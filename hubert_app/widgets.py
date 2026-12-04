"""Small Tk pieces: the markdown renderer and the slim scroll bar."""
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
