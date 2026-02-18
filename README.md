# Blender Synthetic MTG Binder Page Generator

Generate synthetic MTG binder page images for training card detection and recognition models.

## Requirements

- **Blender 3.0+** with Cycles renderer
- **CUDA/OptiX-capable GPU** (RTX recommended for speed)
- Python 3.10+ (Blender's embedded Python)

## Installation

1. Install Blender:
   ```bash
   # Arch Linux
   sudo pacman -S blender

   # Or download from https://www.blender.org/download/
   ```

2. Verify GPU support:
   ```bash
   blender --background --python test_setup.py
   ```

## Usage

### Quick Start

```bash
# Test with 10 renders
./run.sh --num-renders 10

# Full dataset (10,000 pages)
./run.sh --num-renders 10000 --output ./synthetic_data
```

### Direct Blender Usage

```bash
blender --background --python generate.py -- \
    --input ../data/card_images \
    --output ./output \
    --num-renders 1000 \
    --resolution 2048 \
    --samples 64
```

### All Options

| Option | Default | Description |
|--------|---------|-------------|
| `--input, -i` | required | Path to Scryfall card images |
| `--output, -o` | required | Output directory |
| `--num-renders, -n` | 10000 | Number of pages to render |
| `--resolution` | 2048 | Output resolution (square) |
| `--samples` | 64 | Cycles samples (lower = faster/noisier) |
| `--grid-distribution` | 3x3:0.7,2x2:0.15,3x4:0.15 | Grid size probabilities |
| `--resume-from` | 0 | Resume from page number |
| `--device` | GPU | Render device (GPU/CPU) |
| `--no-denoise` | false | Disable denoising |

## Output Format

```
output/
  page_0001.png      # Rendered image
  page_0001.json     # Ground truth manifest
  page_0002.png
  page_0002.json
  ...
  batch_stats.json   # Summary statistics
```

### Manifest JSON

```json
{
  "grid_size": [3, 3],
  "background": "wood",
  "lighting_preset": "overhead",
  "camera_angle_degrees": [2.1, -1.5],
  "slots": [
    {
      "position": [0, 0],
      "card_id": "abc123",
      "bbox": [120, 80, 245, 342],
      "corners": [[120, 80], [365, 82], [363, 422], [118, 420]],
      "rotation_degrees": 1.5,
      "empty": false
    }
  ]
}
```

- **bbox**: Axis-aligned bounding box [x, y, width, height]
- **corners**: Four corner points [TL, TR, BR, BL] for oriented detection
- **position**: Grid position [row, col]

## Scene Parameters

### Grid Layouts
- **3x3**: Standard 9-pocket page (most common)
- **2x2**: 4-pocket layout
- **3x4**: 12-pocket layout (3 columns, 4 rows)

### Lighting Presets
- **overhead**: Soft overhead light, minimal shadows
- **angled**: Directional light from upper right
- **warm**: Incandescent-style warm lighting
- **cool**: Daylight-style cool lighting
- **mixed**: Warm main + cool fill

### Backgrounds
- **wood**: Procedural wood grain texture
- **playmat**: Dark fabric (random colors)
- **neutral**: Light grey/beige surface

### Card Variations
- **Rotation**: ±3 degrees per card
- **Position offset**: ±1-1.5mm jitter
- **Empty slots**: ~10% probability

## Performance

On RTX 5080 with default settings (2048x2048, 64 samples + denoiser):
- Expected: ~2-4 seconds per page
- 10,000 pages: ~6-11 hours

Tips for faster rendering:
- Lower samples (32-48) with denoiser still produces usable results
- Lower resolution if training at 128x128 anyway
- Use OptiX denoiser on RTX cards

## Realism Tuning

The generator includes reference-photo-friendly parameters. To tune realism:

1. Generate a small batch (10-20 renders)
2. Compare side-by-side with reference photos
3. Adjust in `blender_synth/config.py`:
   - `MaterialConfig.sleeve_roughness` for plastic reflections
   - `LightingPreset.*` for lighting intensity/color
   - `SlotConfig.*` for card alignment variance

## Architecture

```
blender_synth/           # Core library
  __init__.py            # Package init, public API
  config.py              # Configuration dataclasses
  scene.py               # Blender scene setup (camera, lighting, background)
  batch.py               # Batch rendering orchestration
  ground_truth.py        # Bounding box / corner computation
  photorealism.py        # Camera effects, card/sleeve imperfections
  foil.py                # Foil card materials
  clutter.py             # Scene clutter/debris
  nodes.py               # Shader/compositor node helpers
  postprocessing.py      # Color grading, GT coordinate scaling
generate.py              # Main CLI entrypoint
generate_photorealistic.py  # Photorealistic CLI entrypoint
generate_fast.py         # Fast/lightweight generation
run.sh                   # Convenience wrapper (supports all modes)
test_setup.py            # Setup verification
convert_to_yolo.py       # Convert GT annotations to YOLO format
extract_synthetic_crops.py  # Extract card crops from rendered pages
```
