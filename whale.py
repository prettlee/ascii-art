"""Static centered Whale ASCII art with selectable style presets."""

from __future__ import annotations

import argparse
import math
import shutil
import sys
from typing import Dict, List, Optional, Tuple


DEFAULT_CHAR_ASPECT = 2.0
PRESETS = ("arched", "spout", "orca", "overhead")


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _dist_to_segment(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> Tuple[float, float]:
    """Return (distance, parameter t in [0, 1]) from point P to segment AB."""
    abx = bx - ax
    aby = by - ay
    denom = abx * abx + aby * aby
    if denom <= 1e-12:
        return math.hypot(px - ax, py - ay), 0.0
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / denom))
    cx = ax + t * abx
    cy = ay + t * aby
    return math.hypot(px - cx, py - cy), t


def _sample_arched(
    nx: float,
    ny: float,
    arc_deg: float,
    edge_softness: float,
) -> str:
    """Option 1: Arched humpback-style side profile with swept flipper."""
    tilt = math.radians(16.0)
    cos_t, sin_t = math.cos(tilt), math.sin(tilt)
    px = (nx * cos_t - ny * sin_t) * 0.88
    py = (nx * sin_t + ny * cos_t) * 0.88

    arc_rad = math.radians(arc_deg)
    spine_radius = 0.62 / max(0.25, math.sin(arc_rad * 0.5))
    arc_cy = spine_radius * math.cos(arc_rad * 0.30) - 0.04

    vx, vy = px, py - arc_cy
    r = math.hypot(vx, vy)
    theta = math.atan2(vx, -vy)
    theta_head = -arc_rad * 0.5
    s = (theta - theta_head) / arc_rad
    d = r - spine_radius

    s_body_end = 0.78
    s_clamped = max(0.0, min(s_body_end, s))
    theta_c = theta_head + s_clamped * arc_rad
    sx = spine_radius * math.sin(theta_c)
    sy = arc_cy - spine_radius * math.cos(theta_c)
    dist_spine = math.hypot(px - sx, py - sy)

    if s_clamped < 0.22:
        u = s_clamped / 0.22
        body_r = 0.27 * math.sqrt(max(0.0, 1.0 - (1.0 - u) ** 2))
    else:
        u = (s_clamped - 0.22) / (s_body_end - 0.22)
        body_r = 0.27 * (1.0 - 0.78 * _smoothstep(0.0, 1.0, u))

    body_sdf = dist_spine - (body_r * 0.86 if (0.0 <= s <= s_body_end and d < 0.0) else body_r)

    # Tail flukes
    base_theta = theta_head + 0.76 * arc_rad
    bx = spine_radius * math.sin(base_theta)
    by = arc_cy - spine_radius * math.cos(base_theta)
    tx, ty = math.cos(base_theta), math.sin(base_theta)
    nx_dir, ny_dir = math.sin(base_theta), -math.cos(base_theta)
    dx_b, dy_b = px - bx, py - by
    u_tail = dx_b * tx + dy_b * ty
    av = abs(dx_b * nx_dir + dy_b * ny_dir)
    d_blade, blade_t = _dist_to_segment(u_tail, av, 0.02, 0.015, 0.22, 0.26)
    blade_r = 0.072 * (1.0 - 0.65 * blade_t) + 0.022
    fluke_sdf = max(d_blade - blade_r, u_tail - (0.13 + 0.55 * av))

    # Low swept dorsal fin
    fin_theta = theta_head + 0.52 * arc_rad
    fx0 = (spine_radius + 0.04) * math.sin(fin_theta)
    fy0 = arc_cy - (spine_radius + 0.04) * math.cos(fin_theta)
    fx1 = (spine_radius + 0.24) * math.sin(fin_theta + 0.14)
    fy1 = arc_cy - (spine_radius + 0.24) * math.cos(fin_theta + 0.14)
    d_dorsal, dorsal_t = _dist_to_segment(px, py, fx0, fy0, fx1, fy1)
    dorsal_sdf = d_dorsal - (0.068 * (1.0 - 0.72 * dorsal_t))

    # Pectoral flipper
    pec_theta = theta_head + 0.30 * arc_rad
    px0 = (spine_radius - 0.11) * math.sin(pec_theta)
    py0 = arc_cy - (spine_radius - 0.11) * math.cos(pec_theta)
    px1 = (spine_radius - 0.40) * math.sin(pec_theta + 0.30)
    py1 = arc_cy - (spine_radius - 0.40) * math.cos(pec_theta + 0.30)
    d_pec, pec_t = _dist_to_segment(px, py, px0, py0, px1, py1)
    pec_sdf = d_pec - (0.072 * (1.0 - 0.65 * pec_t))

    fin_sdf = min(fluke_sdf, dorsal_sdf, pec_sdf)
    sdf = min(body_sdf, fin_sdf)

    eye_theta = theta_head + 0.12 * arc_rad
    ex = (spine_radius - 0.015) * math.sin(eye_theta)
    ey = arc_cy - (spine_radius - 0.015) * math.cos(eye_theta)
    if sdf > 0.0:
        return " "
    if math.hypot(px - ex, py - ey) <= 0.036:
        return " "
    if body_sdf <= fin_sdf + 0.015:
        if 0.02 < s < 0.14 and -0.17 < d < -0.115:
            return "-"
        if 0.12 <= s <= 0.68 and d < -0.055:
            return ":"
    if sdf >= -edge_softness:
        return "#"
    return "@"


def _sample_spout(
    nx: float,
    ny: float,
    arc_deg: float,
    edge_softness: float,
) -> str:
    """Option 2: Classic rounded-head whale with upturned tail and water spout."""
    # Shift whale slightly down so the blowhole spout sits comfortably above it
    px = nx * 0.90
    py = (ny - 0.14) * 0.90

    # Gentle S-curve spine from left head (-0.52, -0.02) to right tail (+0.48, -0.10)
    # Using a curved polynomial spine y_spine(x)
    x_head, x_tail = -0.52, 0.46
    u = max(0.0, min(1.0, (px - x_head) / (x_tail - x_head)))
    # Spine sags gently in the middle and lifts toward the tail
    spine_y = -0.03 + 0.15 * math.sin(math.pi * u) - 0.12 * (u ** 2)
    dist_spine = math.hypot(px - (x_head + u * (x_tail - x_head)), py - spine_y)

    # Big tall rounded head (u < 0.34), tapering smoothly to narrow peduncle
    if u < 0.30:
        t_h = u / 0.30
        body_r = 0.31 * math.sqrt(max(0.0, 1.0 - (1.0 - t_h) ** 2.2))
    else:
        t_b = (u - 0.30) / 0.70
        body_r = 0.31 * (1.0 - 0.80 * _smoothstep(0.0, 1.0, t_b))

    # Give a tall, slightly boxy forehead and flatter bottom belly
    d_vert = py - spine_y
    if d_vert > 0.0 and u < 0.45:
        body_sdf = dist_spine - body_r * 0.82
    else:
        body_sdf = dist_spine - body_r

    # Upturned tail flukes anchored at (0.43, -0.10), angled up-right
    tx0, ty0 = 0.43, -0.10
    d_f1, ft1 = _dist_to_segment(px, py, tx0, ty0, 0.38, -0.42)
    d_f2, ft2 = _dist_to_segment(px, py, tx0, ty0, 0.72, -0.25)
    fluke1 = d_f1 - (0.088 * (1.0 - 0.70 * ft1) + 0.016)
    fluke2 = d_f2 - (0.088 * (1.0 - 0.70 * ft2) + 0.016)
    fluke_sdf = min(fluke1, fluke2)

    # Small side pectoral fin tucked below chest
    d_pec, pt = _dist_to_segment(px, py, -0.18, 0.14, 0.01, 0.40)
    pec_sdf = d_pec - (0.078 * (1.0 - 0.62 * pt))

    fin_sdf = min(fluke_sdf, pec_sdf)
    sdf = min(body_sdf, fin_sdf)

    # Water spout fountain above blowhole at (-0.28, -0.34)
    if sdf > 0.02:
        bx, by = -0.26, -0.34
        # Central rising stream
        d_stem, st_t = _dist_to_segment(px, py, bx, by, bx, by - 0.34)
        if d_stem < 0.032 and -0.70 < py < by - 0.02:
            return "|"
        # Left & right arching water droplets
        for side in (-1.0, 1.0):
            dx_s = (px - bx) * side
            if 0.03 < dx_s < 0.28:
                arc_y = by - 0.35 + 3.2 * (dx_s - 0.13) ** 2
                if abs(py - arc_y) < 0.038:
                    return "~" if dx_s < 0.18 else "."
        return " "

    if sdf > 0.0:
        return " "

    # Eye
    if math.hypot(px - (-0.36), py - 0.02) <= 0.042:
        return " "

    # Happy curved smile line on front-lower jaw (only inside body)
    in_torso = body_sdf < fin_sdf
    if in_torso:
        if -0.54 < px < -0.34 and 0.09 < py < 0.15:
            return "-"
        if -0.45 < px < 0.26 and py > spine_y + 0.07:
            return "=" if int((px + 1.0) * 14) % 2 == 0 else ":"

    if sdf >= -edge_softness:
        return "#"
    return "@"


def _sample_orca(
    nx: float,
    ny: float,
    arc_deg: float,
    edge_softness: float,
) -> str:
    """Option 3: Sleek, tightly curved crescent Orca (built for Yin-Yang pairing)."""
    tilt = math.radians(18.0)
    cos_t, sin_t = math.cos(tilt), math.sin(tilt)
    px = (nx * cos_t - ny * sin_t) * 0.90
    py = (nx * sin_t + ny * cos_t) * 0.90

    arc_rad = math.radians(max(arc_deg, 145.0))
    spine_radius = 0.56 / max(0.25, math.sin(arc_rad * 0.5))
    arc_cy = spine_radius * math.cos(arc_rad * 0.35) - 0.04

    vx, vy = px, py - arc_cy
    r = math.hypot(vx, vy)
    theta = math.atan2(vx, -vy)
    theta_head = -arc_rad * 0.5
    s = (theta - theta_head) / arc_rad
    d = r - spine_radius

    s_body_end = 0.78
    s_clamped = max(0.0, min(s_body_end, s))
    theta_c = theta_head + s_clamped * arc_rad
    sx = spine_radius * math.sin(theta_c)
    sy = arc_cy - spine_radius * math.cos(theta_c)
    dist_spine = math.hypot(px - sx, py - sy)

    # Sleeker, more hydrodynamic snout than humpback
    if s_clamped < 0.24:
        u = s_clamped / 0.24
        body_r = 0.24 * math.sqrt(max(0.0, 1.0 - (1.0 - u) ** 1.7))
    else:
        u = (s_clamped - 0.24) / (s_body_end - 0.24)
        body_r = 0.24 * (1.0 - 0.80 * _smoothstep(0.0, 1.0, u))

    body_sdf = dist_spine - body_r

    # Crescent tail flukes
    base_theta = theta_head + 0.76 * arc_rad
    bx = spine_radius * math.sin(base_theta)
    by = arc_cy - spine_radius * math.cos(base_theta)
    tx, ty = math.cos(base_theta), math.sin(base_theta)
    nx_dir, ny_dir = math.sin(base_theta), -math.cos(base_theta)
    dx_b, dy_b = px - bx, py - by
    u_tail = dx_b * tx + dy_b * ty
    av = abs(dx_b * nx_dir + dy_b * ny_dir)
    d_blade, blade_t = _dist_to_segment(u_tail, av, 0.01, 0.01, 0.20, 0.24)
    blade_r = 0.068 * (1.0 - 0.72 * blade_t) + 0.018
    fluke_sdf = max(d_blade - blade_r, u_tail - (0.12 + 0.55 * av))

    # Tall iconic Orca dorsal fin
    fin_theta = theta_head + 0.45 * arc_rad
    fx0 = (spine_radius + 0.05) * math.sin(fin_theta)
    fy0 = arc_cy - (spine_radius + 0.05) * math.cos(fin_theta)
    fx1 = (spine_radius + 0.34) * math.sin(fin_theta + 0.14)
    fy1 = arc_cy - (spine_radius + 0.34) * math.cos(fin_theta + 0.14)
    d_dorsal, dorsal_t = _dist_to_segment(px, py, fx0, fy0, fx1, fy1)
    dorsal_sdf = d_dorsal - (0.075 * (1.0 - 0.78 * dorsal_t))

    # Rounded Orca paddle flipper
    pec_theta = theta_head + 0.28 * arc_rad
    px0 = (spine_radius - 0.09) * math.sin(pec_theta)
    py0 = arc_cy - (spine_radius - 0.09) * math.cos(pec_theta)
    px1 = (spine_radius - 0.31) * math.sin(pec_theta + 0.22)
    py1 = arc_cy - (spine_radius - 0.31) * math.cos(pec_theta + 0.22)
    d_pec, pec_t = _dist_to_segment(px, py, px0, py0, px1, py1)
    pec_sdf = d_pec - (0.082 * (1.0 - 0.45 * pec_t))

    fin_sdf = min(fluke_sdf, dorsal_sdf, pec_sdf)
    sdf = min(body_sdf, fin_sdf)

    if sdf > 0.0:
        return " "

    # Classic Orca eye patch (oval white spot above/behind eye)
    patch_theta = theta_head + 0.16 * arc_rad
    patch_x = (spine_radius + 0.06) * math.sin(patch_theta)
    patch_y = arc_cy - (spine_radius + 0.06) * math.cos(patch_theta)
    if math.hypot((px - patch_x) * 0.72, (py - patch_y) * 1.35) <= 0.052:
        return "."

    # Eye
    eye_theta = theta_head + 0.10 * arc_rad
    ex = (spine_radius - 0.02) * math.sin(eye_theta)
    ey = arc_cy - (spine_radius - 0.02) * math.cos(eye_theta)
    if math.hypot(px - ex, py - ey) <= 0.032:
        return " "

    # White chin & ventral belly sweep
    if body_sdf <= fin_sdf + 0.015 and 0.06 <= s <= 0.65 and d < -0.055:
        return "."

    if sdf >= -edge_softness:
        return "#"
    return "@"


def _sample_overhead(
    nx: float,
    ny: float,
    arc_deg: float,
    edge_softness: float,
) -> str:
    """Option 4: Top-down (overhead) gliding whale with twin pectoral flippers."""
    # Curved swimming S-arc seen from directly above
    tilt = math.radians(15.0)
    cos_t, sin_t = math.cos(tilt), math.sin(tilt)
    px = (nx * cos_t - ny * sin_t) * 0.90
    py = (nx * sin_t + ny * cos_t) * 0.90

    arc_rad = math.radians(max(arc_deg, 100.0))
    spine_radius = 0.66 / max(0.25, math.sin(arc_rad * 0.5))
    arc_cy = spine_radius * math.cos(arc_rad * 0.35) - 0.05

    vx, vy = px, py - arc_cy
    r = math.hypot(vx, vy)
    theta = math.atan2(vx, -vy)
    theta_head = -arc_rad * 0.5
    s = (theta - theta_head) / arc_rad
    d = r - spine_radius  # + outer side, - inner side

    s_body_end = 0.80
    s_clamped = max(0.0, min(s_body_end, s))
    theta_c = theta_head + s_clamped * arc_rad
    sx = spine_radius * math.sin(theta_c)
    sy = arc_cy - spine_radius * math.cos(theta_c)
    dist_spine = math.hypot(px - sx, py - sy)

    if s_clamped < 0.22:
        u = s_clamped / 0.22
        body_r = 0.24 * math.sqrt(max(0.0, 1.0 - (1.0 - u) ** 2))
    else:
        u = (s_clamped - 0.22) / (s_body_end - 0.22)
        body_r = 0.24 * (1.0 - 0.78 * _smoothstep(0.0, 1.0, u))

    body_sdf = dist_spine - body_r

    # Twin symmetrical pectoral flippers (outer and inner) at s = 0.28
    pec_theta = theta_head + 0.28 * arc_rad
    # Outer flipper sweeping outward and backward
    ox0 = (spine_radius + 0.06) * math.sin(pec_theta)
    oy0 = arc_cy - (spine_radius + 0.06) * math.cos(pec_theta)
    ox1 = (spine_radius + 0.44) * math.sin(pec_theta + 0.30)
    oy1 = arc_cy - (spine_radius + 0.44) * math.cos(pec_theta + 0.30)
    d_out, ot = _dist_to_segment(px, py, ox0, oy0, ox1, oy1)
    outer_pec = d_out - (0.072 * (1.0 - 0.68 * ot))

    # Inner flipper sweeping inward and backward
    ix0 = (spine_radius - 0.06) * math.sin(pec_theta)
    iy0 = arc_cy - (spine_radius - 0.06) * math.cos(pec_theta)
    ix1 = (spine_radius - 0.38) * math.sin(pec_theta + 0.36)
    iy1 = arc_cy - (spine_radius - 0.38) * math.cos(pec_theta + 0.36)
    d_in, it = _dist_to_segment(px, py, ix0, iy0, ix1, iy1)
    inner_pec = d_in - (0.072 * (1.0 - 0.68 * it))

    # Broad horizontal fan-shaped tail fluke at s = 0.78
    base_theta = theta_head + 0.78 * arc_rad
    bx = spine_radius * math.sin(base_theta)
    by = arc_cy - spine_radius * math.cos(base_theta)
    tx, ty = math.cos(base_theta), math.sin(base_theta)
    nx_dir, ny_dir = math.sin(base_theta), -math.cos(base_theta)
    dx_b, dy_b = px - bx, py - by
    u_tail = dx_b * tx + dy_b * ty
    av = abs(dx_b * nx_dir + dy_b * ny_dir)
    d_blade, blade_t = _dist_to_segment(u_tail, av, 0.01, 0.01, 0.18, 0.28)
    blade_r = 0.072 * (1.0 - 0.65 * blade_t) + 0.02
    fluke_sdf = max(d_blade - blade_r, u_tail - (0.11 + 0.48 * av))

    sdf = min(body_sdf, outer_pec, inner_pec, fluke_sdf)
    if sdf > 0.0:
        return " "

    # Twin blowhole slits on top of head around s = 0.16
    bh_theta = theta_head + 0.16 * arc_rad
    bhx = spine_radius * math.sin(bh_theta)
    bhy = arc_cy - spine_radius * math.cos(bh_theta)
    if math.hypot(px - bhx, py - bhy) <= 0.036:
        return "o"

    # Dorsal ridge highlight running down the center of the back
    if body_sdf < min(outer_pec, inner_pec, fluke_sdf) and 0.22 < s < 0.74 and abs(d) < 0.032:
        return ":"

    if sdf >= -edge_softness:
        return "#"
    return "@"


PRESET_SAMPLERS = {
    "arched": _sample_arched,
    "spout": _sample_spout,
    "orca": _sample_orca,
    "overhead": _sample_overhead,
}

PRESET_DESCRIPTIONS: Dict[str, str] = {
    "arched": "Arched humpback (side profile, long pectoral fin, ribbed belly)",
    "spout": "Classic whale with water spout (rounded head, smile, upturned tail)",
    "orca": "Sleek crescent orca (tall dorsal fin, eye patch, tight Yin-Yang curve)",
    "overhead": "Top-down gliding whale (twin pectoral flippers, blowhole, broad fluke)",
}


def sample_whale(
    nx: float,
    ny: float,
    preset: str = "arched",
    arc_deg: float = 120.0,
    edge_softness: float = 0.022,
) -> str:
    """Return the ASCII character for normalized coordinates (nx, ny)."""
    sampler = PRESET_SAMPLERS[preset]
    return sampler(nx, ny, arc_deg, edge_softness)


def render_whale(
    cols: int,
    rows: int,
    preset: str = "arched",
    radius: Optional[float] = None,
    char_aspect: float = DEFAULT_CHAR_ASPECT,
    arc_deg: float = 120.0,
    center_vertical: bool = True,
) -> List[str]:
    """Render a centered static whale into a list of text lines."""
    if radius is None:
        max_ry = max(6.0, (rows - 4) / 2.0)
        max_rx_as_ry = max(6.0, (cols - 6) / (2.0 * char_aspect))
        radius = min(max_ry, max_rx_as_ry)

    height = max(14, int(round(radius * 2)))
    if height % 2 == 1:
        height += 1
    width = max(28, int(round(radius * 2 * char_aspect)))
    if width % 2 == 1:
        width += 1

    cy = (height - 1) / 2.0
    cx = (width - 1) / 2.0
    norm_ry = height / 2.0
    norm_rx = width / 2.0
    edge_softness = max(0.016, 0.28 / norm_ry)

    art_lines: List[str] = []
    for row in range(height):
        ny = (row - cy) / norm_ry
        chars = [
            sample_whale(
                (col - cx) / norm_rx,
                ny,
                preset=preset,
                arc_deg=arc_deg,
                edge_softness=edge_softness,
            )
            for col in range(width)
        ]
        art_lines.append("".join(chars).rstrip())

    while art_lines and not art_lines[0]:
        art_lines.pop(0)
    while art_lines and not art_lines[-1]:
        art_lines.pop()

    max_line_len = max((len(l) for l in art_lines), default=0)
    min_indent = min(
        (len(l) - len(l.lstrip()) for l in art_lines if l.strip()), default=0
    )
    drawn_width = max_line_len - min_indent
    left_pad = max(0, (cols - drawn_width) // 2)
    top_pad = max(0, (rows - len(art_lines)) // 2) if center_vertical else 0

    centered: List[str] = [""] * top_pad
    pad_str = " " * left_pad
    for line in art_lines:
        stripped = line[min_indent:] if len(line) > min_indent else ""
        centered.append(f"{pad_str}{stripped}" if stripped else "")
    return centered


def get_terminal_size() -> Tuple[int, int]:
    size = shutil.get_terminal_size(fallback=(80, 24))
    return size.columns, size.lines


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Display static Whale ASCII art centered in the terminal."
    )
    parser.add_argument(
        "--preset",
        choices=PRESETS,
        default="arched",
        help="Whale style preset (default: arched).",
    )
    parser.add_argument(
        "--gallery",
        action="store_true",
        help="Display all whale style presets one after another.",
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
        "--arc",
        type=float,
        default=120.0,
        help="Body curvature in degrees (default: 120).",
    )
    parser.add_argument(
        "--no-clear",
        action="store_true",
        help="Do not clear the terminal screen before printing.",
    )
    args = parser.parse_args()

    cols, rows = get_terminal_size()

    if args.gallery:
        for idx, name in enumerate(PRESETS, start=1):
            print(f"=== Option {idx}: {name} — {PRESET_DESCRIPTIONS[name]} ===")
            lines = render_whale(
                cols,
                rows,
                preset=name,
                radius=args.radius or 10.0,
                char_aspect=args.aspect,
                arc_deg=args.arc,
                center_vertical=False,
            )
            print("\n".join(lines))
            print()
        return

    lines = render_whale(
        cols,
        rows,
        preset=args.preset,
        radius=args.radius,
        char_aspect=args.aspect,
        arc_deg=args.arc,
    )

    if not args.no_clear and sys.stdout.isatty():
        sys.stdout.write("\033[2J\033[H")

    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
