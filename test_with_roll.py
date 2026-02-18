"""Test render with roll to check GT alignment after fix."""
import sys
sys.path.insert(0, '.')

from blender_synth.config import CameraConfig, SlotConfig
from blender_synth.batch import render_page, CardPool
from pathlib import Path

# Create config with roll
cam_config = CameraConfig()
cam_config.max_roll = 5  # ±5° roll
cam_config.max_pitch = 20  
cam_config.max_lateral = 10

slot_config = SlotConfig()
slot_config.empty_probability = 0

card_pool = CardPool(Path("../data/card_images"))

out_path = Path("/home/jmilnz/Projects/Dev/MTGScanner/BlenderCardGenExperiment/test_with_roll")
render_page(
    out_path,
    card_pool,
    camera_config=cam_config,
    slot_config=slot_config,
)
print("Done")
