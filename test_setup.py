#!/usr/bin/env python3
"""
Test script to verify Blender setup and render a single test page.

Usage:
    blender --background --python test_setup.py

This will:
1. Verify Blender and Cycles are available
2. Create a simple test scene
3. Render a single test image
4. Output diagnostic information
"""

import sys
from pathlib import Path


def test_imports():
    """Test that all required modules are available."""
    print("Testing imports...")

    try:
        import bpy
        print(f"  ✓ bpy (Blender {bpy.app.version_string})")
    except ImportError as e:
        print(f"  ✗ bpy: {e}")
        return False

    try:
        from mathutils import Vector, Matrix
        print("  ✓ mathutils")
    except ImportError as e:
        print(f"  ✗ mathutils: {e}")
        return False

    try:
        from bpy_extras.object_utils import world_to_camera_view
        print("  ✓ bpy_extras")
    except ImportError as e:
        print(f"  ✗ bpy_extras: {e}")
        return False

    return True


def test_gpu():
    """Test GPU compute availability."""
    import bpy

    print("\nTesting GPU compute...")

    prefs = bpy.context.preferences.addons['cycles'].preferences

    # Try CUDA first
    for compute_type in ['CUDA', 'OPTIX', 'HIP', 'METAL']:
        try:
            prefs.compute_device_type = compute_type
            prefs.get_devices()
            devices = [d for d in prefs.devices if d.type == compute_type]
            if devices:
                print(f"  ✓ {compute_type} devices available:")
                for d in devices:
                    print(f"      - {d.name}")
                return compute_type
        except Exception:
            continue

    print("  ⚠ No GPU compute available, falling back to CPU")
    return 'NONE'


def test_render():
    """Render a simple test scene."""
    import bpy

    print("\nRendering test scene...")

    # Clear scene
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)

    # Create a simple plane
    bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, 0))
    plane = bpy.context.active_object

    # Create simple material
    mat = bpy.data.materials.new(name="test_mat")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = (0.8, 0.2, 0.2, 1)
    plane.data.materials.append(mat)

    # Add light
    bpy.ops.object.light_add(type='AREA', location=(0, 0, 2))
    light = bpy.context.active_object
    light.data.energy = 100

    # Add camera
    bpy.ops.object.camera_add(location=(0, -2, 2))
    camera = bpy.context.active_object
    camera.rotation_euler = (0.8, 0, 0)
    bpy.context.scene.camera = camera

    # Configure render settings
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 16  # Low for test
    scene.render.resolution_x = 256
    scene.render.resolution_y = 256

    # Output path
    output_dir = Path(__file__).parent / "test_output"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / "test_render.png"

    scene.render.filepath = str(output_path)

    # Render
    print(f"  Rendering to {output_path}...")
    bpy.ops.render.render(write_still=True)

    if output_path.exists():
        print(f"  ✓ Test render saved to {output_path}")
        return True
    else:
        print(f"  ✗ Render failed")
        return False


def test_card_loading():
    """Test loading a card image as texture."""
    import bpy

    print("\nTesting card image loading...")

    # Find a card image
    card_images_dir = Path(__file__).parent.parent / "data" / "card_images"
    if not card_images_dir.exists():
        print(f"  ⚠ Card images directory not found: {card_images_dir}")
        return True  # Not a failure, just skip

    # Get first image
    images = list(card_images_dir.glob("*.jpg"))[:1]
    if not images:
        print("  ⚠ No card images found")
        return True

    img_path = images[0]
    print(f"  Loading: {img_path.name}")

    try:
        img = bpy.data.images.load(str(img_path))
        print(f"  ✓ Loaded image: {img.size[0]}x{img.size[1]}")
        bpy.data.images.remove(img)
        return True
    except Exception as e:
        print(f"  ✗ Failed to load image: {e}")
        return False


def main():
    print("=" * 50)
    print("Blender Synthetic Data Generator - Setup Test")
    print("=" * 50)
    print()

    all_passed = True

    if not test_imports():
        all_passed = False

    gpu_type = test_gpu()

    if not test_card_loading():
        all_passed = False

    if not test_render():
        all_passed = False

    print("\n" + "=" * 50)
    if all_passed:
        print("All tests passed! Ready to generate synthetic data.")
        print(f"\nRecommended compute type: {gpu_type}")
        print("\nTo generate data, run:")
        print("  ./run.sh --num-renders 10  # Quick test")
        print("  ./run.sh --num-renders 10000  # Full dataset")
    else:
        print("Some tests failed. Please check the errors above.")
    print("=" * 50)


if __name__ == "__main__":
    main()
