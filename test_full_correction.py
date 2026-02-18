"""Full correction: unproject buggy -> reproject correct"""
import bpy
import math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
import json
from pathlib import Path

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()

# Load page params
with open("synthetic_data/page_00001.json") as f:
    gt = json.load(f)

pitch_deg, lateral_deg = gt["camera_angle_degrees"][:2]
grid_rows, grid_cols = gt["grid_size"]

fov_deg = 40
fov_rad = math.radians(fov_deg)
card_width, card_height = 0.63, 0.88
h_spacing, v_spacing = 0.05, 0.05
margin = 0.15

page_width = grid_cols * card_width + (grid_cols - 1) * h_spacing + 2 * margin
page_height = grid_rows * card_height + (grid_rows - 1) * v_spacing + 2 * margin
max_dim = max(page_width, page_height)

distance = (max_dim / 2) / math.tan(fov_rad / 2) * 1.5

pitch_rad = math.radians(pitch_deg)
lateral_rad = math.radians(lateral_deg)

cam_x = distance * math.sin(lateral_rad)
cam_y = -distance * math.sin(pitch_rad) * math.cos(lateral_rad)
cam_z = distance * math.cos(pitch_rad) * math.cos(lateral_rad)

print(f"Camera: ({cam_x:.3f}, {cam_y:.3f}, {cam_z:.3f})")
print(f"Pitch: {pitch_deg:.2f}°, Lateral: {lateral_deg:.2f}°")

# Create camera
bpy.ops.object.camera_add(location=(cam_x, cam_y, cam_z))
camera = bpy.context.active_object
camera.data.angle = fov_rad
scene = bpy.context.scene
scene.camera = camera
scene.render.resolution_x = 2048
scene.render.resolution_y = 2048

# Helper functions
def pixel_to_ndc(px, py, res=2048):
    return (px / res, 1 - py / res)

def ndc_to_pixel(ndc_x, ndc_y, res=2048):
    return (ndc_x * res, (1 - ndc_y) * res)

def unproject_buggy(ndc_x, ndc_y, cam_pos, fov_rad, world_z=0.001):
    """Un-project NDC assuming camera looks -Z (buggy state)."""
    f = 1.0 / math.tan(fov_rad / 2)
    depth = cam_pos[2] - world_z
    
    wx = cam_pos[0] + (ndc_x - 0.5) * 2 * depth / f
    wy = cam_pos[1] + (ndc_y - 0.5) * 2 * depth / f
    
    return Vector((wx, wy, world_z))

# Set rotation for correct projection
target = Vector((0, 0, 0))
direction = target - camera.location
rot_quat = direction.to_track_quat('-Z', 'Y')
camera.rotation_euler = rot_quat.to_euler()
bpy.context.view_layer.update()

# Test on first card corners
card = [s for s in gt["slots"] if s.get("corners")][0]
print(f"\nCard position: {card['position']}")
print("\nBuggy pixel → World → Correct pixel:")

cam_pos = (cam_x, cam_y, cam_z)
corrected_corners = []

for i, corner in enumerate(card["corners"]):
    # Step 1: Buggy pixel to NDC
    ndc = pixel_to_ndc(corner[0], corner[1])
    
    # Step 2: Un-project to world (assuming buggy -Z looking camera)
    world_pt = unproject_buggy(ndc[0], ndc[1], cam_pos, fov_rad)
    
    # Step 3: Re-project using correct camera
    correct_ndc = world_to_camera_view(scene, camera, world_pt)
    correct_px = ndc_to_pixel(correct_ndc.x, correct_ndc.y)
    
    corrected_corners.append(correct_px)
    print(f"  Corner {i}: ({corner[0]:.0f}, {corner[1]:.0f}) → world({world_pt.x:.2f}, {world_pt.y:.2f}) → ({correct_px[0]:.0f}, {correct_px[1]:.0f})")

print(f"\nCorrected corners: {corrected_corners}")
