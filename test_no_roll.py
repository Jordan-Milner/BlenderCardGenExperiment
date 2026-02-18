"""Test render with 0 roll to check GT alignment."""
import sys
sys.path.insert(0, '.')

from blender_synth.config import CameraConfig, SlotConfig
from blender_synth.batch import render_page, CardPool
from pathlib import Path

# Create config with 0 roll
cam_config = CameraConfig()
cam_config.max_roll = 0  # No roll
cam_config.max_pitch = 5  # Minimal pitch  
cam_config.max_lateral = 5  # Minimal lateral

slot_config = SlotConfig()
slot_config.empty_probability = 0  # All slots filled

card_pool = CardPool(Path("../data/card_images"))

out_path = Path("/home/jmilnz/Projects/Dev/MTGScanner/BlenderCardGenExperiment/test_no_roll")
render_page(
    out_path,
    card_pool,
    camera_config=cam_config,
    slot_config=slot_config,
)
print("Done - saved test_no_roll.png and test_no_roll.json")
