"""Derive and test the exact correction formula"""
import bpy
import math
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view
import json
from pathlib import Path

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()

# Load page_00001 params
synth_dir = Path("synthetic_data")
with open(synth_dir / "page_00001.json") as f:
    gt = json.load(f)

pitch_deg, lateral_deg = gt["camera_angle_degrees"][:2]
grid_rows, grid_cols = gt["grid_size"]

# Compute camera params
fov_deg = 40
card_width, card_height = 0.63, 0.88
h_spacing, v_spacing = 0.05, 0.05
margin = 0.15

page_width = grid_cols * card_width + (grid_cols - 1) * h_spacing + 2 * margin
page_height = grid_rows * card_height + (grid_rows - 1) * h_spacing + 2 * margin
max_dim = max(page_width, page_height)

fov_rad = math.radians(fov_deg)
distance_margin = 1.5
distance = (max_dim / 2) / math.tan(fov_rad / 2) * distance_margin

pitch_rad = math.radians(pitch_deg)
lateral_rad = math.radians(lateral_deg)

cam_x = distance * math.sin(lateral_rad)
cam_y = -distance * math.sin(pitch_rad) * math.cos(lateral_rad)
cam_z = distance * math.cos(pitch_rad) * math.cos(lateral_rad)

print(f"Pitch: {pitch_deg:.2f}°, Lateral: {lateral_deg:.2f}°")
print(f"Camera: ({cam_x:.3f}, {cam_y:.3f}, {cam_z:.3f})")

# Create camera
bpy.ops.object.camera_add(location=(cam_x, cam_y, cam_z))
camera = bpy.context.active_object
camera.data.angle = fov_rad
scene = bpy.context.scene
scene.camera = camera

# Set up render resolution
scene.render.resolution_x = 2048
scene.render.resolution_y = 2048

# Set rotation (but don't update yet - simulate bug)
target = Vector((0, 0, 0))
direction = target - camera.location
rot_quat = direction.to_track_quat('-Z', 'Y')
camera.rotation_euler = rot_quat.to_euler()

# Store buggy matrix
buggy_matrix = camera.matrix_world.copy()
print(f"\nBuggy matrix:\n{buggy_matrix}")

# Update to get correct matrix
bpy.context.view_layer.update()
correct_matrix = camera.matrix_world.copy()
print(f"\nCorrect matrix:\n{correct_matrix}")

# Test: can we correct buggy NDC to correct NDC?
def ndc_to_pixel(ndc, res=(2048, 2048)):
    px = ndc[0] * res[0]
    py = (1 - ndc[1]) * res[1]
    return (px, py)

def pixel_to_ndc(px, py, res=(2048, 2048)):
    ndc_x = px / res[0]
    ndc_y = 1 - py / res[1]
    return (ndc_x, ndc_y)

# For the first card corner, convert buggy pixel -> world -> correct pixel
card = [s for s in gt["slots"] if s.get("corners")][0]
buggy_corner = card["corners"][0]  # First corner
print(f"\nFirst buggy corner (pixel): ({buggy_corner[0]:.1f}, {buggy_corner[1]:.1f})")
buggy_ndc = pixel_to_ndc(buggy_corner[0], buggy_corner[1])
print(f"Buggy NDC: ({buggy_ndc[0]:.4f}, {buggy_ndc[1]:.4f})")

# Un-project using buggy matrix to get world point
# The cards are at z ≈ 0.001
# For un-projection, we need to ray-cast from camera through the NDC point to z=0 plane

# In buggy state, camera looks -Z (world), so ray direction is straight down
# Ray origin: camera position
# We want intersection with z = 0.001 plane

# From NDC, get ray in camera space, then transform by (inverse of) buggy matrix
# Actually, since buggy matrix has no rotation, it's simpler:
# In buggy projection: point at (wx, wy, wz) projects to:
#   ndc_x = (wx - cam_x) * f / (cam_z - wz)
#   ndc_y = (wy - cam_y) * f / (cam_z - wz)
# where f is related to FOV

# Solving for world coords at z=0.001:
wz = 0.001
depth = cam_z - wz
f = 1.0 / math.tan(fov_rad / 2)

# The NDC in Blender is 0-1 range, need to convert to centered
ndc_centered_x = buggy_ndc[0] - 0.5
ndc_centered_y = buggy_ndc[1] - 0.5

# Account for aspect ratio (1:1 in this case)
wx = cam_x + ndc_centered_x * depth / f * 2  # *2 because NDC range is 0.5 not 1
wy = cam_y + ndc_centered_y * depth / f * 2

print(f"Reconstructed world point: ({wx:.3f}, {wy:.3f}, {wz:.3f})")

# Now project this world point using the CORRECT camera
world_pt = Vector((wx, wy, wz))
correct_ndc = world_to_camera_view(scene, camera, world_pt)
correct_pixel = ndc_to_pixel((correct_ndc.x, correct_ndc.y))
print(f"Correct NDC: ({correct_ndc.x:.4f}, {correct_ndc.y:.4f})")
print(f"Correct pixel: ({correct_pixel[0]:.1f}, {correct_pixel[1]:.1f})")
