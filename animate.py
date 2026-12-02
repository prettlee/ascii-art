"""Animated Yin-Yang that morphs into two overhead whales moving in circles."""

from __future__ import annotations

import argparse
import math
import shutil
import sys
import time
from typing import List, Optional, Tuple


DEFAULT_CHAR_ASPECT = 2.0


class Canvas:
    """Fixed-size 2D character buffer reused across animation frames."""

    def __init__(self, width: int, height: int, fill: str = " ") -> None:
        self.width = width
        self.height = height
        self.fill = fill
        self.grid: List[List[str]] = [[fill] * width for _ in range(height)]

    def clear(self) -> None:
        fill = self.fill
        for row in self.grid:
            row[:] = [fill] * self.width

    def set(self, col: int, row: int, ch: str) -> None:
        if 0 <= col < self.width and 0 <= row < self.height:
            self.grid[row][col] = ch

    def to_lines(self) -> List[str]:
        return ["".join(row).rstrip() for row in self.grid]


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = _clamp((x - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def _dist_to_segment(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> Tuple[float, float]:
    abx = bx - ax
    aby = by - ay
    denom = abx * abx + aby * aby
    if denom <= 1e-12:
        return math.hypot(px - ax, py - ay), 0.0
    t = _clamp(((px - ax) * abx + (py - ay) * aby) / denom)
    return math.hypot(px - (ax + t * abx), py - (ay + t * aby)), t


def _single_overhead_whale(
    ux: float,
    uy: float,
    m_whale: float,
) -> Tuple[float, float, float, float, float, bool]:
    """Evaluate one overhead whale in co-rotating space (head near top, body wrapping left).

    m_whale: 0.0 = Yin-Yang lobe geometry, 1.0 = full overhead whale silhouette.
    Returns (sdf, body_sdf, fin_sdf, spine_s, perp_d, is_blowhole).
    """
    spine_r = _lerp(0.50, 0.57, m_whale)
    # 2.24 rad (~128 deg) leaves clean water between Whale 1's tail and Whale 2's head
    arc_rad = _lerp(2.70, 2.24, m_whale)
    theta_head = _lerp(0.20, 0.16, m_whale)

    theta = math.atan2(ux, -uy)
    mid_theta = theta_head - arc_rad * 0.5
    rel_theta = (theta - mid_theta + math.pi) % (2.0 * math.pi) - math.pi
    theta_unwrapped = mid_theta + rel_theta

    s = (theta_head - theta_unwrapped) / arc_rad
    r = math.hypot(ux, uy)
    d = r - spine_r  # + outer side, - inner side

    # --- 1. Main body & rounded head ---
    s_body_end = 0.80
    s_clamped = _clamp(s, 0.0, s_body_end)
    theta_c = theta_head - s_clamped * arc_rad
    sx = spine_r * math.sin(theta_c)
    sy = -spine_r * math.cos(theta_c)
    dist_spine = math.hypot(ux - sx, uy - sy)

    head_r = _lerp(0.45, 0.25, m_whale)
    tail_taper = _lerp(0.92, 0.68, m_whale)

    if s_clamped < 0.23:
        u = s_clamped / 0.23
        body_r = head_r * math.sqrt(max(0.0, 1.0 - (1.0 - u) ** 2))
    else:
        u = (s_clamped - 0.23) / (s_body_end - 0.23)
        body_r = head_r * (1.0 - tail_taper * _smoothstep(0.0, 1.0, u))

    body_sdf = dist_spine - body_r

    # --- Sprouting scale for flippers & flukes ---
    fin_grow = _smoothstep(0.20, 0.92, m_whale)

    # --- 2. Broad horizontal tail fluke (at s = 0.78) ---
    fluke_sdf = 1e9
    if fin_grow > 0.01:
        base_theta = theta_head - 0.78 * arc_rad
        bx = spine_r * math.sin(base_theta)
        by = -spine_r * math.cos(base_theta)
        tx = -math.cos(base_theta)
        ty = -math.sin(base_theta)
        nx_dir = math.sin(base_theta)
        ny_dir = -math.cos(base_theta)

        dx_b = ux - bx
        dy_b = uy - by
        u_tail = dx_b * tx + dy_b * ty
        av = abs(dx_b * nx_dir + dy_b * ny_dir)

        fluke_span = 0.24 * fin_grow
        fluke_len = 0.17 * fin_grow
        d_blade, blade_t = _dist_to_segment(u_tail, av, 0.0, 0.01, fluke_len, fluke_span)
        blade_r = (0.075 * (1.0 - 0.60 * blade_t) + 0.022) * fin_grow
        notch_limit = (0.10 + 0.48 * av) * fin_grow
        fluke_sdf = max(d_blade - blade_r, u_tail - notch_limit)

    # --- 3. Twin symmetrical pectoral flippers (at s = 0.30) ---
    outer_fin_sdf = 1e9
    inner_fin_sdf = 1e9
    if fin_grow > 0.01:
        pec_theta = theta_head - 0.30 * arc_rad
        # Anchor deep inside spine so flippers join smoothly at every angle
        fx0 = spine_r * math.sin(pec_theta)
        fy0 = -spine_r * math.cos(pec_theta)
        fx1 = (spine_r + 0.30 * fin_grow) * math.sin(pec_theta - 0.30)
        fy1 = -(spine_r + 0.30 * fin_grow) * math.cos(pec_theta - 0.30)
        d_out, ot = _dist_to_segment(ux, uy, fx0, fy0, fx1, fy1)
        outer_fin_sdf = d_out - (0.088 * (1.0 - 0.56 * ot) * fin_grow)

        px0 = spine_r * math.sin(pec_theta)
        py0 = -spine_r * math.cos(pec_theta)
        px1 = (spine_r - 0.28 * fin_grow) * math.sin(pec_theta - 0.34)
        py1 = -(spine_r - 0.28 * fin_grow) * math.cos(pec_theta - 0.34)
        d_in, it = _dist_to_segment(ux, uy, px0, py0, px1, py1)
        inner_fin_sdf = d_in - (0.084 * (1.0 - 0.56 * it) * fin_grow)

    fin_sdf = min(fluke_sdf, outer_fin_sdf, inner_fin_sdf)
    sdf = min(body_sdf, fin_sdf)

    # --- 4. Blowhole on top of head ---
    bh_theta = theta_head - 0.16 * arc_rad
    bhx = spine_r * math.sin(bh_theta)
    bhy = -spine_r * math.cos(bh_theta)
    is_blowhole = m_whale > 0.45 and math.hypot(ux - bhx, uy - bhy) <= 0.036

    return sdf, body_sdf, fin_sdf, s, d, is_blowhole


def _yin_yang_is_yang(ux: float, uy: float) -> bool:
    d_top = math.hypot(ux, uy + 0.5)
    d_bot = math.hypot(ux, uy - 0.5)
    dot_r = 0.16
    if d_top <= dot_r:
        return False
    if d_bot <= dot_r:
        return True
    if d_top <= 0.5:
        return True
    if d_bot <= 0.5:
        return False
    return ux < 0.0


def sample_frame(
    nx: float,
    ny: float,
    rot_rad: float,
    m_whale: float,
    border_thickness: float = 0.055,
) -> str:
    """Sample a pixel at (nx, ny) for the Yin-Yang -> 2 overhead whales scene."""
    ca = math.cos(-rot_rad)
    sa = math.sin(-rot_rad)
    ux = nx * ca - ny * sa
    uy = nx * sa + ny * ca

    # Pure Yin-Yang (m_whale == 0)
    if m_whale <= 0.001:
        r = math.hypot(ux, uy)
        if r > 1.0:
            return " "
        inner_r = 1.0 - border_thickness
        if r >= inner_r:
            return "#"
        return "@" if _yin_yang_is_yang(ux / inner_r, uy / inner_r) else " "

    # Whale 1 (Yang) and Whale 2 (Yin, rotated 180 deg)
    sdf1, b1, f1, s1, d1, bh1 = _single_overhead_whale(ux, uy, m_whale)
    sdf2, b2, f2, s2, d2, bh2 = _single_overhead_whale(-ux, -uy, m_whale)

    # Blend Yin-Yang disk halves smoothly into the two whales
    if m_whale < 1.0:
        r = math.hypot(ux, uy)
        inner_r = 1.0 - border_thickness
        ix, iy = ux / inner_r, uy / inner_r
        d_top = math.hypot(ix, iy + 0.5) - 0.5
        d_bot = math.hypot(ix, iy - 0.5) - 0.5
        yy1_sdf = max(r - inner_r, min(d_top, max(ix, -d_bot)))
        yy2_sdf = max(r - inner_r, min(d_bot, max(-ix, -d_top)))

        w = _smoothstep(0.0, 1.0, m_whale)
        sdf1 = _lerp(yy1_sdf, sdf1, w)
        sdf2 = _lerp(yy2_sdf, sdf2, w)

        if m_whale < 0.55 and inner_r <= r <= 1.0:
            return "#" if m_whale < 0.30 else "+"

        dot_r = 0.16 * (1.0 - _smoothstep(0.0, 0.55, m_whale))
        if dot_r > 0.015:
            if math.hypot(ix, iy + 0.5) <= dot_r:
                return " "
            if math.hypot(ix, iy - 0.5) <= dot_r:
                return "@" if m_whale < 0.35 else "+"

    edge_w = _lerp(0.040, 0.025, m_whale)

    # Whale 1 (Yang: solid bright silhouette @ / # / :)
    if sdf1 <= 0.0 and sdf1 <= sdf2:
        if bh1:
            return "o"
        if m_whale > 0.5 and b1 < f1 and 0.22 < s1 < 0.62 and abs(d1) < 0.025:
            return ":"
        if sdf1 >= -edge_w and m_whale > 0.25:
            return "#"
        return "@"

    # Whale 2 (Yin: contrasting lighter/stippled silhouette ~ / + / :)
    if sdf2 <= 0.0:
        if m_whale < 0.18:
            return " "
        if bh2:
            return "@"
        if m_whale > 0.5 and b2 < f2 and 0.22 < s2 < 0.62 and abs(d2) < 0.025:
            return ":"
        if sdf2 >= -edge_w:
            return "+" if m_whale > 0.35 else "."
        return "~" if m_whale > 0.45 else "."

    return " "


def timeline_params(elapsed: float, morph_end: float = 10.0) -> Tuple[float, float]:
    """Map elapsed seconds -> (rot_rad, m_whale).

    Timeline:
      0.00 - 0.14 * morph_end: Static Yin-Yang hold
      0.14 - 0.34 * morph_end: Yin-Yang spins up smoothly
      0.34 - 1.00 * morph_end: Morphs into 2 overhead whales swimming in circles
      After morph_end:         Overhead whales keep circling smoothly forever
    """
    if elapsed <= morph_end:
        p = elapsed / morph_end
    else:
        extra = elapsed - morph_end
        rot = 2.0 * math.pi * (1.15 + extra * 0.22)
        return rot, 1.0

    spin_p = max(0.0, (p - 0.14) / 0.86)
    rot = 2.0 * math.pi * 1.15 * (
        spin_p * spin_p if spin_p < 0.30 else (0.09 + (spin_p - 0.30) * 1.30)
    )
    m_whale = _smoothstep(0.36, 0.92, p)
    return rot, m_whale


def _canvas_dimensions(
    cols: int,
    rows: int,
    radius: Optional[float] = None,
    char_aspect: float = DEFAULT_CHAR_ASPECT,
) -> Tuple[int, int]:
    if radius is None:
        max_ry = max(6.0, (rows - 4) / 2.0)
        max_rx_as_ry = max(6.0, (cols - 6) / (2.0 * char_aspect))
        radius = min(max_ry, max_rx_as_ry)

    height = max(12, int(round(radius * 2)))
    if height % 2 == 1:
        height += 1
    width = max(24, int(round(radius * 2 * char_aspect)))
    if width % 2 == 1:
        width += 1
    return width, height


def render_scene(
    cols: int,
    rows: int,
    rot_rad: float,
    m_whale: float,
    radius: Optional[float] = None,
    char_aspect: float = DEFAULT_CHAR_ASPECT,
    center_vertical: bool = True,
    canvas: Optional[Canvas] = None,
) -> List[str]:
    """Render a centered frame into a fixed-size Canvas and return padded lines."""
    if canvas is None:
        width, height = _canvas_dimensions(cols, rows, radius=radius, char_aspect=char_aspect)
        canvas = Canvas(width, height)
    else:
        canvas.clear()
        width, height = canvas.width, canvas.height

    cy = (height - 1) / 2.0
    cx = (width - 1) / 2.0
    norm_ry = height / 2.0
    norm_rx = width / 2.0
    border_thickness = max(0.055, 0.65 / norm_ry)

    for row in range(height):
        ny = (row - cy) / norm_ry
        for col in range(width):
            ch = sample_frame(
                (col - cx) / norm_rx,
                ny,
                rot_rad=rot_rad,
                m_whale=m_whale,
                border_thickness=border_thickness,
            )
            if ch != canvas.fill:
                canvas.set(col, row, ch)

    art_lines = canvas.to_lines()
    left_pad = max(0, (cols - width) // 2)
    top_pad = max(0, (rows - len(art_lines)) // 2) if center_vertical else 0

    centered: List[str] = [""] * top_pad
    pad_str = " " * left_pad
    for line in art_lines:
        centered.append(f"{pad_str}{line}" if line else "")
    return centered


def get_terminal_size() -> Tuple[int, int]:
    size = shutil.get_terminal_size(fallback=(80, 24))
    return size.columns, size.lines


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Animate Yin-Yang morphing into two circling overhead whales."
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=18.0,
        help="Frames per second (default: 18).",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=10.0,
        help="Seconds for the Yin-Yang -> overhead whales morph (default: 10).",
    )
    parser.add_argument(
        "--radius",
        type=float,
        default=None,
        help="Vertical half-height in terminal rows (auto-fit if omitted).",
    )
    parser.add_argument(
        "--aspect",
        type=float,
        default=DEFAULT_CHAR_ASPECT,
        help="Character height-to-width ratio (default: 2.0).",
    )
    parser.add_argument(
        "--stages",
        action="store_true",
        help="Print key static snapshots of the animation and exit.",
    )
    args = parser.parse_args()

    if args.stages:
        cols, rows = get_terminal_size()
        stages = [
            ("Stage 1: Static Yin-Yang", 0.0, 0.0),
            ("Stage 2: Morphing Yin-Yang -> Whales", 0.9, 0.55),
            ("Stage 3: Two Overhead Whales Circling (0 deg)", 0.0, 1.0),
            ("Stage 4: Two Overhead Whales Circling (60 deg)", math.radians(60), 1.0),
            ("Stage 5: Two Overhead Whales Circling (120 deg)", math.radians(120), 1.0),
        ]
        for title, rot, mw in stages:
            print(f"=== {title} ===")
            lines = render_scene(
                cols,
                rows,
                rot_rad=rot,
                m_whale=mw,
                radius=args.radius or 10.0,
                char_aspect=args.aspect,
                center_vertical=False,
            )
            print("\n".join(lines))
            print()
        return

    frame_dt = 1.0 / max(1.0, args.fps)
    start = time.monotonic()
    cols, rows = get_terminal_size()
    cw, ch_h = _canvas_dimensions(cols, rows, radius=args.radius, char_aspect=args.aspect)
    canvas = Canvas(cw, ch_h)

    if sys.stdout.isatty():
        sys.stdout.write("\033[?25l\033[2J")
        sys.stdout.flush()

    try:
        while True:
            t0 = time.monotonic()
            elapsed = t0 - start
            cols, rows = get_terminal_size()
            nw, nh = _canvas_dimensions(cols, rows, radius=args.radius, char_aspect=args.aspect)
            if nw != canvas.width or nh != canvas.height:
                canvas = Canvas(nw, nh)

            rot_rad, m_whale = timeline_params(elapsed, morph_end=args.duration)
            lines = render_scene(
                cols,
                rows,
                rot_rad=rot_rad,
                m_whale=m_whale,
                radius=args.radius,
                char_aspect=args.aspect,
                canvas=canvas,
            )
            while len(lines) < rows - 1:
                lines.append("")
            frame_str = "\033[H" + "\033[K\n".join(lines[: rows - 1]) + "\033[K"
            sys.stdout.write(frame_str)
            sys.stdout.flush()

            sleep_for = frame_dt - (time.monotonic() - t0)
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass
    finally:
        if sys.stdout.isatty():
            sys.stdout.write("\033[?25h\033[0m\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
