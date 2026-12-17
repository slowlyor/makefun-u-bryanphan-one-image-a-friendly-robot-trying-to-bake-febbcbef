#!/usr/bin/env python3
"""A tiny flour-dusted robot proudly presents a lopsided sourdough loaf.

Everything is drawn from scratch with the standard library only: flat,
warm, storybook shapes are rasterised on a 2048x2048 canvas (scanline
fills for ellipses and polygons), then box-downsampled to 1024x1024 for
clean anti-aliased edges and encoded as a PNG by hand.
"""
import math
import os
import random
import struct
import zlib

S = 2                 # supersampling factor
W = 1024 * S
H = 1024 * S
px = bytearray(W * H * 3)


def _span(y, x0, x1, rgb, alpha=255):
    """Fill one horizontal run, optionally alpha-blended."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        px[i:i + n * 3] = bytes(rgb) * n
    else:
        a = alpha / 255.0
        b = 1.0 - a
        r, g, bl = rgb
        for k in range(i, i + n * 3, 3):
            px[k] = int(px[k] * b + r * a)
            px[k + 1] = int(px[k + 1] * b + g * a)
            px[k + 2] = int(px[k + 2] * b + bl * a)


def rect(x, y, w, h, rgb, alpha=255):
    for yy in range(int(y * S), int((y + h) * S)):
        _span(yy, int(x * S), int((x + w) * S) - 1, rgb, alpha)


def vgrad(x, y, w, h, top, bottom):
    """Vertical gradient rectangle."""
    y0, y1 = int(y * S), int((y + h) * S)
    for yy in range(y0, y1):
        t = (yy - y0) / max(1, y1 - y0 - 1)
        rgb = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        _span(yy, int(x * S), int((x + w) * S) - 1, rgb)


def ellipse(cx, cy, rx, ry, rgb, alpha=255):
    cy *= S
    ry *= S
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * S * math.sqrt(1 - t * t)
        _span(yy, int(cx * S - dx), int(cx * S + dx), rgb, alpha)


def polygon(points, rgb, alpha=255):
    """Scanline even-odd polygon fill; points in 1024-space."""
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            _span(yy, int(nodes[i]), int(nodes[i + 1]), rgb, alpha)


def blob(cx, cy, rx, ry, wobble, seed, rgb, alpha=255, rot=0.0):
    """Organic closed blob: an ellipse whose radius wobbles by angle.

    `wobble` is a list of (harmonic, amplitude, phase); this is what makes
    the loaf lopsided, the flour splats irregular and the hat puffy.
    """
    rnd = random.Random(seed)
    terms = [(h, a, rnd.uniform(0, 6.283)) for h, a in wobble]
    pts = []
    for i in range(140):
        th = i / 140 * 2 * math.pi
        r = 1.0 + sum(a * math.sin(h * th + ph) for h, a, ph in terms)
        x = rx * r * math.cos(th)
        y = ry * r * math.sin(th)
        pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                    cy + x * math.sin(rot) + y * math.cos(rot)))
    polygon(pts, rgb, alpha)
    return pts


def line(x1, y1, x2, y2, width, rgb, alpha=255):
    """Thick round-capped line, stamped as a chain of small ellipses."""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / max(1.0, width * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                width / 2, width / 2, rgb, alpha)


def polyline(points, width, rgb, alpha=255):
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        line(x1, y1, x2, y2, width, rgb, alpha)


def bezier(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return pts


def arc(cx, cy, rx, ry, a0, a1, width, rgb, alpha=255):
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / 48),
            cy + ry * math.sin(a0 + (a1 - a0) * i / 48)) for i in range(49)]
    polyline(pts, width, rgb, alpha)


def rrect(x, y, w, h, r, rgb, alpha=255):
    rect(x + r, y, w - 2 * r, h, rgb, alpha)
    rect(x, y + r, w, h - 2 * r, rgb, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        ellipse(cx, cy, r, r, rgb, alpha)


# ---- palette -------------------------------------------------------------
CREAM = (255, 243, 222)
WALL_TOP = (255, 226, 190)
WALL_BOT = (250, 205, 160)
TEAL = (64, 145, 140)
TEAL_D = (43, 108, 105)
TEAL_L = (120, 190, 180)
MINT = (196, 232, 219)
ENAMEL = (253, 250, 240)
ENAMEL_SH = (232, 222, 200)
INK = (58, 44, 38)
CORAL = (238, 108, 82)
PINK = (250, 168, 150)
GOLD = (244, 183, 84)
CRUST = (196, 116, 52)
CRUST_D = (150, 78, 36)
CRUST_L = (232, 160, 84)
CRUMB = (252, 230, 184)
WOOD = (168, 110, 66)
WOOD_D = (128, 80, 46)
WHITE = (255, 255, 252)
FLOUR = (255, 252, 244)


def background():
    vgrad(0, 0, 1024, 1024, WALL_TOP, WALL_BOT)
    # soft sun-halo arch behind the hero, like a kitchen window at dawn
    ellipse(512, 470, 400, 400, (255, 214, 150))
    ellipse(512, 470, 362, 362, (255, 232, 188))
    ellipse(512, 470, 362, 362, (255, 255, 255), alpha=40)
    # window muntins, kept faint so the silhouette stays clean
    for x in (512,):
        rect(x - 7, 118, 14, 704, (244, 196, 140), alpha=120)
    rect(160, 463, 704, 14, (244, 196, 140), alpha=120)
    # teal tile band low on the wall
    rect(0, 742, 1024, 132, TEAL)
    for x in range(0, 1024, 128):
        rect(x, 742, 5, 132, TEAL_D, alpha=110)
    rect(0, 742, 1024, 6, TEAL_D, alpha=140)
    rect(0, 808, 1024, 5, TEAL_D, alpha=90)
    # wooden counter
    vgrad(0, 874, 1024, 150, WOOD, WOOD_D)
    rect(0, 874, 1024, 10, (196, 138, 86))
    for y, a in ((922, 70), (968, 60)):
        rect(0, y, 1024, 5, WOOD_D, alpha=a)
    # hanging utensils, small and at the edges
    line(96, 120, 96, 210, 10, TEAL_D)                      # ladle
    ellipse(96, 248, 34, 42, TEAL)
    ellipse(96, 240, 24, 30, TEAL_L)
    line(928, 120, 928, 190, 10, TEAL_D)                    # hanging pan
    ellipse(928, 248, 46, 46, TEAL_D)
    ellipse(928, 248, 34, 34, TEAL_L)
    # little shelf jars
    rrect(66, 470, 62, 92, 14, (250, 240, 220))
    rect(66, 500, 62, 30, CORAL)
    rrect(896, 470, 62, 92, 14, (250, 240, 220))
    rect(896, 500, 62, 30, GOLD)
    rect(52, 562, 92, 12, WOOD)
    rect(882, 562, 92, 12, WOOD)


def flour_puff(cx, cy, r, seed, alpha=235):
    blob(cx, cy, r, r * 0.72, [(3, 0.16), (5, 0.10)], seed, FLOUR, alpha=alpha)


def props():
    # spilled flour sack, left of the counter
    polygon([(118, 884), (150, 762), (232, 762), (262, 884)], (238, 224, 196))
    polygon([(150, 762), (232, 762), (224, 806), (158, 806)], (222, 202, 168))
    ellipse(191, 764, 42, 14, FLOUR)
    ellipse(191, 838, 34, 30, (250, 244, 226))
    arc(191, 838, 20, 17, 0.3, 5.6, 6, GOLD)                # wheat stamp
    flour_puff(300, 902, 52, 11, alpha=185)
    flour_puff(120, 912, 44, 12, alpha=185)
    # mixing bowl with dough, right side
    polygon([(742, 812), (918, 812), (884, 892), (776, 892)], CORAL)
    polygon([(742, 812), (918, 812), (906, 842), (754, 842)], (222, 88, 64))
    blob(830, 806, 74, 30, [(2, 0.08)], 21, CRUMB)
    line(872, 742, 906, 812, 16, WOOD)                      # spoon handle
    ellipse(868, 736, 20, 26, WOOD)
    flour_puff(716, 910, 40, 13, alpha=185)
    # rolling pin resting in front, right
    line(690, 946, 918, 922, 34, (222, 178, 124))
    line(662, 950, 700, 945, 16, WOOD_D)
    line(908, 923, 946, 918, 16, WOOD_D)
    # scattered flour dust and tiny footprints on the counter
    rnd = random.Random(7)
    for _ in range(90):
        x = rnd.uniform(40, 984)
        y = rnd.uniform(884, 1006)
        r = rnd.uniform(2.5, 7)
        ellipse(x, y, r, r * 0.6, FLOUR, alpha=rnd.randint(70, 170))
    for x, y in ((392, 962), (438, 982), (600, 962), (648, 982)):
        ellipse(x, y, 15, 8, FLOUR, alpha=200)
        for dx in (-10, 0, 10):
            ellipse(x + dx, y - 11, 4.5, 4.5, FLOUR, alpha=200)


def robot_body():
    # soft shadow under the hero
    ellipse(512, 922, 300, 40, (120, 70, 40), alpha=90)
    # stubby legs and big friendly shoes peeking under the loaf
    for cx in (430, 594):
        rrect(cx - 26, 838, 52, 58, 18, TEAL_D)
        ellipse(cx, 908, 58, 26, CORAL)
        ellipse(cx - 14, 896, 34, 14, (248, 140, 112))
        rect(cx - 58, 922, 116, 10, (196, 74, 56))
    # round enamel belly in a mint apron (mostly behind the loaf)
    ellipse(512, 700, 196, 210, ENAMEL)
    ellipse(512, 700, 196, 210, ENAMEL_SH, alpha=0)
    blob(512, 742, 150, 158, [(2, 0.03)], 31, MINT)         # apron
    arc(512, 610, 118, 96, 0.15 * math.pi, 0.85 * math.pi, 14, TEAL)
    # apron pocket + heart, visible in the gap below the loaf
    rrect(462, 806, 100, 66, 16, (170, 216, 200))
    for dx in (-17, 17):
        ellipse(512 + dx, 832, 19, 19, CORAL)
    polygon([(478, 838), (546, 838), (512, 876)], CORAL)
    # neck ring and a little bow tie under the chin
    rrect(462, 522, 100, 34, 14, TEAL_D)
    polygon([(512, 560), (452, 532), (452, 588)], CORAL)
    polygon([(512, 560), (572, 532), (572, 588)], CORAL)
    ellipse(512, 560, 17, 17, (214, 80, 60))


def robot_head():
    # ears: round dials with coral centres
    for cx in (330, 694):
        ellipse(cx, 404, 40, 48, TEAL)
        ellipse(cx, 404, 24, 30, TEAL_L)
        ellipse(cx, 404, 11, 13, CORAL)
    # the big round head
    ellipse(512, 400, 186, 168, ENAMEL)
    ellipse(512, 428, 186, 140, ENAMEL_SH, alpha=70)        # gentle shading
    ellipse(512, 392, 178, 158, ENAMEL)
    # face screen: warm dark panel the eyes glow on
    blob(512, 404, 138, 116, [(2, 0.02)], 41, (66, 58, 66))
    blob(512, 390, 126, 100, [(2, 0.02)], 42, (84, 72, 82), alpha=160)
    # huge sparkling eyes, gazing proudly down at the loaf
    for cx in (452, 572):
        ellipse(cx, 396, 37, 46, WHITE)
        ellipse(cx, 408, 24, 31, INK)
        ellipse(cx - 9, 392, 10, 13, WHITE)
        ellipse(cx + 10, 420, 6, 7, WHITE)
    # raised, delighted brows
    arc(452, 348, 40, 26, 1.15 * math.pi, 1.85 * math.pi, 11, ENAMEL)
    arc(572, 348, 40, 26, 1.15 * math.pi, 1.85 * math.pi, 11, ENAMEL)
    # open grin with a tongue
    blob(512, 470, 46, 34, [(2, 0.05)], 43, (122, 52, 48))
    ellipse(512, 492, 30, 16, (244, 128, 128))
    arc(512, 452, 48, 30, 0.08 * math.pi, 0.92 * math.pi, 9, WHITE)
    # rosy cheeks, one dusted white with flour
    ellipse(404, 466, 30, 19, PINK, alpha=215)
    ellipse(620, 466, 30, 19, PINK, alpha=215)
    flour_puff(628, 452, 30, 51, alpha=230)
    flour_puff(392, 330, 34, 52, alpha=200)
    flour_puff(660, 318, 26, 53, alpha=190)
    # a flour handprint smudge on the forehead
    flour_puff(512, 300, 40, 54, alpha=150)


def chef_hat():
    # tilted puffy hat, squashed a little on one side
    blob(478, 196, 150, 92, [(3, 0.13), (5, 0.06)], 61, WHITE, rot=-0.10)
    blob(404, 222, 78, 66, [(3, 0.12)], 62, WHITE)
    blob(566, 206, 84, 72, [(3, 0.12)], 63, WHITE)
    blob(478, 196, 150, 92, [(3, 0.13), (5, 0.06)], 61,
         (238, 232, 218), alpha=70, rot=-0.10)
    # hat band, sitting crooked
    polygon([(352, 262), (612, 238), (618, 300), (358, 326)], (250, 246, 236))
    polygon([(352, 262), (612, 238), (614, 262), (355, 288)], (232, 224, 204))
    flour_puff(430, 176, 44, 64, alpha=170)
    flour_puff(560, 150, 34, 65, alpha=150)
    # antenna poking out from under the hat, tipped with a wheat grain
    polyline(bezier((636, 300), (700, 262), (716, 214), (700, 168)), 11, TEAL_D)
    ellipse(698, 158, 17, 26, GOLD)
    line(698, 140, 698, 116, 6, CRUST)


def arms_behind():
    # arms stretched wide around the enormous loaf
    for side in (-1, 1):
        sx = 512 + side * 168
        pts = bezier((sx, 648), (512 + side * 300, 640),
                     (512 + side * 322, 716), (512 + side * 268, 764))
        polyline(pts, 44, TEAL)
        polyline(pts, 54, TEAL_D, alpha=0)
        # enamel cuff at the wrist
        ellipse(512 + side * 276, 752, 34, 34, ENAMEL)


def loaf():
    """The star: a sourdough so lopsided it is basically two breads.

    A tall proud dome on the left collapses into a drooping, pointy tail
    on the right; deep scoring slashes gape open along the dome.
    """
    outline = []
    outline += bezier((258, 798), (228, 652), (322, 542), (466, 534))
    outline += bezier((466, 534), (596, 528), (688, 592), (742, 678))
    outline += bezier((742, 678), (806, 742), (852, 792), (812, 826))
    outline += bezier((812, 826), (668, 880), (372, 880), (258, 798))
    polygon(outline, CRUST)
    # sunlit upper crust, following the same silhouette, shrunk upward
    inner = [(512 + (x - 512) * 0.93, y - 26 - max(0, 800 - y) * 0.05)
             for x, y in outline]
    polygon(inner, CRUST_L)
    blob(430, 636, 168, 104, [(2, 0.06), (3, 0.04)], 71,
         (240, 178, 96), alpha=190, rot=-0.12)
    # toasted base band
    polygon([(262, 800), (814, 800), (822, 806), (700, 862),
             (380, 866), (252, 806)], CRUST_D, alpha=150)
    # the drooping tail gets its own darker, sadder shading
    blob(752, 748, 74, 52, [(2, 0.10)], 72, CRUST, alpha=170, rot=0.5)
    # deep scoring slashes gaping along the dome
    for cx, cy, ln, ang in ((372, 622, 118, -0.55), (486, 592, 132, -0.42),
                            (598, 626, 108, -0.30)):
        blob(cx, cy, ln / 2, 21, [(2, 0.10)], int(cx), CRUST_D, rot=ang)
        blob(cx, cy - 3, ln / 2 - 7, 15, [(2, 0.10)], int(cx), CRUMB, rot=ang)
        blob(cx, cy - 7, ln / 4, 7, [(2, 0.10)], int(cx), WHITE,
             alpha=160, rot=ang)
    # one brave little slash on the droopy tail
    line(712, 716, 782, 756, 20, CRUST_D)
    line(712, 716, 782, 756, 13, CRUMB)
    # flour dusting baked onto the crust
    flour_puff(340, 706, 42, 73, alpha=105)
    flour_puff(560, 712, 50, 74, alpha=95)
    flour_puff(668, 580, 40, 75, alpha=140)
    flour_puff(452, 562, 34, 76, alpha=120)
    # seeds and toast speckles
    rnd = random.Random(99)
    for _ in range(130):
        x = rnd.uniform(280, 800)
        y = rnd.uniform(560, 840)
        # keep speckles roughly inside the loaf silhouette
        if (x - 512) ** 2 / 290 ** 2 + (y - 700) ** 2 / 165 ** 2 < 1:
            r = rnd.uniform(2.5, 5.5)
            ellipse(x, y, r, r * 0.7,
                    CRUST_D if rnd.random() < 0.6 else CRUMB, alpha=150)
    # hands gripping the front edges, fingers splayed with effort
    for side in (-1, 1):
        hx = 512 + side * 262
        ellipse(hx, 768, 40, 36, ENAMEL)
        for i, dy in enumerate((-30, -10, 12, 32)):
            fx = hx - side * 34
            line(hx - side * 8, 768 + dy * 0.7, fx, 768 + dy, 17, ENAMEL)
            ellipse(fx, 768 + dy, 10, 10, ENAMEL)
        flour_puff(hx, 748, 26, 80 + side, alpha=210)


def steam_and_sparkles():
    # proud little steam curls rising off the crust
    for x, y, flip in ((252, 548, 1), (786, 612, -1)):
        pts = bezier((x, y), (x + 34 * flip, y - 44),
                     (x - 34 * flip, y - 84), (x + 10 * flip, y - 128))
        polyline(pts, 13, WHITE, alpha=165)
    # sparkles of triumph around the loaf
    for cx, cy, r in ((196, 560, 26), (838, 520, 30), (872, 700, 22),
                      (160, 720, 20), (640, 452, 20)):
        polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28),
                 (cx + r, cy), (cx + r * 0.28, cy + r * 0.28),
                 (cx, cy + r), (cx - r * 0.28, cy + r * 0.28),
                 (cx - r, cy), (cx - r * 0.28, cy - r * 0.28)], GOLD)
    # flour motes drifting in the warm light
    rnd = random.Random(5)
    for _ in range(70):
        x, y = rnd.uniform(60, 964), rnd.uniform(80, 860)
        r = rnd.uniform(2, 5)
        ellipse(x, y, r, r, WHITE, alpha=rnd.randint(60, 150))


# tiny stroke font, just enough for the speech bubble
_GLYPHS = {
    "T": [[(0, 0), (1, 0)], [(0.5, 0), (0.5, 1)]],
    "A": [[(0, 1), (0.5, 0), (1, 1)], [(0.22, 0.62), (0.78, 0.62)]],
    "D": [[(0, 0), (0, 1)], [(0, 0), (0.62, 0.12), (0.85, 0.5),
                             (0.62, 0.88), (0, 1)]],
    "-": [[(0.1, 0.5), (0.9, 0.5)]],
    "!": [[(0.5, 0), (0.5, 0.68)], [(0.5, 0.92), (0.5, 1.0)]],
}


def speech():
    # "TA-DA!" — the whole comic idea in one bubble
    polygon([(742, 226), (664, 322), (798, 248)], WHITE)
    ellipse(806, 168, 158, 84, WHITE)
    ellipse(806, 168, 158, 84, (240, 226, 204), alpha=0)
    text, x, y, w, h = "TA-DA!", 682, 130, 38, 62
    for ch in text:
        for stroke in _GLYPHS[ch]:
            polyline([(x + gx * w, y + gy * h) for gx, gy in stroke],
                     11, CRUST_D)
        x += w + 9


def write_png(path):
    """Box-downsample 2048 -> 1024 and encode a PNG with zlib."""
    raw = bytearray()
    stride = W * 3
    for y in range(1024):
        raw.append(0)                       # filter: none
        r0 = (2 * y) * stride
        r1 = r0 + stride
        row = bytearray(1024 * 3)
        for x in range(1024):
            i = x * 6
            o = x * 3
            for c in range(3):
                row[o + c] = (px[r0 + i + c] + px[r0 + i + 3 + c] +
                              px[r1 + i + c] + px[r1 + i + 3 + c] + 2) // 4
        raw += row

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    background()
    props()
    robot_body()
    arms_behind()
    robot_head()
    chef_hat()
    loaf()
    steam_and_sparkles()
    speech()
    out = os.environ.get("ENTRY_OUT", "/output/entry.png")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    size = write_png(out)
    print(f"wrote {out}: 1024x1024 PNG, {size} bytes")


if __name__ == "__main__":
    main()
