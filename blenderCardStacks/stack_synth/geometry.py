"""Pure-Python fan stack geometry math (no Blender dependency).

All coordinates in Blender units (1 unit = 10cm).
Standard MTG card: 0.63 x 0.88 units.

Fan direction convention
------------------------
stack_angle_degrees=0   → fan extends in +Y (cards fan away from camera)
stack_angle_degrees=90  → fan extends in +X
Card local +Y = card's "top" edge (name row). Fan direction == card top direction,
so the name row is always the leading/exposed edge of each card in the stack.

Corner ordering: [TL, TR, BR, BL] (clockwise from top-left).
TL = card's local (-X, +Y) = name-row left edge.
"""

import math
from typing import List, Tuple


def fan_direction(stack_angle_degrees: float) -> Tuple[float, float]:
    """Unit vector in the fan direction for a given stack angle.

    Args:
        stack_angle_degrees: Rotation of the stack from the default +Y direction.
            0 = fan toward +Y (away from camera), 90 = fan toward +X.

    Returns:
        (dx, dy) unit vector.
    """
    rad = math.radians(stack_angle_degrees)
    return (math.sin(rad), math.cos(rad))


def card_world_corners(
    cx: float,
    cy: float,
    z: float,
    angle_rad: float,
    card_width: float,
    card_height: float,
) -> List[Tuple[float, float, float]]:
    """Compute world-space corners of a card plane.

    Args:
        cx, cy: Card centre in world XY.
        z: Card Z height.
        angle_rad: Card rotation around Z axis (radians).
            0 = card's name row points in +Y.
        card_width, card_height: Card dimensions in Blender units.

    Returns:
        [TL, TR, BR, BL] in world (x, y, z).
    """
    hw = card_width / 2
    hh = card_height / 2
    cos_a = math.cos(angle_rad)
    sin_a = math.sin(angle_rad)

    def rot(lx: float, ly: float) -> Tuple[float, float, float]:
        return (
            cx + lx * cos_a - ly * sin_a,
            cy + lx * sin_a + ly * cos_a,
            z,
        )

    return [
        rot(-hw, +hh),  # TL: name-row left
        rot(+hw, +hh),  # TR: name-row right
        rot(+hw, -hh),  # BR: bottom-right
        rot(-hw, -hh),  # BL: bottom-left
    ]


def strip_world_corners(
    cx: float,
    cy: float,
    z: float,
    angle_rad: float,
    card_width: float,
    card_height: float,
    visible_fraction: float,
) -> List[Tuple[float, float, float]]:
    """Compute world-space corners of the visible title strip.

    The strip is the top `visible_fraction` of the card height,
    i.e. the name/mana-cost row region.

    Args:
        visible_fraction: Fraction of card height that is exposed (0–1).
            1.0 = fully visible (same as card_world_corners).

    Returns:
        [TL, TR, BR, BL] of the visible strip in world (x, y, z).
        TL/TR are identical to the full card's TL/TR.
    """
    hw = card_width / 2
    strip_top_y = card_height / 2
    strip_bot_y = card_height / 2 - visible_fraction * card_height

    cos_a = math.cos(angle_rad)
    sin_a = math.sin(angle_rad)

    def rot(lx: float, ly: float) -> Tuple[float, float, float]:
        return (
            cx + lx * cos_a - ly * sin_a,
            cy + lx * sin_a + ly * cos_a,
            z,
        )

    return [
        rot(-hw, strip_top_y),  # TL
        rot(+hw, strip_top_y),  # TR
        rot(+hw, strip_bot_y),  # BR
        rot(-hw, strip_bot_y),  # BL
    ]


def card_positions_in_stack(
    base_x: float,
    base_y: float,
    base_z: float,
    stack_angle_degrees: float,
    n_cards: int,
    fan_step_pct: float,
    card_height: float,
    z_epsilon: float,
) -> List[Tuple[float, float, float]]:
    """Compute centre positions for all cards in a fan stack.

    Card 0 is the top (fully visible) card at (base_x, base_y, base_z).
    Card i is offset i * fan_step along the fan direction and
    i * z_epsilon below card 0.

    Args:
        fan_step_pct: Fraction of card_height between successive card centres.
            Equals the visible strip height for non-top cards.
        z_epsilon: Z decrement per card (card 0 is highest in Z).

    Returns:
        List of (cx, cy, cz) centre positions, length n_cards.
    """
    fan_step = fan_step_pct * card_height
    dx, dy = fan_direction(stack_angle_degrees)
    return [
        (
            base_x + i * fan_step * dx,
            base_y + i * fan_step * dy,
            base_z + i * z_epsilon,
        )
        for i in range(n_cards)
    ]
