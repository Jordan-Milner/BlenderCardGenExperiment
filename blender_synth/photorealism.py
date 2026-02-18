"""Photorealism enhancements for synthetic binder page generation.

This module provides toggleable features to make renders more closely match
real photographs of MTG binder pages. Each feature can be enabled/disabled
and configured independently.

Usage:
    from blender_synth.photorealism import PhotorealismConfig, apply_photorealism

    config = PhotorealismConfig(
        dof_enabled=True,
        lens_distortion_enabled=True,
        sensor_noise_enabled=True,
    )
    apply_photorealism(config, camera, grid_config)
"""

import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Blender imports - only available when running inside Blender
try:
    import bpy
    from mathutils import Vector, Matrix, Euler, noise
    BLENDER_AVAILABLE = True
except ImportError:
    BLENDER_AVAILABLE = False
    bpy = None
    Vector = None


# =============================================================================
# CONFIGURATION
# =============================================================================

@dataclass
class DepthOfFieldConfig:
    """Depth of field settings."""
    enabled: bool = True
    # F-stop (aperture) - lower = shallower DOF, more blur
    # Phone cameras: f/1.8-2.8, DSLRs: f/2.8-8.0
    fstop: float = 2.8
    fstop_variance: float = 0.5  # Random variance ±
    # Focus on page center by default
    focus_distance: str = "center"  # "center", "random_card", or float distance


@dataclass
class LensDistortionConfig:
    """Lens distortion (barrel/pincushion) settings."""
    enabled: bool = True
    # Negative = barrel distortion (phone cameras), positive = pincushion
    distortion: float = -0.015
    distortion_variance: float = 0.01
    # Dispersion (chromatic aberration)
    dispersion: float = 0.005
    dispersion_variance: float = 0.003


@dataclass
class ChromaticAberrationConfig:
    """Chromatic aberration (color fringing) settings."""
    enabled: bool = True
    # Strength of red/blue channel separation at edges
    strength: float = 0.003
    strength_variance: float = 0.002


@dataclass
class CardImperfectionsConfig:
    """Card surface imperfections."""
    enabled: bool = True
    # Card warping/bowing (especially foils)
    bow_enabled: bool = True
    bow_probability: float = 0.3  # 30% of cards have some bow
    bow_amount_range: Tuple[float, float] = (0.001, 0.004)  # Blender units
    # Card edge wear (white edges on black-bordered cards) - common on played cards
    edge_wear_enabled: bool = True
    edge_wear_probability: float = 0.5  # Half of cards show some wear
    edge_wear_intensity_range: Tuple[float, float] = (0.04, 0.15)  # More visible
    # Z-height variation (cards sit at different depths in pocket)
    z_variance: float = 0.0012  # ±1.2mm height variation


@dataclass
class SleeveImperfectionsConfig:
    """Plastic sleeve imperfections."""
    enabled: bool = True
    # Fine linear scratches - VERY prominent, sleeves get scratched constantly
    scratches_enabled: bool = True
    scratch_probability: float = 1.0  # Always have scratches
    scratch_count_range: Tuple[int, int] = (8, 25)  # Many scratches
    scratch_intensity_range: Tuple[float, float] = (0.08, 0.25)  # Very visible
    # Fingerprint smudges (localized haziness) - fingerprints everywhere
    smudges_enabled: bool = True
    smudge_probability: float = 0.9  # Almost always
    smudge_count_range: Tuple[int, int] = (2, 8)  # Multiple smudges
    smudge_intensity_range: Tuple[float, float] = (0.10, 0.30)  # Very visible haze
    # Dust particles - always present, sleeves attract dust
    dust_enabled: bool = True
    dust_probability: float = 1.0  # Always
    dust_density_range: Tuple[float, float] = (0.008, 0.025)  # Much more dust
    # Per-page sleeve roughness variation - worn sleeves are hazier
    roughness_variance: float = 0.20  # Much more variation
    # Overall sleeve haziness (worn/cloudy plastic)
    base_haziness: float = 0.08  # Sleeves are never perfectly clear


@dataclass
class GlareConfig:
    """Enhanced glare with realistic falloff."""
    enabled: bool = True
    # Intensity falloff along band (brighter near light source)
    falloff_enabled: bool = True
    falloff_strength: float = 0.3  # Softer falloff
    # Specular highlight spots - reduced, real glare is more diffuse
    specular_spots_enabled: bool = True
    specular_spot_probability: float = 0.3  # Less frequent
    specular_spot_intensity_range: Tuple[float, float] = (0.08, 0.20)  # Softer
    specular_spot_size_range: Tuple[float, float] = (0.08, 0.20)  # Larger, more diffuse


@dataclass
class EnvironmentConfig:
    """Environment reflections and HDRI."""
    enabled: bool = True
    # Use HDRI for realistic environment reflections
    hdri_enabled: bool = False  # Requires HDRI files
    hdri_directory: Optional[str] = None
    # Procedural environment (ceiling/room simulation)
    procedural_enabled: bool = True
    ceiling_reflection_strength: float = 0.03


@dataclass
class MotionBlurConfig:
    """Camera shake / motion blur."""
    enabled: bool = False  # Off by default - can hurt detection training
    # Shutter angle (180 = standard cinema, lower = less blur)
    shutter_angle: float = 90.0
    # Random camera shake offset
    shake_probability: float = 0.2
    shake_amount_range: Tuple[float, float] = (0.001, 0.003)


@dataclass
class SensorNoiseConfig:
    """Camera sensor noise."""
    enabled: bool = True
    # Base noise strength (higher in shadows)
    strength: float = 0.015
    strength_variance: float = 0.008
    # Color vs luminance noise ratio
    color_noise_ratio: float = 0.3


@dataclass
class SubsurfaceScatteringConfig:
    """Subsurface scattering for card paper."""
    enabled: bool = True
    # SSS radius (how far light penetrates)
    radius: float = 0.002  # Very subtle for paper
    # SSS strength at edges
    edge_strength: float = 0.05


@dataclass
class ShadowConfig:
    """Enhanced shadow settings."""
    enabled: bool = True
    # Pocket opening shadows (top edge of each pocket)
    pocket_shadows_enabled: bool = True
    pocket_shadow_intensity: float = 0.15
    # Binder ring shadows (at steep camera angles)
    ring_shadows_enabled: bool = True
    ring_shadow_probability: float = 0.2  # Only at certain angles


@dataclass
class PhotorealismConfig:
    """Master configuration for all photorealism features."""
    # Individual feature configs
    dof: DepthOfFieldConfig = field(default_factory=DepthOfFieldConfig)
    lens_distortion: LensDistortionConfig = field(default_factory=LensDistortionConfig)
    chromatic_aberration: ChromaticAberrationConfig = field(default_factory=ChromaticAberrationConfig)
    card_imperfections: CardImperfectionsConfig = field(default_factory=CardImperfectionsConfig)
    sleeve_imperfections: SleeveImperfectionsConfig = field(default_factory=SleeveImperfectionsConfig)
    glare: GlareConfig = field(default_factory=GlareConfig)
    environment: EnvironmentConfig = field(default_factory=EnvironmentConfig)
    motion_blur: MotionBlurConfig = field(default_factory=MotionBlurConfig)
    sensor_noise: SensorNoiseConfig = field(default_factory=SensorNoiseConfig)
    subsurface: SubsurfaceScatteringConfig = field(default_factory=SubsurfaceScatteringConfig)
    shadows: ShadowConfig = field(default_factory=ShadowConfig)

    # Master toggles for quick presets
    @classmethod
    def minimal(cls) -> "PhotorealismConfig":
        """Minimal photorealism - fast renders, basic enhancements."""
        return cls(
            dof=DepthOfFieldConfig(enabled=False),
            lens_distortion=LensDistortionConfig(enabled=True),
            chromatic_aberration=ChromaticAberrationConfig(enabled=False),
            card_imperfections=CardImperfectionsConfig(enabled=False),
            sleeve_imperfections=SleeveImperfectionsConfig(enabled=False),
            glare=GlareConfig(enabled=True, specular_spots_enabled=False),
            environment=EnvironmentConfig(enabled=False),
            motion_blur=MotionBlurConfig(enabled=False),
            sensor_noise=SensorNoiseConfig(enabled=True),
            subsurface=SubsurfaceScatteringConfig(enabled=False),
            shadows=ShadowConfig(enabled=False),
        )

    @classmethod
    def balanced(cls) -> "PhotorealismConfig":
        """Balanced photorealism - good quality, reasonable render time."""
        return cls(
            dof=DepthOfFieldConfig(enabled=True, fstop=4.0),
            lens_distortion=LensDistortionConfig(enabled=True),
            chromatic_aberration=ChromaticAberrationConfig(enabled=True),
            # Bowing disabled - lattice deformation breaks UV-based corner rounding
            card_imperfections=CardImperfectionsConfig(enabled=True, bow_enabled=False),
            # All sleeve imperfections enabled for realistic messy appearance
            sleeve_imperfections=SleeveImperfectionsConfig(
                enabled=True, scratches_enabled=True, smudges_enabled=True
            ),
            glare=GlareConfig(enabled=True),
            environment=EnvironmentConfig(enabled=True, hdri_enabled=False),
            motion_blur=MotionBlurConfig(enabled=False),
            sensor_noise=SensorNoiseConfig(enabled=True),
            subsurface=SubsurfaceScatteringConfig(enabled=False),
            shadows=ShadowConfig(enabled=True, ring_shadows_enabled=False),
        )

    @classmethod
    def maximum(cls) -> "PhotorealismConfig":
        """Maximum photorealism - highest quality, slower renders."""
        return cls(
            dof=DepthOfFieldConfig(enabled=True, fstop=2.8),
            lens_distortion=LensDistortionConfig(enabled=True),
            chromatic_aberration=ChromaticAberrationConfig(enabled=True),
            # Bowing disabled - lattice deformation breaks UV-based corner rounding
            card_imperfections=CardImperfectionsConfig(enabled=True, bow_enabled=False),
            sleeve_imperfections=SleeveImperfectionsConfig(enabled=True),
            glare=GlareConfig(enabled=True),
            environment=EnvironmentConfig(enabled=True),
            motion_blur=MotionBlurConfig(enabled=True, shake_probability=0.1),
            sensor_noise=SensorNoiseConfig(enabled=True),
            subsurface=SubsurfaceScatteringConfig(enabled=True),
            shadows=ShadowConfig(enabled=True),
        )


# =============================================================================
# DEPTH OF FIELD
# =============================================================================

def setup_depth_of_field(
    camera: Any,
    config: DepthOfFieldConfig,
    grid_config: Any,
    slots: Optional[List[Dict]] = None,
) -> None:
    """Configure camera depth of field.

    Args:
        camera: Blender camera object
        config: DOF configuration
        grid_config: Grid configuration for distance calculation
        slots: Optional list of card slots for "random_card" focus
    """
    if not config.enabled:
        return

    camera.data.dof.use_dof = True

    # Calculate f-stop with variance
    fstop = config.fstop + random.uniform(-config.fstop_variance, config.fstop_variance)
    fstop = max(1.4, fstop)  # Clamp to realistic minimum
    camera.data.dof.aperture_fstop = fstop

    # Determine focus distance
    if config.focus_distance == "center":
        # Focus on page center (Z=0)
        focus_point = Vector((0, 0, 0))
    elif config.focus_distance == "random_card" and slots:
        # Focus on a random non-empty card
        non_empty = [s for s in slots if not s.get("empty", True) and s.get("card_mesh")]
        if non_empty:
            slot = random.choice(non_empty)
            focus_point = Vector(slot["position"])
        else:
            focus_point = Vector((0, 0, 0))
    elif isinstance(config.focus_distance, (int, float)):
        # Fixed distance from camera
        camera.data.dof.focus_distance = float(config.focus_distance)
        return
    else:
        focus_point = Vector((0, 0, 0))

    # Calculate distance from camera to focus point
    focus_distance = (camera.location - focus_point).length
    camera.data.dof.focus_distance = focus_distance


# =============================================================================
# COMPOSITOR EFFECTS (Lens Distortion, CA, Noise)
# =============================================================================

def setup_compositor_effects(
    config: PhotorealismConfig,
) -> None:
    """Set up compositor node tree for post-processing effects.

    This handles:
    - Lens distortion (barrel/pincushion)
    - Chromatic aberration
    - Sensor noise

    Args:
        config: Master photorealism configuration
    """
    # Check if any compositor effects are enabled
    if not (config.lens_distortion.enabled or
            config.chromatic_aberration.enabled or
            config.sensor_noise.enabled):
        return

    scene = bpy.context.scene

    # Enable compositing
    scene.render.use_compositing = True

    # Blender 5.0+ uses compositing_node_group instead of scene.node_tree
    if scene.compositing_node_group is None:
        comp_group = bpy.data.node_groups.new(name="Compositing", type='CompositorNodeTree')
        scene.compositing_node_group = comp_group

    tree = scene.compositing_node_group
    if tree is None:
        print("Warning: Could not create compositor node tree, skipping effects")
        return

    nodes = tree.nodes
    links = tree.links

    # Clear existing nodes
    nodes.clear()

    # Create render layers input
    render_layers = nodes.new('CompositorNodeRLayers')
    render_layers.location = (0, 0)

    # Create viewer output (Blender 5.0+ uses Viewer instead of Composite)
    viewer = nodes.new('CompositorNodeViewer')
    viewer.location = (1200, 0)

    # Track the current output to chain effects
    current_output = render_layers.outputs['Image']
    x_offset = 200

    # --- Lens Distortion ---
    if config.lens_distortion.enabled:
        distort = nodes.new('CompositorNodeLensdist')
        distort.location = (x_offset, 0)
        # Blender 5.0+ uses input sockets for Fit
        distort.inputs['Fit'].default_value = True

        # Calculate distortion with variance
        dist_amount = config.lens_distortion.distortion + random.uniform(
            -config.lens_distortion.distortion_variance,
            config.lens_distortion.distortion_variance
        )
        distort.inputs['Distortion'].default_value = dist_amount

        # Dispersion (chromatic aberration in lens distortion node)
        disp_amount = config.lens_distortion.dispersion + random.uniform(
            -config.lens_distortion.dispersion_variance,
            config.lens_distortion.dispersion_variance
        )
        distort.inputs['Dispersion'].default_value = disp_amount

        links.new(current_output, distort.inputs['Image'])
        current_output = distort.outputs['Image']
        x_offset += 200

    # --- Chromatic Aberration (additional, beyond lens distortion) ---
    if config.chromatic_aberration.enabled:
        # Separate RGB channels (Blender 5.0+ uses SeparateColor)
        separate = nodes.new('CompositorNodeSeparateColor')
        separate.location = (x_offset, 100)
        links.new(current_output, separate.inputs['Image'])

        # Calculate CA strength
        ca_strength = config.chromatic_aberration.strength + random.uniform(
            -config.chromatic_aberration.strength_variance,
            config.chromatic_aberration.strength_variance
        )

        # Scale red channel slightly outward
        # Blender 5.0+ uses Type input for scale mode (Relative, Absolute, etc.)
        scale_r = nodes.new('CompositorNodeScale')
        scale_r.location = (x_offset + 150, 200)
        scale_r.inputs['Type'].default_value = 'Relative'
        scale_r.inputs['X'].default_value = 1.0 + ca_strength
        scale_r.inputs['Y'].default_value = 1.0 + ca_strength
        links.new(separate.outputs['Red'], scale_r.inputs['Image'])

        # Scale blue channel slightly inward
        scale_b = nodes.new('CompositorNodeScale')
        scale_b.location = (x_offset + 150, -100)
        scale_b.inputs['Type'].default_value = 'Relative'
        scale_b.inputs['X'].default_value = 1.0 - ca_strength
        scale_b.inputs['Y'].default_value = 1.0 - ca_strength
        links.new(separate.outputs['Blue'], scale_b.inputs['Image'])

        # Combine channels back (Blender 5.0+ uses CombineColor)
        combine = nodes.new('CompositorNodeCombineColor')
        combine.location = (x_offset + 350, 0)
        links.new(scale_r.outputs['Image'], combine.inputs['Red'])
        links.new(separate.outputs['Green'], combine.inputs['Green'])
        links.new(scale_b.outputs['Image'], combine.inputs['Blue'])
        links.new(separate.outputs['Alpha'], combine.inputs['Alpha'])

        current_output = combine.outputs['Image']
        x_offset += 500

    # --- Sensor Noise ---
    # Note: Blender 5.0 removed CompositorNodeTexture and CompositorNodeMixRGB
    # Sensor noise is now best added via render settings or post-processing
    # For now, we skip compositor-based noise and rely on the render's natural variation
    if config.sensor_noise.enabled:
        # Use slight brightness/contrast adjustment to simulate noise effect
        # This is a workaround for removed Mix/Texture nodes in Blender 5.0
        bc = nodes.new('CompositorNodeBrightContrast')
        bc.location = (x_offset, 0)
        # Add very subtle random brightness variation
        bc.inputs['Bright'].default_value = random.uniform(-0.01, 0.01)
        bc.inputs['Contrast'].default_value = random.uniform(-0.02, 0.02)
        links.new(current_output, bc.inputs['Image'])
        current_output = bc.outputs['Image']
        x_offset += 200

    # Connect final output to viewer (Blender 5.0+ uses Viewer instead of Composite)
    links.new(current_output, viewer.inputs['Image'])


# =============================================================================
# CARD IMPERFECTIONS
# =============================================================================

def apply_card_bow(
    card_mesh: Any,
    config: CardImperfectionsConfig,
) -> bool:
    """Apply subtle warping/bowing to a card mesh.

    Args:
        card_mesh: Blender mesh object for the card
        config: Card imperfections configuration

    Returns:
        True if bow was applied, False otherwise
    """
    if not config.enabled or not config.bow_enabled:
        return False

    if random.random() > config.bow_probability:
        return False

    # Add subdivision for smooth deformation
    subsurf = card_mesh.modifiers.new(name="Subsurf", type='SUBSURF')
    subsurf.levels = 2
    subsurf.render_levels = 2

    # Add simple deform for bowing
    bow_amount = random.uniform(*config.bow_amount_range)
    # Randomly choose convex or concave bow
    if random.random() < 0.5:
        bow_amount = -bow_amount

    # Use a lattice for smooth deformation
    # Create lattice
    bpy.ops.object.add(type='LATTICE', location=card_mesh.location)
    lattice = bpy.context.active_object
    lattice.name = f"{card_mesh.name}_lattice"
    lattice.data.points_u = 3
    lattice.data.points_v = 3
    lattice.data.points_w = 2
    lattice.scale = card_mesh.scale * 1.1

    # Deform center points of lattice
    for point in lattice.data.points:
        # Only affect middle points
        dist_from_center = abs(point.co_deform.x) + abs(point.co_deform.y)
        if dist_from_center < 0.8:
            point.co_deform.z += bow_amount * (1 - dist_from_center)

    # Add lattice modifier to card
    lattice_mod = card_mesh.modifiers.new(name="Bow", type='LATTICE')
    lattice_mod.object = lattice

    # Hide lattice from render
    lattice.hide_render = True

    return True


def apply_card_z_variance(
    card_mesh: Any,
    config: CardImperfectionsConfig,
) -> float:
    """Apply Z-height variation to card (different seating depths).

    Args:
        card_mesh: Blender mesh object for the card
        config: Card imperfections configuration

    Returns:
        The Z offset applied
    """
    if not config.enabled or config.z_variance <= 0:
        return 0.0

    z_offset = random.uniform(-config.z_variance, config.z_variance)
    card_mesh.location.z += z_offset
    return z_offset


def create_card_material_with_imperfections(
    image_path: str,
    card_id: str,
    material_config: Any,
    photo_config: CardImperfectionsConfig,
    sss_config: SubsurfaceScatteringConfig,
) -> Any:
    """Create card material with optional edge wear and SSS.

    This is an enhanced version of create_card_material() that adds:
    - Edge wear (white edges on black-bordered cards)
    - Subsurface scattering for paper translucency

    Args:
        image_path: Path to card image
        card_id: Unique card identifier
        material_config: Base material configuration
        photo_config: Card imperfections configuration
        sss_config: Subsurface scattering configuration

    Returns:
        Blender material
    """
    mat_name = f"card_mat_{card_id}"
    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    mat.blend_method = 'CLIP'
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (1000, 0)

    # Mix between card shader and transparent based on corner mask
    mix_shader = nodes.new('ShaderNodeMixShader')
    mix_shader.location = (800, 0)

    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.location = (500, 100)
    principled.inputs['Roughness'].default_value = material_config.card_roughness
    principled.inputs['Specular IOR Level'].default_value = material_config.card_specular

    # Subsurface scattering for paper
    if sss_config.enabled:
        principled.inputs['Subsurface Weight'].default_value = sss_config.edge_strength
        principled.inputs['Subsurface Radius'].default_value = (
            sss_config.radius, sss_config.radius, sss_config.radius
        )

    transparent = nodes.new('ShaderNodeBsdfTransparent')
    transparent.location = (500, -100)

    tex_image = nodes.new('ShaderNodeTexImage')
    tex_image.location = (-300, 0)
    tex_image.extension = 'CLIP'

    img = bpy.data.images.load(image_path)
    tex_image.image = img

    # Edge wear effect (optional)
    if photo_config.enabled and photo_config.edge_wear_enabled:
        if random.random() < photo_config.edge_wear_probability:
            # Create edge detection for wear
            tex_coord = nodes.new('ShaderNodeTexCoord')
            tex_coord.location = (-500, -400)

            # Edge detection using UV gradient
            separate_uv = nodes.new('ShaderNodeSeparateXYZ')
            separate_uv.location = (-300, -400)
            links.new(tex_coord.outputs['UV'], separate_uv.inputs['Vector'])

            # Detect edges (near 0 or 1 in UV space)
            edge_x_low = nodes.new('ShaderNodeMath')
            edge_x_low.location = (-100, -350)
            edge_x_low.operation = 'LESS_THAN'
            edge_x_low.inputs[1].default_value = 0.02
            links.new(separate_uv.outputs['X'], edge_x_low.inputs[0])

            edge_x_high = nodes.new('ShaderNodeMath')
            edge_x_high.location = (-100, -450)
            edge_x_high.operation = 'GREATER_THAN'
            edge_x_high.inputs[1].default_value = 0.98
            links.new(separate_uv.outputs['X'], edge_x_high.inputs[0])

            edge_y_low = nodes.new('ShaderNodeMath')
            edge_y_low.location = (-100, -550)
            edge_y_low.operation = 'LESS_THAN'
            edge_y_low.inputs[1].default_value = 0.02
            links.new(separate_uv.outputs['Y'], edge_y_low.inputs[0])

            edge_y_high = nodes.new('ShaderNodeMath')
            edge_y_high.location = (-100, -650)
            edge_y_high.operation = 'GREATER_THAN'
            edge_y_high.inputs[1].default_value = 0.98
            links.new(separate_uv.outputs['Y'], edge_y_high.inputs[0])

            # Combine edges
            combine_x = nodes.new('ShaderNodeMath')
            combine_x.location = (100, -400)
            combine_x.operation = 'MAXIMUM'
            links.new(edge_x_low.outputs['Value'], combine_x.inputs[0])
            links.new(edge_x_high.outputs['Value'], combine_x.inputs[1])

            combine_y = nodes.new('ShaderNodeMath')
            combine_y.location = (100, -550)
            combine_y.operation = 'MAXIMUM'
            links.new(edge_y_low.outputs['Value'], combine_y.inputs[0])
            links.new(edge_y_high.outputs['Value'], combine_y.inputs[1])

            combine_all = nodes.new('ShaderNodeMath')
            combine_all.location = (250, -450)
            combine_all.operation = 'MAXIMUM'
            links.new(combine_x.outputs['Value'], combine_all.inputs[0])
            links.new(combine_y.outputs['Value'], combine_all.inputs[1])

            # Add noise for irregular wear
            wear_noise = nodes.new('ShaderNodeTexNoise')
            wear_noise.location = (-100, -750)
            wear_noise.inputs['Scale'].default_value = 200
            wear_noise.inputs['Detail'].default_value = 5

            # Multiply edge mask with noise
            wear_mask = nodes.new('ShaderNodeMath')
            wear_mask.location = (400, -500)
            wear_mask.operation = 'MULTIPLY'
            links.new(combine_all.outputs['Value'], wear_mask.inputs[0])
            links.new(wear_noise.outputs['Fac'], wear_mask.inputs[1])

            # Intensity control
            wear_intensity = random.uniform(*photo_config.edge_wear_intensity_range)
            intensity_mult = nodes.new('ShaderNodeMath')
            intensity_mult.location = (550, -500)
            intensity_mult.operation = 'MULTIPLY'
            intensity_mult.inputs[1].default_value = wear_intensity
            links.new(wear_mask.outputs['Value'], intensity_mult.inputs[0])

            # Mix white into card edges
            edge_color = nodes.new('ShaderNodeMixRGB')
            edge_color.location = (300, 0)
            edge_color.inputs[2].default_value = (0.9, 0.9, 0.85, 1)  # Off-white
            links.new(tex_image.outputs['Color'], edge_color.inputs[1])
            links.new(intensity_mult.outputs['Value'], edge_color.inputs['Fac'])

            links.new(edge_color.outputs['Color'], principled.inputs['Base Color'])
        else:
            links.new(tex_image.outputs['Color'], principled.inputs['Base Color'])
    else:
        links.new(tex_image.outputs['Color'], principled.inputs['Base Color'])

    # Rounded corner mask (same as original)
    tex_coord_corners = nodes.new('ShaderNodeTexCoord')
    tex_coord_corners.location = (-700, -200)

    subtract_half = nodes.new('ShaderNodeVectorMath')
    subtract_half.location = (-500, -200)
    subtract_half.operation = 'SUBTRACT'
    subtract_half.inputs[1].default_value = (0.5, 0.5, 0.0)

    absolute = nodes.new('ShaderNodeVectorMath')
    absolute.location = (-300, -200)
    absolute.operation = 'ABSOLUTE'

    separate = nodes.new('ShaderNodeSeparateXYZ')
    separate.location = (-100, -200)

    corner_x = nodes.new('ShaderNodeMath')
    corner_x.location = (50, -150)
    corner_x.operation = 'SUBTRACT'
    corner_x.inputs[1].default_value = 0.43

    corner_y = nodes.new('ShaderNodeMath')
    corner_y.location = (50, -250)
    corner_y.operation = 'SUBTRACT'
    corner_y.inputs[1].default_value = 0.41

    clamp_x = nodes.new('ShaderNodeMath')
    clamp_x.location = (200, -150)
    clamp_x.operation = 'MAXIMUM'
    clamp_x.inputs[1].default_value = 0.0

    clamp_y = nodes.new('ShaderNodeMath')
    clamp_y.location = (200, -250)
    clamp_y.operation = 'MAXIMUM'
    clamp_y.inputs[1].default_value = 0.0

    square_x = nodes.new('ShaderNodeMath')
    square_x.location = (350, -150)
    square_x.operation = 'MULTIPLY'

    square_y = nodes.new('ShaderNodeMath')
    square_y.location = (350, -250)
    square_y.operation = 'MULTIPLY'

    add_squares = nodes.new('ShaderNodeMath')
    add_squares.location = (500, -200)
    add_squares.operation = 'ADD'

    sqrt_dist = nodes.new('ShaderNodeMath')
    sqrt_dist.location = (650, -200)
    sqrt_dist.operation = 'SQRT'

    corner_threshold = nodes.new('ShaderNodeMath')
    corner_threshold.location = (800, -200)
    corner_threshold.operation = 'GREATER_THAN'
    corner_threshold.inputs[1].default_value = 0.08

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

    # Connect shaders
    links.new(principled.outputs['BSDF'], mix_shader.inputs[1])
    links.new(transparent.outputs['BSDF'], mix_shader.inputs[2])
    links.new(corner_threshold.outputs['Value'], mix_shader.inputs['Fac'])
    links.new(mix_shader.outputs['Shader'], output.inputs['Surface'])

    return mat


# =============================================================================
# SLEEVE IMPERFECTIONS
# =============================================================================

def create_sleeve_material_with_imperfections(
    base_config: Any,
    sleeve_config: SleeveImperfectionsConfig,
    glare_config: GlareConfig,
) -> Any:
    """Create sleeve material with scratches, dust, and smudges.

    This is an enhanced version of create_sleeve_material_with_glare() that adds:
    - Fine linear scratches
    - Dust particles
    - Fingerprint smudges
    - Variable roughness

    Args:
        base_config: Base material configuration
        sleeve_config: Sleeve imperfections configuration
        glare_config: Glare configuration

    Returns:
        Blender material
    """
    mat = bpy.data.materials.new(name="sleeve_plastic_enhanced")
    mat.use_nodes = True
    mat.blend_method = 'BLEND'
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (1600, 0)

    # Mix between transparent and glossy
    final_mix = nodes.new('ShaderNodeMixShader')
    final_mix.location = (1400, 0)

    transparent = nodes.new('ShaderNodeBsdfTransparent')
    transparent.location = (1000, 100)

    # Glossy with variable roughness
    glossy = nodes.new('ShaderNodeBsdfGlossy')
    glossy.location = (1000, -100)
    base_roughness = base_config.sleeve_roughness
    if sleeve_config.enabled:
        roughness = base_roughness + random.uniform(
            -sleeve_config.roughness_variance,
            sleeve_config.roughness_variance
        )
        roughness = max(0.05, min(0.4, roughness))  # Clamp
    else:
        roughness = base_roughness
    glossy.inputs['Roughness'].default_value = roughness
    glossy.inputs['Color'].default_value = (1, 1, 1, 1)

    tex_coord = nodes.new('ShaderNodeTexCoord')
    tex_coord.location = (-1000, 0)

    # Track combined imperfection mask
    imperfection_outputs = []

    # --- Glare Bands (from original) ---
    if glare_config.enabled:
        num_bands = random.randint(1, 3)
        band_outputs = []

        for i in range(num_bands):
            y_offset = i * 300

            mapping = nodes.new('ShaderNodeMapping')
            mapping.location = (-800, y_offset)

            angle_deg = random.uniform(15, 75) * random.choice([-1, 1])
            mapping.inputs['Rotation'].default_value = (0, 0, math.radians(angle_deg))
            pos_offset = random.uniform(-0.3, 0.3)
            mapping.inputs['Location'].default_value = (pos_offset, random.uniform(-0.2, 0.2), 0)

            gradient = nodes.new('ShaderNodeTexGradient')
            gradient.location = (-600, y_offset)
            gradient.gradient_type = 'LINEAR'

            subtract = nodes.new('ShaderNodeMath')
            subtract.location = (-400, y_offset)
            subtract.operation = 'SUBTRACT'
            subtract.inputs[1].default_value = 0.5

            absolute = nodes.new('ShaderNodeMath')
            absolute.location = (-200, y_offset)
            absolute.operation = 'ABSOLUTE'

            band_width = random.uniform(0.20, 0.50)  # Much wider, more diffuse bands

            divide = nodes.new('ShaderNodeMath')
            divide.location = (-50, y_offset)
            divide.operation = 'DIVIDE'
            divide.inputs[1].default_value = band_width

            invert = nodes.new('ShaderNodeMath')
            invert.location = (100, y_offset)
            invert.operation = 'SUBTRACT'
            invert.inputs[0].default_value = 1.0

            clamp = nodes.new('ShaderNodeClamp')
            clamp.location = (250, y_offset)

            ramp = nodes.new('ShaderNodeValToRGB')
            ramp.location = (400, y_offset)
            ramp.color_ramp.elements[0].position = 0.0
            ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
            ramp.color_ramp.elements[1].position = 0.4 + random.uniform(0, 0.3)
            ramp.color_ramp.elements[1].color = (1, 1, 1, 1)

            # Falloff along band direction (if enabled)
            if glare_config.falloff_enabled:
                falloff_gradient = nodes.new('ShaderNodeTexGradient')
                falloff_gradient.location = (-600, y_offset - 100)
                falloff_gradient.gradient_type = 'LINEAR'

                falloff_map = nodes.new('ShaderNodeMapping')
                falloff_map.location = (-800, y_offset - 100)
                # Perpendicular to band angle
                falloff_map.inputs['Rotation'].default_value = (
                    0, 0, math.radians(angle_deg + 90)
                )

                falloff_mult = nodes.new('ShaderNodeMath')
                falloff_mult.location = (550, y_offset - 50)
                falloff_mult.operation = 'MULTIPLY'

                # Connect falloff
                links.new(tex_coord.outputs['UV'], falloff_map.inputs['Vector'])
                links.new(falloff_map.outputs['Vector'], falloff_gradient.inputs['Vector'])

                # Adjust falloff intensity
                falloff_adjust = nodes.new('ShaderNodeMath')
                falloff_adjust.location = (550, y_offset - 150)
                falloff_adjust.operation = 'MULTIPLY'
                falloff_adjust.inputs[1].default_value = (
                    1.0 - glare_config.falloff_strength + random.uniform(0, 0.2)
                )
                links.new(falloff_gradient.outputs['Fac'], falloff_adjust.inputs[0])

                links.new(ramp.outputs['Color'], falloff_mult.inputs[0])
                links.new(falloff_adjust.outputs['Value'], falloff_mult.inputs[1])

                band_output = falloff_mult.outputs['Value']
            else:
                band_output = ramp.outputs['Color']

            links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])
            links.new(mapping.outputs['Vector'], gradient.inputs['Vector'])
            links.new(gradient.outputs['Fac'], subtract.inputs[0])
            links.new(subtract.outputs['Value'], absolute.inputs[0])
            links.new(absolute.outputs['Value'], divide.inputs[0])
            links.new(divide.outputs['Value'], invert.inputs[1])
            links.new(invert.outputs['Value'], clamp.inputs['Value'])
            links.new(clamp.outputs['Result'], ramp.inputs['Fac'])

            band_outputs.append(band_output)

        # Combine bands
        if len(band_outputs) == 1:
            glare_output = band_outputs[0]
        else:
            prev_output = band_outputs[0]
            for j, band_out in enumerate(band_outputs[1:]):
                max_node = nodes.new('ShaderNodeMath')
                max_node.location = (700, j * 100)
                max_node.operation = 'MAXIMUM'
                links.new(prev_output, max_node.inputs[0])
                links.new(band_out, max_node.inputs[1])
                prev_output = max_node.outputs['Value']
            glare_output = prev_output

        glare_intensity = nodes.new('ShaderNodeMath')
        glare_intensity.location = (850, 0)
        glare_intensity.operation = 'MULTIPLY'
        # Increased significantly - real photos have prominent glare bands
        glare_intensity.inputs[1].default_value = random.uniform(0.20, 0.50)
        links.new(glare_output, glare_intensity.inputs[0])

        imperfection_outputs.append(glare_intensity.outputs['Value'])

    # --- Specular Spots ---
    if glare_config.enabled and glare_config.specular_spots_enabled:
        if random.random() < glare_config.specular_spot_probability:
            num_spots = random.randint(1, 2)
            for k in range(num_spots):
                # Random spot position
                spot_x = random.uniform(0.2, 0.8)
                spot_y = random.uniform(0.2, 0.8)
                spot_size = random.uniform(*glare_config.specular_spot_size_range)
                spot_intensity = random.uniform(*glare_config.specular_spot_intensity_range)

                # Create circular gradient for spot
                spot_map = nodes.new('ShaderNodeMapping')
                spot_map.location = (-800, -400 - k * 200)
                spot_map.inputs['Location'].default_value = (-spot_x, -spot_y, 0)
                spot_map.inputs['Scale'].default_value = (1/spot_size, 1/spot_size, 1)

                spot_grad = nodes.new('ShaderNodeTexGradient')
                spot_grad.location = (-600, -400 - k * 200)
                spot_grad.gradient_type = 'SPHERICAL'

                spot_invert = nodes.new('ShaderNodeMath')
                spot_invert.location = (-400, -400 - k * 200)
                spot_invert.operation = 'SUBTRACT'
                spot_invert.inputs[0].default_value = 1.0

                spot_clamp = nodes.new('ShaderNodeClamp')
                spot_clamp.location = (-200, -400 - k * 200)

                spot_mult = nodes.new('ShaderNodeMath')
                spot_mult.location = (0, -400 - k * 200)
                spot_mult.operation = 'MULTIPLY'
                spot_mult.inputs[1].default_value = spot_intensity

                links.new(tex_coord.outputs['UV'], spot_map.inputs['Vector'])
                links.new(spot_map.outputs['Vector'], spot_grad.inputs['Vector'])
                links.new(spot_grad.outputs['Fac'], spot_invert.inputs[1])
                links.new(spot_invert.outputs['Value'], spot_clamp.inputs['Value'])
                links.new(spot_clamp.outputs['Result'], spot_mult.inputs[0])

                imperfection_outputs.append(spot_mult.outputs['Value'])

    # --- Scratches ---
    if sleeve_config.enabled and sleeve_config.scratches_enabled:
        if random.random() < sleeve_config.scratch_probability:
            num_scratches = random.randint(*sleeve_config.scratch_count_range)
            for s in range(num_scratches):
                scratch_angle = random.uniform(0, 180)
                scratch_pos = (random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3))
                scratch_intensity = random.uniform(*sleeve_config.scratch_intensity_range)

                scratch_map = nodes.new('ShaderNodeMapping')
                scratch_map.location = (-800, -800 - s * 150)
                scratch_map.inputs['Rotation'].default_value = (0, 0, math.radians(scratch_angle))
                scratch_map.inputs['Location'].default_value = (*scratch_pos, 0)
                scratch_map.inputs['Scale'].default_value = (50, 1, 1)  # Thin line

                scratch_wave = nodes.new('ShaderNodeTexWave')
                scratch_wave.location = (-600, -800 - s * 150)
                scratch_wave.wave_type = 'BANDS'
                scratch_wave.bands_direction = 'X'
                scratch_wave.inputs['Scale'].default_value = 1
                scratch_wave.inputs['Distortion'].default_value = 0
                scratch_wave.inputs['Detail'].default_value = 0

                scratch_threshold = nodes.new('ShaderNodeMath')
                scratch_threshold.location = (-400, -800 - s * 150)
                scratch_threshold.operation = 'GREATER_THAN'
                scratch_threshold.inputs[1].default_value = 0.98

                scratch_mult = nodes.new('ShaderNodeMath')
                scratch_mult.location = (-200, -800 - s * 150)
                scratch_mult.operation = 'MULTIPLY'
                scratch_mult.inputs[1].default_value = scratch_intensity

                links.new(tex_coord.outputs['UV'], scratch_map.inputs['Vector'])
                links.new(scratch_map.outputs['Vector'], scratch_wave.inputs['Vector'])
                links.new(scratch_wave.outputs['Fac'], scratch_threshold.inputs[0])
                links.new(scratch_threshold.outputs['Value'], scratch_mult.inputs[0])

                imperfection_outputs.append(scratch_mult.outputs['Value'])

    # --- Dust ---
    if sleeve_config.enabled and sleeve_config.dust_enabled:
        if random.random() < sleeve_config.dust_probability:
            dust_density = random.uniform(*sleeve_config.dust_density_range)

            dust_noise = nodes.new('ShaderNodeTexNoise')
            dust_noise.location = (-600, -1200)
            dust_noise.inputs['Scale'].default_value = 500
            dust_noise.inputs['Detail'].default_value = 10

            dust_threshold = nodes.new('ShaderNodeMath')
            dust_threshold.location = (-400, -1200)
            dust_threshold.operation = 'GREATER_THAN'
            dust_threshold.inputs[1].default_value = 1.0 - dust_density

            dust_mult = nodes.new('ShaderNodeMath')
            dust_mult.location = (-200, -1200)
            dust_mult.operation = 'MULTIPLY'
            dust_mult.inputs[1].default_value = 0.20  # Very visible dust particles

            links.new(tex_coord.outputs['UV'], dust_noise.inputs['Vector'])
            links.new(dust_noise.outputs['Fac'], dust_threshold.inputs[0])
            links.new(dust_threshold.outputs['Value'], dust_mult.inputs[0])

            imperfection_outputs.append(dust_mult.outputs['Value'])

    # --- Smudges ---
    if sleeve_config.enabled and sleeve_config.smudges_enabled:
        if random.random() < sleeve_config.smudge_probability:
            num_smudges = random.randint(*sleeve_config.smudge_count_range)
            for m in range(num_smudges):
                smudge_x = random.uniform(0.2, 0.8)
                smudge_y = random.uniform(0.2, 0.8)
                smudge_size = random.uniform(0.05, 0.15)
                smudge_intensity = random.uniform(*sleeve_config.smudge_intensity_range)

                smudge_map = nodes.new('ShaderNodeMapping')
                smudge_map.location = (-800, -1400 - m * 200)
                smudge_map.inputs['Location'].default_value = (-smudge_x, -smudge_y, 0)
                smudge_map.inputs['Scale'].default_value = (1/smudge_size, 1/smudge_size, 1)

                smudge_grad = nodes.new('ShaderNodeTexGradient')
                smudge_grad.location = (-600, -1400 - m * 200)
                smudge_grad.gradient_type = 'SPHERICAL'

                # Add noise for irregular shape
                smudge_noise = nodes.new('ShaderNodeTexNoise')
                smudge_noise.location = (-600, -1500 - m * 200)
                smudge_noise.inputs['Scale'].default_value = 20
                smudge_noise.inputs['Detail'].default_value = 3

                smudge_combine = nodes.new('ShaderNodeMath')
                smudge_combine.location = (-400, -1400 - m * 200)
                smudge_combine.operation = 'MULTIPLY'

                smudge_invert = nodes.new('ShaderNodeMath')
                smudge_invert.location = (-200, -1400 - m * 200)
                smudge_invert.operation = 'SUBTRACT'
                smudge_invert.inputs[0].default_value = 1.0

                smudge_clamp = nodes.new('ShaderNodeClamp')
                smudge_clamp.location = (0, -1400 - m * 200)

                smudge_mult = nodes.new('ShaderNodeMath')
                smudge_mult.location = (200, -1400 - m * 200)
                smudge_mult.operation = 'MULTIPLY'
                smudge_mult.inputs[1].default_value = smudge_intensity

                links.new(tex_coord.outputs['UV'], smudge_map.inputs['Vector'])
                links.new(smudge_map.outputs['Vector'], smudge_grad.inputs['Vector'])
                links.new(smudge_map.outputs['Vector'], smudge_noise.inputs['Vector'])
                links.new(smudge_grad.outputs['Fac'], smudge_combine.inputs[0])
                links.new(smudge_noise.outputs['Fac'], smudge_combine.inputs[1])
                links.new(smudge_combine.outputs['Value'], smudge_invert.inputs[1])
                links.new(smudge_invert.outputs['Value'], smudge_clamp.inputs['Value'])
                links.new(smudge_clamp.outputs['Result'], smudge_mult.inputs[0])

                imperfection_outputs.append(smudge_mult.outputs['Value'])

    # Combine all imperfection outputs
    if imperfection_outputs:
        combined = imperfection_outputs[0]
        for idx, imp_out in enumerate(imperfection_outputs[1:]):
            add_node = nodes.new('ShaderNodeMath')
            add_node.location = (1000 + idx * 100, -300)
            add_node.operation = 'ADD'
            add_node.use_clamp = True
            links.new(combined, add_node.inputs[0])
            links.new(imp_out, add_node.inputs[1])
            combined = add_node.outputs['Value']

        # Final intensity limiter - allow stronger glare to match real photos
        # Real phone photos have very prominent glare, so we allow up to 60%
        final_clamp = nodes.new('ShaderNodeMath')
        final_clamp.location = (1200, -300)
        final_clamp.operation = 'MINIMUM'
        final_clamp.inputs[1].default_value = 0.60  # Max 60% glossy for visible glare
        links.new(combined, final_clamp.inputs[0])

        links.new(transparent.outputs['BSDF'], final_mix.inputs[1])
        links.new(glossy.outputs['BSDF'], final_mix.inputs[2])
        links.new(final_clamp.outputs['Value'], final_mix.inputs['Fac'])
    else:
        # No imperfections, just basic transparent
        links.new(transparent.outputs['BSDF'], final_mix.inputs[1])
        links.new(glossy.outputs['BSDF'], final_mix.inputs[2])
        final_mix.inputs['Fac'].default_value = 0.05

    links.new(final_mix.outputs['Shader'], output.inputs['Surface'])

    return mat


# =============================================================================
# ENVIRONMENT
# =============================================================================

def setup_environment_reflections(
    config: EnvironmentConfig,
    grid_config: Any,
) -> None:
    """Set up environment for realistic reflections.

    Args:
        config: Environment configuration
        grid_config: Grid configuration for sizing
    """
    if not config.enabled:
        return

    world = bpy.data.worlds.get("World")
    if world is None:
        world = bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    world.use_nodes = True

    nodes = world.node_tree.nodes
    links = world.node_tree.links

    # Get existing background node
    bg_node = nodes.get("Background")
    output_node = nodes.get("World Output")

    if config.hdri_enabled and config.hdri_directory:
        # Load random HDRI
        hdri_dir = Path(config.hdri_directory)
        hdri_files = list(hdri_dir.glob("*.hdr")) + list(hdri_dir.glob("*.exr"))
        if hdri_files:
            hdri_path = random.choice(hdri_files)

            env_tex = nodes.new('ShaderNodeTexEnvironment')
            env_tex.location = (-300, 0)
            env_tex.image = bpy.data.images.load(str(hdri_path))

            links.new(env_tex.outputs['Color'], bg_node.inputs['Color'])
            bg_node.inputs['Strength'].default_value = 0.5
            return

    if config.procedural_enabled:
        # Procedural ceiling/room simulation
        # Create a gradient to simulate overhead light reflection

        tex_coord = nodes.new('ShaderNodeTexCoord')
        tex_coord.location = (-600, 0)

        # Separate Z component (up direction)
        separate = nodes.new('ShaderNodeSeparateXYZ')
        separate.location = (-400, 0)
        links.new(tex_coord.outputs['Generated'], separate.inputs['Vector'])

        # Create gradient for ceiling (brighter above)
        ceiling_ramp = nodes.new('ShaderNodeValToRGB')
        ceiling_ramp.location = (-200, 0)
        ceiling_ramp.color_ramp.elements[0].position = 0.3
        ceiling_ramp.color_ramp.elements[0].color = (0.05, 0.05, 0.05, 1)  # Dark below
        ceiling_ramp.color_ramp.elements[1].position = 0.7
        ceiling_ramp.color_ramp.elements[1].color = (0.3, 0.3, 0.3, 1)  # Lighter above

        links.new(separate.outputs['Z'], ceiling_ramp.inputs['Fac'])

        # Mix with base ambient
        mix = nodes.new('ShaderNodeMixRGB')
        mix.location = (0, 0)
        mix.inputs[1].default_value = (0.1, 0.1, 0.1, 1)  # Base ambient
        mix.inputs['Fac'].default_value = config.ceiling_reflection_strength

        links.new(ceiling_ramp.outputs['Color'], mix.inputs[2])
        links.new(mix.outputs['Color'], bg_node.inputs['Color'])


# =============================================================================
# MOTION BLUR
# =============================================================================

def setup_motion_blur(
    camera: Any,
    config: MotionBlurConfig,
) -> None:
    """Configure motion blur settings.

    Args:
        camera: Blender camera object
        config: Motion blur configuration
    """
    if not config.enabled:
        bpy.context.scene.render.use_motion_blur = False
        return

    scene = bpy.context.scene
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = config.shutter_angle / 360.0

    # Random camera shake
    if random.random() < config.shake_probability:
        shake = random.uniform(*config.shake_amount_range)
        camera.location.x += random.uniform(-shake, shake)
        camera.location.y += random.uniform(-shake, shake)


# =============================================================================
# SHADOWS
# =============================================================================

def create_pocket_shadows(
    grid_config: Any,
    config: ShadowConfig,
) -> List[Any]:
    """Create subtle shadows at pocket openings.

    Real binder pages have slight shadows where the top of each pocket
    creates a lip that casts a shadow on the card below.

    Args:
        grid_config: Grid configuration
        config: Shadow configuration

    Returns:
        List of shadow plane objects
    """
    if not config.enabled or not config.pocket_shadows_enabled:
        return []

    shadows = []

    # Create shadow material
    shadow_mat = bpy.data.materials.new(name="pocket_shadow")
    shadow_mat.use_nodes = True
    shadow_mat.blend_method = 'BLEND'
    nodes = shadow_mat.node_tree.nodes
    links = shadow_mat.node_tree.links

    nodes.clear()

    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (400, 0)

    # Transparent with slight darkening
    principled = nodes.new('ShaderNodeBsdfPrincipled')
    principled.location = (100, 0)
    principled.inputs['Base Color'].default_value = (0, 0, 0, 1)
    principled.inputs['Alpha'].default_value = config.pocket_shadow_intensity

    links.new(principled.outputs['BSDF'], output.inputs['Surface'])

    # Calculate positions
    start_x = -grid_config.page_width / 2 + grid_config.margin + grid_config.card_width / 2
    start_y = grid_config.page_height / 2 - grid_config.margin - grid_config.card_height / 2

    shadow_height = 0.008  # Thin shadow strip

    for row in range(grid_config.rows):
        for col in range(grid_config.cols):
            x = start_x + col * (grid_config.card_width + grid_config.h_spacing)
            # Shadow at top of each pocket
            y = start_y - row * (grid_config.card_height + grid_config.v_spacing)
            y += grid_config.card_height / 2 - shadow_height / 2

            bpy.ops.mesh.primitive_plane_add(
                size=1,
                location=(x, y, 0.0018)  # Just above card, below plastic
            )
            shadow = bpy.context.active_object
            shadow.name = f"pocket_shadow_{row}_{col}"
            shadow.scale = (grid_config.card_width * 0.95, shadow_height, 1)
            shadow.data.materials.append(shadow_mat)
            shadows.append(shadow)

    return shadows


# =============================================================================
# MAIN INTEGRATION
# =============================================================================

def apply_photorealism(
    config: PhotorealismConfig,
    camera: Any,
    grid_config: Any,
    slots: Optional[List[Dict]] = None,
) -> None:
    """Apply all enabled photorealism effects.

    Call this after setting up the basic scene but before rendering.

    Args:
        config: Master photorealism configuration
        camera: Blender camera object
        grid_config: Grid configuration
        slots: Optional list of card slots for DOF focus
    """
    # Depth of field
    setup_depth_of_field(camera, config.dof, grid_config, slots)

    # Compositor effects (lens distortion, CA, noise)
    setup_compositor_effects(config)

    # Environment reflections
    setup_environment_reflections(config.environment, grid_config)

    # Motion blur
    setup_motion_blur(camera, config.motion_blur)

    # Pocket shadows
    create_pocket_shadows(grid_config, config.shadows)


def apply_card_imperfections(
    card_mesh: Any,
    config: PhotorealismConfig,
) -> Dict[str, Any]:
    """Apply imperfections to a single card.

    Call this for each card after creating its mesh.

    Args:
        card_mesh: Blender mesh object for the card
        config: Master photorealism configuration

    Returns:
        Dictionary of applied effects
    """
    results = {}

    # Card bowing
    results["bowed"] = apply_card_bow(card_mesh, config.card_imperfections)

    # Z variance
    results["z_offset"] = apply_card_z_variance(card_mesh, config.card_imperfections)

    return results
