"""Configuration for card stack scene generation."""

from dataclasses import dataclass, field
from typing import Tuple
import sys
from pathlib import Path

# Reuse render/material/camera/post configs from blender_synth
_BLENDER_SYNTH_PARENT = Path(__file__).parent.parent.parent
if str(_BLENDER_SYNTH_PARENT) not in sys.path:
    sys.path.insert(0, str(_BLENDER_SYNTH_PARENT))

from blender_synth.config import (
    RenderConfig, MaterialConfig, CameraConfig,
    PostProcessingConfig, FoilConfig,
)


@dataclass
class FanConfig:
    """Geometry parameters for a single fan stack."""

    # Fraction of card height visible as a strip per card (title/name row)
    fan_step_pct_range: Tuple[float, float] = (0.12, 0.20)

    # Number of cards per stack (randomised per stack)
    cards_per_stack_range: Tuple[int, int] = (5, 40)

    # Per-card random rotation ±degrees around Z axis
    micro_rotation_degrees: float = 2.0

    # Z-offset per card to prevent z-fighting (Blender units)
    z_epsilon: float = 0.0005

    def __post_init__(self):
        lo, hi = self.fan_step_pct_range
        if not (0.05 <= lo <= hi <= 0.40):
            raise ValueError(
                f"fan_step_pct_range must be within [0.05, 0.40], got {self.fan_step_pct_range}"
            )
        lo_c, hi_c = self.cards_per_stack_range
        if lo_c < 2 or hi_c > 60 or lo_c > hi_c:
            raise ValueError(
                f"cards_per_stack_range invalid: {self.cards_per_stack_range}"
            )


@dataclass
class StackSceneConfig:
    """Scene-level parameters for a card stacks render."""

    # Number of stacks to place per scene
    stacks_per_scene_range: Tuple[int, int] = (3, 15)

    # Sleeve mode: "sleeved", "unsleeved", or "mixed" (randomised per stack)
    sleeve_mode: str = "mixed"

    # Stacks placed within this fraction of the frame to prevent edge clipping
    safe_zone_pct: float = 0.80

    # Minimum strip visible fraction to include in ground truth
    min_strip_visible_pct: float = 0.05

    def __post_init__(self):
        if self.sleeve_mode not in ("sleeved", "unsleeved", "mixed"):
            raise ValueError(
                f"sleeve_mode must be sleeved/unsleeved/mixed, got {self.sleeve_mode!r}"
            )
        lo, hi = self.stacks_per_scene_range
        if lo < 1 or hi > 30 or lo > hi:
            raise ValueError(
                f"stacks_per_scene_range invalid: {self.stacks_per_scene_range}"
            )
        if not 0.5 <= self.safe_zone_pct <= 1.0:
            raise ValueError(f"safe_zone_pct must be 0.5-1.0, got {self.safe_zone_pct}")


@dataclass
class StackGeneratorConfig:
    """Top-level config bundling all sub-configs."""
    render: RenderConfig = field(default_factory=RenderConfig)
    camera: CameraConfig = field(default_factory=CameraConfig)
    material: MaterialConfig = field(default_factory=MaterialConfig)
    fan: FanConfig = field(default_factory=FanConfig)
    scene: StackSceneConfig = field(default_factory=StackSceneConfig)
    post: PostProcessingConfig = field(default_factory=PostProcessingConfig)
    foil: FoilConfig = field(default_factory=FoilConfig)
