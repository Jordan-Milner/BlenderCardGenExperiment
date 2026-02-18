"""Test if card mesh matrix_world is also stale without view_layer.update()"""
import bpy
import math
from mathutils import Vector

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete()

# Create a simple plane at a specific position with rotation
bpy.ops.mesh.primitive_plane_add(size=1, location=(0.5, 0.5, 0))
plane = bpy.context.active_object
plane.rotation_euler.z = math.radians(15)  # 15 degree rotation

print("After creation (no update):")
print(f"  plane.location: {plane.location}")
print(f"  plane.rotation_euler.z: {math.degrees(plane.rotation_euler.z):.1f}°")
print(f"  plane.matrix_world:\n{plane.matrix_world}")

# Get vertices in world space using matrix_world
mesh = plane.data
for i, v in enumerate(mesh.vertices):
    world_co = plane.matrix_world @ v.co
    print(f"  Vertex {i} world: ({world_co.x:.3f}, {world_co.y:.3f}, {world_co.z:.3f})")

# Now update
bpy.context.view_layer.update()

print("\nAfter view_layer.update():")
print(f"  plane.matrix_world:\n{plane.matrix_world}")

for i, v in enumerate(mesh.vertices):
    world_co = plane.matrix_world @ v.co
    print(f"  Vertex {i} world: ({world_co.x:.3f}, {world_co.y:.3f}, {world_co.z:.3f})")
