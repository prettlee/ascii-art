"""Animated Blinking Green Eye -> Pupil Zoom -> Yin-Yang -> Two Circling Overhead Whales."""

from __future__ import annotations

import argparse
import math
import random
import shutil
import sys
import time
from typing import List, Optional, Tuple


DEFAULT_CHAR_ASPECT = 2.0

# ANSI 256-color codes (with pitch-black 16 background)
BG_BLACK = "\033[48;5;16m"
RESET = "\033[0m"
FG_WHITE = "\033[38;5;255m"
FG_GLOW_CORE = "\033[1;38;5;231m"
FG_GLOW_HALO = "\033[38;5;194m"
FG_SILVER = "\033[38;5;250m"
FG_GRAY = "\033[38;5;242m"
# Fire palette (bright orange / ember / gold)
FG_FIRE_BRIGHT = "\033[38;5;208m"
FG_FIRE_EDGE = "\033[38;5;202m"
FG_FIRE_GOLD = "\033[38;5;220m"
FG_FIRE_SPARK = "\033[38;5;228m"
# Ice palette (icy blue / glacier / frost)
FG_ICE_BRIGHT = "\033[38;5;117m"
FG_ICE_EDGE = "\033[38;5;39m"
FG_ICE_FROST = "\033[38;5;195m"
FG_ICE_DEEP = "\033[38;5;75m"
# Eye & animal-skin green palette
FG_GREEN_DARK = "\033[38;5;22m"
FG_GREEN_SKIN = "\033[38;5;23m"
FG_GREEN_MID = "\033[38;5;28m"
FG_GREEN_RICH = "\033[38;5;34m"
FG_GREEN_BRIGHT = "\033[38;5;46m"
FG_GREEN_GLOW = "\033[38;5;82m"
FG_GREEN_MINT = "\033[38;5;120m"
FG_SCLERA = "\033[38;5;65m"


class Canvas:
    """Fixed-size 2D character + color buffer reused across animation frames."""

    def __init__(self, width: int, height: int, fill: str = " ") -> None:
        self.width = width
        self.height = height
        self.fill = fill
        self.grid: List[List[str]] = [[fill] * width for _ in range(height)]
        self.colors: List[List[str]] = [[""] * width for _ in range(height)]

    def clear(self) -> None:
        fill = self.fill
        for r in range(self.height):
            self.grid[r][:] = [fill] * self.width
            self.colors[r][:] = [""] * self.width

    def set(self, col: int, row: int, ch: str, color: str = "") -> None:
        if 0 <= col < self.width and 0 <= row < self.height:
            self.grid[row][col] = ch
            self.colors[row][col] = color

    def to_lines(self, use_color: bool = False) -> List[str]:
        if not use_color:
            return ["".join(row).rstrip() for row in self.grid]

        lines: List[str] = []
        for r in range(self.height):
            chars = self.grid[r]
            cols = self.colors[r]
            parts: List[str] = [BG_BLACK]
            last_color = ""
            for c in range(self.width):
                color = cols[c]
                if color != last_color:
                    parts.append(color if color else FG_WHITE)
                    last_color = color
                parts.append(chars[c])
            parts.append(RESET)
            lines.append("".join(parts))
        return lines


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
    """Evaluate one overhead whale in co-rotating space (head near top, body wrapping left)."""
    spine_r = _lerp(0.50, 0.57, m_whale)
    arc_rad = _lerp(2.70, 2.24, m_whale)
    theta_head = _lerp(0.20, 0.16, m_whale)

    theta = math.atan2(ux, -uy)
    mid_theta = theta_head - arc_rad * 0.5
    rel_theta = (theta - mid_theta + math.pi) % (2.0 * math.pi) - math.pi
    theta_unwrapped = mid_theta + rel_theta

    s = (theta_head - theta_unwrapped) / arc_rad
    r = math.hypot(ux, uy)
    d = r - spine_r

    # Main body & rounded head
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
    fin_grow = _smoothstep(0.20, 0.92, m_whale)

    # Broad horizontal tail fluke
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

    # Twin symmetrical pectoral flippers
    outer_fin_sdf = 1e9
    inner_fin_sdf = 1e9
    if fin_grow > 0.01:
        pec_theta = theta_head - 0.30 * arc_rad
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


def _sample_yin_yang_whales(
    nx: float,
    ny: float,
    rot_rad: float,
    m_whale: float,
    border_thickness: float = 0.055,
) -> Tuple[str, str]:
    """Sample the Yin-Yang / 2-whales coordinate space, returning (char, ansi_color)."""
    ca = math.cos(-rot_rad)
    sa = math.sin(-rot_rad)
    ux = nx * ca - ny * sa
    uy = nx * sa + ny * ca

    if m_whale <= 0.001:
        r = math.hypot(ux, uy)
        if r > 1.0:
            return " ", ""
        inner_r = 1.0 - border_thickness
        if r >= inner_r:
            return "#", FG_SILVER
        return ("@", FG_WHITE) if _yin_yang_is_yang(ux / inner_r, uy / inner_r) else (" ", "")

    sdf1, b1, f1, s1, d1, bh1 = _single_overhead_whale(ux, uy, m_whale)
    sdf2, b2, f2, s2, d2, bh2 = _single_overhead_whale(-ux, -uy, m_whale)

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
            return ("#", FG_SILVER) if m_whale < 0.30 else ("+", FG_GRAY)

        dot_r = 0.16 * (1.0 - _smoothstep(0.0, 0.55, m_whale))
        if dot_r > 0.015:
            if math.hypot(ix, iy + 0.5) <= dot_r:
                return " ", ""
            if math.hypot(ix, iy - 0.5) <= dot_r:
                return ("@", FG_WHITE) if m_whale < 0.35 else ("+", FG_ICE_EDGE)

    edge_w = _lerp(0.040, 0.025, m_whale)

    # Whale 1: Fire (transitions from white Yin-Yang -> bright orange/gold/ember)
    if sdf1 <= 0.0 and sdf1 <= sdf2:
        if bh1:
            return "o", FG_FIRE_SPARK
        if m_whale > 0.5 and b1 < f1 and 0.22 < s1 < 0.62 and abs(d1) < 0.025:
            return ":", FG_FIRE_GOLD
        if sdf1 >= -edge_w and m_whale > 0.25:
            return "#", FG_FIRE_EDGE if m_whale > 0.45 else FG_SILVER
        if m_whale > 0.45:
            return "@", FG_FIRE_BRIGHT
        if m_whale > 0.25:
            return "@", FG_FIRE_GOLD
        return "@", FG_WHITE

    # Whale 2: Ice (emerges from dark half -> icy blue/glacier/frost)
    if sdf2 <= 0.0:
        if m_whale < 0.18:
            return " ", ""
        if bh2:
            return "@", FG_ICE_FROST
        if m_whale > 0.5 and b2 < f2 and 0.22 < s2 < 0.62 and abs(d2) < 0.025:
            return ":", FG_ICE_FROST
        if sdf2 >= -edge_w:
            if m_whale > 0.45:
                return "+", FG_ICE_EDGE
            if m_whale > 0.30:
                return "+", FG_ICE_DEEP
            return ".", FG_GRAY
        if m_whale > 0.45:
            return "~", FG_ICE_BRIGHT
        return ".", FG_ICE_DEEP if m_whale > 0.30 else FG_GRAY

    return " ", ""


def _init_particles(seed: int = 77, count: int = 56) -> List[Tuple[float, float, float, float, float, float, float]]:
    """Generate seeded peripheral particles: (angle, r_start, r_end, speed, phase, freq, t_phase)."""
    rng = random.Random(seed)
    particles = []
    for _ in range(count):
        particles.append((
            rng.uniform(0.0, 2.0 * math.pi),
            rng.uniform(1.42, 1.98),
            rng.uniform(0.62, 0.88),
            rng.uniform(0.14, 0.28),
            rng.uniform(0.0, 1.0),
            rng.uniform(2.6, 5.8),
            rng.uniform(0.0, 2.0 * math.pi),
        ))
    return particles


_PARTICLES = _init_particles()


def _sample_animal_skin(ex: float, ey: float, eye_w: float, lid_y: float, zoom: float) -> Tuple[str, str]:
    """Render close-up green animal scale/fur texture around the eye socket."""
    bg_vis = 1.0 - _smoothstep(1.9, 3.6, zoom)
    if bg_vis <= 0.04:
        return " ", ""

    # Elliptical distance around the eye socket
    socket_r = math.hypot(ex / eye_w, ey / 0.72)
    d_socket = socket_r - 1.0

    # Brow/lid scale fold right around the eye socket
    if d_socket < 0.22:
        ridge = math.sin(d_socket * 38.0 + math.sin(ex * 5.0) * 1.4)
        if ridge > 0.35:
            ch = "~" if abs(ex) < eye_w * 0.7 else ("/" if ex * ey > 0 else "\\")
            return ch, FG_GREEN_MID if bg_vis > 0.5 else FG_GREEN_DARK
        if ridge > -0.25:
            return ",", FG_GREEN_DARK
        return " ", ""

    # Wider close-up staggered diamond animal scales / fur tufts
    # Slight radial & organic warp so scales wrap naturally around the face
    wx = ex * 5.2 + 0.35 * math.sin(ey * 3.4)
    wy = ey * 7.4 + 0.35 * math.cos(ex * 2.6)
    row_idx = math.floor(wy)
    fx = (wx + (0.5 if int(row_idx) % 2 else 0.0)) % 1.0
    fy = wy % 1.0

    # Distance from staggered diamond scale boundary
    diamond = abs(fx - 0.5) + abs(fy - 0.5)
    # Organic variation per scale cell
    cell_var = 0.5 + 0.5 * math.sin(math.floor(wx) * 12.9898 + row_idx * 78.233)

    if diamond > 0.76:
        # Scale rim / fur contour
        if fx < 0.42:
            ch = "/" if fy < 0.5 else "\\"
        elif fx > 0.58:
            ch = "\\" if fy < 0.5 else "/"
        else:
            ch = "v" if fy > 0.5 else "^"
        col = FG_GREEN_MID if (cell_var > 0.65 and bg_vis > 0.55) else FG_GREEN_DARK
        return ch, col
    if diamond > 0.48 and cell_var > 0.35:
        return ("~" if cell_var > 0.72 else ":"), FG_GREEN_SKIN
    if cell_var > 0.78:
        return ".", FG_GREEN_DARK
    return " ", ""


def sample_scene(
    nx: float,
    ny: float,
    max_nx: float,
    zoom: float,
    blink_open: float,
    rot_rad: float,
    m_whale: float,
    border_thickness: float = 0.055,
) -> Tuple[str, str]:
    """Sample a pixel across the full Eye -> Pupil Zoom -> Yin-Yang -> Whales scene."""
    PUPIL_R = 0.22
    IRIS_R = 0.56

    # Coordinates in zoomed eye space
    ex = nx / zoom
    ey = ny / zoom
    r_eye = math.hypot(ex, ey)

    # Almond eyelid boundary in zoomed space
    eye_w = min(1.52, max(1.05, max_nx * 0.90))
    if abs(ex) <= eye_w:
        u_lid = ex / eye_w
        # Smooth almond curve; blink_open in [0, 1] closes top & bottom lids together
        lid_y = blink_open * 0.72 * (1.0 - u_lid * u_lid)
        lid_thickness = 0.065

        # Closed eyelid seam during blink peak (with green animal-skin lid above/below)
        if blink_open <= 0.06:
            if abs(ey) <= 0.045:
                return "=", FG_GREEN_RICH
            return _sample_animal_skin(ex, ey, eye_w, lid_y, zoom)

        # Outside eyelids -> close-up green animal skin & eyelashes
        if abs(ey) > lid_y:
            if 0.0 < (-ey - lid_y) < 0.09 and abs(u_lid) < 0.72 and int((ex + 3.0) * 9.0) % 2 == 0:
                return ("/" if ex < 0 else "\\"), FG_GREEN_MID
            return _sample_animal_skin(ex, ey, eye_w, lid_y, zoom)

        # Eyelid rim
        if abs(ey) >= lid_y - lid_thickness:
            return "#", FG_GREEN_RICH if ey < 0 else FG_GREEN_MID

        # --- Inside the open eye ---
        # 1. Pupil region (contains the Yin-Yang / morphing whales!)
        if r_eye <= PUPIL_R:
            px = ex / PUPIL_R
            py = ey / PUPIL_R
            ch, col = _sample_yin_yang_whales(
                px, py, rot_rad=rot_rad, m_whale=m_whale, border_thickness=border_thickness
            )
            if ch != " ":
                return ch, col
            return " ", ""

        # Fade out iris/sclera into black space as camera finishes zooming into the pupil
        iris_visibility = 1.0 - _smoothstep(2.9, 4.4, zoom)
        if iris_visibility <= 0.02:
            return " ", ""

        # 2. Massive Green Iris (radial emerald fibers)
        if r_eye <= IRIS_R:
            # Specular catchlight on upper-left iris
            if zoom < 2.6 and math.hypot(ex + 0.22, ey + 0.18) <= 0.055:
                return "*", FG_WHITE

            # Inner pupil collar
            if r_eye < PUPIL_R + 0.038:
                return "+", FG_GREEN_DARK

            # Outer limbal ring
            if r_eye > IRIS_R - 0.058:
                return "#", FG_GREEN_DARK

            ang = math.atan2(ey, ex)
            fiber = 0.5 + 0.5 * math.sin(18.0 * ang + 1.8 * math.sin(7.0 * ang + r_eye * 9.0))
            radial_fade = 1.0 - abs((r_eye - PUPIL_R) / (IRIS_R - PUPIL_R) - 0.45) * 0.7

            abs_c, abs_s = abs(math.cos(ang)), abs(math.sin(ang))
            if abs_c > 0.85:
                fchar = "-"
            elif abs_s > 0.85:
                fchar = "|"
            elif (ex * ey) > 0:
                fchar = "\\"
            else:
                fchar = "/"

            score = (fiber * 0.7 + radial_fade * 0.3) * iris_visibility
            if score > 0.78:
                return fchar if fiber > 0.65 else "*", FG_GREEN_GLOW
            if score > 0.58:
                return fchar, FG_GREEN_BRIGHT
            if score > 0.38:
                return fchar if fiber > 0.45 else ":", FG_GREEN_RICH
            if score > 0.18:
                return ":", FG_GREEN_MID
            return " ", ""

        # 3. Sclera (muted dark-green-tinted eye corners)
        if abs(ex) < eye_w * 0.99 and iris_visibility > 0.25:
            if ey < -lid_y * 0.55:
                return ".", FG_GREEN_DARK
            return ".", FG_SCLERA
        return " ", ""

    # Once zoomed past the pupil (zoom >= 1/PUPIL_R), the Yin-Yang / whales fill the view
    if zoom >= (1.0 / PUPIL_R) * 0.98:
        px = ex / PUPIL_R
        py = ey / PUPIL_R
        return _sample_yin_yang_whales(
            px, py, rot_rad=rot_rad, m_whale=m_whale, border_thickness=border_thickness
        )

    # Outer periphery beyond eye_w -> green animal skin texture
    return _sample_animal_skin(ex, ey, eye_w, 0.0, zoom)


def _draw_glowing_particles(
    canvas: Canvas,
    elapsed: float,
    zoom: float,
    cx: float,
    cy: float,
    scale_x: float,
    scale_y: float,
) -> None:
    """Overlay glowing bright-white pixels moving inward from the periphery."""
    vis = 1.0 - _smoothstep(2.4, 3.9, zoom)
    if vis <= 0.03:
        return

    for angle, r_start, r_end, speed, phase, freq, t_phase in _PARTICLES:
        prog = (phase + elapsed * speed) % 1.0
        # Slight inward acceleration and gentle organic drift
        r = _lerp(r_start, r_end, prog ** 1.15)
        a = angle + 0.07 * math.sin(elapsed * 1.3 + phase * 6.28)
        nx = r * math.cos(a) * 1.18 * zoom
        ny = r * math.sin(a) * 0.66 * zoom

        col = int(round(cx + nx * scale_x))
        row = int(round(cy + ny * scale_y))
        if not (0 <= col < canvas.width and 0 <= row < canvas.height):
            continue

        # Keep the eye interior, iris, and eyelid rim crisp (only glow on peripheral skin/black)
        if canvas.colors[row][col] not in ("", FG_GREEN_DARK, FG_GREEN_SKIN, FG_GREEN_MID):
            continue

        # Smooth fade in at periphery, fade out near center, plus pulsing glow
        edge_fade = _smoothstep(0.0, 0.14, prog) * (1.0 - _smoothstep(0.76, 1.0, prog))
        pulse = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(elapsed * freq + t_phase))
        glow = pulse * edge_fade * vis
        if glow < 0.16:
            continue

        # Soft 1-cell halo on surrounding cells when glowing brightly
        if glow > 0.58:
            for dc, dr in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nc, nr = col + dc, row + dr
                if 0 <= nc < canvas.width and 0 <= nr < canvas.height:
                    existing_col = canvas.colors[nr][nc]
                    # Avoid overwriting bright eye iris/pupil details
                    if existing_col in ("", FG_GREEN_DARK, FG_GREEN_SKIN, FG_GREEN_MID):
                        canvas.set(nc, nr, ".", FG_GLOW_HALO)

        if glow > 0.72:
            core_ch = "*"
        elif glow > 0.44:
            core_ch = "+"
        else:
            core_ch = "."
        canvas.set(col, row, core_ch, FG_GLOW_CORE)


def timeline_params(
    elapsed: float,
    eye_duration: float = 3.6,
    zoom_duration: float = 3.2,
    morph_duration: float = 5.6,
) -> Tuple[float, float, float, float]:
    """Map elapsed seconds -> (zoom, blink_open, rot_rad, m_whale).

    Timeline:
      0.0 -> eye_duration:           Massive green eye blinks twice
      + zoom_duration:               Smooth exponential zoom into Yin-Yang pupil
      + morph_duration:              Yin-Yang spins and morphs into 2 overhead whales
      afterwards:                    Overhead whales swim in circles forever
    """
    t_zoom_start = eye_duration
    t_morph_start = t_zoom_start + zoom_duration
    t_orbit_start = t_morph_start + morph_duration

    PUPIL_R = 0.22
    TARGET_ZOOM = 1.0 / PUPIL_R  # ~4.545x so pupil r=0.22 becomes r=1.0

    # --- 1. Blinking during eye phase ---
    blink_open = 1.0
    if elapsed < t_zoom_start:
        for b_center in (0.95, 2.35):
            dt = abs(elapsed - b_center)
            if dt < 0.24:
                # Smooth close & reopen
                blink_open = min(blink_open, _smoothstep(0.02, 0.24, dt))

    # --- 2. Exponential zoom into the pupil ---
    if elapsed <= t_zoom_start:
        zoom = 1.0
    elif elapsed < t_morph_start:
        zp = _smoothstep(t_zoom_start, t_morph_start, elapsed)
        zoom = math.exp(_lerp(0.0, math.log(TARGET_ZOOM), zp))
    else:
        zoom = TARGET_ZOOM

    # --- 3. Spin & morph Yin-Yang -> Overhead Whales ---
    if elapsed <= t_morph_start:
        rot_rad = 0.0
        m_whale = 0.0
    elif elapsed < t_orbit_start:
        mp = (elapsed - t_morph_start) / morph_duration
        # Spin ramps up smoothly during morph
        rot_rad = 2.0 * math.pi * 0.95 * (mp * mp if mp < 0.35 else (0.1225 + (mp - 0.35) * 1.35))
        m_whale = _smoothstep(0.18, 0.88, mp)
    else:
        extra = elapsed - t_orbit_start
        rot_rad = 2.0 * math.pi * (0.95 + extra * 0.22)
        m_whale = 1.0

    return zoom, blink_open, rot_rad, m_whale


def render_scene(
    cols: int,
    rows: int,
    zoom: float,
    blink_open: float,
    rot_rad: float,
    m_whale: float,
    elapsed: float = 0.0,
    radius: Optional[float] = None,
    char_aspect: float = DEFAULT_CHAR_ASPECT,
    use_color: bool = True,
    canvas: Optional[Canvas] = None,
) -> List[str]:
    """Render into a full-viewport fixed-size Canvas and return display lines."""
    target_w = max(40, cols)
    target_h = max(16, rows - 1)
    if canvas is None or canvas.width != target_w or canvas.height != target_h:
        canvas = Canvas(target_w, target_h)
    else:
        canvas.clear()

    if radius is None:
        scale_y = max(6.0, (canvas.height - 2) / 2.0)
    else:
        scale_y = radius
    scale_x = scale_y * char_aspect

    cy = (canvas.height - 1) / 2.0
    cx = (canvas.width - 1) / 2.0
    max_nx = (canvas.width / 2.0) / scale_x
    border_thickness = max(0.055, 0.65 / scale_y)

    for row in range(canvas.height):
        ny = (row - cy) / scale_y
        for col in range(canvas.width):
            nx = (col - cx) / scale_x
            ch, color = sample_scene(
                nx,
                ny,
                max_nx=max_nx,
                zoom=zoom,
                blink_open=blink_open,
                rot_rad=rot_rad,
                m_whale=m_whale,
                border_thickness=border_thickness,
            )
            if ch != canvas.fill or color:
                canvas.set(col, row, ch, color)

    _draw_glowing_particles(
        canvas,
        elapsed=elapsed,
        zoom=zoom,
        cx=cx,
        cy=cy,
        scale_x=scale_x,
        scale_y=scale_y,
    )

    return canvas.to_lines(use_color=use_color)


def get_terminal_size() -> Tuple[int, int]:
    size = shutil.get_terminal_size(fallback=(80, 24))
    return size.columns, size.lines


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Animate a blinking green eye zooming into a Yin-Yang pupil -> two circling overhead whales."
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=18.0,
        help="Frames per second (default: 18).",
    )
    parser.add_argument(
        "--radius",
        type=float,
        default=None,
        help="Vertical half-height scale in terminal rows (auto-fit if omitted).",
    )
    parser.add_argument(
        "--aspect",
        type=float,
        default=DEFAULT_CHAR_ASPECT,
        help="Character height-to-width ratio (default: 2.0).",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI colors.",
    )
    parser.add_argument(
        "--stages",
        action="store_true",
        help="Print key static snapshots of each animation stage and exit.",
    )
    args = parser.parse_args()

    use_color = not args.no_color

    if args.stages:
        cols, rows = get_terminal_size()
        stages = [
            ("Stage 1: Massive Green Eye (Open)", 0.2),
            ("Stage 2: Eye Blinking (Closed)", 0.95),
            ("Stage 3: Zooming Into Yin-Yang Pupil", 5.2),
            ("Stage 4: Revealed Yin-Yang", 6.8),
            ("Stage 5: Morphing Into Overhead Whales", 9.6),
            ("Stage 6: Two Overhead Whales Circling", 14.0),
        ]
        for title, t_val in stages:
            zoom, blink_open, rot_rad, m_whale = timeline_params(t_val)
            print(f"=== {title} (t={t_val}s) ===")
            lines = render_scene(
                cols,
                rows,
                zoom=zoom,
                blink_open=blink_open,
                rot_rad=rot_rad,
                m_whale=m_whale,
                elapsed=t_val,
                radius=args.radius or 10.0,
                char_aspect=args.aspect,
                use_color=use_color and sys.stdout.isatty(),
            )
            print("\n".join(lines))
            print()
        return

    frame_dt = 1.0 / max(1.0, args.fps)
    start = time.monotonic()
    cols, rows = get_terminal_size()
    canvas = Canvas(max(40, cols), max(16, rows - 1))

    if sys.stdout.isatty():
        sys.stdout.write("\033[?25l\033[2J")
        sys.stdout.flush()

    try:
        while True:
            t0 = time.monotonic()
            elapsed = t0 - start
            cols, rows = get_terminal_size()
            target_w, target_h = max(40, cols), max(16, rows - 1)
            if canvas.width != target_w or canvas.height != target_h:
                canvas = Canvas(target_w, target_h)

            zoom, blink_open, rot_rad, m_whale = timeline_params(elapsed)
            lines = render_scene(
                cols,
                rows,
                zoom=zoom,
                blink_open=blink_open,
                rot_rad=rot_rad,
                m_whale=m_whale,
                elapsed=elapsed,
                radius=args.radius,
                char_aspect=args.aspect,
                use_color=use_color,
                canvas=canvas,
            )
            frame_str = "\033[H" + "\n".join(lines)
            sys.stdout.write(frame_str)
            sys.stdout.flush()

            sleep_for = frame_dt - (time.monotonic() - t0)
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        pass
    finally:
        if sys.stdout.isatty():
            sys.stdout.write(f"\033[?25h{RESET}\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
