"""Shared shader node utilities for Blender materials.

This module provides reusable shader node patterns to eliminate duplication
across scene.py and photorealism.py.
"""

from typing import Any, Optional, Tuple
import math
import random

# Blender imports - only available when running inside Blender
try:
    import bpy
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None


# =============================================================================
# CORNER ROUNDING
# =============================================================================

# Magic numbers for corner rounding (documented):
# These control how corners are rounded on card materials.
# Values near 0.5 define where the corner region starts from center.
# Higher values = smaller corner region = less aggressive rounding.
CORNER_THRESHOLD_X = 0.48  # 2% from each horizontal edge
CORNER_THRESHOLD_Y = 0.47  # 3% from each vertical edge
CORNER_RADIUS = 0.02  # Corner roundness (Euclidean distance threshold)


def add_corner_rounding_nodes(
    node_tree: Any,
    corner_x: float = CORNER_THRESHOLD_X,
    corner_y: float = CORNER_THRESHOLD_Y,
    corner_radius: float = CORNER_RADIUS,
    base_location: Tuple[int, int] = (-700, -300),
) -> Any:
    """Add corner rounding nodes to a shader node tree.

    Creates a mask that is 0 inside the card and 1 at rounded corners,
    suitable for mixing with a transparent shader.

    Args:
        node_tree: Blender node tree to add nodes to
        corner_x: X threshold for corner detection (0.5 = edge, lower = larger corners)
        corner_y: Y threshold for corner detection (0.5 = edge, lower = larger corners)
        corner_radius: Euclidean distance threshold for corner roundness
        base_location: Starting (x, y) position for first node

    Returns:
        The output socket providing the corner mask (0=inside, 1=corner)
    """
    nodes = node_tree.nodes
    links = node_tree.links
    x, y = base_location

    # Texture coordinates
    tex_coord = nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (x, y)

    # Center UVs at origin (0.5, 0.5) -> (0, 0)
    subtract_half = nodes.new('ShaderNodeVectorMath')
    subtract_half.location = (x + 200, y)
    subtract_half.operation = 'SUBTRACT'
    subtract_half.inputs[1].default_value = (0.5, 0.5, 0.0)

    # Absolute value (mirror all quadrants to first quadrant)
    absolute = nodes.new('ShaderNodeVectorMath')
    absolute.location = (x + 400, y)
    absolute.operation = 'ABSOLUTE'

    # Separate X and Y components
    separate = nodes.new('ShaderNodeSeparateXYZ')
    separate.location = (x + 600, y)

    # Subtract corner thresholds to get distance from corner region
    corner_x_node = nodes.new('ShaderNodeMath')
    corner_x_node.location = (x + 750, y + 50)
    corner_x_node.operation = 'SUBTRACT'
    corner_x_node.inputs[1].default_value = corner_x

    corner_y_node = nodes.new('ShaderNodeMath')
    corner_y_node.location = (x + 750, y - 100)
    corner_y_node.operation = 'SUBTRACT'
    corner_y_node.inputs[1].default_value = corner_y

    # Clamp to 0+ (only positive values in corner region)
    clamp_x = nodes.new('ShaderNodeMath')
    clamp_x.location = (x + 900, y + 50)
    clamp_x.operation = 'MAXIMUM'
    clamp_x.inputs[1].default_value = 0.0

    clamp_y = nodes.new('ShaderNodeMath')
    clamp_y.location = (x + 900, y - 100)
    clamp_y.operation = 'MAXIMUM'
    clamp_y.inputs[1].default_value = 0.0

    # Euclidean distance: sqrt(x^2 + y^2)
    square_x = nodes.new('ShaderNodeMath')
    square_x.location = (x + 1050, y + 50)
    square_x.operation = 'MULTIPLY'

    square_y = nodes.new('ShaderNodeMath')
    square_y.location = (x + 1050, y - 100)
    square_y.operation = 'MULTIPLY'

    add_squares = nodes.new('ShaderNodeMath')
    add_squares.location = (x + 1200, y)
    add_squares.operation = 'ADD'

    sqrt_dist = nodes.new('ShaderNodeMath')
    sqrt_dist.location = (x + 1350, y)
    sqrt_dist.operation = 'SQRT'

    # Hard cutoff: distance > threshold = transparent (corner)
    threshold = nodes.new('ShaderNodeMath')
    threshold.location = (x + 1500, y)
    threshold.operation = 'GREATER_THAN'
    threshold.inputs[1].default_value = corner_radius

    # Connect all nodes
    links.new(tex_coord.outputs['UV'], subtract_half.inputs[0])
    links.new(subtract_half.outputs['Vector'], absolute.inputs[0])
    links.new(absolute.outputs['Vector'], separate.inputs['Vector'])
    links.new(separate.outputs['X'], corner_x_node.inputs[0])
    links.new(separate.outputs['Y'], corner_y_node.inputs[0])
    links.new(corner_x_node.outputs['Value'], clamp_x.inputs[0])
    links.new(corner_y_node.outputs['Value'], clamp_y.inputs[0])
    links.new(clamp_x.outputs['Value'], square_x.inputs[0])
    links.new(clamp_x.outputs['Value'], square_x.inputs[1])
    links.new(clamp_y.outputs['Value'], square_y.inputs[0])
    links.new(clamp_y.outputs['Value'], square_y.inputs[1])
    links.new(square_x.outputs['Value'], add_squares.inputs[0])
    links.new(square_y.outputs['Value'], add_squares.inputs[1])
    links.new(add_squares.outputs['Value'], sqrt_dist.inputs[0])
    links.new(sqrt_dist.outputs['Value'], threshold.inputs[0])

    return threshold.outputs['Value']


# =============================================================================
# GLARE BANDS
# =============================================================================

# Magic numbers for glare bands (documented):
# These control the appearance of plastic sleeve glare.
GLARE_ANGLE_RANGE = (15, 75)  # Degrees from horizontal for band angle
GLARE_BAND_WIDTH_RANGE = (0.15, 0.30)  # UV-space width of each band
GLARE_INTENSITY_RANGE = (0.01, 0.05)  # Final intensity multiplier
GLARE_RAMP_FALLOFF = (0.6, 0.85)  # Color ramp position for soft edges


def add_glare_band_nodes(
    node_tree: Any,
    tex_coord_output: Any,
    num_bands: int = 2,
    base_location: Tuple[int, int] = (-600, 0),
) -> Any:
    """Add glare band nodes to a shader node tree.

    Creates diagonal glare bands that simulate plastic sleeve reflections.

    Args:
        node_tree: Blender node tree to add nodes to
        tex_coord_output: The UV output socket from a TexCoord node
        num_bands: Number of glare bands to create (1-3 recommended)
        base_location: Starting (x, y) position for first node

    Returns:
        The output socket providing the combined glare intensity
    """
    nodes = node_tree.nodes
    links = node_tree.links
    x, y = base_location

    band_outputs = []

    for i in range(num_bands):
        y_offset = i * 300

        # Mapping node for rotation and position
        mapping = nodes.new('ShaderNodeMapping')
        mapping.location = (x, y + y_offset)

        # Random diagonal angle
        angle_deg = random.uniform(*GLARE_ANGLE_RANGE) * random.choice([-1, 1])
        mapping.inputs['Rotation'].default_value = (0, 0, math.radians(angle_deg))

        # Random position offset
        pos_offset = random.uniform(-0.3, 0.3)
        mapping.inputs['Location'].default_value = (pos_offset, random.uniform(-0.2, 0.2), 0)

        # Linear gradient
        gradient = nodes.new('ShaderNodeTexGradient')
        gradient.location = (x + 200, y + y_offset)
        gradient.gradient_type = 'LINEAR'

        # Center gradient at 0.5
        subtract = nodes.new('ShaderNodeMath')
        subtract.location = (x + 400, y + y_offset)
        subtract.operation = 'SUBTRACT'
        subtract.inputs[1].default_value = 0.5

        # Absolute for symmetric falloff
        absolute = nodes.new('ShaderNodeMath')
        absolute.location = (x + 600, y + y_offset)
        absolute.operation = 'ABSOLUTE'

        # Band width control
        band_width = random.uniform(*GLARE_BAND_WIDTH_RANGE)
        divide = nodes.new('ShaderNodeMath')
        divide.location = (x + 750, y + y_offset)
        divide.operation = 'DIVIDE'
        divide.inputs[1].default_value = band_width

        # Invert (center = 1, edges = 0)
        invert = nodes.new('ShaderNodeMath')
        invert.location = (x + 900, y + y_offset)
        invert.operation = 'SUBTRACT'
        invert.inputs[0].default_value = 1.0

        # Clamp 0-1
        clamp = nodes.new('ShaderNodeClamp')
        clamp.location = (x + 1050, y + y_offset)

        # Color ramp for soft edges
        ramp = nodes.new('ShaderNodeValToRGB')
        ramp.location = (x + 1200, y + y_offset)
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        ramp.color_ramp.elements[1].position = random.uniform(*GLARE_RAMP_FALLOFF)
        ramp.color_ramp.elements[1].color = (1, 1, 1, 1)

        # Connect nodes
        links.new(tex_coord_output, mapping.inputs['Vector'])
        links.new(mapping.outputs['Vector'], gradient.inputs['Vector'])
        links.new(gradient.outputs['Fac'], subtract.inputs[0])
        links.new(subtract.outputs['Value'], absolute.inputs[0])
        links.new(absolute.outputs['Value'], divide.inputs[0])
        links.new(divide.outputs['Value'], invert.inputs[1])
        links.new(invert.outputs['Value'], clamp.inputs['Value'])
        links.new(clamp.outputs['Result'], ramp.inputs['Fac'])

        band_outputs.append(ramp.outputs['Color'])

    # Combine bands using Maximum
    if len(band_outputs) == 1:
        combined = band_outputs[0]
    else:
        prev_output = band_outputs[0]
        for j, band_out in enumerate(band_outputs[1:]):
            max_node = nodes.new('ShaderNodeMath')
            max_node.location = (x + 1400, y + j * 100)
            max_node.operation = 'MAXIMUM'
            links.new(prev_output, max_node.inputs[0])
            links.new(band_out, max_node.inputs[1])
            prev_output = max_node.outputs['Value']
        combined = prev_output

    # Final intensity control
    intensity = nodes.new('ShaderNodeMath')
    intensity.location = (x + 1550, y)
    intensity.operation = 'MULTIPLY'
    intensity.inputs[1].default_value = random.uniform(*GLARE_INTENSITY_RANGE)
    links.new(combined, intensity.inputs[0])

    return intensity.outputs['Value']
