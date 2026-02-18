"""Verify round-trip: actual world -> buggy project -> unproject -> should match"""
import bpy
import math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()

# Camera setup (same as page_00001)
cam_x, cam_y, cam_z = 0.254, 0.238, 6.255
fov_rad = math.radians(40)

bpy.ops.object.camera_add(location=(cam_x, cam_y, cam_z))
camera = bpy.context.active_object
camera.data.angle = fov_rad
scene = bpy.context.scene
scene.camera = camera
scene.render.resolution_x = 2048
scene.render.resolution_y = 2048

# DON'T update - keep buggy state

# Actual card [0,0] corner positions
actual_corners = [
    Vector((-0.995, 1.370, 0.001)),  # TL
    Vector((-0.365, 1.370, 0.001)),  # TR
    Vector((-0.365, 0.490, 0.001)),  # BR
    Vector((-0.995, 0.490, 0.001)),  # BL
]

print("Actual world coords → Buggy NDC → Buggy pixel:")
for i, world_pt in enumerate(actual_corners):
    ndc = world_to_camera_view(scene, camera, world_pt)
    px = ndc.x * 2048
    py = (1 - ndc.y) * 2048
    print(f"  Corner {i}: world({world_pt.x:.3f}, {world_pt.y:.3f}) → ndc({ndc.x:.4f}, {ndc.y:.4f}) → pixel({px:.0f}, {py:.0f})")

# Now let's see what the JSON says the buggy pixels are
print("\nJSON says buggy pixels are:")
print("  Corner 0: (230, 206)")
print("  Corner 1: (384, 206)")
print("  Corner 2: (384, 421)")
print("  Corner 3: (229, 421)")
