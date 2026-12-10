"""Small Tk pieces: the markdown renderer, the slim scroll bar and round corners."""
import math
import re
import tkinter as tk

from . import theme

# -------------------------------------------------------------- markdown ---
INLINE = re.compile(r"(\*\*.+?\*\*|`[^`\n]+`|\[[^\]]+\]\([^)]+\))")


def fill_markdown(t, md):
    """Write a Claude message into a Text widget with light formatting."""
    code = False
    for line in md.replace("\r", "").split("\n"):
        if line.strip().startswith("```"):
            code = not code
            continue
        if code:
            t.insert("end", line + "\n", "code")
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            t.insert("end", m.group(2).replace("**", "") + "\n", "h")
            continue
        if re.match(r"^\s*([-*_])\1{2,}\s*$", line):
            t.insert("end", "\u2500" * 12 + "\n", "dim")
            continue
        base = ()
        m = re.match(r"^(\s*)[-*+]\s+(.*)$", line)
        n = re.match(r"^(\s*)(\d+[.)])\s+(.*)$", line)
        if m:
            base = ("li2",) if len(m.group(1)) >= 2 else ("li",)
            t.insert("end", "\u2022  ", base)
            line = m.group(2)
        elif n:
            base = ("li",)
            t.insert("end", n.group(2) + " ", base + ("b",))
            line = n.group(3)
        elif line.lstrip().startswith("|"):
            t.insert("end", line + "\n", "code")
            continue
        for part in INLINE.split(line):
            if part.startswith("**") and part.endswith("**") and len(part) > 4:
                t.insert("end", part[2:-2], base + ("b",))
            elif part.startswith("`") and part.endswith("`") and len(part) > 2:
                t.insert("end", part[1:-1], base + ("ic",))
            elif part.startswith("[") and part.endswith(")") and "](" in part:
                t.insert("end", part[1:part.index("](")], base + ("link",))
            else:
                t.insert("end", part, base)
        t.insert("end", "\n", base)


class SlimScroll(tk.Canvas):
    """A thin dark scrollbar for a Text widget."""

    def __init__(self, parent, target, width, **kw):
        # height 1: it stretches to the text beside it and must not hold the box open
        super().__init__(parent, width=width, height=1, highlightthickness=0, bg=theme.INSET, **kw)
        self.target, self.lo, self.hi = target, 0.0, 1.0
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Button-1>", self.jump)
        self.bind("<B1-Motion>", self.jump)

    def set(self, lo, hi):
        self.lo, self.hi = float(lo), float(hi)
        self.draw()

    def draw(self):
        self.delete("all")
        if self.hi - self.lo >= 0.999:
            return
        h, w = self.winfo_height(), self.winfo_width()
        y1, y2 = self.lo * h, max(self.hi * h, self.lo * h + 16)
        self.create_rectangle(2, y1, w - 2, y2, fill=theme.THUMB, outline="")

    def jump(self, e):
        h = max(1, self.winfo_height())
        self.target.yview_moveto(max(0.0, e.y / h - (self.hi - self.lo) / 2))


# ------------------------------------------------------------ round corners ---
_corner_cache = {}


def corner_images(r, inside, outside, border=None):
    """Four small pictures (top left, top right, bottom left, bottom right) that turn the
    square corners of a box into smooth round ones. `border` draws a one-pixel outline."""
    key = (r, inside, outside, border)
    images = _corner_cache.get(key)
    if images is None:
        rgb = lambda c: tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
        fill, out, edge = rgb(inside), rgb(outside), rgb(border or inside)
        n, grid = 3, []
        for j in range(r):
            row = []
            for i in range(r):
                total = [0, 0, 0]
                for sj in range(n):
                    for si in range(n):
                        d = math.hypot(r - (i + (si + .5) / n), r - (j + (sj + .5) / n))
                        c = out if d > r else edge if d > r - 1 else fill
                        total = [total[q] + c[q] for q in range(3)]
                row.append("#%02x%02x%02x" % tuple(v // (n * n) for v in total))
            grid.append(row)
        images = []
        for flip_x, flip_y in ((0, 0), (1, 0), (0, 1), (1, 1)):
            img = tk.PhotoImage(width=r, height=r)
            rows = grid[::-1] if flip_y else grid
            img.put(" ".join("{" + " ".join(row[::-1] if flip_x else row) + "}" for row in rows))
            images.append(img)
        images = _corner_cache[key] = tuple(images)
    return images


def round_corners(w, r, inside, outside, border=None):
    """Round the corners of a box of colour `inside` that sits on `outside`. Call it after
    the box's contents are in place, so the corners lie on top; call it again to recolour."""
    images = corner_images(r, inside, outside, border)
    labels = getattr(w, "corners", None)
    if labels is None:
        labels = w.corners = []
        for relx, rely, anchor in ((0, 0, "nw"), (1, 0, "ne"), (0, 1, "sw"), (1, 1, "se")):
            c = tk.Label(w, bd=0, padx=0, pady=0, highlightthickness=0)
            c.place(relx=relx, rely=rely, anchor=anchor, bordermode="outside")
            c.bindtags((str(w),) + c.bindtags())     # a click on a corner is a click on the box
            labels.append(c)
    for c, img in zip(labels, images):
        c.config(image=img, bg=outside)
        c.lift()
