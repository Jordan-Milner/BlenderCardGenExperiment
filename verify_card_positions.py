"""Verify actual card world positions"""
import math

# Grid config (3x3)
grid_rows, grid_cols = 3, 3
card_width, card_height = 0.63, 0.88
h_spacing, v_spacing = 0.05, 0.05
margin = 0.15

page_width = grid_cols * card_width + (grid_cols - 1) * h_spacing + 2 * margin
page_height = grid_rows * card_height + (grid_rows - 1) * v_spacing + 2 * margin

print(f"Page size: {page_width:.2f} x {page_height:.2f}")

# Card positions (top-left of grid is at top-left of page)
start_x = -page_width / 2 + margin + card_width / 2
start_y = page_height / 2 - margin - card_height / 2

print(f"\nCard centers (world coords):")
for row in range(grid_rows):
    for col in range(grid_cols):
        x = start_x + col * (card_width + h_spacing)
        y = start_y - row * (card_height + v_spacing)
        print(f"  [{row},{col}]: ({x:.3f}, {y:.3f})")

# Card [0,0] corners
print(f"\nCard [0,0] corners (world coords):")
cx, cy = start_x, start_y
hw, hh = card_width/2, card_height/2
corners = [
    (cx - hw, cy + hh),  # top-left
    (cx + hw, cy + hh),  # top-right
    (cx + hw, cy - hh),  # bottom-right
    (cx - hw, cy - hh),  # bottom-left
]
for i, (x, y) in enumerate(corners):
    print(f"  Corner {i}: ({x:.3f}, {y:.3f})")
