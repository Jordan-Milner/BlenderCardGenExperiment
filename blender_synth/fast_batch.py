"""Fast batch rendering with persistent scene for maximum throughput."""

import json
import random
import time
from pathlib import Path
from typing import Dict, List, Optional, Any

try:
    import bpy
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None

from .config import (
    GridConfig, RenderConfig, MaterialConfig, CameraConfig, SlotConfig,
    GRID_3X3, LIGHTING_PRESETS, BACKGROUND_TEXTURES
)
from .scene import (
    setup_render_settings, create_background_material,
    create_binder_page_material, create_pocket_border_material,
    create_sleeve_material_with_glare, create_dashed_grid
)
from .ground_truth import compute_page_ground_truth, validate_ground_truth
from .batch import CardPool


class PersistentScene:
    """Manages a persistent Blender scene for fast rendering.

    Instead of rebuilding the scene each frame, we keep the structure
    and just swap card textures.
    """

    def __init__(
        self,
        grid_config: GridConfig,
        render_config: RenderConfig,
        material_config: MaterialConfig,
    ):
        self.grid_config = grid_config
        self.render_config = render_config
        self.material_config = material_config

        self.card_planes = []  # List of card plane objects
        self.card_materials = []  # Materials for each card slot
        self.camera = None
        self.lights = []
        self.initialized = False

    def initialize(self):
        """Set up the persistent scene structure."""
        if self.initialized:
            return

        # Clear everything first
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.object.delete(use_global=False)
        for block in list(bpy.data.materials):
            bpy.data.materials.remove(block)
        for block in list(bpy.data.images):
            bpy.data.images.remove(block)
        for block in list(bpy.data.meshes):
            bpy.data.meshes.remove(block)

        # Setup render settings
        setup_render_settings(self.render_config)

        # Create background (will be updated each frame)
        self._create_background()

        # Create card slot planes (empty, will get textures assigned)
        self._create_card_slots()

        # Create camera
        self._create_camera()

        # Create lights (will be randomized each frame)
        self._create_lights()

        # Create plastic overlay
        self._create_plastic_sheet()

        self.initialized = True

    def _create_background(self):
        """Create background and binder backing planes."""
        # Binder backing
        bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, -0.001))
        self.binder_backing = bpy.context.active_object
        self.binder_backing.name = "binder_backing"
        self.binder_backing.scale = (
            self.grid_config.page_width * 1.1,
            self.grid_config.page_height * 1.1,
            1
        )

        # Background surface
        bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, -0.002))
        self.background = bpy.context.active_object
        self.background.name = "background"
        self.background.scale = (
            self.grid_config.page_width * 1.8,
            self.grid_config.page_height * 1.8,
            1
        )

    def _create_card_slots(self):
        """Create empty card planes for each slot."""
        num_slots = self.grid_config.rows * self.grid_config.cols

        start_x = -self.grid_config.page_width / 2 + self.grid_config.margin + self.grid_config.card_width / 2
        start_y = self.grid_config.page_height / 2 - self.grid_config.margin - self.grid_config.card_height / 2

        for row in range(self.grid_config.rows):
            for col in range(self.grid_config.cols):
                x = start_x + col * (self.grid_config.card_width + self.grid_config.h_spacing)
                y = start_y - row * (self.grid_config.card_height + self.grid_config.v_spacing)

                bpy.ops.mesh.primitive_plane_add(size=1, location=(x, y, 0.001))
                plane = bpy.context.active_object
                plane.name = f"card_{row}_{col}"
                plane.scale = (self.grid_config.card_width, self.grid_config.card_height, 1)

                # Create a placeholder material
                mat = bpy.data.materials.new(name=f"card_mat_{row}_{col}")
                mat.use_nodes = True
                plane.data.materials.append(mat)

                self.card_planes.append(plane)
                self.card_materials.append(mat)

        # Create dashed grid lines
        border_mat = create_pocket_border_material()
        create_dashed_grid(self.grid_config, border_mat)

    def _create_camera(self):
        """Create camera looking down at the scene."""
        import math
        from .config import CameraConfig

        config = CameraConfig()
        fov_rad = math.radians(config.fov)
        max_dim = max(self.grid_config.page_width, self.grid_config.page_height)
        base_distance = (max_dim / 2) / math.tan(fov_rad / 2) * config.distance_margin

        bpy.ops.object.camera_add(location=(0, 0, base_distance))
        self.camera = bpy.context.active_object
        self.camera.name = "render_camera"
        self.camera.rotation_euler = (0, 0, 0)
        self.camera.data.lens_unit = 'FOV'
        self.camera.data.angle = fov_rad

        bpy.context.scene.camera = self.camera

    def _create_lights(self):
        """Create main and fill lights."""
        page_center_z = self.grid_config.page_height * 1.5

        # Main light
        bpy.ops.object.light_add(type='AREA', location=(0, 0, page_center_z))
        self.main_light = bpy.context.active_object
        self.main_light.name = "main_light"
        self.main_light.data.size = self.grid_config.page_width * 0.8
        self.lights.append(self.main_light)

        # Fill light
        bpy.ops.object.light_add(
            type='AREA',
            location=(self.grid_config.page_width * 0.5, -self.grid_config.page_height * 0.3, page_center_z * 0.7)
        )
        self.fill_light = bpy.context.active_object
        self.fill_light.name = "fill_light"
        self.fill_light.data.size = self.grid_config.page_width * 0.5
        self.lights.append(self.fill_light)

        # World ambient
        world = bpy.data.worlds.get("World")
        if world is None:
            world = bpy.data.worlds.new("World")
        bpy.context.scene.world = world
        world.use_nodes = True

    def _create_plastic_sheet(self):
        """Create the plastic overlay sheet."""
        sleeve_mat = create_sleeve_material_with_glare(self.material_config)

        bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, 0.002))
        self.plastic_sheet = bpy.context.active_object
        self.plastic_sheet.name = "plastic_sheet"
        self.plastic_sheet.scale = (self.grid_config.page_width, self.grid_config.page_height, 1)
        self.plastic_sheet.data.materials.append(sleeve_mat)

    def update_card_texture(self, slot_idx: int, image_path: Optional[str], card_id: str):
        """Update a card slot with a new texture."""
        mat = self.card_materials[slot_idx]
        plane = self.card_planes[slot_idx]

        # Clear existing nodes
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()

        if image_path is None:
            # Empty slot - make it dark/transparent
            mat.blend_method = 'OPAQUE'
            output = nodes.new('ShaderNodeOutputMaterial')
            principled = nodes.new('ShaderNodeBsdfPrincipled')
            principled.inputs['Base Color'].default_value = (0.02, 0.02, 0.02, 1)
            links.new(principled.outputs['BSDF'], output.inputs['Surface'])
            plane.hide_render = False
            return

        # Load new image
        mat.blend_method = 'CLIP'

        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (800, 0)

        mix_shader = nodes.new('ShaderNodeMixShader')
        mix_shader.location = (600, 0)

        principled = nodes.new('ShaderNodeBsdfPrincipled')
        principled.location = (300, 100)
        principled.inputs['Roughness'].default_value = self.material_config.card_roughness

        transparent = nodes.new('ShaderNodeBsdfTransparent')
        transparent.location = (300, -100)

        tex_image = nodes.new('ShaderNodeTexImage')
        tex_image.location = (-300, 0)
        tex_image.extension = 'CLIP'

        # Load image
        img = bpy.data.images.load(image_path)
        tex_image.image = img

        # Simple corner mask (faster than full version)
        tex_coord = nodes.new('ShaderNodeTexCoord')
        tex_coord.location = (-500, -200)

        # Connect
        links.new(tex_image.outputs['Color'], principled.inputs['Base Color'])
        links.new(principled.outputs['BSDF'], mix_shader.inputs[1])
        links.new(transparent.outputs['BSDF'], mix_shader.inputs[2])
        mix_shader.inputs['Fac'].default_value = 0  # No transparency for speed
        links.new(mix_shader.outputs['Shader'], output.inputs['Surface'])

        plane.hide_render = False

    def update_camera(self, slot_config: SlotConfig):
        """Position camera at random angle, computing exact distance to fit page.

        Projects page corners into camera space and checks against rectangular
        frustum bounds (not circular cone - that was the bug).
        """
        import math
        from .config import CameraConfig
        from mathutils import Vector, Matrix

        config = CameraConfig()
        fov_rad = math.radians(config.fov)
        # tan(fov/2) defines the frustum boundary
        tan_half_fov = math.tan(fov_rad / 2)

        page_w = self.grid_config.page_width
        page_h = self.grid_config.page_height

        # Page corners in world space (z=0 plane)
        corners = [
            Vector((-page_w/2, -page_h/2, 0)),
            Vector((page_w/2, -page_h/2, 0)),
            Vector((page_w/2, page_h/2, 0)),
            Vector((-page_w/2, page_h/2, 0)),
        ]

        # Random angles
        pitch = random.uniform(-config.max_pitch, config.max_pitch)
        lateral = random.uniform(-config.max_lateral, config.max_lateral)
        pitch_rad = math.radians(pitch)
        lateral_rad = math.radians(lateral)

        def get_camera_matrix(cam_pos):
            """Build camera view matrix (world to camera space)."""
            # Camera looks at origin, up is world +Z projected onto view plane
            forward = -cam_pos.normalized()  # Points toward origin
            world_up = Vector((0, 0, 1))
            right = forward.cross(world_up).normalized()
            up = right.cross(forward).normalized()

            # View matrix: transforms world coords to camera space
            # Camera space: +X right, +Y up, -Z forward
            rot = Matrix((
                (right.x, right.y, right.z),
                (up.x, up.y, up.z),
                (-forward.x, -forward.y, -forward.z),
            ))
            return rot, cam_pos

        def corners_in_frustum(d):
            """Check if all corners fit in camera frustum at distance d."""
            # Camera position using spherical coordinates
            cam_x = d * math.sin(lateral_rad) * math.cos(pitch_rad)
            cam_y = -d * math.sin(pitch_rad)
            cam_z = d * math.cos(lateral_rad) * math.cos(pitch_rad)
            cam_pos = Vector((cam_x, cam_y, cam_z))

            rot, pos = get_camera_matrix(cam_pos)

            for corner in corners:
                # Transform corner to camera space
                rel = corner - pos
                cam_space = Vector((
                    rel.dot(Vector(rot[0])),
                    rel.dot(Vector(rot[1])),
                    rel.dot(Vector(rot[2])),
                ))

                # In camera space: x=right, y=up, z=forward (into scene)
                # Point is visible if |x| < z*tan(fov/2) and |y| < z*tan(fov/2)
                depth = cam_space.z
                if depth <= 0:
                    return False  # Behind camera

                bound = depth * tan_half_fov
                if abs(cam_space.x) > bound or abs(cam_space.y) > bound:
                    return False

            return True

        # Binary search for minimum distance
        d_min = 0.5
        d_max = 15.0

        # Expand if needed
        while not corners_in_frustum(d_max) and d_max < 50:
            d_max *= 1.5

        # Binary search
        for _ in range(25):
            d_mid = (d_min + d_max) / 2
            if corners_in_frustum(d_mid):
                d_max = d_mid
            else:
                d_min = d_mid

        # Apply margin and variation
        distance = d_max * config.distance_margin
        distance *= (1 + random.uniform(0, config.distance_variance))

        # Final camera position
        cam_x = distance * math.sin(lateral_rad) * math.cos(pitch_rad)
        cam_y = -distance * math.sin(pitch_rad)
        cam_z = distance * math.cos(lateral_rad) * math.cos(pitch_rad)
        cam_pos = Vector((cam_x, cam_y, cam_z))

        self.camera.location = cam_pos

        # Point at origin with locked roll
        direction = Vector((0, 0, 0)) - cam_pos
        rot_quat = direction.to_track_quat('-Z', 'Y')
        euler = rot_quat.to_euler()
        euler.z = 0
        self.camera.rotation_euler = euler

        return (pitch, lateral)

    def update_lighting(self, preset_name: str):
        """Update lighting based on preset."""
        import math

        preset = LIGHTING_PRESETS[preset_name]

        self.main_light.data.energy = preset.main_energy * (1 + random.uniform(-0.1, 0.1))
        self.main_light.data.color = preset.main_color

        rot_x = math.radians(preset.main_angle[0] + random.uniform(-5, 5))
        rot_y = math.radians(preset.main_angle[1] + random.uniform(-5, 5))
        self.main_light.rotation_euler = (rot_x, rot_y, 0)

        if preset.fill_energy > 0:
            self.fill_light.data.energy = preset.fill_energy
            self.fill_light.data.color = preset.fill_color
            self.fill_light.hide_render = False
        else:
            self.fill_light.hide_render = True

    def update_background(self, texture_type: str):
        """Update background material."""
        # Remove old materials
        if self.background.data.materials:
            self.background.data.materials.clear()
        if self.binder_backing.data.materials:
            self.binder_backing.data.materials.clear()

        bg_mat = create_background_material(texture_type)
        self.background.data.materials.append(bg_mat)

        backing_mat = create_binder_page_material()
        self.binder_backing.data.materials.append(backing_mat)

    def update_plastic_glare(self):
        """Regenerate plastic glare pattern."""
        if self.plastic_sheet.data.materials:
            old_mat = self.plastic_sheet.data.materials[0]
            self.plastic_sheet.data.materials.clear()
            bpy.data.materials.remove(old_mat)

        new_mat = create_sleeve_material_with_glare(self.material_config)
        self.plastic_sheet.data.materials.append(new_mat)

    def cleanup_unused_images(self):
        """Remove unused images to free memory."""
        for img in list(bpy.data.images):
            if img.users == 0:
                bpy.data.images.remove(img)


def fast_batch_render(
    output_dir: Path,
    card_images_dir: Path,
    num_renders: int = 10000,
    render_config: Optional[RenderConfig] = None,
    resume_from: int = 0,
) -> Dict[str, Any]:
    """Fast batch rendering using persistent scene.

    Uses a fixed 3x3 grid for maximum speed.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    card_pool = CardPool(card_images_dir)

    if render_config is None:
        render_config = RenderConfig()
    material_config = MaterialConfig()
    slot_config = SlotConfig()
    grid_config = GRID_3X3  # Fixed grid for speed

    # Initialize persistent scene
    print("Initializing persistent scene...")
    scene = PersistentScene(grid_config, render_config, material_config)
    scene.initialize()
    print("Scene initialized.")

    start_time = time.time()
    render_times = []

    for i in range(resume_from, num_renders):
        page_start = time.time()

        # Sample cards
        num_slots = grid_config.rows * grid_config.cols
        sampled_cards = card_pool.sample(num_slots)

        # Update card textures
        slots_data = []
        for idx, (img_path, card_id) in enumerate(sampled_cards):
            row = idx // grid_config.cols
            col = idx % grid_config.cols

            # Random empty slot
            if random.random() < slot_config.empty_probability:
                scene.update_card_texture(idx, None, "empty")
                slots_data.append({
                    "row": row, "col": col, "card_id": None,
                    "card_mesh": None, "empty": True,
                    "rotation_degrees": 0,
                })
            else:
                scene.update_card_texture(idx, str(img_path), card_id)
                slots_data.append({
                    "row": row, "col": col, "card_id": card_id,
                    "card_mesh": scene.card_planes[idx], "empty": False,
                    "rotation_degrees": 0,
                })

        # Randomize scene
        lighting_preset = random.choice(list(LIGHTING_PRESETS.keys()))
        background = random.choice(BACKGROUND_TEXTURES)

        scene.update_lighting(lighting_preset)
        scene.update_background(background)
        scene.update_plastic_glare()
        camera_angles = scene.update_camera(slot_config)

        # Compute ground truth
        page_data = {"slots": slots_data, "edge_cards": [], "grid_config": grid_config}
        manifest = compute_page_ground_truth(
            page_data, bpy.context.scene, scene.camera,
            camera_angles, lighting_preset, background
        )

        # Render
        output_path = output_dir / f"page_{i:05d}"
        image_path = output_path.with_suffix('.png')
        bpy.context.scene.render.filepath = str(image_path)
        bpy.ops.render.render(write_still=True)

        # Save manifest
        manifest_path = output_path.with_suffix('.json')
        with open(manifest_path, 'w') as f:
            json.dump(manifest, f, indent=2)

        # Cleanup images periodically
        if i % 10 == 0:
            scene.cleanup_unused_images()

        render_time = time.time() - page_start
        render_times.append(render_time)

        if (i + 1) % 10 == 0:
            avg_time = sum(render_times[-100:]) / len(render_times[-100:])
            remaining = num_renders - i - 1
            eta_minutes = remaining * avg_time / 60
            print(f"Rendered {i + 1}/{num_renders} ({render_time:.1f}s, avg {avg_time:.1f}s, ETA {eta_minutes:.0f}min)")

    total_time = time.time() - start_time

    stats = {
        "total_renders": num_renders - resume_from,
        "total_time_seconds": total_time,
        "avg_render_time": sum(render_times) / len(render_times) if render_times else 0,
        "card_coverage": card_pool.get_coverage_stats(),
    }

    stats_path = output_dir / "batch_stats.json"
    with open(stats_path, 'w') as f:
        json.dump(stats, f, indent=2)

    print(f"\nBatch complete!")
    print(f"Total time: {total_time / 60:.1f} minutes")
    print(f"Average render time: {stats['avg_render_time']:.1f} seconds")

    return stats
