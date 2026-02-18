"""Ground truth computation for bounding boxes and corner points."""

import math
from typing import Dict, List, Tuple, Any, Optional

try:
    import bpy
    from mathutils import Vector
    from bpy_extras.object_utils import world_to_camera_view
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None
    Vector = None


def get_card_corners_world(card_mesh: Any) -> List[Tuple[float, float, float]]:
    """Get the world coordinates of card corners.

    Args:
        card_mesh: Blender mesh object

    Returns:
        List of 4 corner positions [(x,y,z), ...] in order:
        [top-left, top-right, bottom-right, bottom-left]
    """
    # Get mesh vertices in local space
    mesh = card_mesh.data
    local_corners = [v.co.copy() for v in mesh.vertices]

    # Transform to world space
    world_matrix = card_mesh.matrix_world
    world_corners = [world_matrix @ co for co in local_corners]

    # Sort corners: plane primitive has corners in specific order
    # We need to identify TL, TR, BR, BL based on x,y coordinates
    # After sorting by y (descending) then x (ascending)
    sorted_corners = sorted(world_corners, key=lambda c: (-c.y, c.x))

    # sorted_corners should now be: [TL, TR, BL, BR] or similar
    # Let's be more explicit - find corners by position
    xs = [c.x for c in world_corners]
    ys = [c.y for c in world_corners]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    # Find each corner
    def closest_to(target_x, target_y):
        return min(world_corners, key=lambda c: (c.x - target_x)**2 + (c.y - target_y)**2)

    tl = closest_to(min_x, max_y)  # top-left: min x, max y
    tr = closest_to(max_x, max_y)  # top-right: max x, max y
    br = closest_to(max_x, min_y)  # bottom-right: max x, min y
    bl = closest_to(min_x, min_y)  # bottom-left: min x, min y

    return [
        (tl.x, tl.y, tl.z),
        (tr.x, tr.y, tr.z),
        (br.x, br.y, br.z),
        (bl.x, bl.y, bl.z),
    ]


def world_to_pixel(
    world_coord: Tuple[float, float, float],
    scene: Any,
    camera: Any
) -> Tuple[float, float]:
    """Convert world coordinate to pixel coordinate.

    Args:
        world_coord: (x, y, z) world position
        scene: Blender scene
        camera: Camera object

    Returns:
        (x, y) pixel coordinates (origin at top-left)
    """
    co = Vector(world_coord)
    # world_to_camera_view returns normalized coords (0-1, origin bottom-left)
    ndc = world_to_camera_view(scene, camera, co)

    # Convert to pixel coordinates
    render = scene.render
    res_x = render.resolution_x * render.resolution_percentage / 100
    res_y = render.resolution_y * render.resolution_percentage / 100

    # NDC has origin at bottom-left, flip y for top-left origin
    pixel_x = ndc.x * res_x
    pixel_y = (1 - ndc.y) * res_y

    return (pixel_x, pixel_y)


def compute_bbox_from_corners(
    corners: List[Tuple[float, float]]
) -> Tuple[float, float, float, float]:
    """Compute axis-aligned bounding box from corner points.

    Args:
        corners: List of (x, y) corner coordinates

    Returns:
        (x, y, width, height) where x,y is top-left
    """
    xs = [c[0] for c in corners]
    ys = [c[1] for c in corners]

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    return (min_x, min_y, max_x - min_x, max_y - min_y)


def compute_slot_ground_truth(
    slot: Dict[str, Any],
    scene: Any,
    camera: Any,
    resolution: Optional[Tuple[int, int]] = None,
) -> Dict[str, Any]:
    """Compute ground truth for a single slot.

    Args:
        slot: Slot dictionary from create_binder_page
        scene: Blender scene
        camera: Camera object
        resolution: Optional (width, height) for visibility scoring

    Returns:
        Ground truth dictionary for the slot
    """
    card_mesh = slot["card_mesh"]

    # Empty slots have no geometry
    if card_mesh is None:
        return {
            "position": [slot["row"], slot["col"]],
            "card_id": None,
            "bbox": None,
            "corners": None,
            "rotation_degrees": slot["rotation_degrees"],
            "empty": True,
            "visibility_score": 0.0,
        }

    # Get world corners
    world_corners = get_card_corners_world(card_mesh)

    # Project to pixel space
    pixel_corners = [
        world_to_pixel(wc, scene, camera)
        for wc in world_corners
    ]

    # Compute axis-aligned bbox
    bbox = compute_bbox_from_corners(pixel_corners)

    # Compute visibility score if resolution provided
    if resolution is not None:
        visibility = compute_visibility_score(pixel_corners, resolution)
    else:
        # Default to full visibility if resolution not provided
        visibility = 1.0

    result = {
        "position": [slot["row"], slot["col"]],
        "card_id": slot["card_id"],
        "bbox": list(bbox),  # [x, y, w, h]
        "corners": [list(c) for c in pixel_corners],  # [[x1,y1], ...]
        "rotation_degrees": slot["rotation_degrees"],
        "empty": slot["empty"],
        "visibility_score": visibility,
    }

    # Mark face-down cards (card_id will be None, but they're still detectable)
    if slot.get("face_down", False):
        result["face_down"] = True

    # Mark foil cards
    if slot.get("is_foil", False):
        result["is_foil"] = True

    # Mark edge cards as ignore (for detection training)
    if slot.get("ignore", False):
        result["ignore"] = True
        result["edge"] = slot.get("edge", "unknown")

    return result


def compute_page_ground_truth(
    page_data: Dict[str, Any],
    scene: Any,
    camera: Any,
    camera_angles: Tuple[float, float],
    lighting_preset: str,
    background: str,
    resolution: Optional[Tuple[int, int]] = None,
) -> Dict[str, Any]:
    """Compute complete ground truth for a rendered page.

    Args:
        page_data: Data from create_binder_page
        scene: Blender scene
        camera: Camera object
        camera_angles: (angle_x, angle_y) in degrees
        lighting_preset: Name of lighting preset used
        background: Background texture type
        resolution: Optional (width, height) for visibility scoring

    Returns:
        Complete manifest dictionary
    """
    grid_config = page_data["grid_config"]

    # Get resolution from scene if not provided
    if resolution is None:
        render = scene.render
        resolution = (
            int(render.resolution_x * render.resolution_percentage / 100),
            int(render.resolution_y * render.resolution_percentage / 100),
        )

    slots_gt = [
        compute_slot_ground_truth(slot, scene, camera, resolution)
        for slot in page_data["slots"]
    ]

    # Add edge cards (partially visible, to be ignored)
    edge_cards_gt = []
    for edge_card in page_data.get("edge_cards", []):
        edge_cards_gt.append(compute_slot_ground_truth(edge_card, scene, camera, resolution))

    return {
        "grid_size": [grid_config.rows, grid_config.cols],
        "background": background,
        "lighting_preset": lighting_preset,
        "camera_angle_degrees": list(camera_angles),
        "slots": slots_gt,
        "edge_cards": edge_cards_gt,
    }


def compute_visibility_score(
    corners: List[Tuple[float, float]],
    resolution: Tuple[int, int],
) -> float:
    """Compute visibility score based on how much of the card is in frame.

    Args:
        corners: List of (x, y) corner coordinates in pixel space
        resolution: (width, height) of the rendered image

    Returns:
        Visibility score between 0.0 (completely out of frame) and 1.0 (fully visible)
    """
    if not corners:
        return 0.0

    width, height = resolution

    # Count corners that are within frame bounds (with small margin)
    margin = 0.02  # Allow 2% tolerance at edges
    min_x = -width * margin
    max_x = width * (1 + margin)
    min_y = -height * margin
    max_y = height * (1 + margin)

    corners_in_frame = 0
    for x, y in corners:
        if min_x <= x <= max_x and min_y <= y <= max_y:
            corners_in_frame += 1

    # Calculate visibility score based on corners in frame
    # 4 corners = 1.0, 3 corners = 0.85, 2 corners = 0.6, 1 corner = 0.3, 0 corners = 0.0
    score_map = {4: 1.0, 3: 0.85, 2: 0.6, 1: 0.3, 0: 0.0}
    return score_map.get(corners_in_frame, 0.0)


def validate_ground_truth(manifest: Dict[str, Any], resolution: Tuple[int, int]) -> bool:
    """Validate that ground truth coordinates are within image bounds.

    Args:
        manifest: Ground truth manifest
        resolution: (width, height) of rendered image

    Returns:
        True if all non-ignored slots are mostly within bounds
    """
    width, height = resolution
    # Allow 5% margin for minor perspective distortion
    margin = 0.05
    min_x, max_x = -width * margin, width * (1 + margin)
    min_y, max_y = -height * margin, height * (1 + margin)

    for slot in manifest["slots"]:
        # Skip validation for ignored slots (edge cards) and empty slots
        if slot.get("ignore", False) or slot.get("empty", False):
            continue

        # Check corners are mostly in bounds
        for corner in slot["corners"]:
            x, y = corner
            if x < min_x or x > max_x or y < min_y or y > max_y:
                return False

    # Edge cards are expected to be out of bounds, no validation needed
    return True
