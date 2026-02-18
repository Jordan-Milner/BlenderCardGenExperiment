"""Test if projection offset is consistent across different world points"""
import bpy
import math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()

# Camera params (same as page_00001)
pitch_deg = -2.18
lateral_deg = 2.32
distance = 6.26

pitch_rad = math.radians(pitch_deg)
lateral_rad = math.radians(lateral_deg)

cam_x = distance * math.sin(lateral_rad)
cam_y = -distance * math.sin(pitch_rad) * math.cos(lateral_rad)
cam_z = distance * math.cos(pitch_rad) * math.cos(lateral_rad)

# Create camera
bpy.ops.object.camera_add(location=(cam_x, cam_y, cam_z))
camera = bpy.context.active_object
scene = bpy.context.scene
scene.camera = camera

# Set rotation but DON'T update yet
target = Vector((0, 0, 0))
direction = target - camera.location
rot_quat = direction.to_track_quat('-Z', 'Y')
camera.rotation_euler = rot_quat.to_euler()

# Test multiple points
test_points = [
    (0, 0, 0),      # Center
    (-1, 1, 0),     # Top-left
    (1, 1, 0),      # Top-right
    (-1, -1, 0),    # Bottom-left
    (1, -1, 0),     # Bottom-right
]

print("Point | Buggy NDC | Correct NDC | dX | dY")
print("-" * 60)

for pt in test_points:
    world_pt = Vector(pt)
    
    # Buggy (without update)
    buggy = world_to_camera_view(scene, camera, world_pt)
    
# Now update
bpy.context.view_layer.update()

for pt in test_points:
    world_pt = Vector(pt)
    
    # Need to get buggy again... let me restructure

print("\nRe-testing with stored buggy values...")
