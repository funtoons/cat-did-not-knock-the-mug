#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

One square picture, drawn procedurally with the standard library only:
a prim orange tabby sits bolt upright beside a freshly tipped coffee
mug, halo tilted, huge innocent eyes pointedly looking the other way,
while a trail of wet paw prints leads from the spill straight to him.
Rendered at 2x and box-downsampled for clean edges; deterministic.
"""
import math
import os
import struct
import zlib

W = 1024            # final picture is 1024 x 1024
SS = 2              # supersampling factor
S = W * SS          # working canvas edge
buf = bytearray(S * S * 3)


def _span(y, x0, x1, color, alpha=255):
    """Fill one horizontal run on working row y (canvas coordinates)."""
    if y < 0 or y >= S:
        return
    x0 = max(0, int(math.ceil(x0)))
    x1 = min(S - 1, int(math.floor(x1)))
    if x1 < x0:
        return
    base = (y * S + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        buf[base:base + n * 3] = bytes(color) * n
    elif alpha > 0:
        r, g, b = color
        ia = 255 - alpha
        for i in range(base, base + n * 3, 3):
            buf[i] = (r * alpha + buf[i] * ia) // 255
            buf[i + 1] = (g * alpha + buf[i + 1] * ia) // 255
            buf[i + 2] = (b * alpha + buf[i + 2] * ia) // 255


def ellipse(cx, cy, rx, ry, color, alpha=255, rot=0.0):
    """Filled ellipse, optionally rotated (radians), in final-image units."""
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    cr, sr = math.cos(rot), math.sin(rot)
    ext = math.sqrt((rx * cr) ** 2 + (ry * sr) ** 2)
    exty = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2)
    a = (cr / rx) ** 2 + (sr / ry) ** 2
    k = sr * cr * (1.0 / rx ** 2 - 1.0 / ry ** 2)
    c0 = (sr / rx) ** 2 + (cr / ry) ** 2
    for y in range(int(cy - exty), int(cy + exty) + 1):
        dy = y - cy
        bq = 2.0 * dy * k
        cq = dy * dy * c0 - 1.0
        disc = bq * bq - 4.0 * a * cq
        if disc < 0:
            continue
        root = math.sqrt(disc)
        _span(y, cx + (-bq - root) / (2 * a), cx + (-bq + root) / (2 * a),
              color, alpha)


def ring(cx, cy, rx, ry, thick, color, alpha=255, rot=0.0):
    """Ellipse outline: outer spans minus inner spans, row by row."""
    outer = _ellipse_rows(cx, cy, rx, ry, rot)
    inner = _ellipse_rows(cx, cy, rx - thick, ry - thick, rot)
    for y, (x0, x1) in outer.items():
        if y in inner:
            ix0, ix1 = inner[y]
            _span(y, x0, ix0 - 1, color, alpha)
            _span(y, ix1 + 1, x1, color, alpha)
        else:
            _span(y, x0, x1, color, alpha)


def _ellipse_rows(cx, cy, rx, ry, rot):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    cr, sr = math.cos(rot), math.sin(rot)
    exty = math.sqrt((rx * sr) ** 2 + (ry * cr) ** 2)
    a = (cr / rx) ** 2 + (sr / ry) ** 2
    k = sr * cr * (1.0 / rx ** 2 - 1.0 / ry ** 2)
    c0 = (sr / rx) ** 2 + (cr / ry) ** 2
    rows = {}
    for y in range(int(cy - exty), int(cy + exty) + 1):
        dy = y - cy
        bq = 2.0 * dy * k
        cq = dy * dy * c0 - 1.0
        disc = bq * bq - 4.0 * a * cq
        if disc < 0:
            continue
        root = math.sqrt(disc)
        rows[y] = (cx + (-bq - root) / (2 * a), cx + (-bq + root) / (2 * a))
    return rows


def polygon(points, color, alpha=255):
    """Scanline-filled polygon, points in final-image units."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, xs[i], xs[i + 1], color, alpha)


def blob(cx, cy, radius, wobbles, color, alpha=255, squash=1.0):
    """Organic puddle shape: radius modulated by a few harmonics."""
    pts = []
    for i in range(90):
        t = i / 90.0 * 2 * math.pi
        r = radius * (1.0 + sum(a * math.cos(k * t + p)
                                for a, k, p in wobbles))
        pts.append((cx + r * math.cos(t), cy + r * squash * math.sin(t)))
    polygon(pts, color, alpha)


def thick_line(points, width, color, alpha=255):
    """Polyline stroked with round joins (circles along the path)."""
    r = width / 2.0
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / (r * 0.6)))
        for j in range(steps + 1):
            t = j / steps
            ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r,
                    color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=255):
    pts = []
    n = max(8, int(abs(a1 - a0) * 40))
    for i in range(n + 1):
        t = a0 + (a1 - a0) * i / n
        pts.append((cx + rx * math.cos(t), cy + ry * math.sin(t)))
    thick_line(pts, width, color, alpha)


def vgradient(y0, y1, top, bottom):
    """Full-width vertical gradient band, final-image units."""
    for y in range(int(y0 * SS), int(y1 * SS)):
        t = (y / SS - y0) / max(1.0, (y1 - y0))
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t)
                      for i in range(3))
        _span(y, 0, S - 1, color)


def rounded_rect(x0, y0, x1, y1, r, color, alpha=255):
    polygon([(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
              (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)],
             color, alpha)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        ellipse(cx, cy, r, r, color, alpha)


# ---------------------------------------------------------------- palette
WALL_TOP = (250, 233, 205)
WALL_BOT = (240, 211, 168)
TABLE_TOP = (176, 118, 72)
TABLE_BOT = (128, 79, 44)
FUR = (238, 154, 62)
FUR_DARK = (205, 112, 36)
FUR_DEEP = (176, 88, 28)
CREAM = (255, 243, 224)
PINK = (240, 138, 150)
NOSE = (226, 96, 116)
IRIS = (110, 168, 74)
PUPIL = (38, 30, 26)
COFFEE = (74, 44, 23)
COFFEE_LT = (112, 70, 36)
MUG = (38, 128, 140)
MUG_DARK = (26, 96, 106)
GOLD = (250, 196, 64)
SHADOW = (90, 55, 30)


def room():
    vgradient(0, 700, WALL_TOP, WALL_BOT)
    # soft spotlight so the cat pops off the wall
    for rx, ry in ((500, 466), (455, 424), (412, 384), (368, 343),
                   (324, 302)):
        ellipse(410, 420, rx, ry, (255, 249, 231), alpha=24)
    # baseboard
    polygon([(0, 668), (1024, 668), (1024, 700), (0, 700)],
             (222, 190, 148))
    # framed fish picture, top right: the only witness
    rounded_rect(792, 84, 952, 244, 10, (122, 82, 48))
    rounded_rect(806, 98, 938, 230, 6, (214, 232, 238))
    ellipse(862, 164, 42, 20, (96, 156, 190))            # fish body
    polygon([(898, 164), (928, 142), (928, 186)], (96, 156, 190))
    ellipse(838, 158, 5, 5, (30, 50, 66))                # fish eye
    arc(872, 120, 26, 12, 0.2, 2.9, 4, (150, 196, 216))
    # table
    vgradient(700, 1024, TABLE_TOP, TABLE_BOT)
    _span(int(700 * SS), 0, S - 1, (204, 146, 94))
    _span(int(701 * SS), 0, S - 1, (196, 138, 86))
    for y in (782, 872, 962):                            # plank seams
        for yy in range(int(y * SS), int(y * SS) + 3):
            _span(yy, 0, S - 1, (110, 68, 38), alpha=120)
    ellipse(512, 730, 560, 60, (255, 226, 180), alpha=36)  # table sheen


def spill_and_prints():
    # shadow + glossy coffee puddle spreading from the mug mouth
    blob(716, 884, 196, [(0.16, 3, 0.7), (0.10, 5, 2.1)],
         SHADOW, alpha=70, squash=0.34)
    blob(706, 868, 188, [(0.17, 3, 0.7), (0.10, 5, 2.1), (0.06, 8, 0.3)],
         COFFEE, squash=0.36)
    blob(688, 858, 150, [(0.15, 3, 0.9), (0.08, 6, 1.4)],
         COFFEE_LT, alpha=110, squash=0.34)
    arc(640, 842, 92, 26, 2.9, 4.4, 7, (214, 164, 110), alpha=130)
    arc(760, 884, 70, 18, 0.4, 1.7, 6, (214, 164, 110), alpha=100)
    # flung droplets
    for x, y, r in ((512, 812, 10), (556, 776, 7), (486, 862, 8),
                    (606, 742, 6), (930, 812, 9), (962, 880, 7),
                    (880, 736, 6), (540, 916, 8)):
        ellipse(x, y, r, r * 0.72, COFFEE)
        ellipse(x - r * 0.3, y - r * 0.25, r * 0.32, r * 0.22,
                (220, 175, 120), alpha=160)
    # the evidence: wet paw prints walking from the spill to the cat
    for x, y, s, a in ((562, 896, 1.3, 0.6), (512, 932, 1.25, 1.0),
                       (466, 900, 1.18, 0.5)):
        paw_print(x, y, s, a)


def paw_print(x, y, s, tilt):
    ca, sa = math.cos(tilt), math.sin(tilt)
    def place(dx, dy, rx, ry):
        ellipse(x + (dx * ca - dy * sa) * s, y + (dx * sa + dy * ca) * s,
                rx * s, ry * s, COFFEE, alpha=205, rot=tilt)
    place(0, 6, 13, 10)
    for dx, dy in ((-15, -8), (-5, -13), (6, -13), (15, -8)):
        place(dx, dy, 5.5, 7.5)


def tail():
    # tail curls primly around the right side, tip resting by the spill
    pts = [(548, 796), (612, 850), (664, 834), (686, 784), (652, 740)]
    thick_line(pts, 52, FUR)
    thick_line(pts, 52, FUR_DARK, alpha=0)  # keep path warm for stripes
    for t in (0.18, 0.42, 0.66, 0.88):
        i = t * (len(pts) - 1)
        j = int(i)
        f = i - j
        x = pts[j][0] + (pts[j + 1][0] - pts[j][0]) * f
        y = pts[j][1] + (pts[j + 1][1] - pts[j][1]) * f
        ellipse(x, y, 15, 27, FUR_DARK, alpha=150, rot=0.5)
    ellipse(652, 740, 27, 27, CREAM)       # cream tail tip
    ellipse(658, 756, 12, 9, COFFEE, alpha=190)  # ...dipped in coffee
    ellipse(664, 778, 5, 8, COFFEE)         # one drip falling off it


def cat_body():
    ellipse(400, 858, 238, 42, SHADOW, alpha=80)          # ground shadow
    # haunches and pear-shaped sitting body
    ellipse(272, 756, 104, 122, FUR)
    ellipse(528, 756, 104, 122, FUR)
    ellipse(400, 660, 196, 216, FUR)
    ellipse(400, 700, 150, 176, FUR)
    # cream chest bib
    ellipse(400, 688, 104, 150, CREAM)
    ellipse(400, 600, 84, 92, CREAM)
    # short tabby stripes on the haunches
    for side in (-1, 1):
        for dy in (-64, -16, 32):
            thick_line([(400 + side * 128, 676 + dy),
                        (400 + side * 168, 690 + dy)],
                       14, FUR_DARK, alpha=165)
    # front legs straight down, paws together: butter wouldn't melt
    for x in (356, 444):
        rounded_rect(x - 34, 700, x + 34, 852, 32, FUR)
        ellipse(x, 856, 46, 30, CREAM)
        for dx in (-16, 0, 16):                            # toe lines
            thick_line([(x + dx, 842), (x + dx, 862)], 5,
                       (196, 150, 110), alpha=170)
    # right paw toes are stained with coffee. Coincidence, surely.
    ellipse(460, 862, 17, 13, COFFEE, alpha=185)
    ellipse(438, 870, 12, 9, COFFEE, alpha=150)


def cat_head():
    cx, cy = 400, 386
    # ears (left one flops a little, for maximum harmlessness)
    polygon([(cx - 158, cy - 96), (cx - 176, cy - 238), (cx - 52, cy - 158)],
             FUR)
    polygon([(cx + 158, cy - 96), (cx + 182, cy - 232), (cx + 52, cy - 158)],
             FUR)
    polygon([(cx - 140, cy - 116), (cx - 152, cy - 206), (cx - 78, cy - 152)],
             PINK)
    polygon([(cx + 140, cy - 116), (cx + 156, cy - 202), (cx + 78, cy - 152)],
             PINK)
    ellipse(cx - 172, cy - 232, 30, 16, FUR, rot=0.7)      # flopped tip
    # head
    ellipse(cx, cy, 188, 172, FUR)
    ellipse(cx, cy + 66, 150, 116, FUR)
    # cheek fluff
    for side in (-1, 1):
        polygon([(cx + side * 168, cy + 30), (cx + side * 216, cy + 78),
                 (cx + side * 158, cy + 96)], FUR)
        polygon([(cx + side * 156, cy + 92), (cx + side * 202, cy + 138),
                 (cx + side * 140, cy + 142)], FUR)
    # cream muzzle
    ellipse(cx, cy + 88, 104, 76, CREAM)
    ellipse(cx - 52, cy + 74, 58, 48, CREAM)
    ellipse(cx + 52, cy + 74, 58, 48, CREAM)
    # forehead tabby stripes
    for dx, tilt in ((-62, -0.35), (-22, -0.12), (22, 0.12), (62, 0.35)):
        thick_line([(cx + dx, cy - 160), (cx + dx + tilt * 60, cy - 104)],
                   15, FUR_DARK, alpha=180)
    # raised innocent brows
    arc(cx - 78, cy - 74, 44, 30, 3.5, 5.9, 10, FUR_DEEP)
    arc(cx + 78, cy - 74, 44, 30, 3.5, 5.9, 10, FUR_DEEP)
    # enormous eyes, gaze pointedly up and away from the crime scene
    for side in (-1, 1):
        ex = cx + side * 78
        ellipse(ex, cy - 6, 47, 58, (255, 252, 246))
        ellipse(ex - 19, cy - 25, 34, 42, IRIS)
        ellipse(ex - 21, cy - 27, 17, 30, PUPIL)
        ellipse(ex - 32, cy - 45, 11, 13, (255, 255, 255))
        ellipse(ex - 10, cy - 11, 5, 6, (255, 255, 255), alpha=220)
        arc(ex, cy - 8, 49, 60, 3.3, 6.1, 8, FUR_DEEP)     # upper lid line
        thick_line([(ex + side * 44, cy - 34), (ex + side * 62, cy - 46)],
                   7, FUR_DEEP)                            # lash flick
    # blush: the picture of innocence
    ellipse(cx - 128, cy + 62, 34, 20, PINK, alpha=110)
    ellipse(cx + 128, cy + 62, 34, 20, PINK, alpha=110)
    # nose and tiny 'w' mouth
    polygon([(cx - 17, cy + 52), (cx + 17, cy + 52), (cx, cy + 72)], NOSE)
    arc(cx - 20, cy + 72, 20, 15, 0.15, 2.9, 6, (150, 84, 62))
    arc(cx + 20, cy + 72, 20, 15, 0.25, 3.0, 6, (150, 84, 62))
    # whiskers, all present and correct
    for side in (-1, 1):
        for dy, lift in ((48, -16), (66, 2), (84, 20)):
            thick_line([(cx + side * 74, cy + dy),
                        (cx + side * 196, cy + dy + lift)],
                       5, (255, 250, 240), alpha=215)
    # tilted halo, slipping just a fraction
    ring(cx + 6, cy - 262, 96, 30, 15, (214, 150, 30), rot=-0.10)
    ring(cx + 6, cy - 266, 96, 30, 13, GOLD, rot=-0.10)
    ring(cx + 6, cy - 270, 96, 30, 6, (255, 226, 140), rot=-0.10)
    for x, y, r in ((238, 150, 9), (566, 128, 7), (596, 214, 6),
                    (206, 258, 6)):
        sparkle(x, y, r)


def sparkle(x, y, r):
    polygon([(x, y - r * 1.9), (x + r * 0.42, y - r * 0.42),
             (x + r * 1.9, y), (x + r * 0.42, y + r * 0.42),
             (x, y + r * 1.9), (x - r * 0.42, y + r * 0.42),
             (x - r * 1.9, y), (x - r * 0.42, y - r * 0.42)],
            (255, 214, 92), alpha=220)


def mug():
    # tipped on its side, mouth toward the cat, handle up in surrender
    ellipse(806, 884, 150, 30, SHADOW, alpha=75)
    # handle first (behind body)
    ring(836, 644, 58, 62, 27, MUG_DARK, rot=0.35)
    ring(836, 644, 58, 62, 18, MUG, rot=0.35)
    ring(836, 644, 58, 62, 7, (86, 176, 186), alpha=160, rot=0.35)
    # body: a fat cylinder lying down, axis tilted toward lower-left
    body = [(668, 716), (856, 648), (916, 792), (724, 868)]
    polygon(body, MUG)
    # shading along the lower edge and a cream band near the base
    polygon([(700, 812), (892, 736), (916, 792), (724, 868)], MUG_DARK,
             alpha=120)
    # base cap (right end)
    ellipse(886, 720, 42, 84, MUG_DARK, rot=0.36)
    ellipse(890, 718, 32, 72, (52, 148, 160), rot=0.36)
    # mouth (left end): rim, then the last of the coffee inside
    ellipse(694, 792, 46, 86, (245, 236, 214), rot=0.36)
    ellipse(692, 792, 36, 74, COFFEE, rot=0.36)
    ellipse(684, 762, 20, 38, COFFEE_LT, alpha=160, rot=0.36)
    arc(694, 792, 46, 86, 2.2, 4.6, 7, (255, 252, 244), alpha=200)
    # coffee still pouring out, joining the puddle
    polygon([(656, 828), (700, 806), (716, 862), (664, 878)], COFFEE)
    ellipse(672, 866, 34, 15, COFFEE)
    # glossy highlight down the body
    thick_line([(748, 728), (848, 684)], 15, (190, 232, 236), alpha=95)


def vignette():
    for i in range(44):
        t = i / 44.0
        ring(512, 512, 770 - i * 5, 770 - i * 5, 6, (96, 60, 34),
             alpha=int(30 * (1 - t)))


def downsample():
    out = bytearray(W * W * 3)
    row = S * 3
    for y in range(W):
        r0 = (2 * y) * row
        r1 = r0 + row
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1]
                          + buf[i1 + 4] + 2) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2]
                          + buf[i1 + 5] + 2) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    room()
    spill_and_prints()
    cat_body()
    tail()
    cat_head()
    mug()
    vignette()
    pixels = downsample()
    out_dir = "/output" if os.path.isdir("/output") else "."
    write_png(os.path.join(out_dir, "entry.png"), pixels)


if __name__ == "__main__":
    main()
