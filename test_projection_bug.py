"""Test what projection looks like with and without view_layer.update()"""
import bpy
import math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

# Clear scene
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()

# Create a test point at origin
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.1, location=(0, 0, 0))
test_point = Vector((0, 0, 0))

# Camera params
pitch_deg = -2.18
lateral_deg = 2.32
distance = 6.26
fov_deg = 40

pitch_rad = math.radians(pitch_deg)
lateral_rad = math.radians(lateral_deg)

cam_x = distance * math.sin(lateral_rad)
cam_y = -distance * math.sin(pitch_rad) * math.cos(lateral_rad)
cam_z = distance * math.cos(pitch_rad) * math.cos(lateral_rad)

print(f"Camera position: ({cam_x:.3f}, {cam_y:.3f}, {cam_z:.3f})")

# Create camera
bpy.ops.object.camera_add(location=(cam_x, cam_y, cam_z))
camera = bpy.context.active_object

# Project WITHOUT rotation (simulating the bug)
scene = bpy.context.scene
scene.camera = camera

print("\n--- Without view_layer.update() ---")
proj_before = world_to_camera_view(scene, camera, test_point)
print(f"Origin projects to NDC: ({proj_before.x:.4f}, {proj_before.y:.4f})")

# Now set rotation to look at origin
target = Vector((0, 0, 0))
direction = target - camera.location
rot_quat = direction.to_track_quat('-Z', 'Y')
camera.rotation_euler = rot_quat.to_euler()

print("\n--- After rotation, still without update() ---")
proj_after_rot = world_to_camera_view(scene, camera, test_point)
print(f"Origin projects to NDC: ({proj_after_rot.x:.4f}, {proj_after_rot.y:.4f})")

# Now update view layer
bpy.context.view_layer.update()

print("\n--- After view_layer.update() ---")
proj_after_update = world_to_camera_view(scene, camera, test_point)
print(f"Origin projects to NDC: ({proj_after_update.x:.4f}, {proj_after_update.y:.4f})")

# The difference shows the bug
print(f"\nDifference (correct - buggy):")
print(f"  dX = {proj_after_update.x - proj_after_rot.x:.4f}")
print(f"  dY = {proj_after_update.y - proj_after_rot.y:.4f}")
