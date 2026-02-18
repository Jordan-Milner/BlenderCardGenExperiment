"""Test if projection offset is consistent across different world points"""
import bpy
import math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()

pitch_deg = -2.18
lateral_deg = 2.32
distance = 6.26

pitch_rad = math.radians(pitch_deg)
lateral_rad = math.radians(lateral_deg)

cam_x = distance * math.sin(lateral_rad)
cam_y = -distance * math.sin(pitch_rad) * math.cos(lateral_rad)
cam_z = distance * math.cos(pitch_rad) * math.cos(lateral_rad)

bpy.ops.object.camera_add(location=(cam_x, cam_y, cam_z))
camera = bpy.context.active_object
scene = bpy.context.scene
scene.camera = camera

target = Vector((0, 0, 0))
direction = target - camera.location
rot_quat = direction.to_track_quat('-Z', 'Y')
camera.rotation_euler = rot_quat.to_euler()

test_points = [
    (0, 0, 0),
    (-1, 1, 0),
    (1, 1, 0),
    (-1, -1, 0),
    (1, -1, 0),
]

# Get buggy projections
buggy_results = {}
for pt in test_points:
    world_pt = Vector(pt)
    buggy = world_to_camera_view(scene, camera, world_pt)
    buggy_results[pt] = (buggy.x, buggy.y)

# Update view layer
bpy.context.view_layer.update()

# Get correct projections
print("Point        | Buggy NDC      | Correct NDC    | dX     | dY")
print("-" * 70)

for pt in test_points:
    world_pt = Vector(pt)
    correct = world_to_camera_view(scene, camera, world_pt)
    buggy = buggy_results[pt]
    
    dx = correct.x - buggy[0]
    dy = correct.y - buggy[1]
    
    print(f"({pt[0]:2},{pt[1]:2},{pt[2]}) | ({buggy[0]:.3f}, {buggy[1]:.3f}) | ({correct.x:.3f}, {correct.y:.3f}) | {dx:+.4f} | {dy:+.4f}")
