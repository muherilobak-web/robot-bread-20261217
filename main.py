#!/usr/bin/env python3
"""A tiny earnest kitchen robot proudly holding a lopsided sourdough.

Pure standard library: the picture is rasterised by hand at 2x size,
box-downscaled for anti-aliasing, and written as a PNG with zlib+struct.
No external assets, no third-party packages.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024 * S           # internal canvas
OUT = 1024                 # final size
buf = bytearray(W * H * 3)

# ---------------------------------------------------------------- colours
def C(hexstr):
    h = hexstr.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

INK      = C('#5a3826')   # warm dark-brown outline
WALL_TOP = C('#ffedcb')
WALL_BOT = C('#f8cf9e')
HALO     = C('#fff6dd')
COUNTER  = C('#c98a56')
COUNTER_D= C('#a96f3f')
TEAL     = C('#3f9d96')
TEAL_D   = C('#2c7a74')
TEAL_L   = C('#79c6bd')
CREAM    = C('#fff4e0')
FACE     = C('#fff8ea')
CHEEK    = C('#f6a08c')
CRUST_T  = C('#eaa653')
CRUST_B  = C('#b96f2c')
CRUST_D  = C('#96551f')
SLASH    = C('#f7dcab')
FLOUR    = C('#fffdf6')
APRON    = C('#fff1d8')
APRON_SH = C('#f0d9b4')
WOOD     = C('#b07a45')
WOOD_D   = C('#8a5a30')
PINK     = C('#ef8f7d')
YELLOW   = C('#ffd66e')

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t + 0.5) for i in range(3))

# ---------------------------------------------------------------- raster
def _row_span(y, x0, x1, col, alpha):
    """Fill horizontal span [x0,x1) on row y (internal pixels)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0); x1 = min(W, x1)
    if x1 <= x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0
    if alpha >= 255:
        buf[i:i + n * 3] = bytes(col) * n
    else:
        a = alpha / 255.0
        ia = 1.0 - a
        r, g, b = col
        for k in range(i, i + n * 3, 3):
            buf[k]     = int(r * a + buf[k] * ia + 0.5)
            buf[k + 1] = int(g * a + buf[k + 1] * ia + 0.5)
            buf[k + 2] = int(b * a + buf[k + 2] * ia + 0.5)

def poly(pts, col, alpha=255, grad=None):
    """Scanline polygon fill. pts in 1024-space. grad=(y0,y1,c0,c1)."""
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    y_lo = max(0, int(math.floor(min(ys))))
    y_hi = min(H - 1, int(math.ceil(max(ys))))
    edges = []
    m = len(p)
    for i in range(m):
        x1, y1 = p[i]; x2, y2 = p[(i + 1) % m]
        if y1 != y2:
            edges.append((y1, y2, x1, x2))
    for y in range(y_lo, y_hi + 1):
        yc = y + 0.5
        xs = []
        for y1, y2, x1, x2 in edges:
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        if len(xs) < 2:
            continue
        xs.sort()
        if grad:
            gy0, gy1, gc0, gc1 = grad
            t = (yc / S - gy0) / max(1.0, (gy1 - gy0))
            c = lerp(gc0, gc1, min(1.0, max(0.0, t)))
        else:
            c = col
        for j in range(0, len(xs) - 1, 2):
            _row_span(y, int(math.ceil(xs[j] - 0.5)),
                      int(math.ceil(xs[j + 1] - 0.5)), c, alpha)

def ellipse(cx, cy, rx, ry, col, alpha=255, grad=None, rot=0.0):
    if rot:
        pts = []
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(72):
            t = 2 * math.pi * i / 72
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        poly(pts, col, alpha, grad)
        return
    y_lo = max(0, int(math.floor((cy - ry) * S)))
    y_hi = min(H - 1, int(math.ceil((cy + ry) * S)))
    for y in range(y_lo, y_hi + 1):
        dy = ((y + 0.5) / S - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        if grad:
            gy0, gy1, gc0, gc1 = grad
            t = ((y + 0.5) / S - gy0) / max(1.0, (gy1 - gy0))
            c = lerp(gc0, gc1, min(1.0, max(0.0, t)))
        else:
            c = col
        _row_span(y, int(math.ceil((cx - dx) * S - 0.5)),
                  int(math.ceil((cx + dx) * S - 0.5)), c, alpha)

def circle(cx, cy, r, col, alpha=255):
    ellipse(cx, cy, r, r, col, alpha)

def blob_pts(ctrl, samples=14):
    """Closed Catmull-Rom spline through control points -> polygon pts."""
    pts = []
    m = len(ctrl)
    for i in range(m):
        p0 = ctrl[(i - 1) % m]; p1 = ctrl[i]
        p2 = ctrl[(i + 1) % m]; p3 = ctrl[(i + 2) % m]
        for j in range(samples):
            t = j / samples; t2 = t * t; t3 = t2 * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            pts.append((x, y))
    return pts

def blob(ctrl, col, alpha=255, grad=None, outline=0.0):
    pts = blob_pts(ctrl)
    if outline:
        cx = sum(p[0] for p in ctrl) / len(ctrl)
        cy = sum(p[1] for p in ctrl) / len(ctrl)
        big = [(cx + (x - cx) * (1 + outline / 160.0),
                cy + (y - cy) * (1 + outline / 160.0)) for x, y in pts]
        # widen more uniformly: also push along centroid direction
        poly(big, INK, alpha)
    poly(pts, col, alpha, grad)
    return pts

def rrect_pts(cx, cy, w, h, r, rot=0.0):
    pts = []
    for (ox, oy, a0) in ((w/2-r, -h/2+r, -90), (w/2-r, h/2-r, 0),
                         (-w/2+r, h/2-r, 90), (-w/2+r, -h/2+r, 180)):
        for i in range(13):
            a = math.radians(a0 + 90 * i / 12)
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    if rot:
        ca, sa = math.cos(rot), math.sin(rot)
        pts = [(x * ca - y * sa, x * sa + y * ca) for x, y in pts]
    return [(cx + x, cy + y) for x, y in pts]

def rrect(cx, cy, w, h, r, col, alpha=255, grad=None, rot=0.0, outline=0.0):
    if outline:
        poly(rrect_pts(cx, cy, w + outline * 2, h + outline * 2,
                       r + outline, rot), INK, alpha)
    poly(rrect_pts(cx, cy, w, h, r, rot), col, alpha, grad)

def thick_line(pts, width, col, alpha=255, outline=0.0):
    """Polyline with round joints/caps. Optional ink underlay."""
    if outline:
        thick_line(pts, width + outline * 2, INK, alpha)
    r = width / 2.0
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]; x2, y2 = pts[i + 1]
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * r, dx / ln * r
        poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
              (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, alpha)
        circle(x1, y1, r, col, alpha)
    circle(pts[-1][0], pts[-1][1], r, col, alpha)

def bez(p0, p1, p2, p3, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u*u*t * p1[0] +
                    3 * u*t*t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u*u*t * p1[1] +
                    3 * u*t*t * p2[1] + t**3 * p3[1]))
    return pts

def star(cx, cy, r, col, alpha=255):
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    poly(pts, col, alpha)

def soft_shadow(cx, cy, rx, ry):
    for i, a in enumerate((26, 34, 44)):
        f = 1.0 - i * 0.18
        ellipse(cx, cy, rx * f, ry * f, C('#8a5a34'), a)

# ---------------------------------------------------------------- scene
def draw():
    # wall gradient
    for y in range(H):
        t = y / H
        c = lerp(WALL_TOP, WALL_BOT, t)
        i = y * W * 3
        buf[i:i + W * 3] = bytes(c) * W
    # warm halo behind the hero
    ellipse(512, 470, 430, 440, HALO, 120)
    ellipse(512, 470, 340, 350, HALO, 110)
    # faint scallop wallpaper dots, barely there
    for row in range(6):
        for col in range(9):
            cx = 70 + col * 112 + (56 if row % 2 else 0)
            cy = 66 + row * 128
            if 180 < cx < 850 and cy < 430:
                continue
            circle(cx, cy, 7, C('#f2cf9f'), 90)
    # counter
    poly([(0, 842), (1024, 842), (1024, 1024), (0, 1024)], COUNTER,
         grad=(842, 1024, C('#d69a63'), COUNTER_D))
    poly([(0, 842), (1024, 842), (1024, 856), (0, 856)], C('#e2aa72'))
    thick_line([(0, 844), (1024, 844)], 5, INK)
    for x in (140, 420, 700, 930):     # faint plank seams
        thick_line([(x, 880), (x - 26, 1024)], 4, C('#b57c49'), 120)

    # ---- props: mixing bowl (left), flour sack (right) ----
    soft_shadow(168, 892, 118, 20)
    # spoon handle poking out of bowl
    thick_line([(196, 806), (248, 726)], 15, WOOD, outline=3.5)
    ellipse(254, 716, 17, 24, WOOD, rot=0.6)
    # dough mound in bowl
    blob([(102, 808), (122, 752), (176, 734), (222, 766), (230, 808)],
         C('#f3ddba'), outline=4)
    ellipse(160, 762, 30, 13, C('#f9ecd2'), 180, rot=-0.25)
    # bowl body
    blob([(62, 812), (86, 884), (150, 902), (224, 886), (264, 814),
          (220, 798), (108, 798)], TEAL, outline=5,
         grad=(800, 905, TEAL_L, TEAL_D))
    ellipse(163, 806, 101, 17, TEAL_D)
    ellipse(163, 803, 92, 13, C('#f3ddba'))
    ellipse(118, 848, 30, 12, TEAL_L, 130, rot=-0.5)

    soft_shadow(862, 894, 104, 19)
    # flour sack
    blob([(796, 776), (788, 862), (820, 896), (906, 896), (934, 856),
          (926, 776), (884, 748), (828, 750)], C('#e9d3ac'), outline=5,
         grad=(748, 898, C('#f4e3c0'), C('#d9ba86')))
    # folded cuff + flour mound
    blob([(800, 778), (812, 736), (862, 720), (912, 736), (924, 778),
          (862, 794)], C('#dcc096'), outline=4)
    blob([(822, 742), (848, 712), (884, 714), (902, 742), (862, 754)],
         FLOUR, outline=3)
    # wheat-ish sprig mark on sack (no text): three grains on a stem
    thick_line([(862, 862), (862, 800)], 6, C('#b98c4e'))
    for dy, dx in ((10, -24), (10, 24), (-12, -21), (-12, 21), (-34, 0)):
        ellipse(862 + dx, 828 + dy, 10, 17, C('#c49a5e'), rot=dx * 0.028)
    # spilled flour by the sack
    ellipse(788, 900, 44, 10, FLOUR, 200)
    ellipse(930, 904, 34, 8, FLOUR, 180)

    # ---- robot shadow ----
    soft_shadow(508, 906, 205, 27)

    # ---- arms (behind loaf board, in front of body sides) ----
    # left arm reaches up-left, elbow out; right arm up-right, straining
    thick_line([(408, 688), (292, 548), (304, 428), (330, 344)],
               34, TEAL, outline=4.5)
    thick_line([(408, 688), (292, 548), (304, 428), (330, 344)],
               15, TEAL_L, 90)
    thick_line([(604, 688), (726, 556), (720, 456), (692, 402)],
               34, TEAL, outline=4.5)
    thick_line([(604, 688), (726, 556), (720, 456), (692, 402)],
               15, TEAL_L, 90)
    # flour dust on the forearms
    for px, py, r in ((298, 452, 11), (310, 472, 8), (292, 486, 7),
                      (722, 478, 11), (712, 500, 8), (730, 514, 7)):
        circle(px, py, r, FLOUR, 215)
    # shoulder joints
    ellipse(408, 688, 31, 31, TEAL_D)
    ellipse(604, 688, 31, 31, TEAL_D)
    circle(398, 678, 10, TEAL_L)

    for pts in (bez((252, 512), (238, 544), (240, 578), (256, 604)),
                bez((770, 520), (784, 552), (782, 586), (766, 612))):
        thick_line(pts, 7, INK, 110)
    # ---- legs & feet (body leans left, countering the loaf) ----
    thick_line([(462, 822), (452, 866)], 34, TEAL_D, outline=4)
    thick_line([(556, 822), (574, 864)], 34, TEAL_D, outline=4)
    ellipse(442, 886, 52, 24, INK)
    ellipse(442, 882, 52, 24, C('#7a4a2e'))
    ellipse(442, 876, 44, 17, C('#96603a'))
    ellipse(592, 878, 52, 24, INK, rot=-0.32)
    ellipse(592, 874, 52, 24, C('#7a4a2e'), rot=-0.32)
    ellipse(598, 866, 42, 16, C('#96603a'), rot=-0.32)

    # ---- body: small, rounded, leaning slightly left ----
    blob([(500, 628), (596, 652), (622, 742), (592, 830), (500, 852),
          (406, 830), (382, 738), (410, 650)], TEAL, outline=5.5,
         grad=(628, 852, TEAL_L, TEAL_D))
    # belly light
    ellipse(462, 716, 58, 86, TEAL_L, 90, rot=0.25)
    # neck
    rrect(502, 632, 74, 40, 14, TEAL_D, outline=4)
    # apron
    blob([(500, 668), (566, 684), (580, 772), (548, 838), (452, 838),
          (420, 770), (436, 682)], APRON, outline=4.5,
         grad=(668, 840, C('#fff8e8'), APRON_SH))
    # apron straps + neck loop
    thick_line(bez((452, 676), (468, 636), (536, 636), (552, 678)),
               11, APRON_SH, outline=3)
    # pocket
    blob([(500, 776), (544, 782), (540, 826), (462, 826), (458, 784)],
         C('#f7e3bd'), outline=3.5)
    thick_line([(462, 788), (540, 788)], 5, C('#dcb87e'))
    # flour handprint on apron (tan offset shadow makes it read)
    for ox, oy, col, al in ((4, 4, C('#e0bd85'), 200), (0, 0, FLOUR, 240)):
        ellipse(468 + ox, 730 + oy, 16, 19, col, al, rot=-0.3)
        for dx, dy in ((-17, -18), (-7, -25), (4, -26), (14, -20)):
            thick_line([(468 + ox + dx * 0.5, 730 + oy + dy * 0.4),
                        (468 + ox + dx, 730 + oy + dy)], 10, col, al)
    # flour smears on body side
    for px, py, r in ((596, 744, 12), (606, 766, 9), (590, 782, 7),
                      (410, 778, 10), (402, 798, 7)):
        circle(px, py, r, FLOUR, 205)
    # chest button light
    ellipse(502, 690, 12, 12, INK)
    ellipse(502, 690, 9, 9, YELLOW)
    circle(499, 687, 3, FLOUR)

    # ---- head: big, earnest, tilted up toward the loaf ----
    # ear knobs
    ellipse(344, 552, 30, 38, INK)
    ellipse(344, 552, 26, 34, TEAL_D)
    ellipse(344, 552, 13, 18, TEAL_L)
    ellipse(660, 544, 30, 38, INK)
    ellipse(660, 544, 26, 34, TEAL_D)
    ellipse(660, 544, 13, 18, TEAL_L)
    # shell
    rrect(502, 540, 330, 262, 96, TEAL, outline=6, rot=-0.035,
          grad=(410, 672, TEAL_L, TEAL_D))
    # face plate
    rrect(502, 552, 282, 216, 82, FACE, outline=4, rot=-0.035,
          grad=(446, 660, C('#fffdf4'), C('#ffeccf')))
    # flour dust on forehead / cheek (under features, over plate edge)
    ellipse(404, 472, 34, 20, FLOUR, 200, rot=-0.5)
    ellipse(612, 610, 26, 17, FLOUR, 190, rot=0.5)
    circle(428, 452, 9, FLOUR, 200)
    circle(596, 478, 7, FLOUR, 180)

    # raised proud brows
    thick_line(bez((402, 500), (430, 478), (466, 476), (486, 494)),
               10, INK)
    thick_line(bez((528, 490), (552, 468), (590, 468), (610, 488)),
               10, INK)
    # big eyes gazing up at the loaf
    for ex, ey in ((444, 542), (568, 536)):
        ellipse(ex, ey, 34, 42, INK)
        ellipse(ex - 4, ey - 10, 29, 36, C('#3a2a20'))
        ellipse(ex - 5, ey - 21, 17, 20, C('#57402e'))
        circle(ex - 14, ey - 29, 10, FLOUR)
        circle(ex + 7, ey - 6, 5, FLOUR, 230)
    # cheeks
    ellipse(404, 604, 30, 17, CHEEK, 190, rot=-0.15)
    ellipse(606, 596, 30, 17, CHEEK, 190, rot=0.15)
    ellipse(388, 592, 21, 12, FLOUR, 175, rot=-0.35)
    circle(404, 580, 8, FLOUR, 160)
    ellipse(618, 584, 15, 9, FLOUR, 150, rot=0.4)
    # small proud open smile
    blob([(502, 596), (536, 590), (540, 618), (522, 640), (490, 638),
          (472, 616), (478, 594)], C('#7c3f2a'), outline=3.5)
    blob([(506, 622), (528, 620), (524, 638), (492, 636), (488, 624)],
         PINK)
    ellipse(488, 602, 12, 6, FLOUR, 220, rot=-0.4)
    # nose dot
    circle(506, 578, 6, C('#e0a184'))
    circle(510, 574, 5, FLOUR, 230)

    # antenna (right of hat) with glowing ball
    thick_line(bez((640, 456), (676, 428), (694, 434), (698, 456)),
               11, TEAL_D, outline=3)
    circle(698, 466, 21, INK)
    circle(698, 466, 17, YELLOW)
    circle(691, 459, 6, FLOUR)
    # one effort sweat-drop by the right cheek
    blob([(682, 528), (694, 552), (690, 572), (674, 572), (670, 552)],
         C('#9fd8e8'), outline=3)
    circle(678, 556, 4, FLOUR, 220)

    # chef hat, small and tilted, perched left on the head
    blob([(326, 468), (300, 426), (324, 388), (378, 376), (424, 398),
          (428, 444), (394, 472)], FLOUR, outline=5,
         grad=(374, 472, C('#ffffff'), C('#f0dfc2')))
    ellipse(346, 418, 24, 19, C('#f6ead2'), 160, rot=-0.4)
    ellipse(398, 410, 19, 15, C('#f6ead2'), 130, rot=0.3)
    rrect(374, 468, 142, 40, 18, C('#fdf3df'), outline=4.5, rot=-0.20)
    ellipse(344, 456, 15, 8, FLOUR, 200, rot=-0.3)
    ellipse(392, 402, 20, 11, FLOUR, 185, rot=0.35)
    circle(356, 428, 8, FLOUR, 170)

    # ---- the loaf: hilariously lopsided, held high ----
    # wooden board, tilted hard (left side high, droopy side sagging)
    poly([(192, 312), (814, 400), (826, 432), (204, 346)], INK)
    poly([(198, 310), (808, 398), (818, 424), (210, 338)], WOOD,
         grad=(308, 426, C('#c08d55'), WOOD_D))
    thick_line([(238, 327), (772, 410)], 5, WOOD_D, 130)

    # loaf body: giant bulge left, deflated droop spilling right
    loaf_ctrl = [(302, 320), (216, 296), (192, 216), (244, 124),
                 (352, 66), (480, 62), (568, 110), (614, 180),
                 (696, 232), (776, 284), (800, 354), (772, 412),
                 (706, 406), (560, 368), (402, 340)]
    blob(loaf_ctrl, CRUST_T, outline=7,
         grad=(58, 412, C('#f2bc6d'), C('#a55f24')))
    # darker crust along the bottom
    blob([(302, 320), (402, 340), (560, 368), (706, 406), (772, 412),
          (788, 372), (700, 366), (520, 338), (360, 316), (250, 300)],
         CRUST_D, 150)
    # big soft highlight on the giant bulge
    ellipse(356, 168, 118, 72, C('#f8cd85'), 150, rot=-0.45)
    ellipse(322, 140, 62, 35, C('#fbe0a8'), 150, rot=-0.45)
    # sad little highlight on the deflated side
    ellipse(714, 262, 52, 26, C('#e8a558'), 130, rot=0.35)
    # scoring slashes: rounded curved cuts opening in the crust
    for (sx, sy, ln, ang) in ((352, 176, 158, -0.62), (420, 256, 122, -0.62)):
        ca, sa = math.cos(ang), math.sin(ang)
        x0, y0 = sx - ln / 2 * ca, sy - ln / 2 * sa
        x1, y1 = sx + ln / 2 * ca, sy + ln / 2 * sa
        # control points bowed perpendicular for a banana curve
        mx, my = sx - sa * 16, sy + ca * 16
        pts = bez((x0, y0), (x0 + (mx - x0) * 0.7, y0 + (my - y0) * 0.7),
                  (x1 + (mx - x1) * 0.7, y1 + (my - y1) * 0.7), (x1, y1), 28)
        thick_line(pts, 27, SLASH, outline=3.5)
        # shadowed inner lip of the cut, offset to one side
        pts_in = [(x + sa * 6, y - ca * 6) for x, y in pts[4:-4]]
        thick_line(pts_in, 7, C('#d9a75e'))
        # pale floury highlight on the other lip
        pts_hi = [(x - sa * 8, y + ca * 8) for x, y in pts[6:-6]]
        thick_line(pts_hi, 6, FLOUR, 170)
    # one brave little slash on the droopy side
    thick_line(bez((668, 262), (700, 244), (738, 248), (760, 272)),
               14, SLASH, outline=3)
    thick_line(bez((656, 252), (690, 272), (724, 278), (756, 268)),
               6, CRUST_D, 130)
    thick_line(bez((664, 356), (700, 372), (740, 374), (770, 360)),
               6, CRUST_D, 120)
    # cracks on the deflated side
    thick_line([(642, 300), (674, 320), (666, 344)], 5, CRUST_D, 170)
    thick_line([(720, 330), (748, 348)], 5, CRUST_D, 150)
    # flour dusting on top of the loaf
    ellipse(424, 90, 88, 25, FLOUR, 150, rot=-0.12)
    ellipse(302, 122, 46, 20, FLOUR, 130, rot=-0.5)
    ellipse(642, 212, 40, 15, FLOUR, 110, rot=0.2)
    for dx, dy, r in ((-150, -30, 6), (-60, -52, 5), (40, -48, 6),
                      (120, -20, 5), (210, 60, 5)):
        circle(470 + dx, 142 + dy, r, FLOUR, 170)
    for px, py, r in ((268, 286, 5), (330, 306, 4), (452, 300, 5),
                      (540, 268, 4), (612, 300, 5), (688, 330, 4),
                      (250, 196, 4), (520, 168, 4), (600, 222, 4),
                      (420, 222, 4), (740, 316, 4), (356, 258, 4)):
        circle(px, py, r, CRUST_D, 75)
    # hands gripping the board front edge, over the loaf's belly
    for hx, hy in ((330, 344), (692, 406)):
        ellipse(hx, hy, 35, 28, INK)
        ellipse(hx, hy - 3, 31, 24, C('#f6d7ae'))
        for fx in (-19, -7, 6, 18):
            thick_line([(hx + fx, hy - 17), (hx + fx, hy + 3)], 6,
                       C('#c98f5a'))
        ellipse(hx - 8, hy - 12, 13, 7, FLOUR, 170, rot=-0.3)

    # steam curls: fresh out of the oven
    for (sx, sy, flip) in ((262, 66, 1), (566, 44, -1), (748, 178, 1)):
        pts = bez((sx, sy + 44), (sx - 26 * flip, sy + 16),
                  (sx + 26 * flip, sy - 8), (sx - 6 * flip, sy - 38))
        thick_line(pts, 13, FLOUR, 165)
        thick_line(pts, 6, FLOUR, 200)

    # flour puffs drifting off the board + proud sparkles
    for (px, py, pr) in ((232, 380, 20), (262, 400, 14), (788, 442, 18),
                         (756, 460, 12), (512, 396, 13)):
        circle(px, py, pr, FLOUR, 170)
        circle(px - pr, py + 6, pr * 0.6, FLOUR, 140)
        circle(px + pr, py + 5, pr * 0.55, FLOUR, 140)
    star(150, 470, 26, YELLOW, 235)
    star(880, 470, 22, YELLOW, 235)
    star(846, 120, 18, YELLOW, 220)
    star(128, 640, 17, YELLOW, 200)
    # floating flour specks
    for (px, py, r) in ((210, 540, 5), (820, 580, 6), (760, 660, 4),
                        (262, 668, 4), (660, 470, 4), (352, 478, 4),
                        (896, 720, 5), (116, 760, 4)):
        circle(px, py, r, FLOUR, 190)
    # flour dusting on the counter around the robot
    ellipse(392, 912, 58, 9, FLOUR, 105)
    ellipse(628, 916, 48, 8, FLOUR, 95)
    ellipse(508, 928, 78, 8, FLOUR, 70)
    for px, py, r in ((330, 922, 5), (452, 918, 4), (566, 924, 5),
                      (688, 920, 4), (742, 912, 4)):
        circle(px, py, r, FLOUR, 130)

# ---------------------------------------------------------------- output
def downscale():
    out = bytearray(OUT * OUT * 3)
    row = W * 3
    for y in range(OUT):
        src = (2 * y) * row
        dst = y * OUT * 3
        for x in range(OUT):
            i = src + x * 6
            j = dst + x * 3
            out[j]     = (buf[i] + buf[i + 3] + buf[i + row] +
                          buf[i + row + 3] + 2) >> 2
            out[j + 1] = (buf[i + 1] + buf[i + 4] + buf[i + row + 1] +
                          buf[i + row + 4] + 2) >> 2
            out[j + 2] = (buf[i + 2] + buf[i + 5] + buf[i + row + 2] +
                          buf[i + row + 5] + 2) >> 2
    return out

def write_png(path, pixels):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR', struct.pack('>IIBBBBB', OUT, OUT, 8, 2, 0, 0, 0)) +
           chunk(b'IDAT', zlib.compress(bytes(raw), 6)) +
           chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)
    os.chmod(path, 0o644)

def main():
    draw()
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, 'entry.png'), downscale())

if __name__ == '__main__':
    main()
