"""Tests for stack_synth.geometry — pure-Python fan stack geometry math."""
import math
import pytest
from stack_synth.geometry import (
    fan_direction,
    card_world_corners,
    strip_world_corners,
    card_positions_in_stack,
)

CARD_W = 0.63
CARD_H = 0.88


def test_fan_direction_zero():
    """Angle 0 = fan goes in +Y."""
    dx, dy = fan_direction(0.0)
    assert abs(dx) < 1e-9
    assert abs(dy - 1.0) < 1e-9


def test_fan_direction_90():
    """Angle 90 = fan goes in +X."""
    dx, dy = fan_direction(90.0)
    assert abs(dx - 1.0) < 1e-9
    assert abs(dy) < 1e-9


def test_fan_direction_180():
    """Angle 180 = fan goes in -Y."""
    dx, dy = fan_direction(180.0)
    assert abs(dx) < 1e-9
    assert abs(dy + 1.0) < 1e-9


def test_fan_direction_unit_vector():
    """fan_direction always returns a unit vector."""
    for angle in [0, 30, 45, 60, 90, 135, 180, 270, 315]:
        dx, dy = fan_direction(float(angle))
        mag = math.sqrt(dx**2 + dy**2)
        assert abs(mag - 1.0) < 1e-9, f"Not unit vector at {angle}°: mag={mag}"


def test_card_world_corners_upright():
    """Upright card at origin has corners at ±hw, ±hh."""
    hw, hh = CARD_W / 2, CARD_H / 2
    tl, tr, br, bl = card_world_corners(0.0, 0.0, 0.0, 0.0, CARD_W, CARD_H)
    assert abs(tl[0] - (-hw)) < 1e-6 and abs(tl[1] - hh) < 1e-6
    assert abs(tr[0] - hw) < 1e-6 and abs(tr[1] - hh) < 1e-6
    assert abs(br[0] - hw) < 1e-6 and abs(br[1] - (-hh)) < 1e-6
    assert abs(bl[0] - (-hw)) < 1e-6 and abs(bl[1] - (-hh)) < 1e-6


def test_card_world_corners_z_preserved():
    """Z coordinate is passed through unchanged."""
    corners = card_world_corners(0.0, 0.0, 0.42, 0.0, CARD_W, CARD_H)
    for corner in corners:
        assert abs(corner[2] - 0.42) < 1e-9


def test_card_world_corners_90deg_rotation():
    """90° rotation swaps X/Y dimensions."""
    hw, hh = CARD_W / 2, CARD_H / 2
    angle = math.radians(90.0)
    tl, tr, br, bl = card_world_corners(0.0, 0.0, 0.0, angle, CARD_W, CARD_H)
    # After 90° CCW: local (-hw, +hh) → world (-hh, -hw) ... verify width/height swap
    # The bounding box extents should be swapped
    xs = [c[0] for c in [tl, tr, br, bl]]
    ys = [c[1] for c in [tl, tr, br, bl]]
    assert abs(max(xs) - min(xs) - CARD_H) < 1e-5  # width in X = card height
    assert abs(max(ys) - min(ys) - CARD_W) < 1e-5  # height in Y = card width


def test_strip_covers_only_top_fraction():
    """Strip corners span only vis_frac of card height from top."""
    vis_frac = 0.15
    tl, tr, br, bl = strip_world_corners(0.0, 0.0, 0.0, 0.0, CARD_W, CARD_H, vis_frac)
    hh = CARD_H / 2
    expected_bottom_y = hh - vis_frac * CARD_H
    assert abs(tl[1] - hh) < 1e-6          # strip top = card top
    assert abs(tr[1] - hh) < 1e-6
    assert abs(br[1] - expected_bottom_y) < 1e-6
    assert abs(bl[1] - expected_bottom_y) < 1e-6


def test_strip_full_visibility_equals_card():
    """vis_frac=1.0 strip corners == full card corners."""
    full = card_world_corners(1.0, 2.0, 0.5, 0.3, CARD_W, CARD_H)
    strip = strip_world_corners(1.0, 2.0, 0.5, 0.3, CARD_W, CARD_H, 1.0)
    for fc, sc in zip(full, strip):
        for a, b in zip(fc, sc):
            assert abs(a - b) < 1e-6


def test_card_positions_fan_in_y():
    """angle=0 → cards stack in +Y direction."""
    positions = card_positions_in_stack(
        base_x=0.0, base_y=0.0, base_z=0.0,
        stack_angle_degrees=0.0,
        n_cards=3, fan_step_pct=0.15,
        card_height=CARD_H, z_epsilon=0.0005,
    )
    assert len(positions) == 3
    assert abs(positions[0][1]) < 1e-9         # card 0 at base_y
    assert positions[1][1] > positions[0][1]   # card 1 further in Y
    assert positions[2][1] > positions[1][1]
    assert abs(positions[0][0]) < 1e-9         # X unchanged
    assert positions[1][2] > positions[0][2]   # Z increases (z_epsilon)


def test_card_positions_fan_in_x():
    """angle=90 → cards stack in +X direction."""
    positions = card_positions_in_stack(
        base_x=0.0, base_y=0.0, base_z=0.0,
        stack_angle_degrees=90.0,
        n_cards=3, fan_step_pct=0.15,
        card_height=CARD_H, z_epsilon=0.0005,
    )
    assert positions[1][0] > positions[0][0]
    assert abs(positions[1][1]) < 1e-6  # Y stays near 0


def test_card_positions_spacing():
    """Spacing between cards = fan_step_pct * card_height."""
    fan_step_pct = 0.15
    positions = card_positions_in_stack(
        base_x=0.0, base_y=0.0, base_z=0.0,
        stack_angle_degrees=0.0,
        n_cards=4, fan_step_pct=fan_step_pct,
        card_height=CARD_H, z_epsilon=0.0005,
    )
    expected_step = fan_step_pct * CARD_H
    for i in range(1, 4):
        dy = positions[i][1] - positions[i-1][1]
        assert abs(dy - expected_step) < 1e-9
