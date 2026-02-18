# Blender Synthetic Data Generator

## Overview

This experiment generates synthetic MTG binder page images using Blender's Cycles renderer for training detection and recognition models.

## Quick Commands

```bash
# Test setup (run first!)
blender --background --python test_setup.py

# Generate 10 test renders (basic mode)
./run.sh --num-renders 10

# Generate with photorealism enhancements
./run.sh --num-renders 10 --photorealistic

# Photorealistic with maximum quality
./run.sh -n 100 -p --preset maximum

# Fast photorealistic (lower quality, faster)
./run.sh -n 1000 -p --preset minimal --samples 32

# Full generation
./run.sh --num-renders 10000 --output ./synthetic_data --photorealistic
```

## Key Files

| File | Purpose |
|------|---------|
| `generate.py` | Basic CLI entrypoint |
| `generate_photorealistic.py` | Photorealistic CLI entrypoint |
| `run.sh` | Convenience wrapper (supports both modes) |
| `test_setup.py` | Setup verification |
| `blender_synth/config.py` | All configuration constants |
| `blender_synth/scene.py` | Blender scene setup |
| `blender_synth/photorealism.py` | Photorealism enhancements |
| `blender_synth/ground_truth.py` | Bbox/corner computation |
| `blender_synth/batch.py` | Batch rendering orchestration |
| `blender_synth/foil.py` | Foil card materials |
| `blender_synth/clutter.py` | Scene clutter/debris |
| `blender_synth/nodes.py` | Shader/compositor node helpers |
| `blender_synth/postprocessing.py` | Color grading, GT scaling |

## Photorealism Features

The `--photorealistic` mode adds camera and material effects that match real phone photos:

### Presets

| Preset | Render Time | Quality | Use Case |
|--------|-------------|---------|----------|
| `minimal` | ~3-4s | Basic enhancements | Fast iteration, large datasets |
| `balanced` | ~5-7s | Good quality | Default, production training |
| `maximum` | ~8-12s | Highest quality | Small high-quality datasets |

### Feature Toggles

Each feature can be enabled/disabled in `PhotorealismConfig`:

| Feature | Preset: minimal | balanced | maximum |
|---------|----------------|----------|---------|
| Depth of Field | Off | On (f/4.0) | On (f/2.8) |
| Lens Distortion | On | On | On |
| Chromatic Aberration | Off | On | On |
| Card Imperfections | Off | On | On |
| Sleeve Scratches | Off | On | On |
| Sleeve Smudges | Off | Off | On |
| Sleeve Dust | Off | On | On |
| Sensor Noise | On | On | On |
| Motion Blur | Off | Off | On (10%) |
| Pocket Shadows | Off | On | On |
| SSS (Card Paper) | Off | Off | On |

### CLI Overrides

```bash
# Disable specific features
blender --background --python generate_photorealistic.py -- \
    --cards ./cards --num-renders 100 --preset balanced \
    --no-dof --no-lens-distortion

# Custom DOF
blender --background --python generate_photorealistic.py -- \
    --cards ./cards --num-renders 100 --dof-fstop 1.8

# Enable motion blur (off by default)
blender --background --python generate_photorealistic.py -- \
    --cards ./cards --num-renders 100 --enable-motion-blur
```

## Tuning Realism

Compare renders with reference photos and adjust:

### Basic Adjustments
1. **Plastic reflections** - `MaterialConfig.sleeve_roughness` (lower = glossier)
2. **Lighting** - Edit presets in `LIGHTING_PRESETS` dict
3. **Card alignment** - `SlotConfig.max_rotation`, `max_x_offset`
4. **Background variety** - Add procedural textures in `create_background_material()`

### Photorealism Adjustments (in `photorealism.py`)
1. **Depth of Field** - `DepthOfFieldConfig.fstop` (lower = more blur)
2. **Lens Distortion** - `LensDistortionConfig.distortion` (negative = barrel)
3. **Card Wear** - `CardImperfectionsConfig.edge_wear_probability`
4. **Sleeve Scratches** - `SleeveImperfectionsConfig.scratch_count_range`
5. **Sensor Noise** - `SensorNoiseConfig.strength`

## Output Format

```json
{
  "grid_size": [3, 3],
  "background": "wood",
  "lighting_preset": "overhead",
  "camera_angle_degrees": [5.2, -2.1],
  "photorealism": {
    "preset": "balanced",
    "dof_enabled": true,
    "dof_fstop": 4.0,
    "lens_distortion": true,
    "sensor_noise": true
  },
  "slots": [{
    "card_id": "abc123",
    "bbox": [x, y, w, h],
    "corners": [[x1,y1], [x2,y2], [x3,y3], [x4,y4]],
    "imperfections": {"bowed": false, "z_offset": 0.0003}
  }]
}
```

Corners are in order: TL, TR, BR, BL (clockwise from top-left).

## Performance Notes

- RTX 5080 + OptiX: ~2-4 sec/page at 2048x2048, 64 samples (basic mode)
- Photorealistic balanced: ~5-7 sec/page
- Photorealistic maximum: ~8-12 sec/page
- Use `--samples 32` for faster but noisier renders
- Denoiser handles low sample counts well
- `minimal` preset is ~1.5x faster than `balanced`

## Architecture

```
PhotorealismConfig
├── DepthOfFieldConfig      # Camera DOF (f-stop, focus)
├── LensDistortionConfig    # Barrel distortion, dispersion
├── ChromaticAberrationConfig  # Color fringing
├── CardImperfectionsConfig    # Bowing, edge wear, z-variance
├── SleeveImperfectionsConfig  # Scratches, dust, smudges
├── GlareConfig             # Enhanced glare with falloff
├── EnvironmentConfig       # HDRI / procedural environment
├── MotionBlurConfig        # Camera shake
├── SensorNoiseConfig       # Film grain / sensor noise
├── SubsurfaceScatteringConfig  # Paper translucency
└── ShadowConfig            # Pocket shadows, ring shadows
```
