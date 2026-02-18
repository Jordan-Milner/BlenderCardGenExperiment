#!/usr/bin/env python3
"""
Synthetic MTG Binder Page Generator for Blender

Usage:
    blender --background --python generate.py -- [args]

Example:
    blender --background --python generate.py -- \
        --input /path/to/card_images \
        --output /path/to/output \
        --num-renders 1000

For a quick test with 10 renders:
    blender --background --python generate.py -- \
        --input ../data/card_images \
        --output ./output \
        --num-renders 10
"""

import sys
import argparse
from pathlib import Path

# Add script directory to path for blender_synth imports
SCRIPT_DIR = Path(__file__).parent.resolve()
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))


def parse_args():
    """Parse command line arguments after '--'."""
    # Find args after '--'
    try:
        idx = sys.argv.index("--")
        args = sys.argv[idx + 1 :]
    except ValueError:
        args = []

    parser = argparse.ArgumentParser(
        description="Generate synthetic MTG binder page images for training"
    )
    parser.add_argument(
        "--input",
        "-i",
        type=str,
        required=True,
        help="Path to directory containing Scryfall card images",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        required=True,
        help="Output directory for rendered images and manifests",
    )
    parser.add_argument(
        "--num-renders",
        "-n",
        type=int,
        default=10000,
        help="Number of binder pages to render (default: 10000)",
    )
    parser.add_argument(
        "--resolution",
        type=int,
        default=2048,
        help="Output resolution (square, default: 2048)",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=64,
        help="Cycles samples per pixel (default: 64, lower=faster/noisier)",
    )
    parser.add_argument(
        "--grid-distribution",
        type=str,
        default="3x3:0.7,2x2:0.15,3x4:0.15",
        help="Grid size distribution as 'size:prob,...' (default: 3x3:0.7,2x2:0.15,3x4:0.15)",
    )
    parser.add_argument(
        "--resume-from",
        type=int,
        default=0,
        help="Resume from page number (for interrupted runs)",
    )
    parser.add_argument(
        "--device",
        type=str,
        choices=["GPU", "CPU"],
        default="GPU",
        help="Render device (default: GPU)",
    )
    parser.add_argument(
        "--no-denoise",
        action="store_true",
        help="Disable denoising (faster but noisier)",
    )
    parser.add_argument(
        "--no-photorealism",
        action="store_true",
        help="Disable photorealism enhancements (uses basic rendering)",
    )
    parser.add_argument(
        "--preset",
        type=str,
        default="balanced",
        choices=["minimal", "balanced", "maximum"],
        help="Photorealism preset (default: balanced)",
    )
    parser.add_argument(
        "--jpeg",
        action="store_true",
        default=True,
        help="Output JPEG files (default: enabled)",
    )
    parser.add_argument(
        "--no-jpeg", action="store_true", help="Output PNG files instead of JPEG"
    )
    parser.add_argument(
        "--foil-probability",
        type=float,
        default=0.08,
        help="Probability of a card being foil (default: 0.08 = 8%%)",
    )
    parser.add_argument(
        "--no-foil", action="store_true", help="Disable foil card rendering"
    )
    parser.add_argument(
        "--no-page-warp", action="store_true", help="Disable page warping simulation"
    )
    parser.add_argument(
        "--no-clutter",
        action="store_true",
        help="Disable scene clutter (stray cards, dice, fingers)",
    )
    parser.add_argument(
        "--clutter-stray-prob",
        type=float,
        default=0.6,
        help="Probability of stray cards (default: 0.6 = 60%%)",
    )
    parser.add_argument(
        "--clutter-dice-prob",
        type=float,
        default=0.25,
        help="Probability of dice (default: 0.25 = 25%%)",
    )
    parser.add_argument(
        "--clutter-finger-prob",
        type=float,
        default=0.3,
        help="Probability of fingers at edge (default: 0.3 = 30%%)",
    )

    return parser.parse_args(args)


def parse_grid_distribution(dist_str: str) -> dict:
    """Parse grid distribution string to dict.

    Args:
        dist_str: String like "3x3:0.7,2x2:0.15,3x4:0.15"

    Returns:
        Dict mapping grid names to probabilities
    """
    result = {}
    for item in dist_str.split(","):
        name, prob = item.split(":")
        result[name.strip()] = float(prob.strip())
    return result


def main():
    args = parse_args()

    # Import Blender modules (only available inside Blender)
    try:
        import bpy
    except ImportError:
        print("Error: This script must be run inside Blender")
        print("Usage: blender --background --python generate.py -- [args]")
        sys.exit(1)

    # Import our modules
    from blender_synth.config import (
        RenderConfig,
        PostProcessingConfig,
        FoilConfig,
        PageWarpConfig,
        ClutterConfig,
    )
    from blender_synth.batch import batch_render

    # Validate paths
    input_dir = Path(args.input)
    if not input_dir.exists():
        print(f"Error: Input directory does not exist: {input_dir}")
        sys.exit(1)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Parse grid distribution
    grid_dist = parse_grid_distribution(args.grid_distribution)

    # Create render config
    render_config = RenderConfig(
        resolution_x=args.resolution,
        resolution_y=args.resolution,
        samples=args.samples,
        use_denoiser=not args.no_denoise,
        device=args.device,
    )

    # Set up photorealism config (enabled by default)
    photorealism_config = None
    photorealism_preset = None
    if not args.no_photorealism:
        from blender_synth.photorealism import PhotorealismConfig

        photorealism_preset = args.preset
        if args.preset == "minimal":
            photorealism_config = PhotorealismConfig.minimal()
        elif args.preset == "maximum":
            photorealism_config = PhotorealismConfig.maximum()
        else:
            photorealism_config = PhotorealismConfig.balanced()

    # Set up post-processing config
    postprocessing_config = None
    if not args.no_jpeg:
        postprocessing_config = PostProcessingConfig(
            jpeg_enabled=True,
            keep_png=False,
        )

    # Set up foil config
    foil_config = None
    if not args.no_foil:
        foil_config = FoilConfig(
            enabled=True,
            probability=args.foil_probability,
        )

    # Set up page warp config
    page_warp_config = None
    if not args.no_page_warp:
        page_warp_config = PageWarpConfig(enabled=True)

    # Set up clutter config (enabled by default)
    clutter_config = None
    if not args.no_clutter:
        clutter_config = ClutterConfig(
            enabled=True,
            stray_cards_probability=args.clutter_stray_prob,
            dice_probability=args.clutter_dice_prob,
            fingers_probability=args.clutter_finger_prob,
        )

    print(f"Starting synthetic data generation:")
    print(f"  Input:       {input_dir}")
    print(f"  Output:      {output_dir}")
    print(f"  Renders:     {args.num_renders}")
    print(f"  Resolution:  {args.resolution}x{args.resolution}")
    print(f"  Samples:     {args.samples}")
    print(f"  Device:      {args.device}")
    print(f"  Grid dist:   {grid_dist}")
    print(
        f"  Photorealism: {photorealism_preset if photorealism_config else 'disabled'}"
    )
    print(f"  JPEG output: {postprocessing_config is not None}")
    print(f"  Foil cards:  {foil_config is not None}")
    print(f"  Page warp:   {page_warp_config is not None}")
    print(f"  Clutter:     {clutter_config is not None}")
    print()

    # Run batch rendering
    stats = batch_render(
        output_dir=output_dir,
        card_images_dir=input_dir,
        num_renders=args.num_renders,
        grid_distribution=grid_dist,
        render_config=render_config,
        resume_from=args.resume_from,
        photorealism_config=photorealism_config,
        photorealism_preset=photorealism_preset,
        postprocessing_config=postprocessing_config,
        foil_config=foil_config,
        page_warp_config=page_warp_config,
        clutter_config=clutter_config,
    )

    print("\nGeneration complete!")
    print(f"Output saved to: {output_dir}")


if __name__ == "__main__":
    main()
