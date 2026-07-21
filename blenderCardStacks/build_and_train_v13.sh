#!/usr/bin/env bash
# Convert stack_dataset_v10 -> YOLO, merge real GT (26 images), train v13 detectors.
#
# Uses v10 dataset (GT-matched distributions: angles, strip counts, thickness)
# with v8's proven augmentation settings (degrees=90, scale=0.3).
# Trains yolov8m-obb only (medium model consistently beats small by ~3pp).
#
# Run after render_v10.sh completes.

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="/home/jmilnz/Projects/Dev/MTGScanner"

RENDER_DIR="$SCRIPT_DIR/stack_dataset_v10"
YOLO_DIR="$SCRIPT_DIR/yolo_stack_strips_v10"
REAL_GT="$ROOT/stack_identifier/real_gt"

# --- 1. Count renders ---
N_RENDERS=$(python3 -c "from pathlib import Path; d=Path('$RENDER_DIR'); print(len([f for f in d.iterdir() if f.suffix=='.json' and f.stem.startswith('stack_')]))")
echo "=== Renders in $RENDER_DIR: $N_RENDERS ==="
if [ "$N_RENDERS" -lt 100 ]; then
    echo "ERROR: Too few renders ($N_RENDERS). Did render_v10.sh complete?"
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

# --- 3. Merge real GT (26 images, 1254 strips) ---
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
N_TRAIN=$(find "$YOLO_DIR/images/train" -type f 2>/dev/null | wc -l)
N_VAL=$(find "$YOLO_DIR/images/val" -type f 2>/dev/null | wc -l)
echo "=== Dataset ready: $N_TRAIN train, $N_VAL val ==="

# --- 5. Train yolov8m-obb (v13m) ---
echo ""
echo "=== Training strip detector v13m (yolov8m-obb) ==="
python3 - <<EOF
from ultralytics import YOLO

model = YOLO("yolov8m-obb.pt")
results = model.train(
    data="$YOLO_DIR/dataset.yaml",
    epochs=150,
    imgsz=1024,
    batch=4,
    name="strip_det_v13m",
    project="$SCRIPT_DIR/runs/detect",
    device=0,
    workers=4,
    task="obb",
    # v8's proven augmentation settings
    degrees=90,
    translate=0.1,
    scale=0.3,
    fliplr=0.5,
    flipud=0.5,
    mosaic=1.0,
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
print(f"\nv13m training complete. Best weights: {results.save_dir}/weights/best.pt")
EOF

# --- 6. Benchmark all models ---
echo ""
echo "=== Benchmarking against real GT ==="
python3 - <<EOF
from ultralytics import YOLO
from pathlib import Path

yaml_path = Path("/tmp/real_gt_eval.yaml")
yaml_path.write_text(f"""path: {Path("$REAL_GT").resolve()}
train: images
val: images
task: obb
nc: 1
names:
  0: card_strip
""")

models = {
    "v8": "$SCRIPT_DIR/runs/detect/strip_det_v8/weights/best.pt",
    "v11": "$SCRIPT_DIR/runs/detect/strip_det_v11/weights/best.pt",
    "v11m": "$SCRIPT_DIR/runs/detect/strip_det_v11m/weights/best.pt",
    "v12s": "$SCRIPT_DIR/runs/detect/strip_det_v12s/weights/best.pt",
    "v12m": "$SCRIPT_DIR/runs/detect/strip_det_v12m/weights/best.pt",
    "v13m": "$SCRIPT_DIR/runs/detect/strip_det_v13m/weights/best.pt",
}

for name, path in models.items():
    if not Path(path).exists():
        print(f"{name}: weights not found")
        continue
    m = YOLO(path)
    r = m.val(data=str(yaml_path), imgsz=1024, batch=1, verbose=False)
    d = r.results_dict
    print(f"{name}: P={d['metrics/precision(B)']:.3f} R={d['metrics/recall(B)']:.3f} "
          f"mAP50={d['metrics/mAP50(B)']:.3f} mAP50-95={d['metrics/mAP50-95(B)']:.3f}")
EOF
