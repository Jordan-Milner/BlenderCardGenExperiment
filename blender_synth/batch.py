"""Unified batch rendering orchestration for synthetic data generation.

This module provides both basic and photorealistic rendering modes through
a single unified API. Use photorealism_config=None for basic mode, or pass
a PhotorealismConfig for photorealistic rendering.

Usage:
    # Basic mode
    batch_render(output_dir, card_dir, num_renders=100)

    # Photorealistic mode
    from blender_synth.photorealism import PhotorealismConfig
    batch_render(output_dir, card_dir, num_renders=100,
                 photorealism_config=PhotorealismConfig.balanced())
"""

import json
import random
import time
import traceback
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

try:
    import bpy
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None

from .config import (
    GridConfig, RenderConfig, MaterialConfig, CameraConfig, SlotConfig,
    PostProcessingConfig, FoilConfig, PageWarpConfig, ClutterConfig,
    GRID_2X2, GRID_2X3, GRID_2X4, GRID_3X3, GRID_3X4,
    GRID_4X4,
    LIGHTING_PRESETS, BACKGROUND_TEXTURES, LightingPreset
)
from .scene import (
    clear_scene, create_binder_page, create_background,
    setup_lighting, setup_camera, setup_render_settings
)
from .ground_truth import compute_page_ground_truth, validate_ground_truth


# =============================================================================
# BATCH RESULT
# =============================================================================

@dataclass
class BatchResult:
    """Result of a batch rendering run with error tracking."""
    successful_renders: int
    failed_renders: List[Tuple[int, str]]  # (page_index, error_message)
    total_time_seconds: float
    avg_render_time: float
    card_coverage: Dict[str, Any]
    photorealism_preset: Optional[str] = None
    visibility_stats: Optional[Dict[str, Any]] = None
    foil_stats: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dictionary."""
        result = {
            "successful_renders": self.successful_renders,
            "failed_renders": [
                {"page": idx, "error": msg} for idx, msg in self.failed_renders
            ],
            "failed_count": len(self.failed_renders),
            "total_time_seconds": self.total_time_seconds,
            "avg_render_time": self.avg_render_time,
            "card_coverage": self.card_coverage,
            "photorealism_preset": self.photorealism_preset,
        }
        if self.visibility_stats:
            result["visibility_stats"] = self.visibility_stats
        if self.foil_stats:
            result["foil_stats"] = self.foil_stats
        return result


# =============================================================================
# CARD POOL
# =============================================================================

class CardPool:
    """Manages sampling cards from the available pool."""

    def __init__(self, card_images_dir: Path, min_appearances: int = 3):
        """Initialize the card pool.

        Args:
            card_images_dir: Directory containing card images
            min_appearances: Minimum times each card should appear
        """
        self.card_images_dir = card_images_dir
        self.min_appearances = min_appearances

        # Find all card images
        self.cards = []
        for ext in ['*.jpg', '*.jpeg', '*.png']:
            self.cards.extend(card_images_dir.glob(ext))

        if not self.cards:
            raise ValueError(f"No card images found in {card_images_dir}")

        print(f"Found {len(self.cards)} card images")

        # Track appearance counts for weighted sampling
        self.appearance_counts = defaultdict(int)

    def sample(self, n: int) -> List[Tuple[Path, str]]:
        """Sample n cards with weighting to ensure minimum appearances.

        Args:
            n: Number of cards to sample

        Returns:
            List of (image_path, card_id) tuples
        """
        # Calculate weights - cards with fewer appearances get higher weight
        weights = []
        for card in self.cards:
            count = self.appearance_counts.get(card, 0)
            # Higher weight for cards below min_appearances
            if count < self.min_appearances:
                weight = self.min_appearances - count + 1
            else:
                weight = 1
            weights.append(weight)

        # Normalize weights
        total = sum(weights)
        weights = [w / total for w in weights]

        # Sample cards
        sampled = random.choices(self.cards, weights=weights, k=n)

        # Update counts and return
        result = []
        for card_path in sampled:
            self.appearance_counts[card_path] += 1
            # Extract card ID from filename (format: {id}_{name}.jpg)
            card_id = card_path.stem.split('_')[0]
            result.append((card_path, card_id))

        return result

    def get_coverage_stats(self) -> Dict[str, Any]:
        """Get statistics about card coverage.

        Returns:
            Dictionary with coverage statistics
        """
        counts = list(self.appearance_counts.values())
        appeared = len([c for c in counts if c > 0])
        return {
            "total_cards": len(self.cards),
            "cards_appeared": appeared,
            "coverage_percent": 100 * appeared / len(self.cards) if self.cards else 0,
            "min_appearances": min(counts) if counts else 0,
            "max_appearances": max(counts) if counts else 0,
            "avg_appearances": sum(counts) / len(counts) if counts else 0,
        }


# =============================================================================
# GRID SELECTION
# =============================================================================

def select_grid_config(
    distribution: Optional[Dict[str, float]] = None
) -> GridConfig:
    """Select a random grid configuration.

    Args:
        distribution: Optional dict mapping grid names to probabilities
                     e.g., {"3x3": 0.7, "2x2": 0.1, "3x4": 0.2}

    Returns:
        Selected GridConfig
    """
    if distribution is None:
        # Weighted towards common real-world layouts, max 4x4
        distribution = {
            "3x3": 0.40,  # Most common
            "3x4": 0.25,  # Very common
            "2x4": 0.12,  # Seen in real photos
            "2x2": 0.05,  # Small pages
            "2x3": 0.06,
            "4x4": 0.12,  # Max size
        }

    grids = {
        "2x2": GRID_2X2,
        "2x3": GRID_2X3,
        "2x4": GRID_2X4,
        "3x3": GRID_3X3,
        "3x4": GRID_3X4,
        "4x4": GRID_4X4,
    }

    names = list(distribution.keys())
    weights = [distribution[n] for n in names]
    selected = random.choices(names, weights=weights, k=1)[0]

    return grids[selected]


# =============================================================================
# UNIFIED RENDER PAGE
# =============================================================================

def render_page(
    output_path: Path,
    card_pool: CardPool,
    grid_config: Optional[GridConfig] = None,
    lighting_preset: Optional[str] = None,
    background: Optional[str] = None,
    render_config: Optional[RenderConfig] = None,
    material_config: Optional[MaterialConfig] = None,
    camera_config: Optional[CameraConfig] = None,
    slot_config: Optional[SlotConfig] = None,
    photorealism_config: Optional[Any] = None,  # PhotorealismConfig
    postprocessing_config: Optional[PostProcessingConfig] = None,
    foil_config: Optional[FoilConfig] = None,
    page_warp_config: Optional[PageWarpConfig] = None,
    clutter_config: Optional[ClutterConfig] = None,
) -> Dict[str, Any]:
    """Render a single binder page with optional photorealism effects.

    This unified function handles both basic and photorealistic rendering.
    Pass photorealism_config=None for basic mode.

    Args:
        output_path: Path for output image (without extension)
        card_pool: Card sampling pool
        grid_config: Grid layout (random if None)
        lighting_preset: Lighting preset name (random if None)
        background: Background type (random if None)
        render_config: Render settings
        material_config: Material settings
        camera_config: Camera settings
        slot_config: Slot randomization settings
        photorealism_config: PhotorealismConfig for enhanced rendering, None for basic
        postprocessing_config: PostProcessingConfig for JPEG conversion and color grading
        foil_config: FoilConfig for foil card rendering
        page_warp_config: PageWarpConfig for page bending simulation
        clutter_config: ClutterConfig for scene clutter (stray cards, dice, etc.)

    Returns:
        Manifest dictionary for this page
    """
    # Use defaults if not specified
    if render_config is None:
        render_config = RenderConfig()
    if material_config is None:
        material_config = MaterialConfig()
    if camera_config is None:
        camera_config = CameraConfig()
    if slot_config is None:
        slot_config = SlotConfig()

    # Random selections
    if grid_config is None:
        grid_config = select_grid_config()
    if lighting_preset is None:
        lighting_preset = random.choice(list(LIGHTING_PRESETS.keys()))
    if background is None:
        background = random.choice(BACKGROUND_TEXTURES)

    # Clear and set up scene
    clear_scene()
    setup_render_settings(render_config)

    # Calculate number of slots
    num_slots = grid_config.rows * grid_config.cols

    # Sample cards (with some empty slots)
    sampled_cards = card_pool.sample(num_slots)

    # Randomly make some slots empty
    card_images = []
    card_ids = []
    for img_path, card_id in sampled_cards:
        if random.random() < slot_config.empty_probability:
            card_images.append(None)
            card_ids.append(None)
        else:
            card_images.append(str(img_path))
            card_ids.append(card_id)

    # Sample extra cards for edge cards (partially visible)
    extra_samples = card_pool.sample(slot_config.max_edge_cards)
    extra_card_images = [str(p) for p, _ in extra_samples]
    extra_card_ids = [cid for _, cid in extra_samples]

    # Find card back image if it exists
    card_back_path = card_pool.card_images_dir / "card_back.jpg"
    if not card_back_path.exists():
        card_back_path = None
    else:
        card_back_path = str(card_back_path)

    # Create background
    create_background(grid_config, background)

    # Create binder page with cards (with optional photorealism)
    page_data = create_binder_page(
        grid_config,
        card_images,
        card_ids,
        slot_config,
        material_config,
        extra_card_images=extra_card_images,
        extra_card_ids=extra_card_ids,
        photorealism_config=photorealism_config,
        card_back_path=card_back_path,
        foil_config=foil_config,
        page_warp_config=page_warp_config,
    )

    # Add scene clutter (stray cards, dice, fingers, etc.)
    clutter_data = None
    if clutter_config is not None and clutter_config.enabled:
        from .clutter import add_scene_clutter
        clutter_data = add_scene_clutter(
            clutter_config,
            grid_config,
            card_pool=card_pool,
            material_config=material_config,
        )

    # Set up lighting
    preset = LIGHTING_PRESETS[lighting_preset]
    setup_lighting(preset, grid_config)

    # Set up camera
    camera, camera_angles = setup_camera(grid_config, camera_config)

    # Apply photorealism effects if enabled
    if photorealism_config is not None:
        from .photorealism import apply_photorealism
        apply_photorealism(
            photorealism_config,
            camera,
            grid_config,
            page_data["slots"],
        )

    # Compute ground truth
    # CRITICAL: Update view layer to ensure all transforms are applied
    # Without this, world_to_camera_view uses stale transform matrices
    scene = bpy.context.scene
    bpy.context.view_layer.update()

    manifest = compute_page_ground_truth(
        page_data,
        scene,
        camera,
        camera_angles,
        lighting_preset,
        background,
    )

    # Add photorealism metadata if enabled
    if photorealism_config is not None:
        manifest["photorealism"] = {
            "preset": _get_preset_name(photorealism_config),
            "dof_enabled": photorealism_config.dof.enabled,
            "dof_fstop": photorealism_config.dof.fstop if photorealism_config.dof.enabled else None,
            "lens_distortion": photorealism_config.lens_distortion.enabled,
            "chromatic_aberration": photorealism_config.chromatic_aberration.enabled,
            "card_imperfections": photorealism_config.card_imperfections.enabled,
            "sleeve_imperfections": photorealism_config.sleeve_imperfections.enabled,
            "sensor_noise": photorealism_config.sensor_noise.enabled,
            "motion_blur": photorealism_config.motion_blur.enabled,
        }

    # Add foil card metadata to manifest
    foil_count = sum(1 for s in manifest["slots"] if s.get("is_foil", False))
    if foil_config is not None and foil_config.enabled:
        manifest["foil"] = {
            "enabled": True,
            "probability": foil_config.probability,
            "foil_count": foil_count,
        }

    # Add page warp metadata
    if page_data.get("page_warp"):
        manifest["page_warp"] = page_data["page_warp"]

    # Add clutter metadata
    if clutter_data is not None and clutter_data.get("enabled"):
        manifest["clutter"] = clutter_data

    # Validate ground truth
    resolution = (render_config.resolution_x, render_config.resolution_y)
    if not validate_ground_truth(manifest, resolution):
        print(f"Warning: Ground truth validation failed for {output_path}")

    # Render
    image_path = output_path.with_suffix('.png')
    scene.render.filepath = str(image_path)
    bpy.ops.render.render(write_still=True)

    # Apply post-processing if configured
    if postprocessing_config is not None:
        from .postprocessing import process_rendered_image
        manifest = process_rendered_image(image_path, postprocessing_config, manifest)

    # Save manifest
    manifest_path = output_path.with_suffix('.json')
    with open(manifest_path, 'w') as f:
        json.dump(manifest, f, indent=2)

    return manifest


def _get_preset_name(config: Any) -> str:
    """Determine which preset (if any) matches the config."""
    # Simple heuristic based on key features
    if not config.dof.enabled and not config.card_imperfections.enabled:
        return "minimal"
    elif config.motion_blur.enabled and config.subsurface.enabled:
        return "maximum"
    else:
        return "balanced"


# =============================================================================
# UNIFIED BATCH RENDER
# =============================================================================

def batch_render(
    output_dir: Path,
    card_images_dir: Path,
    num_renders: int = 10000,
    grid_distribution: Optional[Dict[str, float]] = None,
    render_config: Optional[RenderConfig] = None,
    resume_from: int = 0,
    photorealism_config: Optional[Any] = None,  # PhotorealismConfig
    photorealism_preset: Optional[str] = None,
    postprocessing_config: Optional[PostProcessingConfig] = None,
    foil_config: Optional[FoilConfig] = None,
    page_warp_config: Optional[PageWarpConfig] = None,
    clutter_config: Optional[ClutterConfig] = None,
) -> BatchResult:
    """Run batch rendering of synthetic pages with optional photorealism.

    This unified function handles both basic and photorealistic batch rendering.
    For photorealistic mode, either pass photorealism_config directly or use
    photorealism_preset to select a preset ("minimal", "balanced", "maximum").

    Args:
        output_dir: Output directory for renders
        card_images_dir: Directory containing card images
        num_renders: Number of pages to render
        grid_distribution: Grid size distribution
        render_config: Render settings
        resume_from: Page number to resume from (for interrupted runs)
        photorealism_config: Custom PhotorealismConfig (overrides preset)
        photorealism_preset: Preset name if photorealism_config not provided
        postprocessing_config: PostProcessingConfig for JPEG/color grading
        foil_config: FoilConfig for foil card rendering
        page_warp_config: PageWarpConfig for page bending simulation
        clutter_config: ClutterConfig for scene clutter (stray cards, dice, etc.)

    Returns:
        BatchResult with statistics and error tracking
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    card_pool = CardPool(card_images_dir)

    # Handle photorealism config
    if photorealism_config is None and photorealism_preset is not None:
        from .photorealism import PhotorealismConfig
        if photorealism_preset == "minimal":
            photorealism_config = PhotorealismConfig.minimal()
        elif photorealism_preset == "maximum":
            photorealism_config = PhotorealismConfig.maximum()
        else:
            photorealism_config = PhotorealismConfig.balanced()

    # Print photorealism info if enabled
    if photorealism_config is not None:
        preset_name = photorealism_preset or _get_preset_name(photorealism_config)
        print(f"Using photorealism preset: {preset_name}")
        print(f"  DOF: {photorealism_config.dof.enabled} (f/{photorealism_config.dof.fstop})")
        print(f"  Lens distortion: {photorealism_config.lens_distortion.enabled}")
        print(f"  Card imperfections: {photorealism_config.card_imperfections.enabled}")
        print(f"  Sleeve imperfections: {photorealism_config.sleeve_imperfections.enabled}")
        print(f"  Sensor noise: {photorealism_config.sensor_noise.enabled}")
        print(f"  Motion blur: {photorealism_config.motion_blur.enabled}")

    # Config objects
    if render_config is None:
        render_config = RenderConfig()
    material_config = MaterialConfig()
    camera_config = CameraConfig()
    slot_config = SlotConfig()

    # Print feature info
    if postprocessing_config is not None and postprocessing_config.jpeg_enabled:
        print(f"  JPEG output: enabled (quality {postprocessing_config.jpeg_quality_range})")
    if foil_config is not None and foil_config.enabled:
        print(f"  Foil cards: enabled ({foil_config.probability*100:.0f}% probability)")
    if page_warp_config is not None and page_warp_config.enabled:
        print(f"  Page warp: enabled ({page_warp_config.probability*100:.0f}% probability)")
    if clutter_config is not None and clutter_config.enabled:
        print(f"  Scene clutter: enabled (cards {clutter_config.stray_cards_probability*100:.0f}%, dice {clutter_config.dice_probability*100:.0f}%)")

    start_time = time.time()
    render_times = []
    failed_renders = []
    successful = 0

    # Track stats across all renders
    total_visibility_scores = []
    total_foil_count = 0
    total_card_count = 0

    for i in range(resume_from, num_renders):
        page_start = time.time()

        output_path = output_dir / f"page_{i:04d}"

        # Select grid config based on distribution (or use default)
        grid_config = select_grid_config(grid_distribution)

        try:
            manifest = render_page(
                output_path,
                card_pool,
                grid_config=grid_config,
                lighting_preset=None,  # Random
                background=None,  # Random
                render_config=render_config,
                material_config=material_config,
                camera_config=camera_config,
                slot_config=slot_config,
                photorealism_config=photorealism_config,
                postprocessing_config=postprocessing_config,
                foil_config=foil_config,
                page_warp_config=page_warp_config,
                clutter_config=clutter_config,
            )

            # Collect visibility and foil stats
            for slot in manifest.get("slots", []):
                if not slot.get("empty", True):
                    total_card_count += 1
                    total_visibility_scores.append(slot.get("visibility_score", 1.0))
                    if slot.get("is_foil", False):
                        total_foil_count += 1

            render_time = time.time() - page_start
            render_times.append(render_time)
            successful += 1

            # Progress update every 10 renders
            if (i + 1) % 10 == 0:
                avg_time = sum(render_times[-100:]) / len(render_times[-100:])
                remaining = num_renders - i - 1
                eta_seconds = remaining * avg_time
                eta_minutes = eta_seconds / 60

                print(f"Rendered {i + 1}/{num_renders} "
                      f"({render_time:.1f}s, avg {avg_time:.1f}s, "
                      f"ETA {eta_minutes:.0f}min)")

        except Exception as e:
            error_msg = str(e)
            failed_renders.append((i, error_msg))
            print(f"Error rendering page {i}: {e}")
            traceback.print_exc()
            continue

    total_time = time.time() - start_time

    # Calculate visibility stats
    visibility_stats = None
    if total_visibility_scores:
        visibility_stats = {
            "mean": sum(total_visibility_scores) / len(total_visibility_scores),
            "min": min(total_visibility_scores),
            "max": max(total_visibility_scores),
            "fully_visible_percent": 100 * sum(1 for v in total_visibility_scores if v >= 0.99) / len(total_visibility_scores),
        }

    # Calculate foil stats
    foil_stats = None
    if total_card_count > 0:
        foil_stats = {
            "total_foils": total_foil_count,
            "total_cards": total_card_count,
            "actual_percent": 100 * total_foil_count / total_card_count,
        }

    # Build result
    result = BatchResult(
        successful_renders=successful,
        failed_renders=failed_renders,
        total_time_seconds=total_time,
        avg_render_time=sum(render_times) / len(render_times) if render_times else 0,
        card_coverage=card_pool.get_coverage_stats(),
        photorealism_preset=photorealism_preset or (
            _get_preset_name(photorealism_config) if photorealism_config else None
        ),
        visibility_stats=visibility_stats,
        foil_stats=foil_stats,
    )

    # Save stats
    stats_path = output_dir / "batch_stats.json"
    with open(stats_path, 'w') as f:
        json.dump(result.to_dict(), f, indent=2)

    print(f"\nBatch complete!")
    print(f"Total time: {total_time / 60:.1f} minutes")
    print(f"Successful: {successful}, Failed: {len(failed_renders)}")
    print(f"Average render time: {result.avg_render_time:.1f} seconds")
    print(f"Card coverage: {result.card_coverage['coverage_percent']:.1f}%")

    if visibility_stats:
        print(f"Visibility: {visibility_stats['mean']:.2f} avg, {visibility_stats['fully_visible_percent']:.1f}% fully visible")

    if foil_stats:
        print(f"Foil cards: {foil_stats['total_foils']}/{foil_stats['total_cards']} ({foil_stats['actual_percent']:.1f}%)")

    if failed_renders:
        print(f"\nFailed pages: {[idx for idx, _ in failed_renders]}")

    return result


# =============================================================================
# LEGACY COMPATIBILITY
# =============================================================================

def batch_render_photorealistic(
    output_dir: Path,
    card_images_dir: Path,
    num_renders: int = 10000,
    photo_preset: str = "balanced",
    photo_config: Optional[Any] = None,
    grid_distribution: Optional[Dict[str, float]] = None,
    render_config: Optional[RenderConfig] = None,
    resume_from: int = 0,
) -> Dict[str, Any]:
    """Legacy wrapper for photorealistic batch rendering.

    This function is deprecated. Use batch_render() with photorealism_config instead.

    Returns a dict for backwards compatibility with existing scripts.
    """
    result = batch_render(
        output_dir=output_dir,
        card_images_dir=card_images_dir,
        num_renders=num_renders,
        grid_distribution=grid_distribution,
        render_config=render_config,
        resume_from=resume_from,
        photorealism_config=photo_config,
        photorealism_preset=photo_preset,
    )

    # Return dict for legacy compatibility
    return {
        "total_renders": result.successful_renders,
        "total_time_seconds": result.total_time_seconds,
        "avg_render_time": result.avg_render_time,
        "card_coverage": result.card_coverage,
        "photorealism_preset": result.photorealism_preset,
    }
