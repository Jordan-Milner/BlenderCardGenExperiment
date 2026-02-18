"""Post-render image processing using Pillow.

This module handles image processing that happens AFTER Blender renders,
including JPEG compression, resolution variants, and color grading.
These operations use Pillow (not Blender) for flexibility and speed.

Usage:
    from blender_synth.postprocessing import process_rendered_image
    from blender_synth.config import PostProcessingConfig

    config = PostProcessingConfig(jpeg_enabled=True)
    manifest = process_rendered_image(png_path, config, manifest)
"""

import random
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageEnhance, ImageFilter
    PILLOW_AVAILABLE = True
except ImportError:
    PILLOW_AVAILABLE = False
    Image = None

from .config import PostProcessingConfig


def apply_color_grading(
    image: "Image.Image",
    config: PostProcessingConfig,
) -> "Image.Image":
    """Apply color grading adjustments to simulate phone camera variability.

    Args:
        image: PIL Image object
        config: PostProcessingConfig with grading parameters

    Returns:
        Color-graded PIL Image
    """
    if not config.color_grading_enabled:
        return image

    # Convert to RGB if needed (PNG might have alpha)
    if image.mode == 'RGBA':
        # Create white background and composite
        background = Image.new('RGB', image.size, (255, 255, 255))
        background.paste(image, mask=image.split()[3])
        image = background
    elif image.mode != 'RGB':
        image = image.convert('RGB')

    # Temperature shift (warm/cool)
    temp_shift = random.uniform(*config.temperature_shift_range)
    if abs(temp_shift) > 0.01:
        # Split into channels
        r, g, b = image.split()

        # Warm = more red/yellow, less blue
        # Cool = more blue, less red/yellow
        if temp_shift > 0:  # Warm
            r = r.point(lambda x: min(255, int(x * (1 + temp_shift))))
            b = b.point(lambda x: max(0, int(x * (1 - temp_shift * 0.5))))
        else:  # Cool
            b = b.point(lambda x: min(255, int(x * (1 - temp_shift))))
            r = r.point(lambda x: max(0, int(x * (1 + temp_shift * 0.5))))

        image = Image.merge('RGB', (r, g, b))

    # Saturation
    saturation = random.uniform(*config.saturation_range)
    if abs(saturation - 1.0) > 0.01:
        enhancer = ImageEnhance.Color(image)
        image = enhancer.enhance(saturation)

    # Brightness
    brightness_offset = random.uniform(*config.brightness_range)
    if abs(brightness_offset) > 0.005:
        enhancer = ImageEnhance.Brightness(image)
        # Convert offset to multiplier (offset of 0.03 -> multiplier of 1.03)
        image = enhancer.enhance(1.0 + brightness_offset)

    # Contrast
    contrast = random.uniform(*config.contrast_range)
    if abs(contrast - 1.0) > 0.01:
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(contrast)

    return image


def scale_ground_truth(
    manifest: Dict[str, Any],
    scale: float,
) -> Dict[str, Any]:
    """Scale ground truth coordinates for resolution variants.

    Args:
        manifest: Original manifest with bbox/corners at original resolution
        scale: Scale factor (e.g., 0.5 for half resolution)

    Returns:
        New manifest with scaled coordinates
    """
    scaled = deepcopy(manifest)

    def scale_slot(slot: Dict[str, Any]) -> Dict[str, Any]:
        if slot.get("bbox"):
            # bbox is [x, y, w, h]
            slot["bbox"] = [v * scale for v in slot["bbox"]]
        if slot.get("corners"):
            # corners is [[x1,y1], [x2,y2], ...]
            slot["corners"] = [[x * scale, y * scale] for x, y in slot["corners"]]
        return slot

    scaled["slots"] = [scale_slot(s) for s in scaled.get("slots", [])]
    scaled["edge_cards"] = [scale_slot(s) for s in scaled.get("edge_cards", [])]

    return scaled


def process_rendered_image(
    png_path: Path,
    config: PostProcessingConfig,
    manifest: Dict[str, Any],
) -> Dict[str, Any]:
    """Process a rendered PNG image with JPEG conversion and optional variants.

    Args:
        png_path: Path to the rendered PNG file
        config: PostProcessingConfig with processing settings
        manifest: Ground truth manifest for this image

    Returns:
        Updated manifest with any post-processing metadata
    """
    if not PILLOW_AVAILABLE:
        print("Warning: Pillow not available, skipping post-processing")
        return manifest

    png_path = Path(png_path)
    if not png_path.exists():
        print(f"Warning: PNG file not found: {png_path}")
        return manifest

    # Load the image
    image = Image.open(png_path)
    original_size = image.size

    # Apply color grading
    image = apply_color_grading(image, config)

    # Track output files in manifest
    manifest["postprocessing"] = {
        "original_resolution": list(original_size),
        "jpeg_enabled": config.jpeg_enabled,
        "color_grading_applied": config.color_grading_enabled,
    }

    # Save JPEG at full resolution
    if config.jpeg_enabled:
        jpeg_quality = random.randint(*config.jpeg_quality_range)
        jpeg_path = png_path.with_suffix('.jpg')

        # Ensure RGB mode for JPEG
        if image.mode == 'RGBA':
            background = Image.new('RGB', image.size, (255, 255, 255))
            background.paste(image, mask=image.split()[3])
            image = background
        elif image.mode != 'RGB':
            image = image.convert('RGB')

        image.save(jpeg_path, 'JPEG', quality=jpeg_quality, optimize=True)
        manifest["postprocessing"]["jpeg_quality"] = jpeg_quality
        manifest["postprocessing"]["jpeg_path"] = str(jpeg_path.name)

        # Delete PNG if configured
        if not config.keep_png:
            png_path.unlink()
            manifest["postprocessing"]["png_deleted"] = True

    # Create resolution variants
    if config.resolution_variants:
        variants = []
        for target_size in config.resolution_variants:
            if target_size >= original_size[0]:
                continue  # Skip if target is larger than original

            # Calculate scale and new dimensions
            scale = target_size / original_size[0]
            new_size = (target_size, int(original_size[1] * scale))

            # Resize image
            variant_image = image.resize(new_size, Image.Resampling.LANCZOS)

            # Save variant
            variant_suffix = f"_{target_size}"
            if config.jpeg_enabled:
                variant_path = png_path.with_stem(png_path.stem + variant_suffix).with_suffix('.jpg')
                jpeg_quality = random.randint(*config.jpeg_quality_range)
                variant_image.save(variant_path, 'JPEG', quality=jpeg_quality, optimize=True)
            else:
                variant_path = png_path.with_stem(png_path.stem + variant_suffix).with_suffix('.png')
                variant_image.save(variant_path, 'PNG')

            # Scale ground truth for this variant
            variant_manifest = scale_ground_truth(manifest, scale)
            variant_manifest["postprocessing"]["resolution"] = list(new_size)

            # Save variant manifest
            manifest_path = variant_path.with_suffix('.json')
            import json
            with open(manifest_path, 'w') as f:
                json.dump(variant_manifest, f, indent=2)

            variants.append({
                "resolution": target_size,
                "path": str(variant_path.name),
                "manifest_path": str(manifest_path.name),
            })

        manifest["postprocessing"]["variants"] = variants

    return manifest
