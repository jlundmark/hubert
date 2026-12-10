"""Record docs/demo.gif again.   python docs/record_demo.py [output.gif]

Opens the real Hubert window for a few seconds with three made-up chats, takes pictures
of it, and puts them together with a drawn-on mouse pointer. Run it after a change to
how the window looks. It reads no real chats and installs nothing.

Needs Pillow (pip install pillow), which Hubert itself does not use. It photographs
the part of the screen the window covers, so leave the window uncovered while it runs."""
import os
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "docs", "demo.gif")
sys.path.insert(0, REPO)
import tkinter as tk
from PIL import Image, ImageDraw, ImageGrab
from hubert_app import app, config, theme, transcripts

config.CONFIG_DIR = tempfile.mkdtemp()
config.CONFIG_PATH = os.path.join(config.CONFIG_DIR, "config.json")
app.Hub.save_cfg = lambda self: None
STAGE = {"needs": False, "allowed": False}
TASKS = [{"id": "1", "c": "Read the checkout code", "s": "completed", "a": ""},
         {"id": "2", "c": "Write the tests", "s": "in_progress", "a": "Writing the tests"},
         {"id": "3", "c": "Run them", "s": "pending", "a": ""}]
PEND = {"id": "p", "type": "perm", "sid": "s1", "summary": "Bash: npm test -- checkout", "questions": [], "picks": {}}


def rows():
    base = dict(pid=1, cwd="", hosts=(), status="idle", waiting=None, started=0, proc_start=0, at=0,
                entry="claude-vscode")
    tx = lambda **kw: dict(transcripts.EMPTY_TX, **kw)
    checkout = dict(base, sid="s1", name="Add checkout tests", base="shop", color=theme.BOT_COLORS[0],
                    tx=tx(tasks=TASKS), pend=None, state="working",
                    line="$ npm test -- checkout" if STAGE["allowed"] else "Edit checkout.test.js")
    if STAGE["needs"]:
        checkout.update(state="needs", line="needs permission", pend=PEND)
    picker = dict(base, sid="s2", name="Fix the date picker", base="booking-app", state="done",
                  line="finished · ready for you", pend=None, color=theme.BOT_COLORS[1], tx=tx())
    readme = dict(base, sid="s3", name="Update the README", base="docs", state="idle", line="idle · 25m",
                  pend=None, color=theme.BOT_COLORS[2], tx=tx())
    return sorted([checkout, picker, readme], key=lambda r: theme.ORDER[r["state"]])


hub = app.Hub()
hub.cfg.update(tray=False, muted=True, collapsed=False, x=120, y=120, anchor="top", theme="dark")
hub.compute = rows
hub.first = False
hub.build_ui()
hub.sessions = {r["sid"]: r for r in rows()}
hub.decide = lambda p, d: (STAGE.update(needs=False, allowed=True), hub.dirty())
shots = {}


def grab(name):
    hub.root.update()
    x, y, w, h = hub.root.winfo_rootx(), hub.root.winfo_rooty(), hub.root.winfo_width(), hub.root.winfo_height()
    shots[name] = ImageGrab.grab((x, y, x + w, y + h)).convert("RGB")


def find(widget, text):
    for w in widget.winfo_children():
        if isinstance(w, tk.Label) and w.cget("text") == text:
            return w
        hit = find(w, text)
        if hit:
            return hit


def later(ms, fn):
    hub.root.after(ms, fn)


def start():
    grab("list")
    STAGE["needs"] = True
    hub.dirty()                     # the real tick sees the change and flashes the header
    later(380, lambda: (grab("flash"), later(260, settled)))


def settled():
    later(1600, at_rest)            # let the flash run out


def at_rest():
    grab("needs")
    btn = find(hub.body, "Allow")
    S = shots
    S["target"] = (btn.winfo_rootx() - hub.root.winfo_rootx() + btn.winfo_width() // 2,
                   btn.winfo_rooty() - hub.root.winfo_rooty() + btn.winfo_height() // 2 + 2)
    btn.event_generate("<Enter>")
    later(200, lambda: (grab("hover"), btn.event_generate("<Button-1>", x=5, y=5), later(900, done)))


def done():
    grab("allowed")
    if hub.tray:
        hub.tray.remove()
    build()
    os._exit(0)


def build():
    W, top, side = 440, 12, 20
    H = max(im.height for k, im in shots.items() if k != "target") + 2 * top
    back = (18, 19, 26)

    def frame(name, cursor=None, ripple=0):
        im = shots[name].copy()
        edge = im.getpixel((im.width // 2, 2))                  # the window's own background
        ImageDraw.Draw(im).rectangle((0, im.height - 2, im.width, im.height), fill=edge)   # drop the screen's edge rows
        f = Image.new("RGB", (W, H), back)
        mask = Image.new("L", im.size, 0)       # the window's own round corners; hides what was behind them
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), 8, fill=255)
        f.paste(im, (side, top), mask)
        d = ImageDraw.Draw(f, "RGBA")
        if cursor:
            x, y = cursor[0] + side, cursor[1] + top
            if ripple:
                d.ellipse((x - ripple, y - ripple, x + ripple, y + ripple), outline=(255, 255, 255, 200), width=2)
            arrow = [(0, 0), (0, 16), (4, 12), (7, 19), (10, 18), (7, 11), (12, 11)]
            d.polygon([(x + a, y + b) for a, b in arrow], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
        return f

    tx, ty = shots["target"]
    sx, sy = 392, H - top - 24                  # the cursor comes in from the lower right
    steps = 8
    path = [(sx + (tx - sx) * e, sy + (ty - sy) * e)
            for e in [1 - (1 - (i + 1) / steps) ** 2 for i in range(steps)]]
    frames = [(frame("list"), 2400), (frame("flash"), 230), (frame("needs"), 230), (frame("flash"), 210),
              (frame("needs"), 430)]
    frames += [(frame("needs", p), 190) for p in path[:-1]]
    frames += [(frame("hover", path[-1]), 400), (frame("hover", path[-1], ripple=9), 300),
               (frame("allowed", path[-1]), 900), (frame("allowed"), 3300)]
    pal = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f, _ in frames]
    pal[0].save(out_path, save_all=True, append_images=pal[1:], duration=[d for _, d in frames], loop=0,
                optimize=True)
    print("frames", len(frames), "size", (W, H), "bytes", os.path.getsize(out_path), flush=True)


later(2800, start)
hub.root.mainloop()
