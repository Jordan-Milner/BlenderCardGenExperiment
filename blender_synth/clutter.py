"""Scene clutter objects for realistic environmental context.

Real photos of binder pages often have other objects partially visible:
- Stray cards on the desk
- Fingers holding the page
- Dice, tokens, pens
- Other random desk items

This module adds these objects to make synthetic images more realistic.
"""

import math
import random
from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    from mathutils import Vector

    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None

from .config import ClutterConfig


def create_stray_card(
    position: Tuple[float, float, float],
    rotation: float,
    card_image_path: Optional[str],
    card_id: str,
    material_config: Any,
) -> Any:
    """Create a stray card lying on the desk surface.

    Args:
        position: (x, y, z) position on desk
        rotation: Z rotation in degrees
        card_image_path: Path to card image (None for face-down)
        card_id: Card identifier
        material_config: Material configuration

    Returns:
        Blender mesh object
    """
    if not BLENDER_AVAILABLE:
        return None

    # Import here to avoid circular dependency
    from .scene import create_card_material, create_card_plane

    # Card dimensions (standard MTG)
    size = (0.63, 0.88)

    # Create material
    if card_image_path:
        material = create_card_material(
            card_image_path, f"stray_{card_id}", material_config
        )
    else:
        # Face-down card - dark back
        material = bpy.data.materials.new(name=f"stray_back_{card_id}")
        material.use_nodes = True
        nodes = material.node_tree.nodes
        links = material.node_tree.links
        nodes.clear()
        output = nodes.new("ShaderNodeOutputMaterial")
        principled = nodes.new("ShaderNodeBsdfPrincipled")
        principled.inputs["Base Color"].default_value = (
            0.15,
            0.12,
            0.18,
            1,
        )  # Dark purple-ish
        principled.inputs["Roughness"].default_value = 0.5
        links.new(principled.outputs["BSDF"], output.inputs["Surface"])

    card = create_card_plane(
        f"stray_card_{card_id}", position, size, rotation, material
    )

    return card


def create_die(
    position: Tuple[float, float, float],
    die_type: str = "d20",
    color: Tuple[float, float, float, float] = None,
) -> Any:
    """Create a die object.

    Args:
        position: (x, y, z) position
        die_type: "d6" or "d20"
        color: RGBA color (random if None)

    Returns:
        Blender mesh object
    """
    if not BLENDER_AVAILABLE:
        return None

    if color is None:
        # Random die colors
        colors = [
            (0.8, 0.1, 0.1, 1),  # Red
            (0.1, 0.1, 0.8, 1),  # Blue
            (0.1, 0.7, 0.1, 1),  # Green
            (0.9, 0.9, 0.9, 1),  # White
            (0.1, 0.1, 0.1, 1),  # Black
            (0.8, 0.6, 0.1, 1),  # Gold
            (0.6, 0.1, 0.6, 1),  # Purple
        ]
        color = random.choice(colors)

    if die_type == "d6":
        bpy.ops.mesh.primitive_cube_add(size=0.04, location=position)
    else:  # d20
        bpy.ops.mesh.primitive_ico_sphere_add(
            radius=0.025, subdivisions=1, location=position
        )

    die = bpy.context.active_object
    die.name = f"die_{die_type}_{random.randint(0, 9999)}"

    # Random rotation
    die.rotation_euler = (
        random.uniform(0, 6.28),
        random.uniform(0, 6.28),
        random.uniform(0, 6.28),
    )

    # Material
    mat = bpy.data.materials.new(name=f"die_mat_{die.name}")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    principled = nodes.get("Principled BSDF")
    if principled:
        principled.inputs["Base Color"].default_value = color
        principled.inputs["Roughness"].default_value = 0.3
        principled.inputs["Specular IOR Level"].default_value = 0.5
    die.data.materials.append(mat)

    return die


def create_finger(
    position: Tuple[float, float, float],
    rotation: float,
    edge: str = "bottom",
) -> List[Any]:
    """Create a simplified finger shape at frame edge.

    Args:
        position: Base position
        rotation: Rotation angle
        edge: Which edge ("top", "bottom", "left", "right")

    Returns:
        List of Blender objects making up the finger
    """
    if not BLENDER_AVAILABLE:
        return []

    objects = []

    # Finger is a simple cylinder with rounded end
    # Skin tone colors
    skin_tones = [
        (0.96, 0.80, 0.69, 1),  # Light
        (0.87, 0.72, 0.53, 1),  # Medium light
        (0.76, 0.57, 0.42, 1),  # Medium
        (0.55, 0.38, 0.26, 1),  # Medium dark
        (0.36, 0.24, 0.16, 1),  # Dark
    ]
    skin_color = random.choice(skin_tones)

    # Create finger material
    mat = bpy.data.materials.new(name="finger_skin")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    principled = nodes.get("Principled BSDF")
    if principled:
        principled.inputs["Base Color"].default_value = skin_color
        principled.inputs["Roughness"].default_value = 0.6
        principled.inputs["Subsurface Weight"].default_value = 0.3
        principled.inputs["Subsurface Radius"].default_value = (0.01, 0.005, 0.003)

    # Main finger body (cylinder) - 25% larger than before
    bpy.ops.mesh.primitive_cylinder_add(
        radius=0.0275,  # ~2.75cm diameter finger (was 2.2cm)
        depth=0.15,  # Length visible (was 0.12)
        location=position,
    )
    finger = bpy.context.active_object
    finger.name = "finger_body"

    # Orient based on edge
    if edge == "bottom":
        finger.rotation_euler = (math.radians(90), 0, math.radians(rotation))
    elif edge == "top":
        finger.rotation_euler = (math.radians(-90), 0, math.radians(rotation))
    elif edge == "left":
        finger.rotation_euler = (0, math.radians(90), math.radians(rotation))
    else:  # right
        finger.rotation_euler = (0, math.radians(-90), math.radians(rotation))

    finger.data.materials.append(mat)
    objects.append(finger)

    # Fingertip (sphere) - 25% larger
    tip_offset = Vector((0, 0, 0.075))  # Match new depth
    tip_pos = Vector(position) + tip_offset
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=0.0275,  # Match new finger radius
        location=tuple(tip_pos),
    )

    tip = bpy.context.active_object
    tip.name = "finger_tip"
    tip.data.materials.append(mat)
    tip.parent = finger

    objects.append(finger)
    objects.append(tip)

    return objects


def create_small_object(position: Tuple[float, float, float]) -> Any:
    """Create a small object (placeholder - currently disabled).

    Args:
        position: (x, y, z) position

    Returns:
        None (disabled)
    """
    # Disabled for now - focus on fingers
    return None


def add_scene_clutter(
    config: ClutterConfig,
    grid_config: Any,
    card_pool: Any = None,
    material_config: Any = None,
) -> Dict[str, Any]:
    """Add clutter objects to the scene.

    Args:
        config: Clutter configuration
        grid_config: Grid config for positioning
        card_pool: Optional card pool for stray card images
        material_config: Material config for cards

    Returns:
        Dictionary with clutter metadata
    """
    if not config.enabled or not BLENDER_AVAILABLE:
        return {"enabled": False}

    result = {
        "enabled": True,
        "stray_cards": [],
        "dice": [],
        "fingers": [],
        "small_objects": [],
    }

    # Calculate frame boundaries (where clutter can appear)
    page_w = grid_config.page_width
    page_h = grid_config.page_height

    # Clutter appears outside the main page area but within camera view
    # Positions are relative to page center (0,0)

    # --- Stray Cards ---
    if config.stray_cards_enabled and random.random() < config.stray_cards_probability:
        count = random.randint(*config.stray_cards_count_range)
        for i in range(count):
            # Position outside page bounds
            side = random.choice(["left", "right", "top", "bottom", "corner"])

            if side == "left":
                x = -page_w / 2 - random.uniform(0.1, 0.4)
                y = random.uniform(-page_h / 2, page_h / 2)
            elif side == "right":
                x = page_w / 2 + random.uniform(0.1, 0.4)
                y = random.uniform(-page_h / 2, page_h / 2)
            elif side == "top":
                x = random.uniform(-page_w / 2, page_w / 2)
                y = page_h / 2 + random.uniform(0.1, 0.3)
            elif side == "bottom":
                x = random.uniform(-page_w / 2, page_w / 2)
                y = -page_h / 2 - random.uniform(0.1, 0.3)
            else:  # corner
                x = random.choice([-1, 1]) * (page_w / 2 + random.uniform(0.1, 0.3))
                y = random.choice([-1, 1]) * (page_h / 2 + random.uniform(0.1, 0.3))

            z = -0.001  # On desk surface
            rotation = random.uniform(-45, 45)

            # Get card image if pool available
            card_image = None
            card_id = f"stray_{i}"
            if card_pool and random.random() > 0.3:  # 70% face up
                samples = card_pool.sample(1)
                if samples:
                    card_image = str(samples[0][0])
                    card_id = samples[0][1]

            card = create_stray_card(
                (x, y, z),
                rotation,
                card_image,
                card_id,
                material_config,
            )
            if card:
                result["stray_cards"].append(
                    {
                        "position": [x, y, z],
                        "rotation": rotation,
                        "card_id": card_id if card_image else None,
                        "face_down": card_image is None,
                    }
                )

    # --- Dice ---
    if config.dice_enabled and random.random() < config.dice_probability:
        count = random.randint(*config.dice_count_range)
        for i in range(count):
            x = random.uniform(-page_w, page_w) * 0.8
            y = random.uniform(-page_h, page_h) * 0.8
            # Avoid placing on cards
            if abs(x) < page_w / 2 - 0.1 and abs(y) < page_h / 2 - 0.1:
                # Move outside
                if random.random() > 0.5:
                    x = (page_w / 2 + random.uniform(0.05, 0.2)) * (1 if x > 0 else -1)
                else:
                    y = (page_h / 2 + random.uniform(0.05, 0.2)) * (1 if y > 0 else -1)

            z = 0.02  # Sitting on surface
            die_type = random.choice(["d6", "d20"])

            die = create_die((x, y, z), die_type)
            if die:
                result["dice"].append(
                    {
                        "position": [x, y, z],
                        "type": die_type,
                    }
                )

    # --- Fingers ---
    if config.fingers_enabled and random.random() < config.fingers_probability:
        edge = random.choice(["bottom", "left", "right"])

        # Position fingers so they extend INTO the page area to obstruct cards
        # Finger depth is 0.15m (15cm), extends 0.075m (7.5cm) from center
        # We need to position the center well inside so the finger overlaps cards
        finger_reach = 0.075  # Half of finger depth

        if edge == "bottom":
            x = random.uniform(-page_w / 4, page_w / 4)
            # Position center 10-20cm inside the page so finger extends into cards
            y = -page_h / 2 + finger_reach + random.uniform(0.10, 0.20)
        elif edge == "left":
            # Position center 10-20cm inside the page so finger extends into cards
            x = -page_w / 2 + finger_reach + random.uniform(0.10, 0.20)
            y = random.uniform(-page_h / 4, page_h / 4)
        else:  # right
            # Position center 10-20cm inside the page so finger extends into cards
            x = page_w / 2 - finger_reach - random.uniform(0.10, 0.20)
            y = random.uniform(-page_h / 4, page_h / 4)

        z = 0.005  # Lower Z to be on card level
        rotation = random.uniform(-15, 15)

        fingers = create_finger((x, y, z), rotation, edge)
        if fingers:
            result["fingers"].append(
                {
                    "position": [x, y, z],
                    "edge": edge,
                }
            )

    # --- Small Objects ---
    if (
        config.small_objects_enabled
        and random.random() < config.small_objects_probability
    ):
        count = random.randint(*config.small_objects_count_range)
        for i in range(count):
            x = random.uniform(-page_w * 0.9, page_w * 0.9)
            y = random.uniform(-page_h * 0.9, page_h * 0.9)

            # Avoid center of page
            if abs(x) < page_w / 2 - 0.15 and abs(y) < page_h / 2 - 0.15:
                if random.random() > 0.5:
                    x = (page_w / 2 + random.uniform(-0.1, 0.15)) * (1 if x > 0 else -1)
                else:
                    y = (page_h / 2 + random.uniform(-0.1, 0.15)) * (1 if y > 0 else -1)

            z = 0.005

            obj = create_small_object((x, y, z))
            if obj:
                result["small_objects"].append(
                    {
                        "position": [x, y, z],
                        "type": obj.name.split("_")[1],
                    }
                )

    return result
