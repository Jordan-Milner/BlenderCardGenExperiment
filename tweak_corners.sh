#!/bin/bash
# Usage: ./tweak_corners.sh <corner_xy> <threshold>
# Example: ./tweak_corners.sh 0.42 0.10

CORNER_XY=${1:-0.42}
THRESHOLD=${2:-0.10}

sed -i "s/corner_x.inputs\[1\].default_value = [0-9.]*/corner_x.inputs[1].default_value = $CORNER_XY/" blender_synth/scene.py
sed -i "s/corner_y.inputs\[1\].default_value = [0-9.]*/corner_y.inputs[1].default_value = $CORNER_XY/" blender_synth/scene.py
sed -i "s/corner_threshold.inputs\[1\].default_value = [0-9.]*/corner_threshold.inputs[1].default_value = $THRESHOLD/" blender_synth/scene.py

echo "corner_xy=$CORNER_XY threshold=$THRESHOLD"
rm -rf test_glare && blender --background --python generate.py -- --input ../data/card_images --output ./test_glare --num-renders 1 --resolution 2048 --samples 64 2>&1 | grep -E "(Saved|Error)" && xdg-open test_glare/page_0000.png
