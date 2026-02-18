#!/bin/bash
# Parallel synthetic data generator
# Runs multiple Blender instances to speed up generation

set -e

# Default settings
NUM_WORKERS=${NUM_WORKERS:-2}
TOTAL_RENDERS=${TOTAL_RENDERS:-10000}
OUTPUT_DIR=${OUTPUT_DIR:-./synthetic_data}
INPUT_DIR=${INPUT_DIR:-../data/card_images}
RESOLUTION=${RESOLUTION:-2048}
SAMPLES=${SAMPLES:-32}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -w|--workers) NUM_WORKERS="$2"; shift 2 ;;
        -n|--num-renders) TOTAL_RENDERS="$2"; shift 2 ;;
        -o|--output) OUTPUT_DIR="$2"; shift 2 ;;
        -i|--input) INPUT_DIR="$2"; shift 2 ;;
        -r|--resolution) RESOLUTION="$2"; shift 2 ;;
        -s|--samples) SAMPLES="$2"; shift 2 ;;
        -h|--help)
            echo "Usage: $0 [options]"
            echo "  -w, --workers N      Number of parallel Blender instances (default: 2)"
            echo "  -n, --num-renders N  Total pages to render (default: 10000)"
            echo "  -o, --output DIR     Output directory (default: ./synthetic_data)"
            echo "  -i, --input DIR      Card images directory (default: ../data/card_images)"
            echo "  -r, --resolution N   Image resolution (default: 2048)"
            echo "  -s, --samples N      Render samples (default: 32)"
            exit 0
            ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
done

# Calculate renders per worker
RENDERS_PER_WORKER=$((TOTAL_RENDERS / NUM_WORKERS))
REMAINDER=$((TOTAL_RENDERS % NUM_WORKERS))

echo "=== Parallel Synthetic Data Generation ==="
echo "Workers:     $NUM_WORKERS"
echo "Total:       $TOTAL_RENDERS pages"
echo "Per worker:  $RENDERS_PER_WORKER pages"
echo "Resolution:  ${RESOLUTION}x${RESOLUTION}"
echo "Samples:     $SAMPLES"
echo "Output:      $OUTPUT_DIR"
echo ""

# Create output directory
mkdir -p "$OUTPUT_DIR"

# Track PIDs
PIDS=()
START_TIME=$(date +%s)

# Launch workers
for ((i=0; i<NUM_WORKERS; i++)); do
    WORKER_OUTPUT="$OUTPUT_DIR/worker_$i"
    mkdir -p "$WORKER_OUTPUT"

    # Last worker gets remainder
    WORKER_RENDERS=$RENDERS_PER_WORKER
    if [ $i -eq $((NUM_WORKERS - 1)) ]; then
        WORKER_RENDERS=$((RENDERS_PER_WORKER + REMAINDER))
    fi

    echo "Starting worker $i: $WORKER_RENDERS pages -> $WORKER_OUTPUT"

    blender --background --python generate.py -- \
        --input "$INPUT_DIR" \
        --output "$WORKER_OUTPUT" \
        --num-renders "$WORKER_RENDERS" \
        --resolution "$RESOLUTION" \
        --samples "$SAMPLES" \
        > "$WORKER_OUTPUT/worker.log" 2>&1 &

    PIDS+=($!)
done

echo ""
echo "All workers started. Monitoring progress..."
echo ""

# Monitor progress
while true; do
    RUNNING=0
    TOTAL_DONE=0

    for ((i=0; i<NUM_WORKERS; i++)); do
        WORKER_OUTPUT="$OUTPUT_DIR/worker_$i"
        if [ -d "$WORKER_OUTPUT" ]; then
            COUNT=$(ls "$WORKER_OUTPUT"/*.png 2>/dev/null | wc -l || echo 0)
            TOTAL_DONE=$((TOTAL_DONE + COUNT))
        fi

        # Check if process is still running
        if kill -0 ${PIDS[$i]} 2>/dev/null; then
            RUNNING=$((RUNNING + 1))
        fi
    done

    ELAPSED=$(($(date +%s) - START_TIME))
    if [ $TOTAL_DONE -gt 0 ] && [ $ELAPSED -gt 0 ]; then
        # Use awk for floating point math
        RATE=$(awk "BEGIN {printf \"%.2f\", $TOTAL_DONE / $ELAPSED}")
        REMAINING=$((TOTAL_RENDERS - TOTAL_DONE))
        ETA=$(awk "BEGIN {printf \"%.0f\", $REMAINING / ($TOTAL_DONE / $ELAPSED) / 60}")
    else
        RATE="0.00"
        ETA="?"
    fi

    printf "\r[%02d:%02d:%02d] %d/%d pages (%s/sec, ETA: %s min) - %d workers active    " \
        $((ELAPSED/3600)) $((ELAPSED%3600/60)) $((ELAPSED%60)) \
        $TOTAL_DONE $TOTAL_RENDERS "$RATE" "$ETA" $RUNNING

    if [ $RUNNING -eq 0 ]; then
        break
    fi

    sleep 5
done

echo ""
echo ""

# Wait for all workers and check exit codes
FAILED=0
for ((i=0; i<NUM_WORKERS; i++)); do
    wait ${PIDS[$i]} || FAILED=$((FAILED + 1))
done

# Merge outputs if needed
echo "Merging worker outputs..."
FINAL_COUNT=0
for ((i=0; i<NUM_WORKERS; i++)); do
    WORKER_OUTPUT="$OUTPUT_DIR/worker_$i"
    for f in "$WORKER_OUTPUT"/page_*.png; do
        if [ -f "$f" ]; then
            BASE=$(basename "$f" .png)
            JSON="${f%.png}.json"
            # Rename with global index
            NEW_NAME=$(printf "page_%05d" $FINAL_COUNT)
            mv "$f" "$OUTPUT_DIR/${NEW_NAME}.png"
            [ -f "$JSON" ] && mv "$JSON" "$OUTPUT_DIR/${NEW_NAME}.json"
            FINAL_COUNT=$((FINAL_COUNT + 1))
        fi
    done
    # Clean up worker directory
    rm -rf "$WORKER_OUTPUT"
done

END_TIME=$(date +%s)
TOTAL_TIME=$((END_TIME - START_TIME))

AVG_RATE=$(awk "BEGIN {printf \"%.2f\", $FINAL_COUNT / $TOTAL_TIME}")

echo ""
echo "=== Generation Complete ==="
echo "Total pages: $FINAL_COUNT"
echo "Total time:  $((TOTAL_TIME / 60)) minutes"
echo "Avg rate:    $AVG_RATE pages/sec"
echo "Output:      $OUTPUT_DIR"

if [ $FAILED -gt 0 ]; then
    echo "WARNING: $FAILED workers failed. Check worker logs."
    exit 1
fi
