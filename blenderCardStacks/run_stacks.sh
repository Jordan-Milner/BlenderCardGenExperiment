#!/usr/bin/env bash
# Run the card stack generator.
#
# Usage:
#   ./run_stacks.sh [--num-renders N] [--preset PRESET] [additional args]
#
# Environment variables (override defaults):
#   CARDS_DIR   Path to card images directory  (default: ../../data/card_images)
#   OUTPUT_DIR  Output directory               (default: ./stack_output)
#
# Examples:
#   ./run_stacks.sh --num-renders 20 --preset minimal          # quick test batch
#   ./run_stacks.sh --num-renders 20000 --preset balanced      # training dataset
#   OUTPUT_DIR=./my_output ./run_stacks.sh --num-renders 100   # custom output

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CARDS_DIR="${CARDS_DIR:-../../data/card_images}"
OUTPUT_DIR="${OUTPUT_DIR:-./stack_output}"

blender --background --python "${SCRIPT_DIR}/generate_stacks.py" -- \
    --cards "${CARDS_DIR}" \
    --output "${OUTPUT_DIR}" \
    "$@"
