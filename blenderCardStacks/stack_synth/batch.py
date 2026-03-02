"""Batch rendering for card stack scenes.

Reuses CardPool from blender_synth.batch for weighted card sampling.
"""

import json
import random
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None

import sys
_BLENDER_SYNTH_PARENT = Path(__file__).parent.parent.parent
if str(_BLENDER_SYNTH_PARENT) not in sys.path:
    sys.path.insert(0, str(_BLENDER_SYNTH_PARENT))

from blender_synth.batch import CardPool
from blender_synth.config import LIGHTING_PRESETS, BACKGROUND_TEXTURES
from blender_synth.postprocessing import process_rendered_image

from .config import StackGeneratorConfig
from .scene import build_stack_scene, CARD_WIDTH, CARD_HEIGHT
from .ground_truth import compute_scene_ground_truth


@dataclass
class StackBatchResult:
    successful_renders: int
    failed_renders: List[Tuple[int, str]]
    total_time_seconds: float
    avg_render_time: float

    def to_dict(self) -> Dict:
        return {
            "successful_renders": self.successful_renders,
            "failed_renders": [{"idx": i, "error": e} for i, e in self.failed_renders],
            "total_time_seconds": round(self.total_time_seconds, 1),
            "avg_render_time": round(self.avg_render_time, 2),
        }


def _random_sleeve_mode(scene_mode: str) -> str:
    """Resolve sleeve_mode for a single stack."""
    if scene_mode in ("sleeved", "unsleeved"):
        return scene_mode
    return random.choice(["sleeved", "unsleeved"])


def _build_scene_layout(
    card_pool: CardPool,
    config: StackGeneratorConfig,
) -> Tuple[List[Dict], str]:
    """Randomly lay out stacks within the safe zone.

    Returns:
        (stacks_data list, sleeve_mode_description)
    """
    n_stacks = random.randint(*config.scene.stacks_per_scene_range)

    max_cards = config.fan.cards_per_stack_range[1]
    max_fan_step = config.fan.fan_step_pct_range[1]
    stack_extent = max_cards * max_fan_step * CARD_HEIGHT
    # Spread stacks across a desk-sized area (max ~30cm radius = 3 Blender units)
    safe_r = min(stack_extent * 0.5 * config.scene.safe_zone_pct, 1.5)

    stacks_data = []
    sleeve_modes_used = set()

    for _ in range(n_stacks):
        n_cards = random.randint(*config.fan.cards_per_stack_range)
        fan_step_pct = random.uniform(*config.fan.fan_step_pct_range)
        angle = random.uniform(0, 360)
        sleeve_mode = _random_sleeve_mode(config.scene.sleeve_mode)
        sleeve_modes_used.add(sleeve_mode)

        base_x = random.uniform(-safe_r, safe_r)
        base_y = random.uniform(-safe_r, safe_r)

        sampled = card_pool.sample(n_cards)
        cards = [(path, cid, path.stem) for path, cid in sampled]

        stacks_data.append({
            "base_x": base_x,
            "base_y": base_y,
            "angle_degrees": angle,
            "fan_step_pct": fan_step_pct,
            "sleeve_mode": sleeve_mode,
            "cards": cards,
        })

    sleeve_desc = "mixed" if len(sleeve_modes_used) > 1 else sleeve_modes_used.pop()
    return stacks_data, sleeve_desc


def render_stack_scene(
    output_dir: Path,
    render_index: int,
    card_pool: CardPool,
    config: StackGeneratorConfig,
    photorealism_config: Optional[Any] = None,
) -> Optional[Dict]:
    """Render one stack scene and write image + GT JSON.

    Returns:
        Ground truth dict on success, None on failure.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    image_stem = f"stack_{render_index:05d}"
    render_path = output_dir / f"{image_stem}.png"

    background = random.choice(BACKGROUND_TEXTURES)
    lighting_preset = random.choice(list(LIGHTING_PRESETS.keys()))
    stacks_data, sleeve_mode_desc = _build_scene_layout(card_pool, config)

    camera, camera_angles, stack_results = build_stack_scene(
        stacks_data, config, background, lighting_preset
    )

    if photorealism_config is not None:
        from blender_synth.photorealism import apply_photorealism
        apply_photorealism(photorealism_config, camera, None)

    bpy.context.scene.render.filepath = str(render_path)
    bpy.ops.render.render(write_still=True)

    render = bpy.context.scene.render
    resolution = (
        int(render.resolution_x * render.resolution_percentage / 100),
        int(render.resolution_y * render.resolution_percentage / 100),
    )
    gt = compute_scene_ground_truth(
        stack_results=stack_results,
        scene=bpy.context.scene,
        camera=camera,
        camera_angles=camera_angles,
        background=background,
        lighting_preset=lighting_preset,
        sleeve_mode=sleeve_mode_desc,
        resolution=resolution,
        min_strip_visible_pct=config.scene.min_strip_visible_pct,
    )
    gt["image"] = f"{image_stem}.jpg"
    gt["resolution"] = list(resolution)

    process_rendered_image(render_path, config.post, gt)

    json_path = output_dir / f"{image_stem}.json"
    with open(json_path, "w") as f:
        json.dump(gt, f, indent=2)

    return gt


def batch_render_stacks(
    output_dir: Path,
    card_images_dir: Path,
    num_renders: int,
    config: StackGeneratorConfig,
    photorealism_config: Optional[Any] = None,
    resume_from: int = 0,
) -> StackBatchResult:
    """Run a full batch of stack renders.

    Args:
        resume_from: Skip renders below this index (for resuming interrupted runs).
    """
    card_pool = CardPool(card_images_dir)
    failed = []
    start = time.time()
    successful = 0

    for i in range(resume_from, num_renders):
        t0 = time.time()
        try:
            gt = render_stack_scene(
                output_dir, i, card_pool, config, photorealism_config
            )
            if gt is not None:
                successful += 1
                elapsed = time.time() - t0
                n_strips = sum(len(s["cards"]) for s in gt["stacks"])
                print(f"[{i+1}/{num_renders}] OK — {n_strips} strips, {elapsed:.1f}s")
        except Exception as e:
            failed.append((i, str(e)))
            traceback.print_exc()
            print(f"[{i+1}/{num_renders}] FAILED: {e}")

    total = time.time() - start
    result = StackBatchResult(successful, failed, total, total / max(successful, 1))
    (output_dir / "batch_summary.json").write_text(
        json.dumps(result.to_dict(), indent=2)
    )
    return result
