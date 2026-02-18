#!/usr/bin/env python3
"""Generate photorealistic synthetic MTG binder page images.

This script generates synthetic training data with enhanced photorealism
features including depth of field, lens distortion, card imperfections,
sleeve scratches/dust, and sensor noise.

Usage:
    blender --background --python generate_photorealistic.py -- [options]

Options:
    --cards DIR          Directory containing card images (required)
    --output DIR         Output directory (default: ./synthetic_photorealistic)
    --num-renders N      Number of pages to render (default: 100)
    --preset PRESET      Photorealism preset: minimal, balanced, maximum (default: balanced)
    --resolution N       Output resolution (default: 2048)
    --samples N          Render samples (default: 64)
    --resume-from N      Resume from page number N
    --help               Show this help message

Presets:
    minimal   - Fast renders with basic enhancements (lens distortion, noise)
    balanced  - Good quality with DOF, imperfections, but no motion blur
    maximum   - Highest quality with all effects enabled

Example:
    blender --background --python generate_photorealistic.py -- \\
        --cards ./card_images --output ./output --num-renders 1000 --preset balanced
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
    # Find arguments after '--'
    try:
        idx = sys.argv.index('--')
        args = sys.argv[idx + 1:]
    except ValueError:
        args = []

    parser = argparse.ArgumentParser(
        description='Generate photorealistic synthetic MTG binder pages',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        '--cards', '-c',
        type=Path,
        required=True,
        help='Directory containing card images',
    )
    parser.add_argument(
        '--output', '-o',
        type=Path,
        default=Path('./synthetic_photorealistic'),
        help='Output directory (default: ./synthetic_photorealistic)',
    )
    parser.add_argument(
        '--num-renders', '-n',
        type=int,
        default=100,
        help='Number of pages to render (default: 100)',
    )
    parser.add_argument(
        '--preset', '-p',
        choices=['minimal', 'balanced', 'maximum'],
        default='balanced',
        help='Photorealism preset (default: balanced)',
    )
    parser.add_argument(
        '--resolution', '-r',
        type=int,
        default=2048,
        help='Output resolution (default: 2048)',
    )
    parser.add_argument(
        '--samples', '-s',
        type=int,
        default=64,
        help='Render samples (default: 64)',
    )
    parser.add_argument(
        '--resume-from',
        type=int,
        default=0,
        help='Resume from page number (default: 0)',
    )

    # Custom feature toggles
    parser.add_argument(
        '--no-dof',
        action='store_true',
        help='Disable depth of field',
    )
    parser.add_argument(
        '--no-lens-distortion',
        action='store_true',
        help='Disable lens distortion',
    )
    parser.add_argument(
        '--no-noise',
        action='store_true',
        help='Disable sensor noise',
    )
    parser.add_argument(
        '--enable-motion-blur',
        action='store_true',
        help='Enable motion blur (disabled by default)',
    )
    parser.add_argument(
        '--dof-fstop',
        type=float,
        default=None,
        help='Override DOF f-stop value',
    )

    return parser.parse_args(args)


def main():
    args = parse_args()

    # Validate card directory
    if not args.cards.exists():
        print(f"Error: Card directory not found: {args.cards}")
        sys.exit(1)

    # Import Blender modules (only available inside Blender)
    try:
        import bpy
    except ImportError:
        print("Error: This script must be run inside Blender")
        print("Usage: blender --background --python generate_photorealistic.py -- [options]")
        sys.exit(1)

    # Import our modules
    from blender_synth.config import RenderConfig
    from blender_synth.photorealism import PhotorealismConfig
    from blender_synth.batch import batch_render

    # Build render config
    render_config = RenderConfig(
        resolution_x=args.resolution,
        resolution_y=args.resolution,
        samples=args.samples,
    )

    # Build photorealism config from preset
    if args.preset == 'minimal':
        photo_config = PhotorealismConfig.minimal()
    elif args.preset == 'maximum':
        photo_config = PhotorealismConfig.maximum()
    else:
        photo_config = PhotorealismConfig.balanced()

    # Apply command-line overrides
    if args.no_dof:
        photo_config.dof.enabled = False
    if args.no_lens_distortion:
        photo_config.lens_distortion.enabled = False
    if args.no_noise:
        photo_config.sensor_noise.enabled = False
    if args.enable_motion_blur:
        photo_config.motion_blur.enabled = True
    if args.dof_fstop is not None:
        photo_config.dof.fstop = args.dof_fstop

    print(f"\n{'='*60}")
    print("Photorealistic Synthetic Data Generator")
    print(f"{'='*60}")
    print(f"Card images:    {args.cards}")
    print(f"Output dir:     {args.output}")
    print(f"Num renders:    {args.num_renders}")
    print(f"Resolution:     {args.resolution}x{args.resolution}")
    print(f"Samples:        {args.samples}")
    print(f"Preset:         {args.preset}")
    print(f"{'='*60}\n")

    # Run batch rendering with photorealism
    result = batch_render(
        output_dir=args.output,
        card_images_dir=args.cards,
        num_renders=args.num_renders,
        render_config=render_config,
        resume_from=args.resume_from,
        photorealism_config=photo_config,
        photorealism_preset=args.preset,
    )

    # Convert to dict for legacy stats output
    stats = {
        "total_renders": result.successful_renders,
        "total_time_seconds": result.total_time_seconds,
        "avg_render_time": result.avg_render_time,
        "card_coverage": result.card_coverage,
    }

    print(f"\n{'='*60}")
    print("Generation Complete!")
    print(f"{'='*60}")
    print(f"Rendered:       {stats['total_renders']} pages")
    print(f"Total time:     {stats['total_time_seconds']/60:.1f} minutes")
    print(f"Avg per page:   {stats['avg_render_time']:.1f} seconds")
    print(f"Card coverage:  {stats['card_coverage']['coverage_percent']:.1f}%")
    print(f"{'='*60}\n")


if __name__ == '__main__':
    main()
