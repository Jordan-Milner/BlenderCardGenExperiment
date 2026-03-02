import pytest

from stack_synth.config import FanConfig, StackSceneConfig, StackGeneratorConfig


def test_fan_config_defaults():
    cfg = FanConfig()
    assert cfg.fan_step_pct_range == (0.12, 0.20)
    assert cfg.cards_per_stack_range == (5, 40)
    assert cfg.micro_rotation_degrees == 2.0
    assert cfg.z_epsilon == 0.0005


def test_fan_config_validation_bad_pct():
    with pytest.raises(ValueError, match="fan_step_pct_range"):
        FanConfig(fan_step_pct_range=(0.5, 0.9))


def test_stack_scene_config_defaults():
    cfg = StackSceneConfig()
    assert cfg.stacks_per_scene_range == (3, 15)
    assert cfg.sleeve_mode == "mixed"


def test_stack_scene_config_bad_sleeve_mode():
    with pytest.raises(ValueError, match="sleeve_mode"):
        StackSceneConfig(sleeve_mode="invalid")


def test_stack_generator_config_composes():
    cfg = StackGeneratorConfig()
    assert cfg.fan is not None
    assert cfg.scene is not None
    assert cfg.render is not None


def test_fan_config_inverted_range():
    with pytest.raises(ValueError, match="low must be <= high"):
        FanConfig(fan_step_pct_range=(0.20, 0.12))


def test_fan_config_inverted_cards_range():
    with pytest.raises(ValueError, match="low must be <= high"):
        FanConfig(cards_per_stack_range=(40, 5))


def test_stack_scene_config_inverted_range():
    with pytest.raises(ValueError, match="low must be <= high"):
        StackSceneConfig(stacks_per_scene_range=(15, 3))


def test_stack_scene_config_bad_safe_zone():
    with pytest.raises(ValueError, match="safe_zone_pct"):
        StackSceneConfig(safe_zone_pct=0.3)


def test_fan_config_bad_z_epsilon():
    with pytest.raises(ValueError, match="z_epsilon"):
        FanConfig(z_epsilon=0.0)


def test_stack_scene_config_bad_min_strip():
    with pytest.raises(ValueError, match="min_strip_visible_pct"):
        StackSceneConfig(min_strip_visible_pct=1.5)
