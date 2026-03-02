"""Pytest configuration — adds package roots to sys.path."""
import sys
from pathlib import Path

# Allow `import stack_synth` from tests
_STACK_ROOT = Path(__file__).parent.parent
if str(_STACK_ROOT) not in sys.path:
    sys.path.insert(0, str(_STACK_ROOT))

# Allow `import blender_synth` (two levels up from blenderCardStacks/)
_BLENDER_SYNTH_PARENT = _STACK_ROOT.parent
if str(_BLENDER_SYNTH_PARENT) not in sys.path:
    sys.path.insert(0, str(_BLENDER_SYNTH_PARENT))
