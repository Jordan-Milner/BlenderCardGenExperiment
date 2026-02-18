"""Configuration constants for the synthetic data generator."""

from dataclasses import dataclass, field
from typing import List, Tuple
import math


@dataclass
class GridConfig:
    """Configuration for binder page grid layouts.

    Physical dimensions are in Blender units, where 1 unit ≈ 10cm.
    Standard MTG card: 63mm x 88mm = 0.63 x 0.88 Blender units.
    """
    rows: int
    cols: int

    # Physical dimensions (in Blender units, 1 unit ≈ 10cm)
    # Standard MTG card: 63mm x 88mm
    card_width: float = 0.63  # 6.3cm
    card_height: float = 0.88  # 8.8cm

    # Pocket spacing (gaps between cards)
    h_spacing: float = 0.05  # 5mm horizontal gap
    v_spacing: float = 0.05  # 5mm vertical gap

    # Page margins
    margin: float = 0.15  # 1.5cm margin around cards

    def __post_init__(self):
        """Validate configuration parameters."""
        if not 1 <= self.rows <= 10:
            raise ValueError(f"rows must be 1-10, got {self.rows}")
        if not 1 <= self.cols <= 10:
            raise ValueError(f"cols must be 1-10, got {self.cols}")
        if self.card_width <= 0:
            raise ValueError(f"card_width must be positive, got {self.card_width}")
        if self.card_height <= 0:
            raise ValueError(f"card_height must be positive, got {self.card_height}")
        if self.h_spacing < 0:
            raise ValueError(f"h_spacing must be non-negative, got {self.h_spacing}")
        if self.v_spacing < 0:
            raise ValueError(f"v_spacing must be non-negative, got {self.v_spacing}")
        if self.margin < 0:
            raise ValueError(f"margin must be non-negative, got {self.margin}")

    @property
    def page_width(self) -> float:
        """Total page width including margins."""
        return (self.cols * self.card_width +
                (self.cols - 1) * self.h_spacing +
                2 * self.margin)

    @property
    def page_height(self) -> float:
        """Total page height including margins."""
        return (self.rows * self.card_height +
                (self.rows - 1) * self.v_spacing +
                2 * self.margin)


# Standard grid configurations
GRID_2X2 = GridConfig(rows=2, cols=2)
GRID_2X3 = GridConfig(rows=3, cols=2)
GRID_2X4 = GridConfig(rows=4, cols=2)
GRID_3X3 = GridConfig(rows=3, cols=3)
GRID_3X4 = GridConfig(rows=4, cols=3)
GRID_3X5 = GridConfig(rows=5, cols=3)
GRID_4X4 = GridConfig(rows=4, cols=4)
GRID_4X5 = GridConfig(rows=5, cols=4)
GRID_5X5 = GridConfig(rows=5, cols=5)
GRID_6X6 = GridConfig(rows=6, cols=6)


@dataclass
class LightingPreset:
    """Lighting configuration preset."""
    name: str
    # Main light
    main_energy: float  # Watts
    main_angle: Tuple[float, float]  # (x_rot, y_rot) in degrees
    main_color: Tuple[float, float, float]  # RGB 0-1
    # Fill light (optional)
    fill_energy: float = 0.0
    fill_angle: Tuple[float, float] = (0, 0)
    fill_color: Tuple[float, float, float] = (1.0, 1.0, 1.0)
    # Ambient/environment
    ambient_strength: float = 0.1
    # Randomization ranges (±)
    position_variance: float = 0.3  # Random offset in Blender units
    energy_variance: float = 0.1  # Percentage variance


LIGHTING_PRESETS = {
    "overhead": LightingPreset(
        name="overhead",
        main_energy=600,
        main_angle=(-5, 0),  # Nearly straight down
        main_color=(1.0, 1.0, 1.0),
        fill_energy=80,
        fill_angle=(30, 45),
        fill_color=(0.95, 0.95, 1.0),
        ambient_strength=0.08,
        energy_variance=0.2,  # More variation
    ),
    "angled": LightingPreset(
        name="angled",
        main_energy=700,
        main_angle=(-35, 25),  # More dramatic angle
        main_color=(1.0, 0.98, 0.95),
        fill_energy=100,
        fill_angle=(20, -30),
        fill_color=(0.9, 0.92, 1.0),
        ambient_strength=0.06,
        energy_variance=0.2,
    ),
    "warm": LightingPreset(
        name="warm",
        main_energy=550,
        main_angle=(-20, 10),
        main_color=(1.0, 0.85, 0.7),  # Warmer/more orange
        fill_energy=60,
        fill_angle=(15, -20),
        fill_color=(1.0, 0.92, 0.85),
        ambient_strength=0.08,
        energy_variance=0.15,
    ),
    "cool": LightingPreset(
        name="cool",
        main_energy=650,
        main_angle=(-15, -15),
        main_color=(0.85, 0.92, 1.0),  # Cooler/more blue
        fill_energy=100,
        fill_angle=(25, 25),
        fill_color=(0.8, 0.88, 1.0),
        ambient_strength=0.1,
        energy_variance=0.15,
    ),
    "harsh": LightingPreset(
        name="harsh",
        main_energy=900,  # Very bright main light
        main_angle=(-40, 35),  # Strong angle creates shadows
        main_color=(1.0, 0.98, 0.95),
        fill_energy=50,  # Weak fill = more contrast
        fill_angle=(10, -40),
        fill_color=(0.9, 0.9, 1.0),
        ambient_strength=0.03,  # Low ambient = harder shadows
        energy_variance=0.25,
    ),
    "window": LightingPreset(
        name="window",
        main_energy=800,
        main_angle=(-50, 40),  # Side lighting like window
        main_color=(1.0, 0.95, 0.9),  # Slightly warm daylight
        fill_energy=150,  # Bounce light from room
        fill_angle=(15, -25),
        fill_color=(0.95, 0.95, 1.0),
        ambient_strength=0.12,
        energy_variance=0.2,
    ),
    "mixed": LightingPreset(
        name="mixed",
        main_energy=500,
        main_angle=(-25, 30),
        main_color=(1.0, 0.88, 0.78),  # Warm main
        fill_energy=250,
        fill_angle=(10, -40),
        fill_color=(0.8, 0.88, 1.0),  # Cool fill
        ambient_strength=0.05,
        energy_variance=0.2,
    ),
}


@dataclass
class RenderConfig:
    """Render settings optimized for speed."""
    resolution_x: int = 2048
    resolution_y: int = 2048
    samples: int = 64  # Low for speed, noise is acceptable
    use_denoiser: bool = True
    device: str = "GPU"  # CUDA
    tile_size: int = 256  # Optimal for RTX cards

    def __post_init__(self):
        """Validate configuration parameters."""
        if self.resolution_x <= 0:
            raise ValueError(f"resolution_x must be positive, got {self.resolution_x}")
        if self.resolution_y <= 0:
            raise ValueError(f"resolution_y must be positive, got {self.resolution_y}")
        if self.samples <= 0:
            raise ValueError(f"samples must be positive, got {self.samples}")
        if self.tile_size <= 0:
            raise ValueError(f"tile_size must be positive, got {self.tile_size}")
        if self.device not in ("GPU", "CPU"):
            raise ValueError(f"device must be 'GPU' or 'CPU', got {self.device}")


@dataclass
class MaterialConfig:
    """Material properties for cards and sleeves."""
    # Plastic sleeve properties
    sleeve_ior: float = 1.45  # Index of refraction for plastic
    sleeve_roughness: float = 0.15  # Slight glossiness
    sleeve_thickness: float = 0.001  # 0.1mm
    sleeve_transmission: float = 0.95  # Mostly transparent

    # Card properties
    card_roughness: float = 0.4  # Matte finish
    card_specular: float = 0.3

    def __post_init__(self):
        """Validate configuration parameters."""
        # IOR validation: realistic range for materials (1.0 = vacuum, ~2.5 = diamond)
        if not 1.0 <= self.sleeve_ior <= 2.5:
            raise ValueError(f"sleeve_ior must be 1.0-2.5, got {self.sleeve_ior}")
        if not 0.0 <= self.sleeve_roughness <= 1.0:
            raise ValueError(f"sleeve_roughness must be 0.0-1.0, got {self.sleeve_roughness}")
        if self.sleeve_thickness <= 0:
            raise ValueError(f"sleeve_thickness must be positive, got {self.sleeve_thickness}")
        if not 0.0 <= self.sleeve_transmission <= 1.0:
            raise ValueError(f"sleeve_transmission must be 0.0-1.0, got {self.sleeve_transmission}")
        if not 0.0 <= self.card_roughness <= 1.0:
            raise ValueError(f"card_roughness must be 0.0-1.0, got {self.card_roughness}")
        if not 0.0 <= self.card_specular <= 1.0:
            raise ValueError(f"card_specular must be 0.0-1.0, got {self.card_specular}")


@dataclass
class CameraConfig:
    """Camera configuration."""
    # Distance from binder page (auto-calculated based on grid)
    fov: float = 40  # Field of view in degrees
    distance_margin: float = 1.5  # Tight framing - page fills most of frame
    distance_variance: float = 0.10  # ±10% distance variation

    # Pitch variation (camera tilting forward/back - looking down at angle)
    max_pitch: float = 45  # ±45 degrees pitch for dramatic angle variety

    # Lateral angle (left/right tilt)
    max_lateral: float = 8  # ±8 degrees lateral (reduced for tight framing)

    # Roll angle (rotation around viewing axis, makes image appear rotated)
    max_roll: float = 5  # ±5 degrees roll

    def __post_init__(self):
        """Validate configuration parameters."""
        if not 1.0 <= self.fov <= 180.0:
            raise ValueError(f"fov must be 1-180 degrees, got {self.fov}")
        if self.distance_margin <= 0:
            raise ValueError(f"distance_margin must be positive, got {self.distance_margin}")
        if not 0.0 <= self.distance_variance <= 1.0:
            raise ValueError(f"distance_variance must be 0.0-1.0, got {self.distance_variance}")
        if self.max_pitch < 0:
            raise ValueError(f"max_pitch must be non-negative, got {self.max_pitch}")
        if self.max_lateral < 0:
            raise ValueError(f"max_lateral must be non-negative, got {self.max_lateral}")
        if self.max_roll < 0:
            raise ValueError(f"max_roll must be non-negative, got {self.max_roll}")


@dataclass
class SlotConfig:
    """Configuration for individual card slots."""
    # Misalignment ranges (small shifts within pocket, never upside-down)
    max_rotation: float = 3.0  # ±3 degrees
    max_x_offset: float = 0.01  # ±1mm position offset
    max_y_offset: float = 0.015  # ±1.5mm (cards can slide down more)

    # Empty slot probability
    empty_probability: float = 0.10  # 10% empty

    # Card back (face-down) probability
    card_back_probability: float = 0.05  # 5% face-down

    # Edge cards (partially visible, to be ignored by detection)
    edge_cards_probability: float = 0.3  # 30% chance to add edge cards
    max_edge_cards: int = 4  # Max number of edge cards to add

    def __post_init__(self):
        """Validate configuration parameters."""
        if self.max_rotation < 0:
            raise ValueError(f"max_rotation must be non-negative, got {self.max_rotation}")
        if self.max_x_offset < 0:
            raise ValueError(f"max_x_offset must be non-negative, got {self.max_x_offset}")
        if self.max_y_offset < 0:
            raise ValueError(f"max_y_offset must be non-negative, got {self.max_y_offset}")
        if not 0.0 <= self.empty_probability <= 1.0:
            raise ValueError(f"empty_probability must be 0.0-1.0, got {self.empty_probability}")
        if not 0.0 <= self.card_back_probability <= 1.0:
            raise ValueError(f"card_back_probability must be 0.0-1.0, got {self.card_back_probability}")
        if not 0.0 <= self.edge_cards_probability <= 1.0:
            raise ValueError(f"edge_cards_probability must be 0.0-1.0, got {self.edge_cards_probability}")
        if self.max_edge_cards < 0:
            raise ValueError(f"max_edge_cards must be non-negative, got {self.max_edge_cards}")


BACKGROUND_TEXTURES = [
    "wood",
    "playmat",
    "neutral",
]


@dataclass
class PostProcessingConfig:
    """Post-render image processing configuration.

    Controls JPEG conversion, resolution variants, and color grading.
    Processing is done with Pillow after Blender renders PNG.
    """
    # JPEG conversion (matches real phone photo format)
    jpeg_enabled: bool = True
    jpeg_quality_range: Tuple[int, int] = (70, 92)  # Slightly lower quality range
    keep_png: bool = False  # Delete PNG after JPEG conversion (saves disk space)

    # Resolution variants (e.g., [1024, 1536] creates downscaled copies)
    resolution_variants: List[int] = field(default_factory=list)

    # Color grading - more aggressive, biased warm to match phone photos
    color_grading_enabled: bool = True
    temperature_shift_range: Tuple[float, float] = (-0.05, 0.15)  # Biased warm
    saturation_range: Tuple[float, float] = (0.88, 1.12)  # More variation
    brightness_range: Tuple[float, float] = (-0.05, 0.05)  # More variation
    contrast_range: Tuple[float, float] = (0.90, 1.10)  # More variation

    def __post_init__(self):
        """Validate configuration parameters."""
        if self.jpeg_quality_range[0] < 1 or self.jpeg_quality_range[1] > 100:
            raise ValueError(f"jpeg_quality_range must be 1-100, got {self.jpeg_quality_range}")
        if self.jpeg_quality_range[0] > self.jpeg_quality_range[1]:
            raise ValueError("jpeg_quality_range min must be <= max")


@dataclass
class FoilConfig:
    """Foil/holographic card material configuration.

    Foil cards have distinctive metallic/iridescent properties that
    create strong reflections and rainbow color shifts at certain angles.
    """
    enabled: bool = True
    probability: float = 0.08  # 8% of cards are foils

    # Material properties
    roughness_range: Tuple[float, float] = (0.08, 0.18)  # Low roughness = shiny
    specular_range: Tuple[float, float] = (0.6, 0.9)  # High specular reflection

    # Anisotropic reflections (stretched highlights)
    anisotropic_enabled: bool = True
    anisotropic_range: Tuple[float, float] = (0.3, 0.7)

    # Rainbow/holo effect strength
    hue_shift_enabled: bool = True
    hue_shift_strength: float = 0.15  # How much color varies across the card

    def __post_init__(self):
        """Validate configuration parameters."""
        if not 0.0 <= self.probability <= 1.0:
            raise ValueError(f"probability must be 0.0-1.0, got {self.probability}")
        if self.roughness_range[0] > self.roughness_range[1]:
            raise ValueError("roughness_range min must be <= max")
        if self.specular_range[0] > self.specular_range[1]:
            raise ValueError("specular_range min must be <= max")


@dataclass
class PageWarpConfig:
    """Page warping/bending configuration.

    Simulates physical page deformation - binder pages are rarely
    perfectly flat when photographed.
    """
    enabled: bool = True
    probability: float = 0.4  # 40% of pages have some warping

    # Edge curl - cards at edges of page raised slightly
    edge_curl_range: Tuple[float, float] = (0.002, 0.008)  # Blender units

    # Center bow - parabolic Z offset (positive = convex, negative = concave)
    center_bow_range: Tuple[float, float] = (-0.005, 0.005)  # Blender units

    def __post_init__(self):
        """Validate configuration parameters."""
        if not 0.0 <= self.probability <= 1.0:
            raise ValueError(f"probability must be 0.0-1.0, got {self.probability}")


@dataclass
class ClutterConfig:
    """Scene clutter configuration for environmental realism.

    Real photos of binder pages often have other objects partially visible:
    stray cards on the desk, fingers holding the page, dice, tokens, etc.
    """
    enabled: bool = True

    # Stray cards on desk (most common clutter)
    stray_cards_enabled: bool = True
    stray_cards_probability: float = 0.6  # 60% of renders have stray cards
    stray_cards_count_range: Tuple[int, int] = (1, 4)

    # Dice (D20, D6, etc.)
    dice_enabled: bool = True
    dice_probability: float = 0.25
    dice_count_range: Tuple[int, int] = (1, 3)

    # Finger/hand at edge (holding page open)
    fingers_enabled: bool = True
    fingers_probability: float = 0.3

    # Small objects (tokens, counters, pen tips)
    small_objects_enabled: bool = True
    small_objects_probability: float = 0.4
    small_objects_count_range: Tuple[int, int] = (1, 5)

    def __post_init__(self):
        """Validate configuration parameters."""
        if not 0.0 <= self.stray_cards_probability <= 1.0:
            raise ValueError(f"stray_cards_probability must be 0.0-1.0")
        if not 0.0 <= self.dice_probability <= 1.0:
            raise ValueError(f"dice_probability must be 0.0-1.0")
        if not 0.0 <= self.fingers_probability <= 1.0:
            raise ValueError(f"fingers_probability must be 0.0-1.0")
        if not 0.0 <= self.small_objects_probability <= 1.0:
            raise ValueError(f"small_objects_probability must be 0.0-1.0")
