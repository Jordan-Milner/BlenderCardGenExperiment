# Blender Synthetic MTG Binder Page Generator
"""Generate synthetic MTG binder page images for training detection models."""

__version__ = "1.2.0"

from .config import (
    GridConfig,
    LightingPreset,
    RenderConfig,
    MaterialConfig,
    CameraConfig,
    SlotConfig,
    PostProcessingConfig,
    FoilConfig,
    PageWarpConfig,
    GRID_2X2, GRID_2X3, GRID_2X4, GRID_3X3, GRID_3X4, GRID_3X5,
    GRID_4X4, GRID_4X5, GRID_5X5, GRID_6X6,
    LIGHTING_PRESETS,
    BACKGROUND_TEXTURES,
)

from .photorealism import (
    PhotorealismConfig,
    DepthOfFieldConfig,
    LensDistortionConfig,
    ChromaticAberrationConfig,
    CardImperfectionsConfig,
    SleeveImperfectionsConfig,
    GlareConfig,
    EnvironmentConfig,
    MotionBlurConfig,
    SensorNoiseConfig,
    SubsurfaceScatteringConfig,
    ShadowConfig,
    apply_photorealism,
    apply_card_imperfections,
)

from .foil import (
    create_foil_card_material,
    should_be_foil,
)

from .postprocessing import (
    apply_color_grading,
    scale_ground_truth,
    process_rendered_image,
)

__all__ = [
    # Config
    "GridConfig",
    "LightingPreset",
    "RenderConfig",
    "MaterialConfig",
    "CameraConfig",
    "SlotConfig",
    "PostProcessingConfig",
    "FoilConfig",
    "PageWarpConfig",
    # Grid presets
    "GRID_2X2", "GRID_2X3", "GRID_2X4", "GRID_3X3", "GRID_3X4", "GRID_3X5",
    "GRID_4X4", "GRID_4X5", "GRID_5X5", "GRID_6X6",
    # Other presets
    "LIGHTING_PRESETS",
    "BACKGROUND_TEXTURES",
    # Photorealism
    "PhotorealismConfig",
    "DepthOfFieldConfig",
    "LensDistortionConfig",
    "ChromaticAberrationConfig",
    "CardImperfectionsConfig",
    "SleeveImperfectionsConfig",
    "GlareConfig",
    "EnvironmentConfig",
    "MotionBlurConfig",
    "SensorNoiseConfig",
    "SubsurfaceScatteringConfig",
    "ShadowConfig",
    "apply_photorealism",
    "apply_card_imperfections",
    # Foil
    "create_foil_card_material",
    "should_be_foil",
    # Post-processing
    "apply_color_grading",
    "scale_ground_truth",
    "process_rendered_image",
]
