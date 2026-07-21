#!/usr/bin/env bash
# Convert stack_dataset_v7 -> YOLO dataset, merge real GT, then train strip detector v10.
#
# Changes from v6 training:
#   - Single class (nc=1) — matches real GT format
#   - Geometric OBBs always (no area-ratio fallback)
#   - Reduced augmentation: degrees=15 (was 90), scale=0.15 (was 0.3)
#   - Lower mosaic (0.5 vs 1.0) to preserve strip aspect ratios
#   - Filter out very thin strips (<6px at training resolution)
#
# Run after render_v7.sh completes.

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="/home/jmilnz/Projects/Dev/MTGScanner"

RENDER_DIR="$SCRIPT_DIR/stack_dataset_v7"
YOLO_DIR="$SCRIPT_DIR/yolo_stack_strips_v7"
REAL_GT="$ROOT/stack_identifier/real_gt"

# --- 1. Count renders ---
N_RENDERS=$(python3 -c "from pathlib import Path; d=Path('$RENDER_DIR'); print(len([f for f in d.iterdir() if f.suffix=='.json']))")
echo "=== Renders in $RENDER_DIR: $N_RENDERS ==="
if [ "$N_RENDERS" -lt 100 ]; then
    echo "ERROR: Too few renders ($N_RENDERS). Did render_v7.sh complete?"
    exit 1
fi

# --- 2. Convert to YOLO-OBB (single class) ---
echo ""
echo "=== Converting to YOLO-OBB (val-split 10%, single class) ==="
source "$ROOT/venv/bin/activate"
python3 "$SCRIPT_DIR/convert_stacks_to_yolo.py" \
    --input "$RENDER_DIR" \
    --output "$YOLO_DIR" \
    --val-split 0.10 \
    --seed 42

# --- 3. Merge real GT (if available) ---
if [ -d "$REAL_GT/images" ] && [ -d "$REAL_GT/labels" ]; then
    echo ""
    echo "=== Merging real GT from $REAL_GT ==="
    python3 "$ROOT/stack_identifier/add_real_gt_to_dataset.py" \
        --dataset "$YOLO_DIR" \
        --split train
    N_REAL=$(python3 -c "from pathlib import Path; print(len(list(Path('$REAL_GT/images').glob('*.jpg'))))")
    echo "Added $N_REAL real images to train split"
else
    echo "WARNING: real GT not found at $REAL_GT — skipping merge"
fi

# --- 4. Report dataset size ---
echo ""
N_TRAIN=$(python3 -c "from pathlib import Path; print(len(list((Path('$YOLO_DIR/train/images')).glob('*'))))")
N_VAL=$(python3 -c "from pathlib import Path; print(len(list((Path('$YOLO_DIR/val/images')).glob('*'))))")
echo "=== Dataset ready: $N_TRAIN train, $N_VAL val ==="

# --- 5. Train ---
echo ""
echo "=== Training strip detector v10 ==="
python3 - <<EOF
from ultralytics import YOLO

model = YOLO("yolov8s-obb.pt")
results = model.train(
    data="$YOLO_DIR/dataset.yaml",
    epochs=150,
    imgsz=1024,
    batch=8,
    name="strip_det_v10",
    project="$SCRIPT_DIR/runs/detect",
    device=0,
    workers=4,
    task="obb",
    # Augmentation: gentle rotation + conservative scale
    # degrees=15 (was 90): thin strips lose orientation at high rotation
    # scale=0.15 (was 0.3): avoid shrinking strips below detection threshold
    # mosaic=0.5 (was 1.0): preserve strip aspect ratios in more samples
    degrees=15,
    translate=0.1,
    scale=0.15,
    fliplr=0.5,
    flipud=0.5,
    mosaic=0.5,
    close_mosaic=10,
    # LR
    lr0=0.01,
    lrf=0.01,
    warmup_epochs=3,
    patience=20,
    save_period=10,
    verbose=True,
    deterministic=True,
    seed=0,
)
print(f"\nTraining complete. Best weights: {results.save_dir}/weights/best.pt")
EOF
