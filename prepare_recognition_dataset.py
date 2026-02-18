#!/usr/bin/env python3
"""Prepare recognition training dataset from synthetic Blender renders.

This script creates a dataset that bridges the domain gap between clean Scryfall
reference images and real phone photos by using synthetic renders that simulate
realistic photography conditions (glare, sleeves, lighting, perspective).

The output dataset is formatted for train_mobile_embedding.py:
    output/
        train/
            {scryfall_id}.jpg  # Images (synthetic crops + clean references)
        val/
            {scryfall_id}.jpg
        train_metadata.json
        val_metadata.json
        train_name_groups.json
        val_name_groups.json

Usage:
    python prepare_recognition_dataset.py \
        --synthetic ./synthetic_10k \
        --scryfall ../data/card_images \
        --output ../data/training/synthetic_recognition

The training script can then be run with:
    python scripts/train/train_mobile_embedding.py \
        --config configs/mobile_pro_embedding_config.yaml \
        --data data/training/synthetic_recognition
"""

import argparse
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import cv2
import numpy as np
from tqdm import tqdm


def extract_card_crops(
    synthetic_dir: Path,
    output_size: Tuple[int, int] = (224, 312),
) -> Dict[str, List[Tuple[np.ndarray, dict]]]:
    """Extract card crops from synthetic renders.

    Args:
        synthetic_dir: Directory with page_XXXX.png/json files
        output_size: Output crop size (width, height)

    Returns:
        Dict mapping card_id to list of (crop_image, metadata) tuples
    """
    from extract_synthetic_crops import extract_crops_from_page

    json_files = sorted(synthetic_dir.glob("page_*.json"))
    if not json_files:
        raise ValueError(f"No page_*.json files found in {synthetic_dir}")

    print(f"Extracting crops from {len(json_files)} pages...")

    # Group crops by card_id
    card_crops = defaultdict(list)

    for json_path in tqdm(json_files, desc="Processing pages"):
        image_path = json_path.with_suffix(".png")
        if not image_path.exists():
            continue

        crops = extract_crops_from_page(image_path, json_path, output_size)

        for crop_data in crops:
            card_id = crop_data["card_id"]
            card_crops[card_id].append((
                crop_data["crop"],
                {
                    "page_id": crop_data["page_id"],
                    "slot": crop_data["slot"],
                    "rotation": crop_data["rotation"],
                    "source": "synthetic",
                }
            ))

    return card_crops


def load_scryfall_images(
    scryfall_dir: Path,
) -> Dict[str, Tuple[Path, dict]]:
    """Load Scryfall card images and extract metadata from filenames.

    Args:
        scryfall_dir: Directory with Scryfall card images

    Returns:
        Dict mapping card_id (8 char) to (image_path, metadata)
    """
    scryfall_dir = Path(scryfall_dir)
    images = list(scryfall_dir.glob("*.jpg")) + list(scryfall_dir.glob("*.png"))

    print(f"Loading {len(images)} Scryfall reference images...")

    card_data = {}

    for img_path in images:
        # Parse filename: {8char_id}_{name}_{variant}.jpg
        stem = img_path.stem
        parts = stem.split("_", 1)

        if len(parts) < 2:
            continue

        card_id = parts[0]
        name_variant = parts[1]

        # Try to extract name and variant
        # Common variants: borderless, extended, showcase, art, etc.
        variant = "regular"
        name = name_variant

        # Check for known variant suffixes
        known_variants = ["borderless", "extended", "showcase", "art", "fullart",
                         "retro", "etched", "promo", "prerelease"]
        for v in known_variants:
            if name_variant.endswith(f"_{v}"):
                variant = v
                name = name_variant[: -len(v) - 1]
                break

        # Clean up name
        name = name.replace("_", " ").replace("____", " // ")

        card_data[card_id] = (img_path, {
            "card_id": card_id,
            "name": name,
            "variant": variant,
            "scryfall_path": str(img_path),
            "source": "scryfall",
        })

    return card_data


def prepare_dataset(
    synthetic_dir: Path,
    scryfall_dir: Path,
    output_dir: Path,
    val_split: float = 0.1,
    max_crops_per_card: int = 10,
    include_clean_reference: bool = True,
    crop_size: Tuple[int, int] = (224, 312),
    seed: int = 42,
):
    """Prepare the full recognition training dataset.

    Args:
        synthetic_dir: Directory with synthetic Blender renders
        scryfall_dir: Directory with clean Scryfall images
        output_dir: Output directory for training dataset
        val_split: Fraction for validation
        max_crops_per_card: Maximum synthetic crops per card
        include_clean_reference: Also include clean Scryfall images
        crop_size: Size of output crops
        seed: Random seed
    """
    random.seed(seed)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load data
    card_crops = extract_card_crops(synthetic_dir, crop_size)
    scryfall_data = load_scryfall_images(scryfall_dir)

    print(f"\nSynthetic crops: {sum(len(v) for v in card_crops.values())} "
          f"from {len(card_crops)} unique cards")
    print(f"Scryfall reference: {len(scryfall_data)} cards")

    # Find cards that have both synthetic crops AND Scryfall reference
    matched_cards = set(card_crops.keys()) & set(scryfall_data.keys())
    print(f"Matched cards: {len(matched_cards)}")

    if not matched_cards:
        print("Error: No matching cards found!")
        return

    # Split into train/val by card name (not card_id) to avoid data leakage
    # Group cards by name first
    name_to_cards = defaultdict(list)
    for card_id in matched_cards:
        name = scryfall_data[card_id][1]["name"]
        name_to_cards[name].append(card_id)

    all_names = list(name_to_cards.keys())
    random.shuffle(all_names)

    val_count = int(len(all_names) * val_split)
    val_names = set(all_names[:val_count])
    train_names = set(all_names[val_count:])

    print(f"Train names: {len(train_names)}, Val names: {len(val_names)}")

    # Create output directories
    for split in ["train", "val"]:
        (output_dir / split).mkdir(parents=True, exist_ok=True)

    # Process and save images
    train_metadata = {}
    val_metadata = {}
    train_name_groups = defaultdict(list)
    val_name_groups = defaultdict(list)

    stats = {"train_synthetic": 0, "train_clean": 0, "val_synthetic": 0, "val_clean": 0}

    for name in tqdm(all_names, desc="Preparing dataset"):
        card_ids = name_to_cards[name]
        is_train = name in train_names
        split = "train" if is_train else "val"
        metadata = train_metadata if is_train else val_metadata
        name_groups = train_name_groups if is_train else val_name_groups

        for card_id in card_ids:
            scryfall_path, scryfall_meta = scryfall_data[card_id]

            # Save synthetic crops (limited per card)
            crops = card_crops.get(card_id, [])
            random.shuffle(crops)
            crops = crops[:max_crops_per_card]

            for i, (crop_img, crop_meta) in enumerate(crops):
                key = f"syn_{card_id}_{i}"
                img_path = output_dir / split / f"{key}.jpg"

                cv2.imwrite(str(img_path), crop_img, [cv2.IMWRITE_JPEG_QUALITY, 95])

                metadata[key] = {
                    "card_id": card_id,
                    "name": name,
                    "variant": scryfall_meta.get("variant", "regular"),
                    "oracle_id": card_id,  # Using card_id as oracle_id
                    "source": "synthetic",
                    **crop_meta,
                }
                name_groups[name].append(key)
                stats[f"{split}_synthetic"] += 1

            # Also include clean Scryfall reference
            if include_clean_reference:
                key = f"ref_{card_id}"
                img_path = output_dir / split / f"{key}.jpg"

                # Load and resize Scryfall image
                ref_img = cv2.imread(str(scryfall_path))
                if ref_img is not None:
                    ref_img = cv2.resize(ref_img, crop_size)
                    cv2.imwrite(str(img_path), ref_img, [cv2.IMWRITE_JPEG_QUALITY, 95])

                    metadata[key] = {
                        "card_id": card_id,
                        "name": name,
                        "variant": scryfall_meta.get("variant", "regular"),
                        "oracle_id": card_id,
                        "source": "scryfall",
                    }
                    name_groups[name].append(key)
                    stats[f"{split}_clean"] += 1

    # Save metadata
    with open(output_dir / "train_metadata.json", "w") as f:
        json.dump(train_metadata, f, indent=2)
    with open(output_dir / "val_metadata.json", "w") as f:
        json.dump(val_metadata, f, indent=2)

    # Save name groups
    with open(output_dir / "train_name_groups.json", "w") as f:
        json.dump(dict(train_name_groups), f, indent=2)
    with open(output_dir / "val_name_groups.json", "w") as f:
        json.dump(dict(val_name_groups), f, indent=2)

    print(f"\nDataset prepared!")
    print(f"  Train: {stats['train_synthetic']} synthetic + {stats['train_clean']} clean")
    print(f"  Val: {stats['val_synthetic']} synthetic + {stats['val_clean']} clean")
    print(f"  Output: {output_dir}")

    # Print next steps
    print(f"\nTo train the recognition model, run:")
    print(f"  python scripts/train/train_mobile_embedding.py \\")
    print(f"      --config configs/mobile_pro_embedding_config.yaml \\")
    print(f"      --data {output_dir}")


def main():
    parser = argparse.ArgumentParser(
        description="Prepare recognition training dataset from synthetic renders"
    )
    parser.add_argument(
        "--synthetic", "-s",
        type=Path,
        required=True,
        help="Directory with synthetic Blender renders"
    )
    parser.add_argument(
        "--scryfall", "-r",
        type=Path,
        required=True,
        help="Directory with clean Scryfall reference images"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path,
        required=True,
        help="Output directory for training dataset"
    )
    parser.add_argument(
        "--val-split",
        type=float,
        default=0.1,
        help="Validation split fraction (default: 0.1)"
    )
    parser.add_argument(
        "--max-crops-per-card",
        type=int,
        default=10,
        help="Maximum synthetic crops per card (default: 10)"
    )
    parser.add_argument(
        "--no-clean-reference",
        action="store_true",
        help="Don't include clean Scryfall images in training"
    )
    parser.add_argument(
        "--crop-width",
        type=int,
        default=224,
        help="Crop width (default: 224)"
    )
    parser.add_argument(
        "--crop-height",
        type=int,
        default=312,
        help="Crop height (default: 312)"
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed (default: 42)"
    )

    args = parser.parse_args()

    prepare_dataset(
        synthetic_dir=args.synthetic,
        scryfall_dir=args.scryfall,
        output_dir=args.output,
        val_split=args.val_split,
        max_crops_per_card=args.max_crops_per_card,
        include_clean_reference=not args.no_clean_reference,
        crop_size=(args.crop_width, args.crop_height),
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
