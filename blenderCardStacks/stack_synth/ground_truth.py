"""Ground truth computation for card stack strip OBBs.

Pure-math helpers (is_strip_in_frame, corners_to_pixel_list) have no Blender
dependency and are unit-tested. Projection helpers require bpy.
"""

from typing import Any, Dict, List, Optional, Tuple

try:
    import bpy
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None
    Vector = None

import sys
from pathlib import Path
_BLENDER_SYNTH_PARENT = Path(__file__).parent.parent.parent
if str(_BLENDER_SYNTH_PARENT) not in sys.path:
    sys.path.insert(0, str(_BLENDER_SYNTH_PARENT))

from blender_synth.ground_truth import world_to_pixel
from .geometry import card_world_corners, strip_world_corners

CARD_WIDTH = 0.63
CARD_HEIGHT = 0.88


def corners_to_pixel_list(
    corners_3d: List[Tuple[float, float, float]]
) -> List[List[float]]:
    """Drop Z and return [[x,y], ...] (JSON-serialisable)."""
    return [[c[0], c[1]] for c in corners_3d]


def is_strip_in_frame(
    corners_px: List[Tuple[float, float]],
    resolution: Tuple[int, int],
    margin: float = 0.02,
) -> bool:
    """Return True if at least 3 of 4 strip corners are within frame bounds.

    Args:
        margin: Fractional tolerance beyond frame edges (0.02 = 2%).
    """
    w, h = resolution
    min_x = -w * margin
    max_x = w * (1 + margin)
    min_y = -h * margin
    max_y = h * (1 + margin)

    in_frame = sum(
        1 for x, y in corners_px
        if min_x <= x <= max_x and min_y <= y <= max_y
    )
    return in_frame >= 3


def compute_card_ground_truth(
    card_entry: Dict,
    scene: Any,
    camera: Any,
    resolution: Tuple[int, int],
    min_strip_visible_pct: float = 0.05,
) -> Optional[Dict]:
    """Compute ground truth for a single card in a stack.

    Args:
        card_entry: Dict from create_card_stack with cx, cy, cz, angle_rad,
                    visible_fraction, card_id, card_name, sleeved, etc.

    Returns:
        Ground truth dict, or None if the strip is too narrow or out of frame.
    """
    cx = card_entry["cx"]
    cy = card_entry["cy"]
    cz = card_entry["cz"]
    angle_rad = card_entry["angle_rad"]
    vis_frac = card_entry["visible_fraction"]

    if vis_frac < min_strip_visible_pct:
        return None

    # Full card corners (world → pixel)
    full_corners_world = card_world_corners(cx, cy, cz, angle_rad, CARD_WIDTH, CARD_HEIGHT)
    full_corners_px = [world_to_pixel(c, scene, camera) for c in full_corners_world]

    # Strip corners (world → pixel)
    strip_corners_world = strip_world_corners(
        cx, cy, cz, angle_rad, CARD_WIDTH, CARD_HEIGHT, vis_frac
    )
    strip_corners_px = [world_to_pixel(c, scene, camera) for c in strip_corners_world]

    if not is_strip_in_frame(strip_corners_px, resolution):
        return None

    return {
        "stack_pos": card_entry["stack_pos"],
        "card_id": card_entry["card_id"],
        "card_name": card_entry["card_name"],
        "sleeved": card_entry["sleeved"],
        "fully_visible": card_entry["fully_visible"],
        "visible_fraction": round(vis_frac, 4),
        "obb": [list(c) for c in strip_corners_px],          # TL TR BR BL
        "full_card_corners": [list(c) for c in full_corners_px],
    }


def compute_scene_ground_truth(
    stack_results: List[Dict],
    scene: Any,
    camera: Any,
    camera_angles: Tuple[float, float, float],
    background: str,
    lighting_preset: str,
    sleeve_mode: str,
    resolution: Tuple[int, int],
    min_strip_visible_pct: float = 0.05,
) -> Dict:
    """Compute complete ground truth for a rendered stack scene."""
    stacks_gt = []
    for stack in stack_results:
        cards_gt = []
        for card_entry in stack["cards"]:
            gt = compute_card_ground_truth(
                card_entry, scene, camera, resolution, min_strip_visible_pct
            )
            if gt is not None:
                cards_gt.append(gt)
        stacks_gt.append({
            "stack_id": len(stacks_gt),
            "angle_degrees": round(stack["stack_angle_degrees"], 2),
            "fan_step_pct": round(stack["fan_step_pct"], 4),
            "sleeve_mode": stack["sleeve_mode"],
            "cards": cards_gt,
        })

    pitch, lateral, roll = camera_angles
    return {
        "camera": {
            "pitch": round(pitch, 2),
            "lateral": round(lateral, 2),
            "roll": round(roll, 2),
        },
        "background": background,
        "lighting_preset": lighting_preset,
        "sleeve_mode": sleeve_mode,
        "stacks": stacks_gt,
    }
