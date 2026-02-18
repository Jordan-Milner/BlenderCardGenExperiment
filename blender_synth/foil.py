"""Foil/holographic card material creation for Blender.

This module provides materials that simulate foil MTG cards with their
distinctive metallic, iridescent properties - including anisotropic
reflections and rainbow color shifts.

Usage:
    from blender_synth.foil import create_foil_card_material, should_be_foil
    from blender_synth.config import FoilConfig, MaterialConfig

    config = FoilConfig()
    if should_be_foil(config):
        material = create_foil_card_material(image_path, card_id, config, MaterialConfig())
"""

import random
from typing import Any, Optional

try:
    import bpy
    from mathutils import Vector
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None

from .config import FoilConfig, MaterialConfig


def should_be_foil(config: FoilConfig) -> bool:
    """Determine if a card should be rendered as a foil.

    Args:
        config: FoilConfig with probability setting

    Returns:
        True if card should be foil, False otherwise
    """
    if not config.enabled:
        return False
    return random.random() < config.probability


def create_foil_card_material(
    image_path: str,
    card_id: str,
    foil_config: FoilConfig,
    material_config: MaterialConfig,
) -> Any:
    """Create a foil card material with metallic/iridescent properties.

    Foil cards have:
    - Low roughness (shiny metallic surface)
    - High specular reflection
    - Anisotropic reflections (stretched highlights)
    - Rainbow hue shift across the card surface

    Args:
        image_path: Path to the card image texture
        card_id: Unique card identifier for material naming
        foil_config: FoilConfig with foil material settings
        material_config: Base MaterialConfig for card properties

    Returns:
        Blender material configured for foil appearance
    """
    if not BLENDER_AVAILABLE:
        return None

    mat_name = f"foil_card_mat_{card_id}"
    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    mat.blend_method = 'CLIP'  # Enable alpha clipping for rounded corners
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    # Output node
    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (1200, 0)

    # Mix shader for corner transparency
    mix_shader = nodes.new('ShaderNodeMixShader')
    mix_shader.location = (1000, 0)

    # Transparent shader for corners
    transparent = nodes.new('ShaderNodeBsdfTransparent')
    transparent.location = (700, -100)

    # Main principled shader with foil properties
    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.location = (700, 100)

    # Foil material properties
    roughness = random.uniform(*foil_config.roughness_range)
    specular = random.uniform(*foil_config.specular_range)

    principled.inputs['Roughness'].default_value = roughness
    principled.inputs['Specular IOR Level'].default_value = specular

    # Metallic look
    principled.inputs['Metallic'].default_value = 0.3  # Partial metallic

    # Anisotropic reflections (stretched highlights)
    if foil_config.anisotropic_enabled:
        aniso = random.uniform(*foil_config.anisotropic_range)
        principled.inputs['Anisotropic'].default_value = aniso
        # Random rotation for anisotropic direction
        principled.inputs['Anisotropic Rotation'].default_value = random.uniform(0, 1)

    # Load card texture
    tex_image = nodes.new('ShaderNodeTexImage')
    tex_image.location = (-500, 0)
    tex_image.extension = 'CLIP'
    img = bpy.data.images.load(image_path)
    tex_image.image = img

    # Texture coordinates
    tex_coord = nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (-900, 0)

    # Rainbow/holo hue shift effect
    if foil_config.hue_shift_enabled:
        # Create gradient-based hue shift
        mapping = nodes.new('ShaderNodeMapping')
        mapping.location = (-700, -300)
        # Random rotation for hue gradient direction
        mapping.inputs['Rotation'].default_value = (
            0, 0, random.uniform(0, 6.28)  # 0 to 2*pi
        )

        gradient = nodes.new('ShaderNodeTexGradient')
        gradient.location = (-500, -300)
        gradient.gradient_type = 'LINEAR'

        # Hue/Saturation node for color shift
        hue_sat = nodes.new('ShaderNodeHueSaturation')
        hue_sat.location = (-100, 0)
        hue_sat.inputs['Saturation'].default_value = 1.1  # Slightly boost saturation

        # Multiply gradient by hue shift strength
        hue_mult = nodes.new('ShaderNodeMath')
        hue_mult.location = (-300, -300)
        hue_mult.operation = 'MULTIPLY'
        hue_mult.inputs[1].default_value = foil_config.hue_shift_strength

        # Connect hue shift chain
        links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])
        links.new(mapping.outputs['Vector'], gradient.inputs['Vector'])
        links.new(gradient.outputs['Fac'], hue_mult.inputs[0])
        links.new(hue_mult.outputs['Value'], hue_sat.inputs['Hue'])
        links.new(tex_image.outputs['Color'], hue_sat.inputs['Color'])
        links.new(hue_sat.outputs['Color'], principled.inputs['Base Color'])
    else:
        # No hue shift, direct connection
        links.new(tex_image.outputs['Color'], principled.inputs['Base Color'])

    # --- Rounded corner mask (same as regular cards) ---
    tex_coord_corners = nodes.new('ShaderNodeTexCoord')
    tex_coord_corners.location = (-700, -600)

    subtract_half = nodes.new('ShaderNodeVectorMath')
    subtract_half.location = (-500, -600)
    subtract_half.operation = 'SUBTRACT'
    subtract_half.inputs[1].default_value = (0.5, 0.5, 0.0)

    absolute = nodes.new('ShaderNodeVectorMath')
    absolute.location = (-300, -600)
    absolute.operation = 'ABSOLUTE'

    separate = nodes.new('ShaderNodeSeparateXYZ')
    separate.location = (-100, -600)

    # Corner region detection
    corner_x = nodes.new('ShaderNodeMath')
    corner_x.location = (50, -550)
    corner_x.operation = 'SUBTRACT'
    corner_x.inputs[1].default_value = 0.48

    corner_y = nodes.new('ShaderNodeMath')
    corner_y.location = (50, -650)
    corner_y.operation = 'SUBTRACT'
    corner_y.inputs[1].default_value = 0.47

    clamp_x = nodes.new('ShaderNodeMath')
    clamp_x.location = (200, -550)
    clamp_x.operation = 'MAXIMUM'
    clamp_x.inputs[1].default_value = 0.0

    clamp_y = nodes.new('ShaderNodeMath')
    clamp_y.location = (200, -650)
    clamp_y.operation = 'MAXIMUM'
    clamp_y.inputs[1].default_value = 0.0

    square_x = nodes.new('ShaderNodeMath')
    square_x.location = (350, -550)
    square_x.operation = 'MULTIPLY'

    square_y = nodes.new('ShaderNodeMath')
    square_y.location = (350, -650)
    square_y.operation = 'MULTIPLY'

    add_squares = nodes.new('ShaderNodeMath')
    add_squares.location = (500, -600)
    add_squares.operation = 'ADD'

    sqrt_dist = nodes.new('ShaderNodeMath')
    sqrt_dist.location = (650, -600)
    sqrt_dist.operation = 'SQRT'

    corner_threshold = nodes.new('ShaderNodeMath')
    corner_threshold.location = (800, -600)
    corner_threshold.operation = 'GREATER_THAN'
    corner_threshold.inputs[1].default_value = 0.02

    # Connect corner mask
    links.new(tex_coord_corners.outputs['UV'], subtract_half.inputs[0])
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

    # Connect final shaders
    links.new(principled.outputs['BSDF'], mix_shader.inputs[1])
    links.new(transparent.outputs['BSDF'], mix_shader.inputs[2])
    links.new(corner_threshold.outputs['Value'], mix_shader.inputs['Fac'])
    links.new(mix_shader.outputs['Shader'], output.inputs['Surface'])

    return mat
