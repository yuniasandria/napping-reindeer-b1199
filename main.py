#!/usr/bin/env python3
"""One Image: Santa's Reindeer Caught Napping on the Job.

Pure-stdlib deterministic renderer. Draws a single wordless 1200x900 PNG:
a plump reindeer asleep on a pile of presents on a snowy rooftop, harness
half on, one strap slipped loose, the sleigh waiting behind it under a
crescent moon. No text anywhere except the floating Z shapes of sleep.
"""

import math
import os
import struct
import zlib

W, H = 1200, 900
BUF = bytearray(W * H * 3)


# --------------------------------------------------------------------------
# Rasterizer: alpha-blended shapes over an RGB bytearray canvas.
# --------------------------------------------------------------------------

def blend_px(x, y, color, alpha):
    if 0 <= x < W and 0 <= y < H and alpha > 0:
        i = (y * W + x) * 3
        if alpha >= 255:
            BUF[i] = color[0]
            BUF[i + 1] = color[1]
            BUF[i + 2] = color[2]
        else:
            inv = 255 - alpha
            BUF[i] = (color[0] * alpha + BUF[i] * inv) // 255
            BUF[i + 1] = (color[1] * alpha + BUF[i + 1] * inv) // 255
            BUF[i + 2] = (color[2] * alpha + BUF[i + 2] * inv) // 255


def fill_rect(x0, y0, x1, y1, color, alpha=255):
    x0, y0 = max(0, int(x0)), max(0, int(y0))
    x1, y1 = min(W - 1, int(x1)), min(H - 1, int(y1))
    if x1 < x0 or y1 < y0:
        return
    if alpha >= 255:
        row = bytes(color) * (x1 - x0 + 1)
        for y in range(y0, y1 + 1):
            i = (y * W + x0) * 3
            BUF[i:i + len(row)] = row
    else:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                blend_px(x, y, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=255, rot=0.0):
    """Filled ellipse, optionally rotated (radians)."""
    if rx <= 0 or ry <= 0:
        return
    reach = int(math.hypot(rx, ry)) + 1
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    inv_rx2 = 1.0 / (rx * rx)
    inv_ry2 = 1.0 / (ry * ry)
    for y in range(max(0, int(cy) - reach), min(H, int(cy) + reach + 1)):
        dy = y - cy
        for x in range(max(0, int(cx) - reach), min(W, int(cx) + reach + 1)):
            dx = x - cx
            u = dx * cos_r + dy * sin_r
            v = -dx * sin_r + dy * cos_r
            if u * u * inv_rx2 + v * v * inv_ry2 <= 1.0:
                blend_px(x, y, color, alpha)


def circle(cx, cy, r, color, alpha=255):
    ellipse(cx, cy, r, r, color, alpha)


def polygon(points, color, alpha=255):
    """Scanline filled polygon."""
    ys = [p[1] for p in points]
    y_top = max(0, int(math.floor(min(ys))))
    y_bot = min(H - 1, int(math.ceil(max(ys))))
    n = len(points)
    for y in range(y_top, y_bot + 1):
        nodes = []
        for i in range(n):
            x0, y0 = points[i]
            x1, y1 = points[(i + 1) % n]
            if y0 == y1:
                continue
            if (y0 <= y < y1) or (y1 <= y < y0):
                nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        nodes.sort()
        for k in range(0, len(nodes) - 1, 2):
            xa = max(0, int(math.ceil(nodes[k])))
            xb = min(W - 1, int(math.floor(nodes[k + 1])))
            if alpha >= 255 and xb >= xa:
                row = bytes(color) * (xb - xa + 1)
                i = (y * W + xa) * 3
                BUF[i:i + len(row)] = row
            else:
                for x in range(xa, xb + 1):
                    blend_px(x, y, color, alpha)


def line(x0, y0, x1, y1, width, color, alpha=255):
    """Thick line with round caps, stamped along its length."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist * 1.6))
    r = width / 2.0
    for s in range(steps + 1):
        t = s / steps
        ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, r, color, alpha)


def polyline(points, width, color, alpha=255):
    for i in range(len(points) - 1):
        line(points[i][0], points[i][1], points[i + 1][0],
             points[i + 1][1], width, color, alpha)


def curve(p0, p1, p2, width, color, alpha=255):
    """Quadratic bezier, thick."""
    steps = 64
    prev = p0
    for s in range(1, steps + 1):
        t = s / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        line(prev[0], prev[1], x, y, width, color, alpha)
        prev = (x, y)


def rounded_rect(x0, y0, x1, y1, r, color, alpha=255):
    fill_rect(x0 + r, y0, x1 - r, y1, color, alpha)
    fill_rect(x0, y0 + r, x1, y1 - r, color, alpha)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, color, alpha)


def ring(cx, cy, r, width, color, alpha=255):
    steps = max(24, int(r * 2.2))
    prev = None
    for s in range(steps + 1):
        a = 2 * math.pi * s / steps
        p = (cx + r * math.cos(a), cy + r * math.sin(a))
        if prev is not None:
            line(prev[0], prev[1], p[0], p[1], width, color, alpha)
        prev = p


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=255):
    steps = 48
    prev = None
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev is not None:
            line(prev[0], prev[1], p[0], p[1], width, color, alpha)
        prev = p


def soft_shadow(cx, cy, rx, ry):
    for scale, alpha in ((1.0, 42), (0.78, 52), (0.55, 62)):
        ellipse(cx, cy, rx * scale, ry * scale, (24, 38, 84), alpha)


def glow(cx, cy, r, color, strength=60):
    for scale, frac in ((1.0, 0.30), (0.7, 0.45), (0.45, 0.65), (0.25, 0.9)):
        circle(cx, cy, r * scale, color, int(strength * frac))


def pseudo(i, salt=0.0):
    """Deterministic 0..1 hash from an index (no random module state)."""
    v = math.sin(i * 127.1 + salt * 311.7) * 43758.5453
    return v - math.floor(v)


# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------

SKY_TOP = (9, 13, 46)
SKY_MID = (24, 42, 96)
SKY_LOW = (58, 92, 142)
SNOW = (232, 240, 252)
SNOW_SHADE = (178, 198, 232)
SNOW_DEEP = (140, 166, 214)
MOON = (250, 240, 200)
BROWN = (146, 96, 58)
BROWN_DARK = (104, 64, 36)
BROWN_LIGHT = (186, 132, 84)
CREAM = (244, 222, 188)
MUZZLE = (226, 188, 148)
NOSE_RED = (222, 32, 40)
SLEIGH_RED = (176, 26, 34)
SLEIGH_DARK = (120, 16, 26)
GOLD = (238, 184, 64)
GOLD_LIGHT = (252, 220, 130)
GREEN = (34, 120, 72)
GREEN_DARK = (22, 88, 54)
LEATHER = (110, 66, 38)
INK = (38, 26, 30)


def lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# --------------------------------------------------------------------------
# Scene pieces
# --------------------------------------------------------------------------

def draw_sky():
    for y in range(H):
        t = y / H
        if t < 0.55:
            color = lerp_color(SKY_TOP, SKY_MID, t / 0.55)
        else:
            color = lerp_color(SKY_MID, SKY_LOW, (t - 0.55) / 0.45)
        fill_rect(0, y, W - 1, y, color)
    # Faint aurora ribbons sweeping the upper sky.
    for band, (base_y, color, alpha) in enumerate((
            (70, (70, 220, 180), 26), (118, (90, 200, 220), 20),
            (165, (150, 130, 230), 14))):
        pts_top, pts_bot = [], []
        for x in range(-40, W + 41, 40):
            wave = math.sin(x / 260.0 + band * 1.4) * 34
            pts_top.append((x, base_y + wave))
            pts_bot.append((x, base_y + 46 + wave * 0.8))
        polygon(pts_top + pts_bot[::-1], color, alpha)
    # Stars: dots plus a few four-point sparkles.
    for i in range(210):
        x = pseudo(i, 1) * W
        y = pseudo(i, 2) * 560
        r = 1.0 + pseudo(i, 3) * 1.9
        alpha = 120 + int(pseudo(i, 4) * 135)
        circle(x, y, r, (255, 252, 235), alpha)
    for i in range(16):
        x = 40 + pseudo(i, 5) * (W - 80)
        y = 30 + pseudo(i, 6) * 380
        s = 7 + pseudo(i, 7) * 9
        line(x - s, y, x + s, y, 2.4, (255, 250, 220), 200)
        line(x, y - s, x, y + s, 2.4, (255, 250, 220), 200)
        circle(x, y, 3, (255, 255, 245), 255)


def draw_moon():
    cx, cy, r = 1028, 148, 92
    glow(cx, cy, 210, (240, 230, 180), 52)
    circle(cx, cy, r, MOON)
    # Crescent bite, offset up-left so the lit limb faces the sleigh.
    circle(cx - 44, cy - 26, r - 14, lerp_color(SKY_TOP, SKY_MID, 0.35))
    # Soft crater shading on the remaining limb.
    for dx, dy, cr in ((52, -38, 13), (66, 6, 10), (44, 44, 12), (70, 52, 7)):
        circle(cx + dx, cy + dy, cr, (228, 212, 168), 150)
    arc(cx, cy, r - 3, r - 3, -1.25, 1.25, 5, (255, 250, 222), 220)


def draw_roof_and_house():
    # Distant rooftops silhouette for depth.
    polygon([(0, 612), (210, 548), (430, 612), (430, 700), (0, 700)],
            (30, 46, 92), 190)
    polygon([(760, 586), (980, 522), (1200, 586), (1200, 680), (760, 680)],
            (30, 46, 92), 170)
    # Main snowy roof: a broad diagonal slab the whole scene sits on.
    polygon([(-20, 648), (1220, 528), (1220, 760), (-20, 880)], SNOW)
    polygon([(-20, 648), (1220, 528), (1220, 566), (-20, 688)],
            (248, 252, 255))
    # Shingle hints under the snow lip + cool shading drifts.
    for i in range(9):
        x = 30 + i * 140
        y = 700 - i * 13
        ellipse(x + 70, y + 78, 120, 26, SNOW_SHADE, 90, rot=-0.09)
    for i in range(26):
        x = pseudo(i, 11) * W
        y = 640 - x * 0.096 + pseudo(i, 12) * 190
        ellipse(x, y, 26 + pseudo(i, 13) * 46, 7 + pseudo(i, 14) * 8,
                SNOW_SHADE, 70, rot=-0.09)
    # Front fascia and the warm house wall below.
    polygon([(-20, 880), (1220, 760), (1220, 900), (-20, 900)], (96, 52, 48))
    polygon([(-20, 880), (1220, 760), (1220, 784), (-20, 900)], (128, 70, 60))
    # Icicles along the eave.
    for i in range(30):
        x = 12 + i * 40 + pseudo(i, 15) * 14
        y = 876 - x * 0.097
        length = 20 + pseudo(i, 16) * 34
        polygon([(x - 5, y), (x + 5, y), (x, y + length)],
                (205, 230, 252), 215)
    # One small warm window glowing under the eave, right side.
    wx, wy = 1010, 812
    glow(wx + 34, wy + 30, 92, (255, 190, 90), 66)
    rounded_rect(wx, wy, wx + 68, wy + 62, 8, (74, 44, 40))
    rounded_rect(wx + 7, wy + 7, wx + 61, wy + 55, 6, (255, 196, 96))
    fill_rect(wx + 31, wy + 7, wx + 37, wy + 55, (74, 44, 40))
    fill_rect(wx + 7, wy + 28, wx + 61, wy + 34, (74, 44, 40))
    ellipse(wx + 20, wy + 20, 9, 6, (255, 232, 170), 200, rot=-0.5)


def draw_chimney():
    x0, y0, x1, y1 = 66, 452, 168, 652
    soft_shadow(118, 656, 96, 20)
    fill_rect(x0, y0, x1, y1, (150, 72, 60))
    # Brick courses.
    for row in range(9):
        y = y0 + 14 + row * 22
        fill_rect(x0, y, x1, y + 3, (112, 50, 44))
        offset = 26 if row % 2 else 0
        for bx in range(x0 + offset + 12, x1 - 6, 52):
            fill_rect(bx, y - 18, bx + 3, y, (112, 50, 44))
    fill_rect(x0, y0, x0 + 16, y1, (176, 92, 76))          # lit edge
    fill_rect(x1 - 18, y0, x1, y1, (116, 54, 48))          # shade edge
    rounded_rect(x0 - 10, y0 - 20, x1 + 10, y0 + 8, 8, (104, 56, 50))
    ellipse(117, y0 - 18, 66, 16, (250, 252, 255))         # snow cap
    ellipse(96, y0 - 26, 34, 11, (255, 255, 255))
    # Curling smoke: a lazy spiral of soft puffs drifting up-left.
    for i in range(11):
        t = i / 10.0
        cx = 112 - t * 118 + math.sin(t * 7.5) * 20
        cy = y0 - 44 - t * 196
        r = 13 + t * 30
        circle(cx, cy, r, (214, 224, 242), int(150 - t * 92))
        circle(cx - r * 0.3, cy - r * 0.3, r * 0.55,
               (240, 246, 255), int(120 - t * 70))


def present(x, y, w, h, body, ribbon, rot=0.0):
    """A gift box with lid, ribbon cross and bow, axis-aligned for clarity."""
    soft_shadow(x + w / 2, y + h + 6, w * 0.58, 12)
    rounded_rect(x, y, x + w, y + h, 7, body)
    rounded_rect(x - 4, y - 12, x + w + 4, y + 6, 6,
                 lerp_color(body, (255, 255, 255), 0.16))
    fill_rect(x + w / 2 - 7, y - 12, x + w / 2 + 7, y + h, ribbon)
    fill_rect(x, y + h / 2 - 6, x + w, y + h / 2 + 6, ribbon)
    ellipse(x + w / 2 - 15, y - 20, 16, 9, ribbon, 255, rot=-0.55)
    ellipse(x + w / 2 + 15, y - 20, 16, 9, ribbon, 255, rot=0.55)
    circle(x + w / 2, y - 16, 7, lerp_color(ribbon, (255, 255, 255), 0.25))
    ellipse(x + w * 0.26, y + h * 0.3, w * 0.16, h * 0.2,
            (255, 255, 255), 52, rot=-0.4)


def draw_present_pile():
    # The soft heap the reindeer is using as a mattress.
    present(120, 716, 168, 104, (40, 130, 140), GOLD)
    present(268, 748, 196, 96, (178, 44, 72), (250, 226, 160))
    present(446, 726, 172, 108, GREEN, (226, 64, 64))
    present(596, 756, 150, 84, (92, 70, 168), GOLD_LIGHT)
    present(196, 646, 132, 84, (226, 140, 44), (150, 40, 60))
    present(520, 664, 128, 78, (52, 96, 178), (250, 226, 160))


def bell(cx, cy, r):
    glow(cx, cy, r * 2.5, (255, 210, 110), 44)
    circle(cx, cy, r, GOLD)
    ellipse(cx + r * 0.34, cy + r * 0.4, r * 0.62, r * 0.5,
            (196, 138, 38), 170, rot=0.6)
    arc(cx, cy + r * 0.18, r * 0.82, r * 0.62, 0.25, math.pi - 0.25,
        max(2.4, r * 0.16), (150, 98, 26))
    circle(cx, cy + r * 0.52, r * 0.2, (120, 76, 20))
    ellipse(cx - r * 0.36, cy - r * 0.4, r * 0.34, r * 0.2,
            (255, 246, 205), 235, rot=-0.6)
    ring(cx, cy - r - 3, r * 0.34, max(2.2, r * 0.18), GOLD_LIGHT)


def draw_sleigh():
    soft_shadow(952, 640, 228, 30)
    # Gift sack bulging behind the seat.
    ellipse(1016, 452, 118, 104, GREEN_DARK, 255, rot=0.18)
    ellipse(996, 424, 96, 82, GREEN, 255, rot=0.18)
    ellipse(962, 396, 52, 34, (86, 176, 112), 190, rot=-0.4)
    curve((946, 392), (1006, 356), (1072, 398), 13, (196, 160, 92))
    present(928, 322, 84, 62, (178, 44, 72), GOLD_LIGHT)
    present(1022, 306, 72, 56, (52, 96, 178), (250, 226, 160))
    # Candy cane poking out of the sack.
    curve((1086, 402), (1106, 330), (1078, 302), 15, (250, 248, 244))
    for t in (0.12, 0.34, 0.56, 0.78):
        x = 1086 + 26 * math.sin(t * 2.6)
        y = 402 - t * 96
        line(x - 8, y + 5, x + 8, y - 5, 7, NOSE_RED)
    # Curled front scroll and glossy red body.
    body = [(796, 540), (826, 452), (884, 430), (1052, 430), (1108, 470),
            (1118, 548), (1078, 596), (884, 606), (822, 584)]
    polygon(body, SLEIGH_RED)
    polygon([(796, 540), (826, 452), (884, 430), (1052, 430), (1108, 470),
             (1112, 512), (880, 512), (820, 520)], (204, 48, 54))
    polygon([(822, 584), (884, 606), (1078, 596), (1118, 548),
             (1116, 574), (1070, 616), (890, 624)], SLEIGH_DARK)
    # Seat cushion and backrest.
    rounded_rect(918, 402, 1086, 470, 26, GREEN)
    rounded_rect(930, 412, 1074, 452, 20, (52, 148, 92))
    ellipse(1002, 428, 58, 13, (120, 204, 150), 170, rot=-0.05)
    # Gold trim sweeping along the flank + specular streak.
    curve((824, 528), (956, 566), (1096, 520), 9, GOLD)
    curve((838, 486), (950, 462), (1064, 478), 13, (255, 150, 140), 150)
    ellipse(920, 478, 66, 15, (255, 210, 200), 130, rot=-0.12)
    ring(806, 512, 34, 15, SLEIGH_RED)
    ring(806, 512, 34, 6, GOLD_LIGHT)
    circle(806, 512, 11, GOLD)
    # Struts down to the long curved gold runner.
    line(876, 600, 862, 648, 11, GOLD)
    line(1036, 596, 1044, 644, 11, GOLD)
    curve((762, 618), (880, 664), (1128, 638), 12, GOLD)
    curve((762, 618), (880, 664), (1128, 638), 5, GOLD_LIGHT)
    curve((762, 618), (736, 598), (748, 572), 11, GOLD)
    # String of coloured lights along the sleigh rim.
    curve((832, 448), (958, 486), (1092, 452), 3.4, (44, 36, 40))
    bulb_colors = [(255, 92, 92), (255, 196, 64), (96, 224, 140),
                   (96, 180, 255), (240, 130, 255)]
    for i in range(11):
        t = i / 10.0
        x = 832 + (1092 - 832) * t
        y = 448 + math.sin(t * math.pi) * 30 + t * 4
        color = bulb_colors[i % len(bulb_colors)]
        glow(x, y + 9, 22, color, 92)
        circle(x, y + 9, 7.5, color)
        circle(x - 2.4, y + 6.4, 2.4, (255, 255, 255), 235)


def draw_harness_to_sleigh():
    # Main traces from the sleigh front sagging toward the reindeer.
    curve((812, 548), (742, 586), (668, 612), 11, LEATHER)
    curve((812, 548), (742, 586), (668, 612), 4,
          lerp_color(LEATHER, (255, 220, 180), 0.35))
    curve((806, 576), (728, 630), (656, 646), 10, LEATHER)
    bell(736, 600, 15)
    bell(700, 628, 13)
    # The slipped strap: unbuckled, drooping into the snow with its bell.
    curve((668, 640), (700, 716), (776, 742), 11, LEATHER)
    curve((776, 742), (826, 752), (852, 724), 10, LEATHER)
    ring(852, 720, 13, 5, GOLD)                     # empty buckle ring
    bell(788, 748, 16)
    ellipse(806, 762, 58, 12, SNOW_SHADE, 130)      # strap pressed in snow


def fur_strokes(cx, cy, rx, ry, count, color, alpha, seed, rot=0.0):
    """Short directional strokes hugging an ellipse: cheap fur texture."""
    cos_r, sin_r = math.cos(rot), math.sin(rot)
    for i in range(count):
        a = pseudo(i, seed) * 2 * math.pi
        rr = 0.55 + pseudo(i, seed + 1) * 0.42
        u, v = math.cos(a) * rx * rr, math.sin(a) * ry * rr
        x = cx + u * cos_r - v * sin_r
        y = cy + u * sin_r + v * cos_r
        length = 9 + pseudo(i, seed + 2) * 13
        ang = a + 1.25 + pseudo(i, seed + 3) * 0.5
        line(x, y, x + math.cos(ang) * length, y + math.sin(ang) * length,
             2.6, color, alpha)


def draw_reindeer():
    soft_shadow(452, 796, 330, 40)
    # Tail: a cream puff sticking out behind, under the blanket edge.
    ellipse(726, 618, 44, 34, CREAM, 255, rot=0.5)
    ellipse(738, 606, 28, 20, (252, 240, 216), 255, rot=0.5)

    # Folded legs tucked under the body, hooves peeking out front.
    ellipse(330, 756, 128, 40, BROWN_DARK, 255, rot=0.06)
    ellipse(560, 768, 140, 42, BROWN_DARK, 255, rot=-0.04)
    ellipse(330, 744, 112, 32, BROWN, 255, rot=0.06)
    ellipse(560, 756, 122, 34, BROWN, 255, rot=-0.04)
    for hx, hy in ((222, 752), (682, 760)):
        rounded_rect(hx - 26, hy - 20, hx + 28, hy + 22, 12, (66, 48, 44))
        ellipse(hx - 8, hy - 8, 13, 7, (150, 128, 118), 200, rot=-0.4)
        line(hx + 2, hy - 18, hx + 2, hy + 20, 4, (40, 30, 28))

    # Plump body, belly rising with sleep, cream underside.
    ellipse(486, 638, 272, 162, BROWN, 255, rot=-0.05)
    ellipse(470, 600, 248, 138, BROWN_LIGHT, 255, rot=-0.05)
    ellipse(452, 686, 196, 104, CREAM, 255, rot=-0.04)
    ellipse(440, 668, 168, 84, (250, 236, 208), 255, rot=-0.04)
    # Moon rim light along the back.
    arc(486, 638, 266, 156, math.pi * 1.08, math.pi * 1.72, 9,
        (196, 220, 255), 190)
    arc(486, 638, 252, 144, math.pi * 1.14, math.pi * 1.6, 5,
        (232, 244, 255), 200)
    fur_strokes(486, 620, 262, 150, 130, BROWN_DARK, 74, 21, rot=-0.05)
    fur_strokes(470, 596, 236, 128, 90, (214, 164, 112), 80, 24, rot=-0.05)

    # Plaid blanket half-covering the rear body, draped askew.
    blanket = [(470, 520), (640, 500), (742, 566), (730, 700),
               (612, 752), (486, 724), (440, 612)]
    polygon(blanket, (168, 40, 52))
    polygon([(470, 520), (640, 500), (742, 566), (736, 616),
             (560, 600), (452, 578)], (196, 58, 68))
    for i in range(5):                              # plaid stripes
        x = 492 + i * 56
        line(x, 516 + i * 4, x - 26, 736 - i * 6, 17, (240, 214, 150), 120)
        y = 548 + i * 44
        line(452 + i * 8, y, 736 - i * 4, y + 18, 15, (52, 96, 84), 130)
    curve((470, 520), (596, 486), (742, 566), 10, (250, 236, 200))
    for i in range(9):                              # fringe
        x = 500 + i * 28
        line(x, 738 - i * 2, x - 4, 766 - i * 2, 5, (250, 236, 200))
    ellipse(600, 560, 96, 30, (255, 190, 180), 66, rot=0.12)

    # Half-on harness: a tilted collar strap with bells, riding crooked.
    curve((330, 520), (420, 596), (404, 716), 26, LEATHER)
    curve((330, 520), (420, 596), (404, 716), 9,
          lerp_color(LEATHER, (255, 220, 180), 0.4))
    curve((300, 560), (372, 640), (356, 736), 20, LEATHER)
    for bx, by, br in ((392, 612, 17), (404, 668, 15), (366, 690, 13)):
        bell(bx, by, br)
    ring(332, 528, 16, 6, GOLD)                     # crooked buckle

    # Neck ruff of cream fur where head meets body.
    for i in range(7):
        a = -0.9 + i * 0.34
        ellipse(318 + math.cos(a) * 40, 596 + math.sin(a) * 78,
                40, 30, CREAM, 255, rot=a)

    # ---- Head, resting sideways on the presents, facing the viewer-left.
    hx, hy = 268, 548
    # Far antler first (darker, behind).
    antler(hx + 66, hy - 96, 0.92, (122, 88, 58), sock=False)
    # Droopy ear flopped over.
    ellipse(hx + 96, hy - 34, 58, 26, BROWN_DARK, 255, rot=0.72)
    ellipse(hx + 98, hy - 30, 40, 15, (232, 168, 158), 255, rot=0.72)
    # Skull: layered shading for a rounded, 3D-ish read.
    ellipse(hx, hy, 138, 124, BROWN, 255, rot=-0.08)
    ellipse(hx - 14, hy - 22, 120, 102, BROWN_LIGHT, 255, rot=-0.08)
    ellipse(hx - 34, hy - 48, 78, 56, (206, 154, 102), 200, rot=-0.2)
    arc(hx, hy, 132, 118, math.pi * 1.05, math.pi * 1.62, 8,
        (196, 220, 255), 180)
    fur_strokes(hx, hy - 8, 128, 112, 90, BROWN_DARK, 66, 31, rot=-0.08)
    # Muzzle pushed into the gift box, squished cheek.
    ellipse(hx - 78, hy + 44, 82, 60, MUZZLE, 255, rot=-0.1)
    ellipse(hx - 92, hy + 30, 58, 40, (240, 206, 168), 255, rot=-0.1)
    ellipse(hx - 30, hy + 66, 54, 34, CREAM, 220, rot=-0.1)
    # Big glossy red nose with a fat specular highlight.
    glow(hx - 138, hy + 22, 66, (255, 90, 90), 58)
    ellipse(hx - 138, hy + 22, 44, 38, NOSE_RED, 255, rot=-0.15)
    ellipse(hx - 128, hy + 34, 34, 26, (168, 20, 30), 200, rot=-0.15)
    ellipse(hx - 154, hy + 6, 16, 10, (255, 226, 220), 245, rot=-0.5)
    circle(hx - 162, hy + 0, 5, (255, 255, 255))
    # Closed eye: a happy downward curve with three lashes.
    curve((hx - 66, hy - 26), (hx - 34, hy - 2), (hx + 2, hy - 28),
          8, INK)
    for lx, ly, ang in ((-58, -14, 2.5), (-34, -6, 1.65), (-10, -14, 0.75)):
        line(hx + lx, hy + ly,
             hx + lx + math.cos(ang) * 17, hy + ly + math.sin(ang) * 17,
             5, INK)
    # Raised brow arc + rosy cheek + tiny contented smile.
    curve((hx - 64, hy - 58), (hx - 32, hy - 72), (hx + 0, hy - 60),
          6, BROWN_DARK)
    glow(hx - 44, hy + 38, 44, (255, 140, 140), 84)
    ellipse(hx - 44, hy + 38, 30, 19, (244, 138, 138), 190, rot=-0.15)
    curve((hx - 104, hy + 66), (hx - 78, hy + 82), (hx - 50, hy + 70),
          6, (120, 66, 58))
    # Near antler, big and branching, with the stocking and bell.
    antler(hx + 22, hy - 108, 1.12, (158, 116, 76), sock=True)


def antler(x, y, scale, color, sock):
    """Branching antler grown from thick tapered segments."""
    def seg(x0, y0, x1, y1, w):
        line(x0, y0, x1, y1, w * scale, color)
        line(x0 - w * 0.16 * scale, y0, x1 - w * 0.16 * scale, y1,
             w * 0.42 * scale, lerp_color(color, (255, 240, 210), 0.45))

    tip_x, tip_y = x + 96 * scale, y - 168 * scale
    seg(x, y, x + 30 * scale, y - 74 * scale, 21)
    seg(x + 30 * scale, y - 74 * scale, x + 66 * scale, y - 128 * scale, 16)
    seg(x + 66 * scale, y - 128 * scale, tip_x, tip_y, 11)
    seg(x + 14 * scale, y - 40 * scale, x - 34 * scale, y - 92 * scale, 12)
    seg(x - 34 * scale, y - 92 * scale, x - 44 * scale, y - 138 * scale, 8)
    seg(x + 44 * scale, y - 98 * scale, x + 30 * scale, y - 158 * scale, 10)
    seg(x + 80 * scale, y - 146 * scale, x + 128 * scale, y - 176 * scale, 8)
    if sock:
        # A Christmas stocking hooked over the top tine, bell on its toe.
        sx, sy = x + 118 * scale, y - 172 * scale
        polygon([(sx - 17, sy), (sx + 19, sy), (sx + 19, sy + 52),
                 (sx + 52, sy + 76), (sx + 50, sy + 104), (sx + 8, sy + 106),
                 (sx - 17, sy + 78)], (196, 44, 56))
        rounded_rect(sx - 20, sy - 14, sx + 22, sy + 8, 7, (250, 244, 230))
        ellipse(sx + 30, sy + 92, 24, 15, (250, 244, 230), 255, rot=0.25)
        line(sx - 15, sy + 30, sx + 18, sy + 30, 9, GREEN)
        line(sx - 15, sy + 48, sx + 18, sy + 48, 9, GOLD)
        bell(sx + 52, sy + 112, 14)
        bell(x - 46 * scale, y - 140 * scale, 13)


def draw_gags():
    # Slow breath puffs drifting from the red nose, swelling as they rise:
    # the instant thumbnail read that he is fast asleep, not just resting.
    for px, py, pr, pa in ((104, 556, 13, 120), (76, 528, 19, 92),
                           (52, 494, 27, 62), (40, 452, 36, 38)):
        circle(px, py, pr, (236, 244, 255), pa)
        circle(px - pr * 0.32, py - pr * 0.3, pr * 0.55,
               (255, 255, 255), pa)
    # Dream-twitch motion arcs by the front hoof, mid-gallop in his sleep.
    for r, alpha in ((34, 150), (50, 105), (66, 66)):
        arc(196, 752, r, r * 0.72, math.pi * 0.72, math.pi * 1.28,
            5, (240, 248, 255), alpha)

    # Alarm clock in the snow, hands a breath before midnight.
    cx, cy, r = 760, 806, 52
    soft_shadow(cx, cy + r - 2, 62, 13)
    line(cx - 30, cy + 38, cx - 44, cy + 66, 9, GOLD)
    line(cx + 30, cy + 38, cx + 44, cy + 66, 9, GOLD)
    ellipse(cx - 40, cy - 52, 24, 15, GOLD, 255, rot=-0.6)
    ellipse(cx + 40, cy - 52, 24, 15, GOLD, 255, rot=0.6)
    line(cx, cy - r + 4, cx, cy - r - 16, 7, GOLD)
    circle(cx, cy - r - 20, 8, GOLD_LIGHT)
    glow(cx, cy, 96, (255, 220, 160), 40)
    circle(cx, cy, r, (196, 44, 56))
    circle(cx, cy, r - 9, (252, 246, 230))
    for i in range(12):                             # tick marks, no numerals
        a = i * math.pi / 6
        big = i % 3 == 0
        r0 = r - (24 if big else 19)
        line(cx + math.cos(a) * r0, cy + math.sin(a) * r0,
             cx + math.cos(a) * (r - 13), cy + math.sin(a) * (r - 13),
             5 if big else 3, INK)
    # Hour hand just shy of twelve, minute hand nearly there too.
    for ang, length, wdt in ((-math.pi / 2 - 0.16, 26, 8),
                             (-math.pi / 2 - 0.05, 38, 6)):
        line(cx, cy, cx + math.cos(ang) * length,
             cy + math.sin(ang) * length, wdt, INK)
    circle(cx, cy, 6, NOSE_RED)
    ellipse(cx - 20, cy - 24, 18, 10, (255, 255, 255), 130, rot=-0.6)

    # Steaming mug of hot cocoa abandoned by the front hoof.
    mx, my = 150, 812
    soft_shadow(mx + 6, my + 56, 56, 11)
    rounded_rect(mx - 34, my - 26, mx + 34, my + 50, 12, (52, 96, 178))
    rounded_rect(mx - 34, my - 26, mx + 34, my - 2, 12, (76, 126, 206))
    ellipse(mx, my - 24, 34, 11, (96, 54, 34))
    ellipse(mx - 6, my - 26, 20, 7, (140, 88, 54))
    circle(mx + 8, my - 28, 9, (252, 246, 238))     # marshmallow
    circle(mx - 16, my - 27, 7, (252, 246, 238))
    arc(mx + 40, my + 10, 20, 24, -1.35, 1.35, 10, (52, 96, 178))
    ellipse(mx - 14, my + 14, 10, 20, (150, 196, 244), 160, rot=0.15)
    for i, dx in enumerate((-14, 4, 20)):           # steam curls
        curve((mx + dx, my - 44), (mx + dx - 16, my - 76),
              (mx + dx + 6, my - 108 - i * 8), 6, (240, 248, 255), 150)

    # Three dream bubbles rising from the sleeper's head.
    bubbles = [(392, 330, 34), (486, 238, 52), (612, 138, 72)]
    for bx, by, br in bubbles:
        glow(bx, by, br * 1.7, (200, 225, 255), 34)
        circle(bx, by, br, (226, 240, 255), 196)
        ring(bx, by, br - 2, 4, (255, 255, 255), 235)
        ellipse(bx - br * 0.38, by - br * 0.44, br * 0.3, br * 0.16,
                (255, 255, 255), 220, rot=-0.55)
    # Smallest bubble: a carrot.
    bx, by, _ = bubbles[0]
    polygon([(bx - 9, by - 8), (bx + 11, by - 4), (bx - 2, by + 26)],
             (240, 126, 40))
    line(bx - 4, by + 4, bx + 6, by + 2, 3.4, (196, 92, 26))
    line(bx - 3, by + 13, bx + 3, by + 11, 3.4, (196, 92, 26))
    for ang in (-2.2, -1.65, -1.1):
        line(bx + 1, by - 8, bx + 1 + math.cos(ang) * 20,
             by - 8 + math.sin(ang) * 20, 5, GREEN)
    # Middle bubble: a sunny beach, wave and umbrella.
    bx, by, _ = bubbles[1]
    circle(bx - 22, by - 20, 13, (255, 206, 64))
    for i in range(8):
        a = i * math.pi / 4
        line(bx - 22 + math.cos(a) * 17, by - 20 + math.sin(a) * 17,
             bx - 22 + math.cos(a) * 24, by - 20 + math.sin(a) * 24,
             3.6, (255, 186, 48))
    polygon([(bx - 42, by + 34), (bx + 42, by + 34), (bx + 30, by + 14),
             (bx - 30, by + 14)], (246, 216, 150))
    curve((bx - 40, by + 16), (bx - 14, by + 2), (bx + 8, by + 16),
          7, (64, 160, 220))
    curve((bx - 6, by + 26), (bx + 18, by + 12), (bx + 40, by + 26),
          7, (64, 160, 220))
    polygon([(bx + 2, by - 12), (bx + 40, by + 8), (bx - 30, by + 8)],
             (226, 64, 84))
    line(bx + 6, by + 6, bx + 12, by + 32, 4.4, BROWN_DARK)
    # Largest bubble: the sleigh flying off without him.
    bx, by, _ = bubbles[2]
    for i in range(5):
        circle(bx - 48 + i * 24, by + 40 - (i % 2) * 7, 13 - (i % 2) * 3,
               (255, 255, 255), 230)
    polygon([(bx - 38, by + 6), (bx - 26, by - 14), (bx + 34, by - 14),
             (bx + 46, by + 2), (bx + 30, by + 18), (bx - 24, by + 18)],
            SLEIGH_RED)
    curve((bx - 46, by + 30), (bx, by + 42), (bx + 52, by + 28), 6, GOLD)
    ellipse(bx + 22, by - 26, 26, 20, GREEN)
    present(bx - 6, by - 44, 30, 24, (52, 96, 178), GOLD_LIGHT)
    # Tiny dream reindeer pulling it, wide awake.
    ellipse(bx - 66, by - 2, 20, 13, BROWN, 255, rot=-0.15)
    circle(bx - 84, by - 14, 11, BROWN_LIGHT)
    circle(bx - 94, by - 10, 5, NOSE_RED)
    line(bx - 80, by - 24, bx - 70, by - 40, 4.4, (158, 116, 76))
    line(bx - 70, by - 40, bx - 58, by - 44, 3.6, (158, 116, 76))
    for lx in (-76, -58):
        line(bx + lx, by + 8, bx + lx - 8, by + 24, 5, BROWN_DARK)
    line(bx - 48, by + 2, bx - 34, by + 4, 4, LEATHER)

    # Floating Z shapes, growing as they drift up from the nose.
    for zx, zy, size, alpha in ((196, 392, 30, 215), (262, 318, 44, 235),
                                (356, 226, 62, 255)):
        glow(zx, zy, size * 1.15, (190, 215, 255), 36)
        wdt = size * 0.2
        polyline([(zx - size / 2, zy - size / 2), (zx + size / 2, zy - size / 2),
                  (zx - size / 2, zy + size / 2), (zx + size / 2, zy + size / 2)],
                 wdt, (238, 246, 255), alpha)


def draw_snowfall_and_finish():
    # Falling snow: crisp flakes near, soft bokeh orbs far.
    for i in range(150):
        x = pseudo(i, 41) * W
        y = pseudo(i, 42) * H
        r = 1.6 + pseudo(i, 43) * 3.2
        circle(x, y, r, (255, 255, 255), 140 + int(pseudo(i, 44) * 115))
    for i in range(26):
        x = pseudo(i, 45) * W
        y = pseudo(i, 46) * H
        r = 9 + pseudo(i, 47) * 20
        circle(x, y, r, (240, 248, 255), 34)
        ring(x, y, r - 1, 2, (255, 255, 255), 52)
    # A few hero snowflakes with spokes.
    for i in range(9):
        x = 60 + pseudo(i, 48) * (W - 120)
        y = 50 + pseudo(i, 49) * 620
        s = 8 + pseudo(i, 50) * 7
        for k in range(3):
            a = k * math.pi / 3 + 0.4
            line(x - math.cos(a) * s, y - math.sin(a) * s,
                 x + math.cos(a) * s, y + math.sin(a) * s,
                 2.6, (255, 255, 255), 215)
    # Warm light spill from the window and sleigh onto the snow.
    ellipse(1000, 742, 210, 40, (255, 196, 110), 40, rot=-0.09)
    ellipse(430, 812, 330, 44, (255, 210, 160), 34, rot=-0.04)
    # Gentle vignette to seat the cinematic frame.
    cx, cy = W / 2, H / 2
    max_d2 = cx * cx + cy * cy
    for y in range(H):
        dy = y - cy
        row = y * W * 3
        for x in range(W):
            dx = x - cx
            d2 = (dx * dx + dy * dy) / max_d2
            if d2 > 0.42:
                f = 1.0 - (d2 - 0.42) * 0.52
                i = row + x * 3
                BUF[i] = int(BUF[i] * f)
                BUF[i + 1] = int(BUF[i + 1] * f)
                BUF[i + 2] = int(BUF[i + 2] * f)


def render():
    draw_sky()
    draw_moon()
    draw_roof_and_house()
    draw_chimney()
    draw_sleigh()
    draw_harness_to_sleigh()
    draw_present_pile()
    draw_reindeer()
    draw_gags()
    draw_snowfall_and_finish()


# --------------------------------------------------------------------------
# PNG encoder (RGB, filter 0 per row) and entry point.
# --------------------------------------------------------------------------

def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw.extend(BUF[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    render()
    out = os.environ.get("ENTRY_OUT") or "/output/entry.png"
    write_png(out)


if __name__ == "__main__":
    main()
