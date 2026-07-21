#!/usr/bin/env python3
"""Augment a YOLO-OBB dataset with glare blobs to improve real-world detection.

For each training image, generates one glare-augmented copy with 1-4 random
Gaussian-falloff white blobs overlaid. Labels are copied unchanged (glare
doesn't affect bounding box positions).

Output: new images written into the same images/train directory with suffix
_glare.jpg, so the existing YAML and label files require no changes.

Usage:
    python augment_glare_dataset.py --dataset ./yolo_stack_strips_v3 [--p 0.8]
"""
import argparse
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def add_glare(img: Image.Image, min_blobs: int = 1, max_blobs: int = 4) -> Image.Image:
    """Add Gaussian-falloff white blobs simulating specular sleeve glare.

    Blobs are additive (pixels only brighten), placed randomly, with varying
    size and intensity to cover the range from mild sheen to heavy washout.
    """
    img = img.convert("RGB")
    arr = np.array(img, dtype=np.float32)
    h, w = arr.shape[:2]
    n_blobs = random.randint(min_blobs, max_blobs)

    for _ in range(n_blobs):
        cx = random.uniform(0.05 * w, 0.95 * w)
        cy = random.uniform(0.05 * h, 0.95 * h)
        # Two modes: small bright hotspot or larger diffuse wash
        if random.random() < 0.5:
            # Tight specular highlight — very bright, small
            rx = random.uniform(0.04 * w, 0.18 * w)
            ry = random.uniform(0.04 * h, 0.18 * h)
            intensity = random.uniform(160, 230)
        else:
            # Larger diffuse glare band — moderate brightness
            rx = random.uniform(0.10 * w, 0.35 * w)
            ry = random.uniform(0.10 * h, 0.35 * h)
            intensity = random.uniform(90, 180)

        ys, xs = np.mgrid[0:h, 0:w]
        dist = ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2
        blob = intensity * np.exp(-dist)
        arr += blob[:, :, np.newaxis]

    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True, help="Path to YOLO dataset root")
    ap.add_argument("--p", type=float, default=1.0,
                    help="Fraction of training images to augment (default: all)")
    ap.add_argument("--suffix", default="_glare", help="Filename suffix for augmented images")
    args = ap.parse_args()

    train_img_dir = Path(args.dataset) / "images" / "train"
    if not train_img_dir.exists():
        print(f"ERROR: {train_img_dir} not found", file=sys.stderr)
        sys.exit(1)

    images = sorted(train_img_dir.glob("*.jpg")) + sorted(train_img_dir.glob("*.jpeg"))
    # Exclude already-augmented files
    images = [p for p in images if args.suffix not in p.stem]
    print(f"Found {len(images)} original training images in {train_img_dir}")

    if args.p < 1.0:
        random.shuffle(images)
        images = images[:int(len(images) * args.p)]
        print(f"Augmenting {len(images)} images (p={args.p:.2f})")

    created = 0
    for img_path in images:
        img = Image.open(img_path)
        label_src = Path(str(img_path).replace("/images/", "/labels/")).with_suffix(".txt")

        # Generate 3 variants of each image with different glare patterns
        for variant in range(3):
            out_path = img_path.parent / f"{img_path.stem}{args.suffix}_v{variant}.jpg"
            if out_path.exists():
                continue

            aug = add_glare(img)
            aug.save(out_path, quality=92)

            # Copy label file
            label_dst = Path(str(out_path).replace("/images/", "/labels/")).with_suffix(".txt")
            if label_src.exists():
                label_dst.write_bytes(label_src.read_bytes())

            created += 1

        if (created // 3) % 100 == 0 and created % 3 == 0:
            print(f"  {created//3}/{len(images)}...")

    print(f"Done — created {created} glare-augmented image+label pairs ({created//3} images × 3 variants)")
    print(f"Training set now: {len(images) + created} images ({len(images)} original + {created} glare variants)")


if __name__ == "__main__":
    main()
