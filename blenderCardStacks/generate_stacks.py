#!/usr/bin/env python3
"""Generate synthetic card stack images for detector training.

Run from inside Blender (background mode):

    blender --background --python generate_stacks.py -- \\
        --cards PATH --output PATH --num-renders N [--preset PRESET]

Args after '--' are parsed by argparse; everything before is consumed by Blender.

Presets: minimal | balanced | maximum  (default: balanced)
"""

import sys
import argparse
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

BLENDER_SYNTH_PARENT = SCRIPT_DIR.parent
if str(BLENDER_SYNTH_PARENT) not in sys.path:
    sys.path.insert(0, str(BLENDER_SYNTH_PARENT))


def parse_args():
    """Parse arguments after '--' (Blender consumes everything before)."""
    try:
        idx = sys.argv.index('--')
        args = sys.argv[idx + 1:]
    except ValueError:
        args = []

    parser = argparse.ArgumentParser(
        description='Generate synthetic card stack images for MTGScanner training',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('--cards', '-c', type=Path, required=True,
                        help='Directory of card images ({8char_id}_{name}.jpg)')
    parser.add_argument('--output', '-o', type=Path,
                        default=Path('./stack_output'),
                        help='Output directory (default: ./stack_output)')
    parser.add_argument('--num-renders', '-n', type=int, default=20,
                        help='Number of scenes to render (default: 20)')
    parser.add_argument('--preset', type=str, default='balanced',
                        choices=['minimal', 'balanced', 'maximum'],
                        help='Photorealism preset (default: balanced)')
    parser.add_argument('--samples', type=int, default=64,
                        help='Render samples (default: 64)')
    parser.add_argument('--resume-from', type=int, default=0,
                        help='Resume from render index N (default: 0)')
    return parser.parse_args(args)


def main():
    args = parse_args()

    from blender_synth.config import RenderConfig
    from blender_synth.photorealism import PhotorealismConfig
    from stack_synth.config import StackGeneratorConfig
    from stack_synth.batch import batch_render_stacks

    config = StackGeneratorConfig(
        render=RenderConfig(samples=args.samples),
    )

    preset_map = {
        'minimal': PhotorealismConfig.minimal(),
        'balanced': PhotorealismConfig.balanced(),
        'maximum': PhotorealismConfig.maximum(),
    }
    photo_config = preset_map[args.preset]

    print(f"Generating {args.num_renders} stack scenes → {args.output}")
    print(f"Cards: {args.cards}  |  Preset: {args.preset}  |  Samples: {args.samples}")

    result = batch_render_stacks(
        output_dir=args.output,
        card_images_dir=args.cards,
        num_renders=args.num_renders,
        config=config,
        photorealism_config=photo_config,
        resume_from=args.resume_from,
    )

    print(f"\nDone: {result.successful_renders} OK, "
          f"{len(result.failed_renders)} failed, "
          f"{result.avg_render_time:.1f}s avg")


if __name__ == '__main__':
    main()
