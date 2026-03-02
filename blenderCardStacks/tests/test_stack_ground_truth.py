import pytest
from stack_synth.ground_truth import is_strip_in_frame, corners_to_pixel_list


def test_strip_in_frame_fully_inside():
    corners = [(100, 100), (200, 100), (200, 150), (100, 150)]
    assert is_strip_in_frame(corners, resolution=(512, 512), margin=0.0)


def test_strip_out_of_frame_no_margin():
    corners = [(-100, -100), (-50, -100), (-50, -50), (-100, -50)]
    assert not is_strip_in_frame(corners, resolution=(512, 512), margin=0.0)


def test_strip_partially_out_passes_with_margin():
    # 3 corners inside, 1 just outside → passes with margin
    corners = [(-5, 100), (200, 100), (200, 150), (-5, 150)]
    assert is_strip_in_frame(corners, resolution=(512, 512), margin=0.02)


def test_strip_only_2_corners_fails():
    # Only 2 corners in frame → fails (need >= 3)
    corners = [(-100, 100), (200, 100), (200, 150), (-100, 150)]
    assert not is_strip_in_frame(corners, resolution=(512, 512), margin=0.0)


def test_corners_to_pixel_list_drops_z():
    corners_3d = [(1.0, 2.0, 0.5), (3.0, 4.0, 0.5), (5.0, 6.0, 0.5)]
    result = corners_to_pixel_list(corners_3d)
    assert result == [[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]]


def test_corners_to_pixel_list_preserves_order():
    corners_3d = [(10.0, 20.0, 1.0), (30.0, 40.0, 2.0)]
    result = corners_to_pixel_list(corners_3d)
    assert result[0] == [10.0, 20.0]
    assert result[1] == [30.0, 40.0]
