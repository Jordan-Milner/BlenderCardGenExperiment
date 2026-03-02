import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from stack_synth.config import FanConfig, StackSceneConfig, StackGeneratorConfig


def test_fan_config_defaults():
    cfg = FanConfig()
    assert cfg.fan_step_pct_range == (0.12, 0.20)
    assert cfg.cards_per_stack_range == (5, 40)
    assert cfg.micro_rotation_degrees == 2.0
    assert cfg.z_epsilon == 0.0005


def test_fan_config_validation_bad_pct():
    try:
        FanConfig(fan_step_pct_range=(0.5, 0.9))
        assert False, "Should have raised"
    except ValueError:
        pass


def test_stack_scene_config_defaults():
    cfg = StackSceneConfig()
    assert cfg.stacks_per_scene_range == (3, 15)
    assert cfg.sleeve_mode == "mixed"


def test_stack_scene_config_bad_sleeve_mode():
    try:
        StackSceneConfig(sleeve_mode="invalid")
        assert False, "Should have raised"
    except ValueError:
        pass


def test_stack_generator_config_composes():
    cfg = StackGeneratorConfig()
    assert cfg.fan is not None
    assert cfg.scene is not None
    assert cfg.render is not None
