#!/usr/bin/env python3
"""Extract individual card crops from synthetic Blender renders.

This script processes the rendered binder pages and extracts individual card
images using the corner annotations. The crops simulate real-world conditions
(glare, sleeves, lighting) and can be used to train recognition models that
bridge the domain gap between clean reference images and phone photos.

Usage:
    python extract_synthetic_crops.py --input ./synthetic_10k --output ./synthetic_crops

Output structure:
    synthetic_crops/
        crops/
            {page_id}_{slot_row}_{slot_col}.jpg  # Individual card crops
        metadata.json                             # Maps crop filename to card_id
"""

import argparse
import json
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
from tqdm import tqdm


def order_corners(corners: List[List[float]]) -> np.ndarray:
    """Order corners as TL, TR, BR, BL.

    The Blender output should already be in this order, but we verify.
    """
    pts = np.array(corners, dtype=np.float32)

    # Sort by y first (top vs bottom)
    sorted_by_y = pts[np.argsort(pts[:, 1])]
    top_pts = sorted_by_y[:2]
    bottom_pts = sorted_by_y[2:]

    # Sort each pair by x (left vs right)
    tl, tr = top_pts[np.argsort(top_pts[:, 0])]
    bl, br = bottom_pts[np.argsort(bottom_pts[:, 0])]

    return np.array([tl, tr, br, bl], dtype=np.float32)


def perspective_crop(
    image: np.ndarray,
    corners: np.ndarray,
    output_size: Tuple[int, int] = (224, 312),  # MTG card aspect ratio ~0.72
) -> np.ndarray:
    """Extract and rectify a card from the image using perspective transform.

    Args:
        image: Source image
        corners: Four corners [TL, TR, BR, BL]
        output_size: (width, height) of output crop

    Returns:
        Rectified card image
    """
    w, h = output_size

    # Destination corners (rectangle)
    dst = np.array([
        [0, 0],
        [w - 1, 0],
        [w - 1, h - 1],
        [0, h - 1],
    ], dtype=np.float32)

    # Compute perspective transform
    M = cv2.getPerspectiveTransform(corners, dst)

    # Apply transform
    warped = cv2.warpPerspective(image, M, (w, h))

    return warped


def extract_crops_from_page(
    image_path: Path,
    json_path: Path,
    output_size: Tuple[int, int] = (224, 312),
) -> List[dict]:
    """Extract all card crops from a single rendered page.

    Args:
        image_path: Path to rendered PNG
        json_path: Path to annotation JSON
        output_size: Size of output crops

    Returns:
        List of dicts with 'crop', 'card_id', 'page_id', 'slot'
    """
    # Load image
    image = cv2.imread(str(image_path))
    if image is None:
        return []

    # Load annotations
    with open(json_path) as f:
        data = json.load(f)

    page_id = image_path.stem
    crops = []

    for slot in data.get("slots", []):
        # Skip empty slots
        if slot.get("empty", False):
            continue

        card_id = slot.get("card_id")
        corners = slot.get("corners")

        if not card_id or not corners:
            continue

        # Order corners and extract crop
        try:
            ordered = order_corners(corners)
            crop = perspective_crop(image, ordered, output_size)

            row, col = slot.get("position", [0, 0])
            crops.append({
                "crop": crop,
                "card_id": card_id,
                "page_id": page_id,
                "slot": f"{row}_{col}",
                "rotation": slot.get("rotation_degrees", 0),
            })
        except Exception as e:
            print(f"Warning: Failed to extract {page_id} slot {slot.get('position')}: {e}")
            continue

    return crops


def main():
    parser = argparse.ArgumentParser(
        description="Extract card crops from synthetic Blender renders"
    )
    parser.add_argument(
        "--input", "-i",
        type=Path,
        required=True,
        help="Input directory with rendered pages (page_XXXX.png/json)"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path,
        required=True,
        help="Output directory for crops"
    )
    parser.add_argument(
        "--width",
        type=int,
        default=224,
        help="Output crop width (default: 224)"
    )
    parser.add_argument(
        "--height",
        type=int,
        default=312,
        help="Output crop height (default: 312, maintains MTG aspect ratio)"
    )
    parser.add_argument(
        "--card-mapping",
        type=Path,
        help="Optional: JSON mapping card_id (8-char) to full scryfall_id"
    )

    args = parser.parse_args()

    # Find all page JSON files
    json_files = sorted(args.input.glob("page_*.json"))
    if not json_files:
        print(f"Error: No page_*.json files found in {args.input}")
        return

    print(f"Found {len(json_files)} rendered pages")

    # Create output directory
    crops_dir = args.output / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    # Load card mapping if provided
    card_mapping = {}
    if args.card_mapping and args.card_mapping.exists():
        with open(args.card_mapping) as f:
            card_mapping = json.load(f)
        print(f"Loaded card mapping with {len(card_mapping)} entries")

    # Process all pages
    metadata = {}
    total_crops = 0
    output_size = (args.width, args.height)

    for json_path in tqdm(json_files, desc="Extracting crops"):
        image_path = json_path.with_suffix(".png")
        if not image_path.exists():
            continue

        crops = extract_crops_from_page(image_path, json_path, output_size)

        for crop_data in crops:
            # Generate filename
            filename = f"{crop_data['page_id']}_{crop_data['slot']}.jpg"
            filepath = crops_dir / filename

            # Save crop
            cv2.imwrite(str(filepath), crop_data["crop"], [cv2.IMWRITE_JPEG_QUALITY, 95])

            # Map card_id to full scryfall_id if available
            card_id = crop_data["card_id"]
            full_id = card_mapping.get(card_id, card_id)

            # Store metadata
            metadata[filename] = {
                "card_id": card_id,
                "scryfall_id": full_id,
                "page_id": crop_data["page_id"],
                "slot": crop_data["slot"],
                "rotation": crop_data["rotation"],
            }
            total_crops += 1

    # Save metadata
    metadata_path = args.output / "metadata.json"
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)

    print(f"\nExtraction complete!")
    print(f"  Total crops: {total_crops}")
    print(f"  Unique cards: {len(set(m['card_id'] for m in metadata.values()))}")
    print(f"  Output: {args.output}")


if __name__ == "__main__":
    main()
