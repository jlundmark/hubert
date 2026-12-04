"""Drawing Hubert's face, on screen and as .ico files."""
import math
import struct
import tkinter as tk

from . import theme


def _rr(x, y, cx, cy, hx, hy, r):
    """Signed distance to a rounded rectangle (negative = inside)."""
    dx, dy = abs(x - cx) - hx + r, abs(y - cy) - hy + r
    return math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) - r


def _rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def _bot_sample(x, y, col, state, bg, amber):
    """Colour of the mascot at a point in the unit square."""
    face, c = (31, 30, 29), None
    if _rr(x, y, .5, .13, .02, .07, .02) < 0 or math.hypot(x - .5, y - .075) < .055:
        c = _mix(col, (0, 0, 0), .15)                                   # antenna
    if _rr(x, y, .5, .57, .41, .36, .18) < 0:                          # head
        c = _mix(_mix(col, (255, 255, 255), .20), _mix(col, (0, 0, 0), .10),
                 min(1.0, max(0.0, (y - .21) / .72)))
        for ex in (.34, .66):
            if state == "idle":
                eye = _rr(x, y, ex, .54, .075, .02, .02) < 0
            elif state == "done":
                eye = math.hypot(x - ex, y - .55) < .085 and math.hypot(x - ex, y - .61) > .085
            else:
                eye = _rr(x, y, ex, .53, .052, .08, .052) < 0
            if eye:
                c = face
        if state == "done":
            mouth = math.hypot(x - .5, y - .68) < .10 and math.hypot(x - .5, y - .63) > .105
        else:
            mouth = _rr(x, y, .5, .75, .065, .016, .016) < 0
        if mouth:
            c = face
    if state == "needs":                                               # "!" badge
        d = math.hypot(x - .83, y - .18)
        if d < .18:
            c = None
        if d < .145:
            c = amber
        if _rr(x, y, .83, .15, .02, .06, .02) < 0 or math.hypot(x - .83, y - .262) < .024:
            c = face
    return c


_bot_cache = {}
_bot_pixels = {}


def bot_pixels(color, state, px, bg, amber):
    """The mascot as rows of colours (safe to compute on any thread; cached)."""
    key = (color, state, px, bg, amber)
    data = _bot_pixels.get(key)
    if data is None:
        col, bgc, am = _rgb(color), _rgb(bg), _rgb(amber)
        n, rows = 3, []
        for j in range(px):
            row = []
            for i in range(px):
                r = g = b = 0.0
                for sj in range(n):
                    for si in range(n):
                        c = _bot_sample((i + (si + .5) / n) / px, (j + (sj + .5) / n) / px,
                                        col, state, bgc, am) or bgc
                        r += c[0]; g += c[1]; b += c[2]
                row.append("#%02x%02x%02x" % (int(r / 9), int(g / 9), int(b / 9)))
            rows.append("{" + " ".join(row) + "}")
        data = _bot_pixels[key] = " ".join(rows)
    return data


def bot_image(color, state, px, bg):
    """Anti-aliased mascot as a PhotoImage (cached)."""
    key = (color, state, px, bg, theme.COLORS["needs"])
    img = _bot_cache.get(key)
    if img is None:
        img = tk.PhotoImage(width=px, height=px)
        img.put(bot_pixels(*key))
        _bot_cache[key] = img
    return img


def prewarm_bots(scale):
    """Pre-compute every mascot the window can show, so new rows appear without a pause."""
    for palette in theme.THEMES.values():
        amber = palette["COLORS"]["needs"]
        for state in ("idle", "working", "needs", "done"):
            for color in theme.BOT_COLORS:
                for px, bg in ((int(40 * scale * 1.05), palette["CARD"]),
                               (int(40 * scale * 0.58), palette["CARD"]),
                               (int(16 * scale), palette["BG"])):
                    try:
                        bot_pixels(color, state, px, bg, amber)
                    except Exception:
                        return


def write_ico(path, color, state, px=32, alpha=1.0):
    """Save the mascot as a .ico file with a transparent background."""
    col, amber = _rgb(color), _rgb(theme.THEMES["dark"]["COLORS"]["needs"])
    rows, n = [], 3
    for j in range(px):
        row = bytearray()
        for i in range(px):
            r = g = b = cnt = 0
            for sj in range(n):
                for si in range(n):
                    c = _bot_sample((i + (si + .5) / n) / px, (j + (sj + .5) / n) / px,
                                    col, state, None, amber)
                    if c:
                        r += c[0]; g += c[1]; b += c[2]; cnt += 1
            row += bytes((int(b / cnt), int(g / cnt), int(r / cnt),
                    int(cnt * 255 // 9 * alpha)) if cnt else (0, 0, 0, 0))
        rows.append(bytes(row))
    pixels = b"".join(reversed(rows)) + b"\0" * (((px + 31) // 32) * 4 * px)
    header = struct.pack("<IiiHHIIiiII", 40, px, px * 2, 1, 32, 0, len(pixels), 0, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(struct.pack("<HHH", 0, 1, 1))
        f.write(struct.pack("<BBBBHHII", px % 256, px % 256, 0, 0, 1, 32, len(header) + len(pixels), 22))
        f.write(header + pixels)


def draw_bot(cv, color, state, k=1.0, ox=0, oy=0, bg=None):
    """Little bot mascot. k scales it; state changes its face."""
    cv.create_image(ox, oy, anchor="nw", image=bot_image(color, state, int(40 * k), bg or theme.CARD))
