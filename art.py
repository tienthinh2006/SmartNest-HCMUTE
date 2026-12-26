"""Resolution-independent artwork for SmartNest. Coordinates use logical Qt pixels."""

from math import cos, sin, pi
from random import Random
from PyQt5 import QtCore as C, QtGui as G
from PyQt5.QtCore import Qt, QPointF as P, QRectF as R
from PyQt5.QtGui import QColor as Color, QPainterPath as Path
from services import DAYS, NAMES

INK, MUTED, MINT = "#f2f7ff", "#a3b4cf", "#4ce5cc"
COLORS = [MINT, "#64beff", "#ffbe65", "#b79bff"]
DEVICE = dict(light="#ffca64", fan="#50e7cd", ac="#68bfff", tv="#c0a2ff")
POWER = dict(light=12, fan=55, ac=900, tv=100)
METRICS = ["Nhiệt độ", "Độ ẩm", "Ánh sáng", "Công suất"]
UNITS = ["°C", "%", "lx", "W"]
LEFT = Qt.AlignVCenter | Qt.AlignLeft
CENTER = Qt.AlignCenter
RIGHT = Qt.AlignVCenter | Qt.AlignRight


def alpha(c, a):
    col = Color(c)
    col.setAlpha(int(a))
    return col


def lin(x, y, x1, y1, *colors):
    g = G.QLinearGradient(x, y, x1, y1)
    for i, cl in enumerate(colors):
        g.setColorAt(i / (len(colors) - 1), Color(cl))
    return g


def radial(x, y, r, *colors):
    g = G.QRadialGradient(x, y, r)
    for i, cl in enumerate(colors):
        g.setColorAt(i / (len(colors) - 1), Color(cl))
    return g


def fill(p, c, stroke=None, lw=1):
    p.setPen(
        G.QPen(Color(stroke), lw, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin) if stroke else Qt.NoPen
    )
    p.setBrush(G.QBrush(Color(c) if isinstance(c, str) else c) if c is not None else Qt.NoBrush)


def box(p, x, y, w, h, r, c, stroke=None, lw=1):
    fill(p, c, stroke, lw)
    p.drawRoundedRect(R(x, y, w, h), r, r)


def dot(p, x, y, r, c, stroke=None, lw=1, ry=None):
    fill(p, c, stroke, lw)
    p.drawEllipse(P(x, y), r, ry if ry is not None else r)


def glow(p, x, y, r, c, a):
    dot(p, x, y, r, radial(x, y, r, alpha(c, a), alpha(c, a * 0.45), alpha(c, 0)))


def line(p, x, y, u, v, c, lw=1):
    fill(p, None, c, lw)
    p.drawLine(P(x, y), P(u, v))


def path(p, commands, c=None, stroke=None, lw=1):
    t = Path(P(*commands[0]))
    for z in commands[1:]:
        if len(z) == 2:
            t.lineTo(*z)
        elif len(z) == 4:
            t.quadTo(*z)
        else:
            t.cubicTo(*z)
    fill(p, c, stroke, lw)
    p.drawPath(t)


def font(px, bold=False):
    f = G.QFont()
    f.setPixelSize(round(px))
    f.setWeight(G.QFont.DemiBold if bold else G.QFont.Normal)
    return f


def text(p, x, y, w, h, s, px, c=INK, bold=False, align=LEFT):
    f = font(px, bold)
    p.setFont(f)
    p.setPen(Color(c))
    p.drawText(R(x, y, w, h), align, s)


def begin(obj):
    p = G.QPainter(obj)
    p.setRenderHints(
        G.QPainter.Antialiasing | G.QPainter.TextAntialiasing | G.QPainter.SmoothPixmapTransform
    )
    return p


def glyph(p, key, x, y, size, c):
    p.save()
    p.translate(x, y)
    p.scale(size / 24, size / 24)

    def l(*pts):
        path(p, pts, None, c, 1.85)

    if key == "house":
        box(p, 0, 0, 24, 24, 7, lin(0, 0, 20, 24, "#72ffe3", "#29c5b1"))
        c = "#082238"
        l((5, 11), (10.7, 5.8), (12, 4.8, 13.3, 5.8), (19, 11))
        l(
            (6.5, 10.5),
            (6.5, 17),
            (6.5, 19, 8.5, 19),
            (15.5, 19),
            (17.5, 19, 17.5, 17),
            (17.5, 10.5),
        )
        l((10, 12.5), (12, 10.9, 14, 12.5))
        dot(p, 12, 15.3, 0.95, c)
    elif key == "power":
        l((12, 3), (12, 11))
        fill(p, None, c, 2)
        p.drawArc(R(3.5, 4, 17, 17), 128 * 16, 284 * 16)
    elif key == "cloud":
        l((7, 18), (0, 18, 1, 9, 6, 9), (9, 1, 18, 4, 18, 10), (24, 10, 23, 18, 18, 18), (7, 18))
    elif key == "reload":
        fill(p, None, c, 2)
        p.drawArc(R(4, 4, 16, 16), 30 * 16, 294 * 16)
        l((19.7, 3), (19.7, 9), (14, 9))
    elif key == "clear":
        l((4, 6), (20, 6))
        l((9, 6), (9, 3), (15, 3), (15, 6))
        l((6, 7), (7, 21), (17, 21), (18, 7))
        l((10, 10), (10.5, 17))
        l((14, 10), (13.5, 17))
    elif key == "send":
        l((2, 10), (21, 3), (15, 21), (11, 13), (2, 10))
        l((11, 13), (21, 3))
    elif key == "rain":
        l((5, 14), (1, 13, 2, 7, 6, 7), (8, 0, 17, 2, 17, 7), (22, 6, 23, 13, 19, 14))
        for i in range(3):
            l((8 + 4 * i, 14), (6 + 4 * i, 19 + i % 2 * 2))
    elif key == "0":
        l((9, 14), (9, 5), (9, 1, 15, 1, 15, 5), (15, 14), (21, 23, 3, 23, 9, 14))
        l((12, 9), (12, 17))
        dot(p, 12, 17, 1.7, c)
    elif key == "1":
        l((12, 2), (16, 8, 19, 11, 19, 14), (19, 24, 5, 24, 5, 14), (5, 11, 8, 8, 12, 2))
    elif key == "2":
        dot(p, 12, 12, 4.8, None, c, 1.9)
        for i in range(8):
            a = i * pi / 4
            l((12 + 8 * cos(a), 12 + 8 * sin(a)), (12 + 10.5 * cos(a), 12 + 10.5 * sin(a)))
    elif key == "3":
        l((14, 2), (4, 14), (11, 14), (10, 22), (20, 9), (13, 9), (14, 2))
    elif key == "sparkle":
        path(
            p,
            [(10, 3), (11.5, 11, 19, 13), (11.5, 14, 10, 22), (8, 14, 1, 13), (8.5, 11, 10, 3)],
            c,
        )
        path(p, [(19, 1), (20, 5, 24, 6), (20, 7, 19, 11), (18, 7, 14, 6), (18, 5, 19, 1)], c)
    elif key == "fan":
        p.translate(12, 12)
        for i in range(3):
            path(p, [(0, -2), (-9, -7, 1, -14, 4, -8), (6, -4, 1, -3, 0, -2)], c)
            p.rotate(120)
        dot(p, 0, 0, 1.6, c)
    elif key == "pin":
        l((12, 22), (10, 19, 4, 14, 4, 10), (4, 0, 20, 0, 20, 10), (20, 14, 14, 19, 12, 22))
        dot(p, 12, 10, 2.7, None, c, 1.8)
    p.restore()


def icon(key, size, color):
    pic = G.QPixmap(size * 2, size * 2)
    pic.fill(Qt.transparent)
    p = begin(pic)
    glyph(p, key, 0, 0, size * 2, color)
    p.end()
    pic.setDevicePixelRatio(2)
    return pic


def lamp(p, on, t):
    # Glass bulb and screw base
    p.translate(60, 59)
    p.rotate(17)
    p.translate(-60, -59)
    if on:
        glow(p, 60, 43, 62, "#ffae2e", 120 + 20 * sin(t * 3))
    box(p, 51, 99, 18, 10, 5, "#6e829e")
    for i in range(4):
        w = 34 - 2 * i
        box(
            p,
            60 - w / 2,
            84 + i * 5,
            w,
            6,
            3,
            lin(42, 0, 78, 0, "#52647b", "#e4f1fb", "#8b9cb0", "#37465e"),
            "#344359",
            0.6,
        )
    shade = radial(
        46,
        25,
        65,
        *(
            ["#fffdf0", "#fff3b4", "#ffbd38", "#b66315"]
            if on
            else ["#fffdf4", "#d8dfe5", "#8794ab", "#384863"]
        ),
    )
    path(
        p,
        [
            (45, 85),
            (44, 70, 24, 62, 24, 40),
            (24, -5, 96, -5, 96, 40),
            (96, 62, 76, 70, 75, 85),
            (45, 85),
        ],
        shade,
        "#fff7dd" if on else "#c3cfe2",
        1.2,
    )
    path(p, [(32, 34), (35, 21, 44, 16, 52, 15)], None, alpha("#ffffff", 185), 4)
    path(
        p,
        [(54, 81), (47, 46), (52, 51, 56, 45), (60, 51, 64, 45), (68, 51, 73, 46), (66, 81)],
        None,
        "#fffef3" if on else "#6f7e94",
        2.6,
    )
    if on:
        glow(p, 60, 51, 24, "#fff9b1", 190)
        for a in [0, pi, pi * 1.25, pi * 1.75]:
            line(
                p,
                60 + 43 * cos(a),
                41 + 43 * sin(a),
                60 + 50 * cos(a),
                41 + 50 * sin(a),
                "#ffe293",
                2.3,
            )


def fan(p, on, t):
    metal = lin(17, 0, 104, 0, "#475b73", "#f2f6ff", "#9eafc5", "#435676")
    box(p, 52, 66, 16, 42, 6, lin(52, 0, 68, 0, "#7d8ea6", "#b9cae2", "#536384"))
    dot(p, 60, 107, 33, metal, ry=7)
    dot(p, 60, 104, 32, lin(0, 98, 0, 111, "#abbdd3", "#546581"), ry=6)
    dot(p, 60, 46, 43, metal)
    dot(p, 60, 46, 40, "#14283b", MINT if on else "#9facc2", 1.5)
    p.save()
    p.translate(60, 46)
    if on:
        p.rotate(t * 245)
    for _ in range(5):
        path(
            p,
            [
                (1, -4),
                (-2, -11, -18, -28, -6, -35),
                (5, -41, 23, -33, 17, -23),
                (12, -14, 4, -7, 1, -4),
            ],
            lin(
                -4,
                -37,
                5,
                -3,
                *(["#9bffef", "#21d1b0", "#126f75"] if on else ["#e2ebfa", "#9fafc8", "#526580"]),
            ),
        )
        p.rotate(72)
    p.restore()
    for r in (19, 28, 36):
        dot(p, 60, 46, r, None, alpha("#142c45", 88), 0.9)
    for i in range(24):
        a = i * pi / 12
        line(p, 60, 46, 60 + 39 * cos(a), 46 + 39 * sin(a), alpha("#193a50", 118), 0.85)
    dot(p, 60, 46, 11, radial(57, 39, 17, "#fff", "#b5c6dc", "#586a86"), "#405472")
    dot(p, 60, 46, 6, "#244059", MINT if on else "#8293ae", 1)


def ac(p, on, t):
    p.save()
    p.translate(1, 14)
    p.shear(0, -0.08)
    box(p, 1, 18, 118, 52, 9, lin(0, 17, 0, 72, "#dce6f6", "#8395b2", "#455575"))
    box(p, 1, 18, 111, 49, 8, lin(0, 18, 0, 67, "#fff", "#d7e2f1", "#a2b2c7"), "#e6f0ff", 0.8)
    line(p, 6, 21, 106, 21, "#fff", 1.5)
    box(p, 7, 54, 99, 11, 4, "#394663")
    box(p, 8, 55, 97, 7 if not on else 3, 2, "#aebfce")
    if on:
        text(p, 76, 26, 26, 23, "24°", 11, "#2078bd", True, CENTER)
        for i in range(5):
            x = 19 + i * 18
            phase = (t * 1.1 + i * 0.21) % 1
            y = 68 + phase * 10
            path(
                p,
                [(x, y), (x - 1, y + 9, x - 12, y + 11, x - 11, y + 22)],
                None,
                alpha("#8fddff", 100 + 150 * sin(phase * pi)),
                2,
            )
    dot(p, 102, 38, 1.5, "#229fd7" if on else "#8595aa")
    p.restore()


def tv(p, on, t):
    p.save()
    p.shear(0, 0.055)
    for x, s in [(18, -1), (102, 1)]:
        line(p, x, 82, x + 8 * s, 94, "#9fb0cd", 3)
        line(p, x, 82, x - 3 * s, 92, "#576683", 2)
    box(p, 1, 16, 118, 70, 4, lin(0, 12, 0, 90, "#a7b6d6", "#485677", "#7c8aa9"))
    box(p, 3, 18, 114, 65, 2, lin(0, 15, 115, 95, "#111a35", "#233858", "#0c152a"))
    p.setClipRect(R(4, 19, 112, 63))
    if on:
        box(p, 4, 19, 112, 63, 0, lin(10, 19, 88, 81, "#28155a", "#9129cc", "#ff8d91"))
        dot(p, 83, 43, 13, lin(0, 31, 0, 57, "#fffad9", "#ffb174"))
        for i, col in enumerate(["#c399ff", "#7154df", "#3931a3", "#231c76", "#0c1045"]):
            y = 43 + i * 8
            d = sin(t * 1.7 + i) * 7
            path(
                p,
                [
                    (0, 92),
                    (0, y),
                    (26, y - 32 + d, 55, y + 25, 88, y + d),
                    (121, y - 19),
                    (122, 90),
                ],
                lin(0, 15, 100, 90, col, "#25136e"),
            )
    else:
        path(p, [(5, 19), (95, 19), (44, 82), (5, 82)], alpha("#8faddf", 25))
        path(p, [(104, 19), (112, 19), (61, 82), (53, 82)], alpha("#8faddf", 15))
    p.restore()


def device(p, b, phase, motion, active):
    k = b.objectName()
    w, h = b.width(), b.height()
    r = min(1.35, max(0.78, min(w / 285, h / 136)))
    c = DEVICE[k]
    hover = b.underMouse() or b.hasFocus()
    box(
        p,
        1,
        1,
        w - 2,
        h - 2,
        14,
        lin(0, 0, w, h, "#182538", "#111d31"),
        alpha(c, 195 if active or hover else 48) if active or hover else "#2a384e",
        1.5 if hover else 1,
    )
    p.save()
    clip = Path()
    clip.addRoundedRect(R(2, 2, w - 4, h - 4), 13, 13)
    p.setClipPath(clip)
    side = min(h * 0.91, w * 0.48, 205)
    cx = w - side * 0.57 - 6 * r
    glow(p, cx, h * 0.5, side * 0.95, c, 18 + 50 * motion)
    if active:
        box(p, 0, 0, w, h, 0, lin(0, h, w, 0, alpha(c, 11), alpha(c, 2)))
    p.translate(cx - side / 2, (h - side) / 2)
    p.scale(side / 120, side / 120)
    dot(p, 60, 113, 40, radial(60, 113, 40, alpha("#000916", 125), alpha("#000916", 0)), ry=5)
    if not active:
        p.setOpacity(0.82)
    {"light": lamp, "fan": fan, "ac": ac, "tv": tv}[k](p, active, phase)
    p.restore()
    x = 17 * r
    text(p, x, h * 0.23 - 14 * r, w * 0.48, 27 * r, NAMES[k], 19 * r, INK, True)
    text(
        p,
        x,
        h * 0.45 - 10 * r,
        w * 0.54,
        20 * r,
        f"{POWER[k] if active else 0} W",
        14 * r,
        c if active else MUTED,
    )
    sy = h * 0.76
    box(p, x, sy - 11 * r, 41 * r, 22 * r, 11 * r, c if active else "#40516b")
    dot(p, x + (11 + 19 * motion) * r, sy, 8 * r, "#0d1c30" if active else "#e9f1ff")
    text(
        p,
        x + 50 * r,
        sy - 12 * r,
        50 * r,
        24 * r,
        "ON" if active else "OFF",
        12 * r,
        c if active else MUTED,
        True,
    )
    if b.isDown():
        box(p, 1, 1, w - 2, h - 2, 14, alpha("#ffffff", 16))


def metric(p, b, value, selected):
    i = int(b.objectName()[-1])
    w, h = b.width(), b.height()
    f = min(1.25, max(0.76, min(w / 124, h / 73)))
    c = COLORS[i]
    box(
        p,
        1,
        1,
        w - 2,
        h - 2,
        11,
        alpha(c, 24) if selected else "#162237",
        (
            alpha(c, 190 if selected else 110)
            if selected or b.underMouse() or b.hasFocus()
            else "#25334a"
        ),
    )
    x = 11 * f
    glyph(p, str(i), x, h * 0.30 - 8 * f, 16 * f, c)
    text(
        p,
        x + 21 * f,
        h * 0.30 - 10 * f,
        w,
        20 * f,
        METRICS[i],
        12.5 * f,
        c if selected else MUTED,
        True,
    )
    s = f"{value:.1f}" if i < 2 else str(value)
    text(p, x, h * 0.69 - 17 * f, w, 34 * f, s + " " + UNITS[i], 19 * f, INK, True)


def skyline(p, w, h, night):
    """Illustrated Saigon skyline, clipped to the weather banner."""
    p.save()
    region = Path()
    region.addRoundedRect(R(0, 0, w, h), 14, 14)
    p.setClipPath(region)
    p.scale(w / 680, h / 180)
    sky = (
        ["#111740", "#27367a", "#535fbc", "#997cc7"]
        if night
        else ["#2054a1", "#526cdb", "#b881d6", "#ffbb91"]
    )
    box(p, 0, 0, 680, 147, 0, lin(0, 0, 0, 142, *sky))
    rd = Random(2209)
    for _ in range(88):
        dot(
            p,
            rd.randrange(670),
            rd.randrange(100),
            rd.random() * 0.9,
            alpha("#d4edff", rd.randint(40, 185)),
        )
    for k in range(18):
        y = rd.randint(29, 118)
        x = rd.randint(180, 630)
        path(
            p,
            [(x, y), (x + 26, y - 2, x + 85, y - 3, x + 110, y), (x + 60, y + 2)],
            alpha("#ffe5db", rd.randint(7, 32)),
        )
    p.save()
    p.translate(437, 68)
    p.scale(min(1, 680 * h / (w * 180)), min(1, 180 * w / (h * 680)))
    glow(p, 0, 0, 81, "#c1e3ff" if night else "#ffa163", 144)
    dot(
        p,
        0,
        0,
        26,
        lin(0, -25, 0, 30, "#efffff" if night else "#fffed9", "#aec7ff" if night else "#ffb36b"),
    )
    p.restore()
    for j, c in enumerate(["#555799", "#2b3c7a", "#1a2856"]):
        x = 205
        while x < 680:
            width = rd.randint(7, 24)
            y = rd.randint(78 + j * 17, 126 + j * 6)
            box(p, x, y, width, 146 - y, 0, c)
            if j > 0:
                for x1 in range(x + 2, x + width - 1, 4):
                    for y1 in range(y + 4, 142, 6):
                        if rd.random() > 0.55:
                            line(p, x1, y1, x1 + 1, y1, alpha("#ffdda7", rd.randint(60, 175)), 0.8)
            x += width + 1
    # Stepped Landmark 81 profile
    for x, y, width in [
        (532, 66, 14),
        (541, 48, 11),
        (547, 26, 10),
        (556, 42, 10),
        (565, 74, 8),
        (537, 89, 16),
        (554, 64, 7),
    ]:
        box(p, x, y, width, 146 - y, 0, lin(x, 0, x + width, 0, "#182355", "#294288", "#101e4b"))
        line(p, x, y + 1, x, 137, "#78c4ff", 0.85)
        line(p, x + width - 1, y + 1, x + width - 1, 137, "#362988", 1.2)
        for yy in range(y + 3, 140, 4):
            line(p, x + 2, yy, x + width - 2, yy, alpha("#9ceaff", rd.randint(50, 220)), 0.8)
    line(p, 551, 26, 551, 10, "#afddff", 1.4)
    dot(p, 551, 9, 1.2, "#ffd0a6")
    path(
        p,
        [(349, 145), (348, 119, 343, 91, 351, 60), (367, 73, 372, 101, 367, 145)],
        lin(348, 0, 369, 0, "#102754", "#4d69b0", "#172758"),
    )
    for i in range(16):
        line(p, 349, 81 + i * 4, 363 + min(i * 0.5, 4), 80 + i * 4, alpha("#9ddcff", 148), 0.8)
    dot(p, 363, 86, 11, "#bbc9f7", ry=2.1)
    # Cable-stayed bridge and lit river
    for n in range(1, 10):
        line(p, 610, 72 + 5 * n, 607 - 13 * n, 135, "#a8b3e1", 0.65)
        line(p, 612, 72 + 5 * n, 614 + 10 * n, 135, "#a8b3e1", 0.65)
    path(p, [(601, 145), (612, 61), (620, 145)], None, "#172245", 3)
    line(p, 462, 135, 680, 135, "#ffdfaf", 2)
    line(p, 462, 138, 680, 138, "#15224d", 4)
    box(p, 0, 145, 680, 35, 0, lin(0, 145, 0, 180, "#445797", "#1c3471", "#122145"))
    for _ in range(460):
        x = rd.randrange(210, 680)
        y = rd.randrange(145, 179)
        c = (
            "#ffe5ac"
            if abs(x - 437) < 30
            else rd.choice(["#87dafa", "#e9bbf9", "#6e9dff", "#11244e"])
        )
        line(p, x, y, x + rd.randint(1, 11), y, alpha(c, rd.randint(20, 116)), 0.9)
    box(
        p,
        0,
        0,
        680,
        180,
        0,
        lin(
            0,
            0,
            440,
            0,
            "#142752",
            "#1e3469",
            alpha("#253778", 193),
            alpha("#201f52", 45),
            alpha("#221744", 0),
        ),
    )
    p.restore()


def weather(p, widget, data, error):
    w, h = widget.width(), widget.height()
    f = min(1.38, max(0.76, min(w / 605, h / 244)))
    big = h * 0.59 if data else h
    skyline(p, w, big, data and (data[0].hour >= 18 or data[0].hour < 6))
    x = 21 * f
    if not data:
        text(
            p,
            x,
            h * 0.30,
            w - 2 * x,
            34 * f,
            "Chưa có dự báo" if error else "Đang tải dự báo…",
            21 * f,
            INK,
            True,
        )
        text(
            p,
            x,
            h * 0.54,
            w - 2 * x,
            25 * f,
            "Kiểm tra mạng rồi bấm Cập nhật." if error else "Open-Meteo  /  ECMWF AIFS",
            13 * f,
        )
        return
    stamp, current, days = data[:3]
    text(p, x, big * 0.19 - 12 * f, w, 24 * f, f"Dự báo lúc {stamp:%H}:00", 14 * f, "#d3e7ff", True)
    text(p, x - 2, big * 0.5 - 34 * f, w, 68 * f, f"{current:.1f}°C", 46 * f, INK, True)
    glyph(p, "rain", x, big * 0.81 - 9 * f, 18 * f, "#a9d8ff")
    text(p, x + 25 * f, big * 0.81 - 12 * f, w, 24 * f, f"Mưa hôm nay  {days[0][2]:.1f} mm", 13 * f)
    gap = 9 * f
    block = (w - 2 * gap) / 3
    y = big + gap
    bh = h - y
    for i, (lo, hi, mm) in enumerate(days):
        left = i * (gap + block)
        x = left + 13 * f
        box(p, left + 0.5, y, block - 1, bh - 1, 11, "#152339", "#28364e")
        text(p, x, y + bh * 0.21 - 11 * f, block, 22 * f, DAYS[i], 13 * f, MUTED, True)
        glyph(
            p,
            "rain" if mm >= 0.1 else "2",
            left + block - 32 * f,
            y + bh * 0.23 - 9 * f,
            18 * f,
            COLORS[1] if mm >= 0.1 else COLORS[2],
        )
        text(
            p,
            x,
            y + bh * 0.53 - 12 * f,
            block - 14 * f,
            24 * f,
            f"{lo:.1f}° – {hi:.1f}°",
            16 * f,
            INK,
            True,
        )
        glyph(p, "1", x - 1, y + bh * 0.81 - 7 * f, 14 * f, COLORS[1])
        text(
            p, x + 18 * f, y + bh * 0.81 - 10 * f, block, 20 * f, f"{mm:.1f} mm", 12 * f, "#b9d9fb"
        )


def robot(p, x, y, side, t):
    p.save()
    p.translate(x, y)
    p.scale(side / 100, side / 100)
    glow(p, 0, 0, 70, "#42e1d7", 49)
    dot(p, 0, 40, 26, radial(0, 40, 26, alpha(MINT, 90), alpha(MINT, 0)), ry=4)
    p.translate(0, 3 * sin(t * 2.1))
    line(p, 0, -22, 0, -39, "#9bbcd3", 4)
    dot(p, 0, -40, 5, MINT)
    for u in (-43, 43):
        box(p, u - 5, -9, 10, 23, 4, lin(0, -10, 0, 12, "#abfff9", "#16aeac"))
    box(p, -41, -28, 82, 59, 24, lin(0, -29, 5, 33, "#fbffff", "#bbdef2", "#6596bc"), "#d7faff")
    box(p, -33, -20, 66, 41, 18, lin(0, -18, 0, 22, "#132f4c", "#091426"), "#58799b", 2)
    for x1 in (-14, 14):
        glow(p, x1, -2, 12, "#13e4db", 88)
        dot(p, x1, -2, 3.6, "#63fff2", ry=1 if t % 4 < 0.14 else 6.5)
    path(p, [(-5, 7), (0, 12, 5, 7)], None, MINT, 2.1)
    glyph(p, "sparkle", 42, -37, 18, "#66e9ff")
    glyph(p, "sparkle", -60, -22, 11, "#c1b4ff")
    p.restore()


def welcome(p, obj, phase):
    w, h = obj.width(), obj.height()
    f = min(1.4, max(0.76, min(w / 560, h / 165)))
    if h < 126:
        robot(p, w / 2 - 137 * f, h / 2, 68 * f, phase)
        text(
            p,
            w / 2 - 88 * f,
            h / 2 - 25 * f,
            292 * f,
            25 * f,
            "Mình có thể giúp gì cho bạn?",
            17 * f,
            INK,
            True,
        )
        text(
            p,
            w / 2 - 88 * f,
            h / 2 + 2 * f,
            292 * f,
            25 * f,
            "Hỏi về mưa, nhiệt độ hoặc thiết bị.",
            13 * f,
            MUTED,
        )
    else:
        robot(p, w / 2, h * 0.32, 84 * f, phase)
        text(
            p,
            0,
            h * 0.69 - 15 * f,
            w,
            30 * f,
            "Mình có thể giúp gì cho bạn?",
            18 * f,
            INK,
            True,
            CENTER,
        )
        text(
            p,
            0,
            h * 0.85 - 12 * f,
            w,
            24 * f,
            "Hỏi theo giờ, so sánh các ngày hoặc xem thiết bị.",
            13 * f,
            MUTED,
            False,
            CENTER,
        )
