"""Test un-projection formula with known world points"""
import bpy
import math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()

# Simple test setup
cam_x, cam_y, cam_z = 0.254, 0.238, 6.255
fov_rad = math.radians(40)

bpy.ops.object.camera_add(location=(cam_x, cam_y, cam_z))
camera = bpy.context.active_object
camera.data.angle = fov_rad
scene = bpy.context.scene
scene.camera = camera
scene.render.resolution_x = 2048
scene.render.resolution_y = 2048

# DON'T set rotation or update - keep buggy state (looking -Z)

# Test: project a known world point, then un-project
known_world = Vector((0, 0, 0))  # Origin
buggy_ndc = world_to_camera_view(scene, camera, known_world)

print(f"Known world point: {known_world}")
print(f"Buggy NDC: ({buggy_ndc.x:.4f}, {buggy_ndc.y:.4f}, z={buggy_ndc.z:.4f})")

# Now un-project this NDC back to world coords
# For camera looking -Z at position (cam_x, cam_y, cam_z):
# The projection is:
#   frame_x = (wx - cam_x) / (cam_z - wz) * f_x
#   frame_y = (wy - cam_y) / (cam_z - wz) * f_y
# where f_x, f_y depend on FOV and aspect ratio

# Blender's NDC is 0-1, with (0.5, 0.5) being the principal point for -Z looking camera
# at position (cam_x, cam_y, cam_z), the point (cam_x, cam_y, 0) should project to (0.5, 0.5)

# Test this:
directly_below = Vector((cam_x, cam_y, 0))
ndc_below = world_to_camera_view(scene, camera, directly_below)
print(f"\nPoint directly below camera: {directly_below}")
print(f"Projects to NDC: ({ndc_below.x:.4f}, {ndc_below.y:.4f})")

# Un-projection formula (for -Z looking camera):
# wx = cam_x + (ndc_x - 0.5) * 2 * (cam_z - wz) / f
# wy = cam_y + (ndc_y - 0.5) * 2 * (cam_z - wz) / f
# where f = 1/tan(fov/2) for a square image

f = 1.0 / math.tan(fov_rad / 2)
wz = 0
depth = cam_z - wz

# Test un-project of origin
ndc_x, ndc_y = buggy_ndc.x, buggy_ndc.y
recovered_x = cam_x + (ndc_x - 0.5) * 2 * depth / f
recovered_y = cam_y + (ndc_y - 0.5) * 2 * depth / f

print(f"\nUn-projecting origin's NDC ({ndc_x:.4f}, {ndc_y:.4f}):")
print(f"Recovered world: ({recovered_x:.3f}, {recovered_y:.3f}, 0)")
print(f"Original was:    ({known_world.x:.3f}, {known_world.y:.3f}, 0)")
print(f"Error: ({recovered_x - known_world.x:.4f}, {recovered_y - known_world.y:.4f})")

# Test another point
test_world = Vector((-0.5, 0.5, 0))
test_ndc = world_to_camera_view(scene, camera, test_world)
print(f"\nTest point: {test_world}")
print(f"Projects to NDC: ({test_ndc.x:.4f}, {test_ndc.y:.4f})")

recovered_x2 = cam_x + (test_ndc.x - 0.5) * 2 * depth / f
recovered_y2 = cam_y + (test_ndc.y - 0.5) * 2 * depth / f
print(f"Recovered: ({recovered_x2:.3f}, {recovered_y2:.3f}, 0)")
print(f"Error: ({recovered_x2 - test_world.x:.4f}, {recovered_y2 - test_world.y:.4f})")
