#!/usr/bin/env python3
"""
Fast Synthetic MTG Binder Page Generator - Persistent Scene Mode

Usage:
    blender --background --python generate_fast.py -- [args]

This version uses a persistent scene for faster rendering:
- Fixed 3x3 grid (most common layout)
- Reuses scene structure, only swaps textures
- ~2x faster than standard mode
"""

import sys
import argparse
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))


def parse_args():
    """Parse command line arguments after '--'."""
    try:
        idx = sys.argv.index('--')
        args = sys.argv[idx + 1:]
    except ValueError:
        args = []

    parser = argparse.ArgumentParser(
        description="Fast synthetic MTG binder page generation (persistent scene)"
    )
    parser.add_argument(
        "--input", "-i", type=str, required=True,
        help="Path to directory containing Scryfall card images"
    )
    parser.add_argument(
        "--output", "-o", type=str, required=True,
        help="Output directory for rendered images and manifests"
    )
    parser.add_argument(
        "--num-renders", "-n", type=int, default=10000,
        help="Number of binder pages to render (default: 10000)"
    )
    parser.add_argument(
        "--resolution", type=int, default=1024,
        help="Output resolution (square, default: 1024)"
    )
    parser.add_argument(
        "--samples", type=int, default=32,
        help="Cycles samples per pixel (default: 32)"
    )
    parser.add_argument(
        "--resume-from", type=int, default=0,
        help="Resume from page number (for interrupted runs)"
    )

    return parser.parse_args(args)


def main():
    args = parse_args()

    try:
        import bpy
    except ImportError:
        print("Error: This script must be run inside Blender")
        print("Usage: blender --background --python generate_fast.py -- [args]")
        sys.exit(1)

    from blender_synth.config import RenderConfig
    from blender_synth.fast_batch import fast_batch_render

    input_dir = Path(args.input)
    if not input_dir.exists():
        print(f"Error: Input directory does not exist: {input_dir}")
        sys.exit(1)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    render_config = RenderConfig(
        resolution_x=args.resolution,
        resolution_y=args.resolution,
        samples=args.samples,
        use_denoiser=True,
        device="GPU",
    )

    print(f"=== Fast Synthetic Data Generation ===")
    print(f"  Input:       {input_dir}")
    print(f"  Output:      {output_dir}")
    print(f"  Renders:     {args.num_renders}")
    print(f"  Resolution:  {args.resolution}x{args.resolution}")
    print(f"  Samples:     {args.samples}")
    print(f"  Grid:        3x3 (fixed for speed)")
    print()

    stats = fast_batch_render(
        output_dir=output_dir,
        card_images_dir=input_dir,
        num_renders=args.num_renders,
        render_config=render_config,
        resume_from=args.resume_from,
    )

    print("\nGeneration complete!")
    print(f"Output saved to: {output_dir}")


if __name__ == "__main__":
    main()
