"""Scene setup for synthetic binder page generation."""

import math
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

# Blender imports - only available when running inside Blender
try:
    import bpy
    import bmesh
    from mathutils import Vector, Matrix, Euler
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    # Mock for IDE support
    bpy = None
    Vector = None

from .config import (
    GridConfig, LightingPreset, RenderConfig, MaterialConfig,
    CameraConfig, SlotConfig, PageWarpConfig, LIGHTING_PRESETS, GRID_3X3
)


def clear_scene():
    """Remove all objects from the scene and free GPU memory."""
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)

    # Force-clear ALL data blocks (not just orphans) to free GPU memory
    # Order matters: materials reference images, so clear materials first
    for block in list(bpy.data.materials):
        bpy.data.materials.remove(block)
    for block in list(bpy.data.textures):
        bpy.data.textures.remove(block)
    for block in list(bpy.data.images):
        bpy.data.images.remove(block)
    for block in list(bpy.data.meshes):
        bpy.data.meshes.remove(block)


def create_card_material(image_path: str, card_id: str,
                         config: MaterialConfig) -> Any:
    """Create a material for a card with its image texture and transparent rounded corners."""
    mat_name = f"card_mat_{card_id}"
    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    mat.blend_method = 'CLIP'  # Enable alpha clipping
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (800, 0)

    # Mix between card shader and transparent based on corner mask
    mix_shader = nodes.new('ShaderNodeMixShader')
    mix_shader.location = (600, 0)

    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.location = (300, 100)
    principled.inputs['Roughness'].default_value = config.card_roughness
    principled.inputs['Specular IOR Level'].default_value = config.card_specular

    transparent = nodes.new('ShaderNodeBsdfTransparent')
    transparent.location = (300, -100)

    tex_image = nodes.new('ShaderNodeTexImage')
    tex_image.location = (-300, 0)
    tex_image.extension = 'CLIP'

    img = bpy.data.images.load(image_path)
    tex_image.image = img

    # Rounded corner mask
    tex_coord = nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (-700, -300)

    # Center UVs at origin
    subtract_half = nodes.new('ShaderNodeVectorMath')
    subtract_half.location = (-500, -300)
    subtract_half.operation = 'SUBTRACT'
    subtract_half.inputs[1].default_value = (0.5, 0.5, 0.0)

    # Absolute value (mirror all quadrants)
    absolute = nodes.new('ShaderNodeVectorMath')
    absolute.location = (-300, -300)
    absolute.operation = 'ABSOLUTE'

    # Separate X and Y
    separate = nodes.new('ShaderNodeSeparateXYZ')
    separate.location = (-100, -300)

    # Corner region - subtle rounding for realistic card corners
    # Higher value = smaller corner region (0.48 = outer 2% of each edge)
    corner_x = nodes.new('ShaderNodeMath')
    corner_x.location = (50, -250)
    corner_x.operation = 'SUBTRACT'
    corner_x.inputs[1].default_value = 0.48

    corner_y = nodes.new('ShaderNodeMath')
    corner_y.location = (50, -350)
    corner_y.operation = 'SUBTRACT'
    corner_y.inputs[1].default_value = 0.47

    # Clamp to 0+
    clamp_x = nodes.new('ShaderNodeMath')
    clamp_x.location = (200, -250)
    clamp_x.operation = 'MAXIMUM'
    clamp_x.inputs[1].default_value = 0.0

    clamp_y = nodes.new('ShaderNodeMath')
    clamp_y.location = (200, -350)
    clamp_y.operation = 'MAXIMUM'
    clamp_y.inputs[1].default_value = 0.0

    # Euclidean distance
    square_x = nodes.new('ShaderNodeMath')
    square_x.location = (350, -250)
    square_x.operation = 'MULTIPLY'

    square_y = nodes.new('ShaderNodeMath')
    square_y.location = (350, -350)
    square_y.operation = 'MULTIPLY'

    add_squares = nodes.new('ShaderNodeMath')
    add_squares.location = (500, -300)
    add_squares.operation = 'ADD'

    sqrt_dist = nodes.new('ShaderNodeMath')
    sqrt_dist.location = (650, -300)
    sqrt_dist.operation = 'SQRT'

    # Hard cutoff - corner distance > threshold = transparent
    # Smaller value = subtler corner rounding
    corner_threshold = nodes.new('ShaderNodeMath')
    corner_threshold.location = (800, -300)
    corner_threshold.operation = 'GREATER_THAN'
    corner_threshold.inputs[1].default_value = 0.02

    # Connect corner mask
    links.new(tex_coord.outputs['UV'], subtract_half.inputs[0])
    links.new(subtract_half.outputs['Vector'], absolute.inputs[0])
    links.new(absolute.outputs['Vector'], separate.inputs['Vector'])
    links.new(separate.outputs['X'], corner_x.inputs[0])
    links.new(separate.outputs['Y'], corner_y.inputs[0])
    links.new(corner_x.outputs['Value'], clamp_x.inputs[0])
    links.new(corner_y.outputs['Value'], clamp_y.inputs[0])
    links.new(clamp_x.outputs['Value'], square_x.inputs[0])
    links.new(clamp_x.outputs['Value'], square_x.inputs[1])
    links.new(clamp_y.outputs['Value'], square_y.inputs[0])
    links.new(clamp_y.outputs['Value'], square_y.inputs[1])
    links.new(square_x.outputs['Value'], add_squares.inputs[0])
    links.new(square_y.outputs['Value'], add_squares.inputs[1])
    links.new(add_squares.outputs['Value'], sqrt_dist.inputs[0])
    links.new(sqrt_dist.outputs['Value'], corner_threshold.inputs[0])

    # Connect shaders - factor 0 = card, factor 1 = transparent
    links.new(tex_image.outputs['Color'], principled.inputs['Base Color'])
    links.new(principled.outputs['BSDF'], mix_shader.inputs[1])
    links.new(transparent.outputs['BSDF'], mix_shader.inputs[2])
    links.new(corner_threshold.outputs['Value'], mix_shader.inputs['Fac'])
    links.new(mix_shader.outputs['Shader'], output.inputs['Surface'])

    return mat


def create_sleeve_material_with_glare(config: MaterialConfig) -> Any:
    """Create plastic sleeve material with continuous sheet-like glare bands.

    Real plastic sheet glare appears as:
    - Long diagonal or horizontal streaks spanning the entire page
    - Consistent intensity along the streak with soft/diffuse edges
    - Often follows light source direction
    - Clearly crosses multiple card pockets as one continuous band
    """
    mat = bpy.data.materials.new(name="sleeve_plastic_glare")
    mat.use_nodes = True
    mat.blend_method = 'BLEND'
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (1200, 0)

    # Mix between transparent and glossy based on glare pattern
    mix_shader = nodes.new('ShaderNodeMixShader')
    mix_shader.location = (1000, 0)

    # Transparent base
    transparent = nodes.new('ShaderNodeBsdfTransparent')
    transparent.location = (700, 100)

    # Glossy for reflections
    glossy = nodes.new('ShaderNodeBsdfGlossy')
    glossy.location = (700, -100)
    glossy.inputs['Roughness'].default_value = config.sleeve_roughness
    glossy.inputs['Color'].default_value = (1, 1, 1, 1)

    # Texture coordinates for all bands
    tex_coord = nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (-800, 0)

    # Create 1-2 subtle diagonal glare bands (reduced from 1-3 to prevent overlap blowout)
    num_bands = random.randint(1, 2)
    band_outputs = []

    for i in range(num_bands):
        y_offset = i * 300  # Vertical spacing in node editor

        # Mapping node to rotate and position the band
        mapping = nodes.new('ShaderNodeMapping')
        mapping.location = (-600, y_offset)

        # Random diagonal angle (typically 15-75 degrees from horizontal)
        # Negative or positive for different diagonal directions
        angle_deg = random.uniform(15, 75) * random.choice([-1, 1])
        mapping.inputs['Rotation'].default_value = (0, 0, math.radians(angle_deg))

        # Random position offset to shift band across the page
        # Range allows band center to be anywhere from -0.5 to 1.5 in UV space
        pos_offset = random.uniform(-0.3, 0.3)
        mapping.inputs['Location'].default_value = (pos_offset, random.uniform(-0.2, 0.2), 0)

        # Scale to control band width (larger X = thinner band after rotation)
        # We want wide bands, so keep scale moderate
        mapping.inputs['Scale'].default_value = (1, 1, 1)

        # Gradient texture - creates a linear gradient across UV space
        gradient = nodes.new('ShaderNodeTexGradient')
        gradient.location = (-400, y_offset)
        gradient.gradient_type = 'LINEAR'

        # Math node to center the gradient (default is 0-1, we want -0.5 to 0.5)
        subtract = nodes.new('ShaderNodeMath')
        subtract.location = (-200, y_offset)
        subtract.operation = 'SUBTRACT'
        subtract.inputs[1].default_value = 0.5

        # Absolute value to create symmetric falloff from center
        absolute = nodes.new('ShaderNodeMath')
        absolute.location = (0, y_offset)
        absolute.operation = 'ABSOLUTE'

        # Narrower bands (increased min from 0.08 to 0.15 to prevent large bright areas)
        band_width = random.uniform(0.15, 0.30)

        # Divide to control band width
        divide = nodes.new('ShaderNodeMath')
        divide.location = (150, y_offset)
        divide.operation = 'DIVIDE'
        divide.inputs[1].default_value = band_width

        # Subtract from 1 and clamp to create the band shape
        # Values near center become high (bright), edges become low (dark)
        invert = nodes.new('ShaderNodeMath')
        invert.location = (300, y_offset)
        invert.operation = 'SUBTRACT'
        invert.inputs[0].default_value = 1.0

        # Clamp to 0-1 range
        clamp = nodes.new('ShaderNodeClamp')
        clamp.location = (450, y_offset)

        # Color ramp for soft falloff edges (more gradual falloff to prevent harsh bright spots)
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.location = (600, y_offset)
        # Soft gaussian-like falloff - pushed further out to be more subtle
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        ramp.color_ramp.elements[1].position = 0.6 + random.uniform(0, 0.25)  # Was 0.4-0.7, now 0.6-0.85
        ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        # Use smooth interpolation
        ramp.color_ramp.elements[0].alpha = 1
        ramp.color_ramp.elements[1].alpha = 1

        # Connect this band's nodes
        links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])
        links.new(mapping.outputs['Vector'], gradient.inputs['Vector'])
        links.new(gradient.outputs['Fac'], subtract.inputs[0])
        links.new(subtract.outputs['Value'], absolute.inputs[0])
        links.new(absolute.outputs['Value'], divide.inputs[0])
        links.new(divide.outputs['Value'], invert.inputs[1])
        links.new(invert.outputs['Value'], clamp.inputs['Value'])
        links.new(clamp.outputs['Result'], ramp.inputs['Fac'])

        band_outputs.append(ramp.outputs['Color'])

    # Combine multiple bands using Maximum (brightest wins)
    if len(band_outputs) == 1:
        combined_output = band_outputs[0]
    else:
        # Chain Maximum nodes to combine bands
        prev_output = band_outputs[0]
        for i, band_out in enumerate(band_outputs[1:]):
            max_node = nodes.new('ShaderNodeMath')
            max_node.location = (750, i * 100)
            max_node.operation = 'MAXIMUM'
            links.new(prev_output, max_node.inputs[0])
            links.new(band_out, max_node.inputs[1])
            prev_output = max_node.outputs['Value']
        combined_output = prev_output

    # Final intensity control - prominent glare to match real phone photos
    glare_intensity = nodes.new('ShaderNodeMath')
    glare_intensity.location = (850, 0)
    glare_intensity.operation = 'MULTIPLY'
    # Increased significantly - real photos have very visible glare bands
    glare_intensity.inputs[1].default_value = random.uniform(0.15, 0.40)

    links.new(combined_output, glare_intensity.inputs[0])

    # Connect shaders
    links.new(transparent.outputs['BSDF'], mix_shader.inputs[1])
    links.new(glossy.outputs['BSDF'], mix_shader.inputs[2])
    links.new(glare_intensity.outputs['Value'], mix_shader.inputs['Fac'])
    links.new(mix_shader.outputs['Shader'], output.inputs['Surface'])

    return mat


def create_pocket_border_material() -> Any:
    """Create dark material for pocket seams/borders."""
    mat = bpy.data.materials.new(name="pocket_border")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (400, 0)

    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.location = (100, 0)
    # Dark grey/black for pocket seams
    principled.inputs['Base Color'].default_value = (0.08, 0.08, 0.08, 1)
    principled.inputs['Roughness'].default_value = 0.6
    principled.inputs['Specular IOR Level'].default_value = 0.2

    links.new(principled.outputs['BSDF'], output.inputs['Surface'])

    return mat


def create_empty_slot_material() -> Any:
    """Create a dark material for empty card slots (binder backing visible)."""
    mat = bpy.data.materials.new(name="empty_slot")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (400, 0)

    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.location = (100, 0)
    # Very dark - simulating binder backing through empty pocket
    principled.inputs['Base Color'].default_value = (0.05, 0.05, 0.05, 1)
    principled.inputs['Roughness'].default_value = 0.9

    links.new(principled.outputs['BSDF'], output.inputs['Surface'])

    return mat


def create_binder_page_material() -> Any:
    """Create binder page backing material with varied colors.

    Real binder backings come in various colors:
    - Black (most common)
    - White/off-white
    - Dark blue, dark green, burgundy
    """
    mat = bpy.data.materials.new(name="binder_page")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (400, 0)

    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.location = (100, 0)

    # Varied backing colors (weighted toward black which is most common)
    backing_colors = [
        (0.02, 0.02, 0.02, 1),    # Black (most common)
        (0.02, 0.02, 0.02, 1),    # Black (duplicate for weighting)
        (0.02, 0.02, 0.02, 1),    # Black (duplicate for weighting)
        (0.85, 0.85, 0.82, 1),    # Off-white/cream
        (0.95, 0.95, 0.95, 1),    # White
        (0.03, 0.03, 0.08, 1),    # Dark navy blue
        (0.02, 0.05, 0.03, 1),    # Dark forest green
        (0.08, 0.02, 0.03, 1),    # Dark burgundy/maroon
        (0.04, 0.04, 0.06, 1),    # Dark charcoal/slate
    ]
    principled.inputs['Base Color'].default_value = random.choice(backing_colors)
    principled.inputs['Roughness'].default_value = 0.8

    links.new(principled.outputs['BSDF'], output.inputs['Surface'])

    return mat


def create_background_material(texture_type: str, textures_dir: Optional[Path] = None) -> Any:
    """Create a background surface material."""
    mat = bpy.data.materials.new(name=f"background_{texture_type}")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (400, 0)

    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.location = (100, 0)

    if texture_type == "wood":
        principled.inputs['Roughness'].default_value = 0.7

        noise = nodes.new('ShaderNodeTexNoise')
        noise.location = (-500, 0)
        noise.inputs['Scale'].default_value = 15
        noise.inputs['Detail'].default_value = 8

        color_ramp = nodes.new('ShaderNodeValToRGB')
        color_ramp.location = (-300, 0)
        color_ramp.color_ramp.elements[0].color = (0.25, 0.15, 0.08, 1)
        color_ramp.color_ramp.elements[1].color = (0.45, 0.28, 0.15, 1)

        links.new(noise.outputs['Fac'], color_ramp.inputs['Fac'])
        links.new(color_ramp.outputs['Color'], principled.inputs['Base Color'])

    elif texture_type == "playmat":
        # More varied playmat colors based on real photos
        colors = [
            (0.1, 0.15, 0.3, 1),    # Dark blue
            (0.15, 0.25, 0.15, 1),  # Dark green
            (0.25, 0.1, 0.1, 1),    # Dark red
            (0.15, 0.15, 0.15, 1),  # Dark grey
            (0.3, 0.15, 0.2, 1),    # Purple/pink
            (0.1, 0.2, 0.2, 1),     # Teal
        ]
        principled.inputs['Base Color'].default_value = random.choice(colors)
        principled.inputs['Roughness'].default_value = 0.9

        noise = nodes.new('ShaderNodeTexNoise')
        noise.location = (-300, 100)
        noise.inputs['Scale'].default_value = 50
        noise.inputs['Detail'].default_value = 2

        bump = nodes.new('ShaderNodeBump')
        bump.location = (-100, 100)
        bump.inputs['Strength'].default_value = 0.1

        links.new(noise.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], principled.inputs['Normal'])

    else:  # neutral / desk surface
        # Light wood or laminate desk
        principled.inputs['Base Color'].default_value = (0.5, 0.45, 0.4, 1)
        principled.inputs['Roughness'].default_value = 0.4

    links.new(principled.outputs['BSDF'], output.inputs['Surface'])

    return mat


def create_card_plane(
    name: str,
    position: Tuple[float, float, float],
    size: Tuple[float, float],
    rotation: float = 0,
    material: Any = None
) -> Any:
    """Create a card plane mesh."""
    bpy.ops.mesh.primitive_plane_add(size=1, location=position)
    card = bpy.context.active_object
    card.name = name

    card.scale = (size[0], size[1], 1)
    card.rotation_euler.z = math.radians(rotation)

    if material:
        card.data.materials.append(material)

    return card


def create_dashed_grid(
    grid_config: GridConfig,
    material: Any,
    dash_length: float = 0.012,
    gap_length: float = 0.010,
    line_width: float = 0.0025,
) -> List[Any]:
    """Create dashed grid lines between card pockets.

    This simulates the heat-sealed/perforated seams in real binder pages.
    Lines run between rows and columns, not around each card.

    Args:
        grid_config: Grid configuration for sizing and layout
        material: Material for the seam lines
        dash_length: Length of each dash segment
        gap_length: Length of gap between dashes
        line_width: Width/thickness of the dash lines

    Returns:
        List of dash mesh objects
    """
    dashes = []
    z_pos = 0.0015  # Just above cards

    # Calculate grid positions
    start_x = -grid_config.page_width / 2 + grid_config.margin + grid_config.card_width / 2
    start_y = grid_config.page_height / 2 - grid_config.margin - grid_config.card_height / 2

    # Horizontal lines between rows
    for row in range(1, grid_config.rows):
        # Y position between row-1 and row
        y = start_y - (row - 1) * (grid_config.card_height + grid_config.v_spacing)
        y -= grid_config.card_height / 2 + grid_config.v_spacing / 2

        # Create dashes across the full width
        line_start_x = start_x - grid_config.card_width / 2 - grid_config.margin * 0.3
        line_end_x = start_x + (grid_config.cols - 1) * (grid_config.card_width + grid_config.h_spacing) + grid_config.card_width / 2 + grid_config.margin * 0.3

        x = line_start_x
        dash_idx = 0
        while x < line_end_x:
            dash_end = min(x + dash_length, line_end_x)
            dash_center_x = (x + dash_end) / 2
            actual_dash_length = dash_end - x

            bpy.ops.mesh.primitive_plane_add(size=1, location=(dash_center_x, y, z_pos))
            dash = bpy.context.active_object
            dash.name = f"h_dash_{row}_{dash_idx}"
            dash.scale = (actual_dash_length, line_width, 1)
            dash.data.materials.append(material)
            dashes.append(dash)

            x += dash_length + gap_length
            dash_idx += 1

    # Vertical lines between columns
    for col in range(1, grid_config.cols):
        # X position between col-1 and col
        x = start_x + (col - 1) * (grid_config.card_width + grid_config.h_spacing)
        x += grid_config.card_width / 2 + grid_config.h_spacing / 2

        # Create dashes across the full height
        line_start_y = start_y + grid_config.card_height / 2 + grid_config.margin * 0.3
        line_end_y = start_y - (grid_config.rows - 1) * (grid_config.card_height + grid_config.v_spacing) - grid_config.card_height / 2 - grid_config.margin * 0.3

        y = line_start_y
        dash_idx = 0
        while y > line_end_y:
            dash_end = max(y - dash_length, line_end_y)
            dash_center_y = (y + dash_end) / 2
            actual_dash_length = y - dash_end

            bpy.ops.mesh.primitive_plane_add(size=1, location=(x, dash_center_y, z_pos))
            dash = bpy.context.active_object
            dash.name = f"v_dash_{col}_{dash_idx}"
            dash.scale = (line_width, actual_dash_length, 1)
            dash.data.materials.append(material)
            dashes.append(dash)

            y -= dash_length + gap_length
            dash_idx += 1

    return dashes


def create_binder_holes(
    grid_config: GridConfig,
    material: Any,
    side: str = "right"
) -> List[Any]:
    """Create binder ring holes on the side of the page.

    Args:
        grid_config: Grid configuration for sizing
        material: Material for the holes (dark)
        side: Which side to put holes ("left" or "right")

    Returns:
        List of hole objects
    """
    holes = []
    num_holes = 3  # Standard 3-ring binder

    page_height = grid_config.page_height
    hole_spacing = page_height / (num_holes + 1)

    x_pos = grid_config.page_width / 2 + 0.08 if side == "right" else -grid_config.page_width / 2 - 0.08

    for i in range(num_holes):
        y_pos = page_height / 2 - hole_spacing * (i + 1)

        bpy.ops.mesh.primitive_circle_add(
            vertices=16,
            radius=0.025,  # ~5mm diameter holes
            fill_type='NGON',
            location=(x_pos, y_pos, 0.001)
        )
        hole = bpy.context.active_object
        hole.name = f"binder_hole_{i}"
        hole.data.materials.append(material)
        holes.append(hole)

    return holes


def create_edge_cards(
    grid_config: GridConfig,
    card_images: List[str],
    card_ids: List[str],
    material_config: MaterialConfig,
    slot_config: SlotConfig,
) -> List[Dict[str, Any]]:
    """Create partially visible cards at frame edges (from adjacent pages).

    These simulate cards from adjacent binder pages that are partially
    visible at the edge of the photo. They should be ignored by detection.
    """
    if random.random() > slot_config.edge_cards_probability:
        return []

    edge_cards = []
    num_edge_cards = random.randint(1, slot_config.max_edge_cards)
    size = (grid_config.card_width, grid_config.card_height)

    # Possible edges: left, right, top, bottom
    edges = ["right", "left"]  # Most common: adjacent page on left/right
    if random.random() < 0.3:
        edges.extend(["top", "bottom"])

    for i in range(num_edge_cards):
        if not card_images:
            break

        edge = random.choice(edges)
        card_idx = random.randint(0, len(card_images) - 1)

        # Position cards at the edge of the camera's visible area
        # Since camera distance varies with angle (up to 2x at max angle),
        # the visible area extends beyond the page boundary.
        # We use an expanded boundary to account for this.

        # Base page boundary
        page_boundary_x = grid_config.page_width / 2
        page_boundary_y = grid_config.page_height / 2

        # Expand boundary to account for camera distance variance at angles
        # At max combined angle, camera can be ~2.5x further, so visible area is wider
        # Using 2.0x pushes edge cards to the actual frame edge for partial visibility
        frame_boundary_x = page_boundary_x * 2.0
        frame_boundary_y = page_boundary_y * 2.0

        # visible_fraction: how much of the card is visible in frame
        # -0.15 to 0.30 gives a range from mostly outside to partially inside
        visible_fraction = random.uniform(-0.15, 0.30)

        if edge == "right":
            x = frame_boundary_x + size[0] * (0.5 - visible_fraction)
            y = random.uniform(-page_boundary_y * 0.8, page_boundary_y * 0.8)
        elif edge == "left":
            x = -frame_boundary_x - size[0] * (0.5 - visible_fraction)
            y = random.uniform(-page_boundary_y * 0.8, page_boundary_y * 0.8)
        elif edge == "top":
            x = random.uniform(-page_boundary_x * 0.8, page_boundary_x * 0.8)
            y = frame_boundary_y + size[1] * (0.5 - visible_fraction)
        else:  # bottom
            x = random.uniform(-page_boundary_x * 0.8, page_boundary_x * 0.8)
            y = -frame_boundary_y - size[1] * (0.5 - visible_fraction)

        pos = (x, y, 0.001)
        rotation = random.uniform(-5, 5)

        # Create the edge card
        card_material = create_card_material(
            card_images[card_idx],
            f"edge_{i}",
            material_config
        )
        card_mesh = create_card_plane(
            f"edge_card_{i}",
            pos,
            size,
            rotation,
            card_material
        )

        edge_cards.append({
            "row": -1,  # Indicate edge card
            "col": -1,
            "card_id": card_ids[card_idx],
            "card_mesh": card_mesh,
            "sleeve_mesh": None,
            "position": pos,
            "rotation_degrees": rotation,
            "empty": False,
            "ignore": True,  # Mark for detection to ignore
            "edge": edge,
        })

    return edge_cards


def apply_page_warp(
    slots: List[Dict[str, Any]],
    grid_config: GridConfig,
    warp_config: PageWarpConfig,
) -> Dict[str, Any]:
    """Apply page warping to simulate non-flat binder pages.

    Modifies card Z positions to create:
    - Edge curl: cards at page edges raised slightly
    - Center bow: parabolic Z offset across the page

    Only Z coordinates are modified to preserve 2D ground truth accuracy.

    Args:
        slots: List of slot dictionaries with card_mesh objects
        grid_config: Grid configuration for position calculations
        warp_config: Page warping configuration

    Returns:
        Dictionary with warping metadata
    """
    if not warp_config.enabled:
        return {"enabled": False}

    if random.random() > warp_config.probability:
        return {"enabled": False, "skipped": True}

    # Calculate warp parameters
    edge_curl = random.uniform(*warp_config.edge_curl_range)
    center_bow = random.uniform(*warp_config.center_bow_range)

    # Page dimensions for normalization
    half_width = grid_config.page_width / 2
    half_height = grid_config.page_height / 2

    warp_applied = []

    for slot in slots:
        card_mesh = slot.get("card_mesh")
        if card_mesh is None:
            continue

        # Get card position
        x, y, z = card_mesh.location

        # Normalize position to -1 to 1 range
        norm_x = x / half_width if half_width > 0 else 0
        norm_y = y / half_height if half_height > 0 else 0

        # Calculate Z offset
        z_offset = 0.0

        # Edge curl: increases with distance from center
        # Using max of abs values to get distance to nearest edge
        edge_dist = max(abs(norm_x), abs(norm_y))
        edge_factor = edge_dist ** 2  # Quadratic falloff from center
        z_offset += edge_curl * edge_factor

        # Center bow: parabolic offset
        # Maximum at center (0,0), zero at edges
        center_factor = 1 - (norm_x**2 + norm_y**2) / 2
        center_factor = max(0, center_factor)  # Clamp to positive
        z_offset += center_bow * center_factor

        # Apply Z offset
        card_mesh.location.z = z + z_offset

        warp_applied.append({
            "slot": [slot["row"], slot["col"]],
            "z_offset": z_offset,
        })

    return {
        "enabled": True,
        "edge_curl": edge_curl,
        "center_bow": center_bow,
        "cards_warped": len(warp_applied),
    }


def create_binder_page(
    grid_config: GridConfig,
    card_images: List[Optional[str]],
    card_ids: List[Optional[str]],
    slot_config: SlotConfig,
    material_config: MaterialConfig,
    extra_card_images: Optional[List[str]] = None,
    extra_card_ids: Optional[List[str]] = None,
    photorealism_config: Optional[Any] = None,
    card_back_path: Optional[str] = None,
    foil_config: Optional[Any] = None,
    page_warp_config: Optional[PageWarpConfig] = None,
) -> Dict[str, Any]:
    """Create a complete binder page with cards in pockets.

    Includes realistic features:
    - Pocket borders/seams between cards
    - Plastic sleeves with glare
    - Binder holes on side
    - Optional edge cards (partially visible, to be ignored)
    - Optional face-down cards (showing card back)

    When photorealism_config is provided, adds:
    - Card imperfections (bowing, z-variance)
    - Enhanced sleeve materials
    """
    slots = []
    sleeve_material = create_sleeve_material_with_glare(material_config)
    empty_material = create_empty_slot_material()
    border_material = create_pocket_border_material()

    # Calculate starting position (top-left of grid)
    start_x = -grid_config.page_width / 2 + grid_config.margin + grid_config.card_width / 2
    start_y = grid_config.page_height / 2 - grid_config.margin - grid_config.card_height / 2

    # Create dashed grid between pockets (like heat-sealed seams in real binder pages)
    create_dashed_grid(grid_config, border_material)

    idx = 0
    for row in range(grid_config.rows):
        for col in range(grid_config.cols):
            # Base position for this slot (no random offset for border alignment)
            base_x = start_x + col * (grid_config.card_width + grid_config.h_spacing)
            base_y = start_y - row * (grid_config.card_height + grid_config.v_spacing)
            base_z = 0.001

            # Random misalignment for the card within the pocket
            rotation = random.uniform(-slot_config.max_rotation, slot_config.max_rotation)
            x_offset = random.uniform(-slot_config.max_x_offset, slot_config.max_x_offset)
            y_offset = random.uniform(-slot_config.max_y_offset, slot_config.max_y_offset)

            card_pos = (base_x + x_offset, base_y + y_offset, base_z)
            size = (grid_config.card_width, grid_config.card_height)

            slot_name = f"slot_{row}_{col}"
            is_empty = idx >= len(card_images) or card_images[idx] is None

            imperfections = {}
            is_face_down = False
            is_foil = False
            if is_empty:
                # Empty slots - no geometry, just let binder backing show through
                card_mesh = None
                card_id = None
            else:
                # Check if this card should be face-down
                is_face_down = (
                    card_back_path is not None and
                    random.random() < slot_config.card_back_probability
                )

                if is_face_down:
                    # Use card back image
                    card_material = create_card_material(
                        card_back_path,
                        f"back_{row}_{col}",
                        material_config
                    )
                    card_id = None  # Face-down cards have no recognizable ID
                else:
                    # Check if this card should be a foil
                    if foil_config is not None:
                        from .foil import should_be_foil, create_foil_card_material
                        is_foil = should_be_foil(foil_config)

                    if is_foil:
                        card_material = create_foil_card_material(
                            card_images[idx],
                            card_ids[idx],
                            foil_config,
                            material_config
                        )
                    else:
                        card_material = create_card_material(
                            card_images[idx],
                            card_ids[idx],
                            material_config
                        )
                    card_id = card_ids[idx]

                card_mesh = create_card_plane(
                    slot_name,
                    card_pos,
                    size,
                    rotation,
                    card_material
                )

                # Apply photorealism imperfections if enabled
                if photorealism_config is not None:
                    from .photorealism import apply_card_imperfections
                    imperfections = apply_card_imperfections(card_mesh, photorealism_config)

            slots.append({
                "row": row,
                "col": col,
                "card_id": card_id,
                "card_mesh": card_mesh,
                "sleeve_mesh": None,  # Single sheet covers whole page
                "position": card_pos,
                "rotation_degrees": rotation,
                "empty": is_empty,
                "face_down": is_face_down,
                "is_foil": is_foil,
                "imperfections": imperfections if not is_empty else {},
            })

            idx += 1

    # Add single plastic sheet covering entire page (not individual sleeves per card)
    # This is how real binder pages work - one sheet with welded pocket seams
    create_card_plane(
        "page_plastic_sheet",
        (0, 0, 0.002),  # Above cards and borders
        (grid_config.page_width, grid_config.page_height),
        rotation=0,
        material=sleeve_material
    )

    # Add binder holes (randomly on left or right)
    hole_side = random.choice(["left", "right"])
    hole_material = create_empty_slot_material()  # Dark holes
    create_binder_holes(grid_config, hole_material, hole_side)

    # Add edge cards (partially visible cards from adjacent pages)
    edge_cards = []
    if extra_card_images and extra_card_ids:
        edge_cards = create_edge_cards(
            grid_config,
            extra_card_images,
            extra_card_ids,
            material_config,
            slot_config,
        )

    # Apply page warping if configured
    page_warp_result = {}
    if page_warp_config is not None:
        page_warp_result = apply_page_warp(slots, grid_config, page_warp_config)

    return {
        "slots": slots,
        "edge_cards": edge_cards,
        "grid_config": grid_config,
        "page_warp": page_warp_result,
    }


def create_background(grid_config: GridConfig, texture_type: str) -> Any:
    """Create the background surface with binder page backing."""
    # Binder page (dark backing)
    page_mat = create_binder_page_material()

    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, -0.001))
    page_backing = bpy.context.active_object
    page_backing.name = "binder_backing"
    page_backing.scale = (grid_config.page_width * 1.1, grid_config.page_height * 1.1, 1)
    page_backing.data.materials.append(page_mat)

    # Background surface (desk/playmat)
    bg_width = grid_config.page_width * 1.8
    bg_height = grid_config.page_height * 1.8

    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, -0.002))
    bg = bpy.context.active_object
    bg.name = "background"
    bg.scale = (bg_width, bg_height, 1)

    material = create_background_material(texture_type)
    bg.data.materials.append(material)

    return bg


def setup_lighting(preset: LightingPreset, grid_config: GridConfig) -> List[Any]:
    """Set up scene lighting based on preset."""
    lights = []
    page_center_z = grid_config.page_height * 1.5

    # Main light
    bpy.ops.object.light_add(type='AREA', location=(0, 0, page_center_z))
    main_light = bpy.context.active_object
    main_light.name = "main_light"
    main_light.data.energy = preset.main_energy * (1 + random.uniform(
        -preset.energy_variance, preset.energy_variance))
    main_light.data.color = preset.main_color
    main_light.data.size = grid_config.page_width * 0.8

    rot_x = math.radians(preset.main_angle[0] + random.uniform(-5, 5))
    rot_y = math.radians(preset.main_angle[1] + random.uniform(-5, 5))
    main_light.rotation_euler = (rot_x, rot_y, 0)

    main_light.location.x += random.uniform(-preset.position_variance, preset.position_variance)
    main_light.location.y += random.uniform(-preset.position_variance, preset.position_variance)

    lights.append(main_light)

    # Fill light
    if preset.fill_energy > 0:
        fill_x = grid_config.page_width * 0.5
        fill_y = -grid_config.page_height * 0.3
        bpy.ops.object.light_add(
            type='AREA',
            location=(fill_x, fill_y, page_center_z * 0.7)
        )
        fill_light = bpy.context.active_object
        fill_light.name = "fill_light"
        fill_light.data.energy = preset.fill_energy * (1 + random.uniform(
            -preset.energy_variance, preset.energy_variance))
        fill_light.data.color = preset.fill_color
        fill_light.data.size = grid_config.page_width * 0.5

        rot_x = math.radians(preset.fill_angle[0])
        rot_y = math.radians(preset.fill_angle[1])
        fill_light.rotation_euler = (rot_x, rot_y, 0)

        lights.append(fill_light)

    # Set world ambient
    world = bpy.data.worlds.get("World")
    if world is None:
        world = bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg_node = world.node_tree.nodes.get("Background")
    if bg_node:
        bg_node.inputs['Strength'].default_value = preset.ambient_strength

    return lights


def setup_camera(grid_config: GridConfig, camera_config: CameraConfig) -> Tuple[Any, Tuple[float, float]]:
    """Set up the camera to frame the binder page.

    Camera variation focuses on:
    - Distance: varying how close/far the camera is
    - Pitch: camera tilting forward/back (looking down at angle)
    - Minimal lateral angle (pages are usually oriented properly)

    The camera distance is dynamically adjusted based on the selected angles
    to ensure the entire grid remains visible regardless of angle.
    """
    fov_rad = math.radians(camera_config.fov)
    max_dim = max(grid_config.page_width, grid_config.page_height)

    # Pitch angle (forward/back tilt) - primary variation
    # Only use positive pitch (camera in front of page) as negative pitch has
    # numerical issues with the projection that cause grid to fall out of frame
    pitch = random.uniform(0, camera_config.max_pitch)

    # Lateral angle (left/right) - minimal to avoid rotation appearance
    lateral = random.uniform(-camera_config.max_lateral, camera_config.max_lateral)

    # Base distance calculation
    base_distance = (max_dim / 2) / math.tan(fov_rad / 2) * camera_config.distance_margin

    # Position camera at actual angle relative to the page
    # For pitch: camera moves in Y and adjusts Z to maintain viewing angle
    # For lateral: camera moves in X
    distance_mult = 1 + random.uniform(-camera_config.distance_variance,
                                        camera_config.distance_variance)
    distance = base_distance * distance_mult

    # Convert angles to radians
    pitch_rad = math.radians(pitch)
    lateral_rad = math.radians(lateral)

    # Camera position for true angular viewing
    # At 0° pitch: camera is straight above (0, 0, distance)
    # At 45° pitch: camera is at 45° angle, offset in Y
    cam_x = distance * math.sin(lateral_rad)
    cam_y = -distance * math.sin(pitch_rad) * math.cos(lateral_rad)
    cam_z = distance * math.cos(pitch_rad) * math.cos(lateral_rad)

    bpy.ops.object.camera_add(location=(cam_x, cam_y, cam_z))
    camera = bpy.context.active_object
    camera.name = "render_camera"

    # Point camera at the grid center
    target = Vector((0, 0, 0))

    direction = target - camera.location
    rot_quat = direction.to_track_quat('-Z', 'Y')

    # Apply random roll around viewing axis (proper quaternion multiplication)
    roll = random.uniform(-camera_config.max_roll, camera_config.max_roll)
    roll_rad = math.radians(roll)
    roll_quat = Euler((0, 0, roll_rad)).to_quaternion()
    final_quat = rot_quat @ roll_quat

    camera.rotation_euler = final_quat.to_euler()

    camera.data.lens_unit = 'FOV'
    camera.data.angle = fov_rad

    bpy.context.scene.camera = camera

    return camera, (pitch, lateral, roll)


def setup_render_settings(config: RenderConfig):
    """Configure render settings for GPU rendering."""
    scene = bpy.context.scene

    scene.render.engine = 'CYCLES'

    cycles = scene.cycles
    cycles.device = config.device

    # Auto-detect best GPU compute type
    prefs = bpy.context.preferences.addons['cycles'].preferences

    compute_type = 'NONE'
    for try_type in ['OPTIX', 'CUDA', 'HIP', 'METAL']:
        try:
            prefs.compute_device_type = try_type
            prefs.get_devices()
            devices = [d for d in prefs.devices if d.type == try_type]
            if devices:
                compute_type = try_type
                print(f"Using {try_type} compute with devices: {[d.name for d in devices]}")
                break
        except Exception:
            continue

    if compute_type == 'NONE':
        print("Warning: No GPU compute available, using CPU")
        cycles.device = 'CPU'
    else:
        prefs.get_devices()
        for device in prefs.devices:
            device.use = device.type in [compute_type, 'CPU']

    cycles.samples = config.samples
    cycles.use_adaptive_sampling = True
    cycles.adaptive_threshold = 0.1

    if config.use_denoiser:
        cycles.use_denoising = True
        if compute_type == 'OPTIX':
            cycles.denoiser = 'OPTIX'
        else:
            cycles.denoiser = 'OPENIMAGEDENOISE'

    scene.render.resolution_x = config.resolution_x
    scene.render.resolution_y = config.resolution_y
    scene.render.resolution_percentage = 100

    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.render.image_settings.color_depth = '8'
