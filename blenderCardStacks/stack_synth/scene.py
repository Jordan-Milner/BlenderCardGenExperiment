"""Blender scene construction for card stack rendering.

Reuses card material, background, lighting, and render setup from blender_synth.
New geometry: fan stacks of N card planes.
"""

import math
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    from mathutils import Vector, Euler
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None
    Vector = None

from blender_synth.scene import (
    clear_scene,
    create_card_material,
    create_sleeve_material_with_glare,
    create_background,
    setup_lighting,
    setup_render_settings,
)
from blender_synth.config import LIGHTING_PRESETS, BACKGROUND_TEXTURES

from .config import StackGeneratorConfig
from .geometry import card_positions_in_stack

# Standard MTG card dimensions in Blender units (1 unit = 10cm)
CARD_WIDTH = 0.63
CARD_HEIGHT = 0.88


def create_card_plane(
    image_path: str,
    card_id: str,
    cx: float, cy: float, cz: float,
    angle_rad: float,
    config: StackGeneratorConfig,
    sleeved: bool = False,
) -> Any:
    """Create a single card plane mesh in Blender.

    The card's local +Y axis points in the fan/name direction.
    Rotation is around Z by angle_rad.

    Returns:
        Blender mesh object.
    """
    bpy.ops.mesh.primitive_plane_add(
        size=1,
        location=(cx, cy, cz),
        rotation=(0, 0, angle_rad),
    )
    card_obj = bpy.context.active_object
    card_obj.name = f"card_{card_id}_{cx:.3f}_{cy:.3f}"

    # Scale to card dimensions
    card_obj.scale = (CARD_WIDTH, CARD_HEIGHT, 1.0)
    bpy.ops.object.transform_apply(scale=True)

    # Apply card material
    mat = create_card_material(image_path, card_id, config.material)
    card_obj.data.materials.append(mat)

    if sleeved:
        sleeve_mat = create_sleeve_material_with_glare(config.material)
        card_obj.data.materials.append(sleeve_mat)

    return card_obj


def create_card_stack(
    base_x: float,
    base_y: float,
    base_z: float,
    stack_angle_degrees: float,
    cards: List[Tuple[Path, str, str]],  # (image_path, card_id, card_name)
    fan_step_pct: float,
    sleeve_mode: str,
    config: StackGeneratorConfig,
) -> Dict[str, Any]:
    """Create a fan stack of card planes in the Blender scene.

    Args:
        cards: List of (image_path, card_id, card_name). cards[0] = top card.
        fan_step_pct: Fraction of card height exposed per card.
        sleeve_mode: "sleeved", "unsleeved", or "mixed" (resolved per-card here).

    Returns:
        Dict with stack metadata and per-card entries including mesh objects and transforms.
    """
    angle_rad = math.radians(stack_angle_degrees)
    positions = card_positions_in_stack(
        base_x, base_y, base_z,
        stack_angle_degrees,
        n_cards=len(cards),
        fan_step_pct=fan_step_pct,
        card_height=CARD_HEIGHT,
        z_epsilon=config.fan.z_epsilon,
    )

    card_entries = []
    for i, ((image_path, card_id, card_name), (cx, cy, cz)) in enumerate(
        zip(cards, positions)
    ):
        sleeved = (sleeve_mode == "sleeved") or (
            sleeve_mode == "mixed" and random.random() < 0.5
        )
        micro_rot = math.radians(
            random.uniform(
                -config.fan.micro_rotation_degrees,
                config.fan.micro_rotation_degrees,
            )
        )
        total_angle_rad = angle_rad + micro_rot

        card_obj = create_card_plane(
            str(image_path), card_id,
            cx, cy, cz,
            total_angle_rad,
            config,
            sleeved=sleeved,
        )

        is_top = (i == 0)
        visible_fraction = 1.0 if is_top else fan_step_pct

        card_entries.append({
            "stack_pos": i,
            "card_id": card_id,
            "card_name": card_name,
            "sleeved": sleeved,
            "fully_visible": is_top,
            "visible_fraction": visible_fraction,
            "cx": cx, "cy": cy, "cz": cz,
            "angle_rad": total_angle_rad,
            "mesh": card_obj,
        })

    return {
        "stack_angle_degrees": stack_angle_degrees,
        "fan_step_pct": fan_step_pct,
        "sleeve_mode": sleeve_mode,
        "cards": card_entries,
    }


def setup_overhead_camera(
    scene_radius: float,
    config: StackGeneratorConfig,
) -> Tuple[Any, Tuple[float, float, float]]:
    """Create an overhead camera looking down at the card stacks.

    Args:
        scene_radius: Approximate half-extent of the scene in Blender units.

    Returns:
        (camera object, (pitch, lateral, roll) angles in degrees)
    """
    pitch = random.uniform(0, config.camera.max_pitch)
    lateral = random.uniform(-config.camera.max_lateral, config.camera.max_lateral)
    roll = random.uniform(-config.camera.max_roll, config.camera.max_roll)

    fov_rad = math.radians(config.camera.fov)
    base_dist = scene_radius / math.tan(fov_rad / 2)
    variance = random.uniform(
        1 - config.camera.distance_variance,
        1 + config.camera.distance_variance,
    )
    dist = base_dist * config.camera.distance_margin * variance

    cx = dist * math.sin(math.radians(lateral))
    cy = -dist * math.sin(math.radians(pitch))
    cz = dist * math.cos(math.radians(pitch))

    bpy.ops.object.camera_add(location=(cx, cy, cz))
    camera = bpy.context.active_object
    camera.name = "StackCamera"

    direction = Vector((0, 0, 0)) - Vector((cx, cy, cz))
    rot_quat = direction.to_track_quat('-Z', 'Y')
    camera.rotation_euler = rot_quat.to_euler()
    camera.rotation_euler.z += math.radians(roll)

    camera.data.lens_unit = 'FOV'
    camera.data.angle = fov_rad

    bpy.context.scene.camera = camera
    return camera, (pitch, lateral, roll)


def build_stack_scene(
    stacks_data: List[Dict],
    config: StackGeneratorConfig,
    background: str,
    lighting_preset: str,
) -> Tuple[Any, Tuple[float, float, float], List[Dict]]:
    """Assemble a full Blender scene with card stacks.

    Args:
        stacks_data: List of dicts with keys: base_x, base_y, angle_degrees,
                     fan_step_pct, sleeve_mode, cards [(path, id, name), ...].

    Returns:
        (camera, camera_angles, stack_results)
    """
    clear_scene()
    create_background(background, config.material)
    preset = LIGHTING_PRESETS[lighting_preset]
    setup_lighting(preset)
    setup_render_settings(config.render)

    stack_results = []
    for sd in stacks_data:
        result = create_card_stack(
            base_x=sd["base_x"],
            base_y=sd["base_y"],
            base_z=0.001,
            stack_angle_degrees=sd["angle_degrees"],
            cards=sd["cards"],
            fan_step_pct=sd["fan_step_pct"],
            sleeve_mode=sd["sleeve_mode"],
            config=config,
        )
        stack_results.append(result)

    # Camera framing: scene radius from stack extents
    all_x = [sd["base_x"] for sd in stacks_data]
    all_y = [sd["base_y"] for sd in stacks_data]
    scene_radius = max(
        max(abs(x) for x in all_x) + CARD_WIDTH,
        max(abs(y) for y in all_y) + CARD_HEIGHT,
        1.0,
    )

    camera, angles = setup_overhead_camera(scene_radius, config)
    return camera, angles, stack_results
