#!/usr/bin/env python3
"""Convert Blender synthetic data JSON annotations to YOLO format.

Usage:
    python convert_to_yolo.py --input ./synthetic_10k --output ../data/training/synthetic_10k

This creates a YOLO-format dataset with:
    output/
        dataset.yaml
        images/
            train/
            val/
        labels/
            train/
            val/
"""

import argparse
import json
import random
import shutil
from pathlib import Path


def convert_bbox_to_yolo(bbox: list, img_width: int, img_height: int) -> tuple:
    """Convert [x, y, w, h] bbox to YOLO format [cx, cy, w, h] normalized.

    Args:
        bbox: [x, y, width, height] in pixels
        img_width: Image width in pixels
        img_height: Image height in pixels

    Returns:
        (center_x, center_y, width, height) normalized to 0-1
    """
    x, y, w, h = bbox
    center_x = (x + w / 2) / img_width
    center_y = (y + h / 2) / img_height
    norm_w = w / img_width
    norm_h = h / img_height
    return center_x, center_y, norm_w, norm_h


def process_annotation(json_path: Path, img_width: int, img_height: int,
                       obb: bool = False) -> list:
    """Process a single annotation file and return YOLO format lines.

    Args:
        json_path: Path to the JSON annotation file
        img_width: Image width
        img_height: Image height
        obb: If True, output OBB format (class x1 y1 x2 y2 x3 y3 x4 y4)

    Returns:
        List of YOLO format strings
    """
    with open(json_path) as f:
        data = json.load(f)

    lines = []
    for slot in data.get("slots", []):
        # Skip empty slots
        if slot.get("empty", False):
            continue

        class_id = 1 if slot.get("face_down", False) else 0

        if obb:
            corners = slot.get("corners")
            if not corners or len(corners) != 4:
                continue
            # Normalize corners to 0-1
            norm = [(x / img_width, y / img_height) for x, y in corners]
            # Validate all corners in bounds
            if not all(0 <= x <= 1 and 0 <= y <= 1 for x, y in norm):
                print(f"Warning: Corner out of bounds in {json_path}")
                continue
            coords = " ".join(f"{x:.6f} {y:.6f}" for x, y in norm)
            lines.append(f"{class_id} {coords}")
        else:
            bbox = slot.get("bbox")
            if not bbox:
                continue
            cx, cy, w, h = convert_bbox_to_yolo(bbox, img_width, img_height)
            if not (0 <= cx <= 1 and 0 <= cy <= 1 and 0 < w <= 1 and 0 < h <= 1):
                print(f"Warning: Invalid bbox in {json_path}: {bbox}")
                continue
            lines.append(f"{class_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")

    # Also process edge cards if present (they're valid detections too)
    for edge_card in data.get("edge_cards", []):
        if obb:
            corners = edge_card.get("corners")
            if not corners or len(corners) != 4:
                continue
            norm = [(x / img_width, y / img_height) for x, y in corners]
            if all(0 <= x <= 1 and 0 <= y <= 1 for x, y in norm):
                coords = " ".join(f"{x:.6f} {y:.6f}" for x, y in norm)
                lines.append(f"0 {coords}")
        else:
            bbox = edge_card.get("bbox")
            if not bbox:
                continue
            cx, cy, w, h = convert_bbox_to_yolo(bbox, img_width, img_height)
            if 0 <= cx <= 1 and 0 <= cy <= 1 and 0 < w <= 1 and 0 < h <= 1:
                lines.append(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")

    return lines


def convert_dataset(
    input_dir: Path,
    output_dir: Path,
    val_split: float = 0.1,
    img_width: int = 2048,
    img_height: int = 2048,
    seed: int = 42,
    obb: bool = False,
):
    """Convert entire synthetic dataset to YOLO format.

    Args:
        input_dir: Directory containing page_XXXX.png and page_XXXX.json files
        output_dir: Output directory for YOLO dataset
        val_split: Fraction of data for validation (default 10%)
        img_width: Image width (default 2048)
        img_height: Image height (default 2048)
        seed: Random seed for reproducible splits
    """
    random.seed(seed)

    # Find all JSON files
    json_files = sorted(input_dir.glob("page_*.json"))
    if not json_files:
        print(f"Error: No page_*.json files found in {input_dir}")
        return

    print(f"Found {len(json_files)} annotation files")

    # Shuffle and split
    random.shuffle(json_files)
    val_count = int(len(json_files) * val_split)
    val_files = json_files[:val_count]
    train_files = json_files[val_count:]

    print(f"Split: {len(train_files)} train, {len(val_files)} val")

    # Create output directories
    for split in ["train", "val"]:
        (output_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (output_dir / "labels" / split).mkdir(parents=True, exist_ok=True)

    # Process files
    stats = {
        "train": 0, "val": 0, "cards_train": 0, "cards_val": 0,
        "backs_train": 0, "backs_val": 0, "skipped": 0,
    }

    for split, files in [("train", train_files), ("val", val_files)]:
        for json_path in files:
            # Find corresponding image
            img_path = json_path.with_suffix(".png")
            if not img_path.exists():
                img_path = json_path.with_suffix(".jpg")
            if not img_path.exists():
                print(f"Warning: No image for {json_path}")
                stats["skipped"] += 1
                continue

            # Convert annotations
            yolo_lines = process_annotation(json_path, img_width, img_height, obb=obb)
            if not yolo_lines:
                # Skip images with no valid cards
                stats["skipped"] += 1
                continue

            # Copy image
            dest_img = output_dir / "images" / split / img_path.name
            shutil.copy2(img_path, dest_img)

            # Write label file
            label_name = img_path.stem + ".txt"
            dest_label = output_dir / "labels" / split / label_name
            with open(dest_label, "w") as f:
                f.write("\n".join(yolo_lines))

            stats[split] += 1
            stats[f"cards_{split}"] += len(yolo_lines)
            stats[f"backs_{split}"] += sum(1 for l in yolo_lines if l.startswith("1 "))

    # Write dataset.yaml
    task_line = "\ntask: obb" if obb else ""
    yaml_content = f"""# YOLOv8/v11 dataset configuration
# Synthetic data generated with Blender
# Total: {stats['train']} train, {stats['val']} val

path: {output_dir.resolve()}
train: images/train
val: images/val

# Classes
names:
  0: card_front
  1: card_back
{task_line}
"""

    with open(output_dir / "dataset.yaml", "w") as f:
        f.write(yaml_content)

    print(f"\nConversion complete!")
    print(f"  Train: {stats['train']} images, {stats['cards_train']} cards ({stats['backs_train']} backs)")
    print(f"  Val:   {stats['val']} images, {stats['cards_val']} cards ({stats['backs_val']} backs)")
    print(f"  Skipped: {stats['skipped']}")
    print(f"\nDataset saved to: {output_dir}")
    print(f"Config: {output_dir / 'dataset.yaml'}")


def main():
    parser = argparse.ArgumentParser(description="Convert Blender synthetic data to YOLO format")
    parser.add_argument("--input", "-i", type=Path, required=True, help="Input directory with synthetic data")
    parser.add_argument("--output", "-o", type=Path, required=True, help="Output directory for YOLO dataset")
    parser.add_argument("--val-split", type=float, default=0.1, help="Validation split fraction (default: 0.1)")
    parser.add_argument("--width", type=int, default=2048, help="Image width (default: 2048)")
    parser.add_argument("--height", type=int, default=2048, help="Image height (default: 2048)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--obb", action="store_true", help="Output OBB format (4 corners) instead of AABB")

    args = parser.parse_args()

    if not args.input.exists():
        print(f"Error: Input directory does not exist: {args.input}")
        return

    convert_dataset(
        input_dir=args.input,
        output_dir=args.output,
        val_split=args.val_split,
        img_width=args.width,
        img_height=args.height,
        seed=args.seed,
        obb=args.obb,
    )


if __name__ == "__main__":
    main()
