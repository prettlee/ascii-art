"""Static centered Yin-Yang ASCII art (Step 1 toward circling whales animation)."""

from __future__ import annotations

import argparse
import math
import shutil
import sys
from typing import List, Optional, Tuple


# Terminal characters are typically ~2x taller than wide.
DEFAULT_CHAR_ASPECT = 2.0


def sample_yin_yang(
    nx: float,
    ny: float,
    border_thickness: float = 0.06,
    yin_char: str = " ",
    yang_char: str = "@",
    border_char: str = "#",
) -> str:
    """Return the ASCII character for normalized Yin-Yang coordinates (nx, ny).

    The circle has radius 1.0 centered at (0, 0), with +ny pointing downward.
    """
    r = math.hypot(nx, ny)
    if r > 1.0:
        return " "

    # Outer border so both halves have a clear circular silhouette on any theme.
    inner_r = 1.0 - border_thickness
    if r >= inner_r:
        return border_char

    # Scale interior coordinates so lobes meet the inner border cleanly.
    ix = nx / inner_r
    iy = ny / inner_r

    # Top and bottom inner lobes (centers at (0, -0.5) and (0, +0.5), radius 0.5)
    d_top = math.hypot(ix, iy + 0.5)
    d_bottom = math.hypot(ix, iy - 0.5)
    dot_radius = 0.16

    # Eyes (opposite polarity inside each lobe)
    if d_top <= dot_radius:
        is_yang = False
    elif d_bottom <= dot_radius:
        is_yang = True
    # S-curve lobes
    elif d_top <= 0.5:
        is_yang = True
    elif d_bottom <= 0.5:
        is_yang = False
    # Main left/right halves
    else:
        is_yang = ix < 0.0

    return yang_char if is_yang else yin_char


def render_yin_yang(
    cols: int,
    rows: int,
    radius: Optional[float] = None,
    char_aspect: float = DEFAULT_CHAR_ASPECT,
) -> List[str]:
    """Render a centered Yin-Yang symbol into a list of text lines."""
    if radius is None:
        # Leave comfortable margin horizontally and vertically.
        max_ry = max(4.0, (rows - 4) / 2.0)
        max_rx_as_ry = max(4.0, (cols - 6) / (2.0 * char_aspect))
        radius = min(max_ry, max_rx_as_ry)

    # Even row/col counts place cell centers away from exact +/-1.0 tangents,
    # avoiding lone single-character spikes at the poles.
    height = max(6, int(round(radius * 2)))
    if height % 2 == 1:
        height += 1
    width = max(12, int(round(radius * 2 * char_aspect)))
    if width % 2 == 1:
        width += 1

    cy = (height - 1) / 2.0
    cx = (width - 1) / 2.0
    # Slight inset keeps outer border clean without clipping poles.
    norm_ry = height / 2.0
    norm_rx = width / 2.0
    border_thickness = max(0.06, 0.65 / norm_ry)

    art_lines: List[str] = []
    for row in range(height):
        ny = (row - cy) / norm_ry
        chars = []
        for col in range(width):
            nx = (col - cx) / norm_rx
            chars.append(sample_yin_yang(nx, ny, border_thickness=border_thickness))
        art_lines.append("".join(chars).rstrip())

    # Center horizontally and vertically within (cols, rows)
    left_pad = max(0, (cols - width) // 2)
    top_pad = max(0, (rows - len(art_lines)) // 2)

    centered: List[str] = [""] * top_pad
    pad_str = " " * left_pad
    for line in art_lines:
        centered.append(f"{pad_str}{line}" if line else "")
    return centered


def get_terminal_size() -> Tuple[int, int]:
    """Return (columns, rows) of the current terminal."""
    size = shutil.get_terminal_size(fallback=(80, 24))
    return size.columns, size.lines


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Display a static Yin-Yang ASCII symbol centered in the terminal."
    )
    parser.add_argument(
        "--radius",
        type=float,
        default=None,
        help="Vertical radius in terminal rows (auto-fit to terminal if omitted).",
    )
    parser.add_argument(
        "--aspect",
        type=float,
        default=DEFAULT_CHAR_ASPECT,
        help="Character height-to-width ratio (default: 2.0).",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not clear the terminal screen before printing.",
    )
    args = parser.parse_args()

    cols, rows = get_terminal_size()
    lines = render_yin_yang(cols, rows, radius=args.radius, char_aspect=args.aspect)

    if not args.no_clear and sys.stdout.isatty():
        # Clear screen and move cursor to home position.
        sys.stdout.write("\033[2J\033[H")

    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
