#!/bin/bash
# Wrapper script for running the Blender synthetic data generator

# Default values
BLENDER_PATH="${BLENDER_PATH:-blender}"
INPUT_DIR="${INPUT_DIR:-../data/card_images}"
OUTPUT_DIR="${OUTPUT_DIR:-./output}"
NUM_RENDERS="${NUM_RENDERS:-10}"
PHOTOREALISTIC=true  # Enabled by default
PRESET="balanced"
RESOLUTION=2048
SAMPLES=64
JPEG=true
FOIL=true
PAGE_WARP=true
CLUTTER=true
FOIL_PROBABILITY=0.08

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --blender)
            BLENDER_PATH="$2"
            shift 2
            ;;
        --input|-i)
            INPUT_DIR="$2"
            shift 2
            ;;
        --output|-o)
            OUTPUT_DIR="$2"
            shift 2
            ;;
        --num-renders|-n)
            NUM_RENDERS="$2"
            shift 2
            ;;
        --photorealistic|--photo|-p)
            PHOTOREALISTIC=true
            shift
            ;;
        --no-photorealistic|--no-photo)
            PHOTOREALISTIC=false
            shift
            ;;
        --no-jpeg)
            JPEG=false
            shift
            ;;
        --no-foil)
            FOIL=false
            shift
            ;;
        --no-page-warp)
            PAGE_WARP=false
            shift
            ;;
        --no-clutter)
            CLUTTER=false
            shift
            ;;
        --foil-probability)
            FOIL_PROBABILITY="$2"
            shift 2
            ;;
        --preset)
            PRESET="$2"
            shift 2
            ;;
        --resolution|-r)
            RESOLUTION="$2"
            shift 2
            ;;
        --samples|-s)
            SAMPLES="$2"
            shift 2
            ;;
        --help|-h)
            echo "Usage: $0 [options]"
            echo ""
            echo "Basic Options:"
            echo "  --blender PATH       Path to Blender executable (default: blender)"
            echo "  --input, -i DIR      Input directory with card images"
            echo "  --output, -o DIR     Output directory for renders"
            echo "  --num-renders, -n N  Number of pages to render"
            echo "  --help, -h           Show this help"
            echo ""
            echo "Photorealism Options (enabled by default):"
            echo "  --no-photorealistic  Disable photorealism enhancements"
            echo "  --preset PRESET      Preset: minimal, balanced, maximum (default: balanced)"
            echo "  --resolution, -r N   Output resolution (default: 2048)"
            echo "  --samples, -s N      Render samples (default: 64)"
            echo ""
            echo "Output Options:"
            echo "  --no-jpeg            Output PNG instead of JPEG (default: JPEG)"
            echo ""
            echo "Card Features (enabled by default):"
            echo "  --no-foil            Disable foil card rendering"
            echo "  --foil-probability N Foil probability (default: 0.08 = 8%)"
            echo "  --no-page-warp       Disable page warping simulation"
            echo "  --no-clutter         Disable scene clutter (stray cards, dice, fingers)"
            echo ""
            echo "Presets:"
            echo "  minimal   - Fast renders with basic enhancements"
            echo "  balanced  - Good quality with DOF, imperfections (default)"
            echo "  maximum   - Highest quality with all effects"
            echo ""
            echo "Environment variables:"
            echo "  BLENDER_PATH        Path to Blender executable"
            echo ""
            echo "Examples:"
            echo "  $0 --num-renders 100                    # Default (photorealistic + JPEG)"
            echo "  $0 -n 100 --no-photorealistic           # Basic mode"
            echo "  $0 -n 100 --preset maximum              # Maximum quality"
            echo "  $0 -n 1000 --preset minimal -s 32       # Fast photorealistic"
            echo "  $0 -n 100 --no-foil --no-page-warp      # No foils or warping"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Check Blender is available
if ! command -v "$BLENDER_PATH" &> /dev/null; then
    echo "Error: Blender not found at '$BLENDER_PATH'"
    echo ""
    echo "Please install Blender or set BLENDER_PATH:"
    echo "  export BLENDER_PATH=/path/to/blender"
    echo ""
    echo "On Arch Linux: sudo pacman -S blender"
    echo "Or download from: https://www.blender.org/download/"
    exit 1
fi

# Check input directory
if [ ! -d "$INPUT_DIR" ]; then
    echo "Error: Input directory not found: $INPUT_DIR"
    exit 1
fi

# Create output directory
mkdir -p "$OUTPUT_DIR"

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Running Blender synthetic data generator..."
echo "  Blender:         $BLENDER_PATH"
echo "  Input:           $INPUT_DIR"
echo "  Output:          $OUTPUT_DIR"
echo "  Renders:         $NUM_RENDERS"
echo "  Photorealism:    $PHOTOREALISTIC"
echo "  Preset:          $PRESET"
echo "  Resolution:      ${RESOLUTION}x${RESOLUTION}"
echo "  Samples:         $SAMPLES"
echo "  JPEG output:     $JPEG"
echo "  Foil cards:      $FOIL"
echo "  Page warp:       $PAGE_WARP"
echo "  Scene clutter:   $CLUTTER"
echo ""

# Build command arguments
ARGS=(
    --input "$INPUT_DIR"
    --output "$OUTPUT_DIR"
    --num-renders "$NUM_RENDERS"
    --resolution "$RESOLUTION"
    --samples "$SAMPLES"
    --preset "$PRESET"
    --foil-probability "$FOIL_PROBABILITY"
)

# Add disable flags if needed
if [ "$PHOTOREALISTIC" = false ]; then
    ARGS+=(--no-photorealism)
fi
if [ "$JPEG" = false ]; then
    ARGS+=(--no-jpeg)
fi
if [ "$FOIL" = false ]; then
    ARGS+=(--no-foil)
fi
if [ "$PAGE_WARP" = false ]; then
    ARGS+=(--no-page-warp)
fi
if [ "$CLUTTER" = false ]; then
    ARGS+=(--no-clutter)
fi

# Run unified generator
"$BLENDER_PATH" --background --python "$SCRIPT_DIR/generate.py" -- "${ARGS[@]}"
