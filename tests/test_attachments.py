"""Attachments in the reply box: the + picker's text, pasting a screenshot, copied image or
copied files with Ctrl+V, and getting them back when a send is unsure.
Puts things on the real clipboard, so it replaces whatever you had copied."""
import ctypes
import faulthandler
import os
import struct
import sys
import tempfile
import time
import tkinter as tk
import zlib
from ctypes import wintypes

faulthandler.dump_traceback_later(30, exit=True)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import actions, attachments, config, win32

tmp = tempfile.mkdtemp()
config.CONFIG_DIR = tmp

# ---- the text that is sent
p1, p2 = r"C:\pics\site one.jpg", r"D:\notes\plan.md"
assert attachments.with_attachments("look at these", [p1, p2]) == 'look at these "%s" "%s"' % (p1, p2)
assert attachments.with_attachments("  just text ", []) == "just text"
assert attachments.with_attachments("", [p1]) == '"%s"' % p1
assert attachments.with_attachments("", []) == ""
print("reply text: ok")


# ---- a bitmap to PNG, checked pixel by pixel
def dib(w, h, bpp, top_down=False, fields=False):
    n, stride = bpp // 8, (w * bpp // 8 + 3) & ~3
    rows = []
    for y in range(h):          # pixel (x, y) is red x*10, green y*20, blue 7
        row = b"".join(bytes([7, y * 20, x * 10]) + (b"\0" if n == 4 else b"") for x in range(w))
        rows.append(row + b"\0" * (stride - len(row)))
    data = b"".join(rows if top_down else rows[::-1])
    head = struct.pack("<IiiHHIIiiII", 40, w, -h if top_down else h, 1, bpp, 3 if fields else 0,
                       len(data), 0, 0, 0, 0)
    return head + (struct.pack("<III", 0xFF0000, 0xFF00, 0xFF) if fields else b"") + data


def pixels(png):
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    at, idat = 8, b""
    while at < len(png):
        size, kind = struct.unpack(">I4s", png[at:at + 8])
        if kind == b"IDAT":
            idat += png[at + 8:at + 8 + size]
        at += 12 + size
    raw = zlib.decompress(idat)
    return w, h, [[tuple(raw[y * (w * 3 + 1) + 1 + x * 3:][:3]) for x in range(w)] for y in range(h)]


want = [[(x * 10, y * 20, 7) for x in range(5)] for y in range(3)]
for bpp, top_down, fields in ((24, False, False), (32, False, False), (24, True, False), (32, False, True)):
    assert pixels(attachments.dib_to_png(dib(5, 3, bpp, top_down, fields))) == (5, 3, want), (bpp, top_down, fields)
assert attachments.dib_to_png(b"short") is None
assert attachments.dib_to_png(dib(5, 3, 24)[:60]) is None                     # cut off
assert attachments.dib_to_png(struct.pack("<IiiHHIIiiII", 40, 2, 2, 1, 8, 0, 0, 0, 0, 0, 0) + b"\0" * 40) is None
print("bitmap to png: ok")

# ---- saving pasted images, and clearing out old ones
first = attachments.save_png(b"one")
second = attachments.save_png(b"two")
assert first != second and open(second, "rb").read() == b"two"
old = time.time() - 30 * 86400
os.utime(first, (old, old))
third = attachments.save_png(b"three")
assert open(second, "rb").read() == b"two" and open(third, "rb").read() == b"three"
assert sorted(open(os.path.join(attachments.pasted_dir(), n), "rb").read()
              for n in os.listdir(attachments.pasted_dir())) == [b"three", b"two"]       # "one" is gone
print("saving: ok")

# ---- the real clipboard
u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
k32.GlobalAlloc.restype = wintypes.HANDLE
k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]


def put(fmt, data):
    while not u32.OpenClipboard(None):
        time.sleep(0.05)
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x2, len(data))
        p = k32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k32.GlobalUnlock(h)
        assert u32.SetClipboardData(fmt, h)
    finally:
        u32.CloseClipboard()


class Fake(actions.ActionsMixin):
    def __init__(self):
        self.root = tk.Tk()
        self.root.geometry("220x40+60+60")     # shown: Tk sends no events to a hidden window
        self.unseen, self.drafts, self.attached = set(), {}, {}
        self.sending: dict | None = None
        self.refocus = False

    def dirty(self):
        pass


h = Fake()
entry = tk.Entry(h.root)
entry.pack()
entry.bind("<<Paste>>", lambda e: h.paste_attachment("s1"))     # as the reply box does
h.root.update()

put(win32.CF_DIB, dib(5, 3, 32))            # a screenshot
entry.event_generate("<<Paste>>")
got = h.attached.get("s1", [])
assert len(got) == 1 and got[0].startswith(attachments.pasted_dir()) and got[0].endswith(".png"), got
assert pixels(open(got[0], "rb").read()) == (5, 3, want)
assert entry.get() == ""
print("paste a screenshot: ok")

note = os.path.join(tmp, "plan.md")
open(note, "w").write("# plan")
names = (note + "\0" + os.path.join(tmp, "gone.png") + "\0\0").encode("utf-16-le")
put(win32.CF_HDROP, struct.pack("<IiiII", 20, 0, 0, 0, 1) + names)     # files copied in Explorer
entry.event_generate("<<Paste>>")
assert h.attached["s1"] == [got[0], os.path.normpath(note)], h.attached     # a missing file is skipped
print("paste copied files: ok")

h.root.clipboard_clear()
h.root.clipboard_append("plain words")
h.root.update()
entry.event_generate("<<Paste>>")
h.root.update()
assert entry.get() == "plain words" and len(h.attached["s1"]) == 2, (entry.get(), h.attached)
print("text still pastes as text: ok")

# ---- sending, removing, giving back
win32.find_window = lambda r: None
r = {"sid": "s1", "entry": "cli", "state": "done"}
h.open_session(r, "see these", h.attached["s1"])
assert h.root.clipboard_get() == 'see these "%s" "%s"' % (got[0], os.path.normpath(note))
assert "s1" not in h.attached
h.open_session(r, "", [p1])         # an attachment on its own still goes
assert h.root.clipboard_get() == '"%s"' % p1
h.attach("s1", [p1, p2, p1])
assert h.attached["s1"] == [p1, p2]
h.remove_attachment("s1", "nothing")
h.remove_attachment("s1", p1)
h.remove_attachment("s1", p2)
assert "s1" not in h.attached
h.sending = {"sid": "s1", "text": "see this", "files": [p1], "state": "sending", "at": 0}
h.send_unsure()
assert h.drafts["s1"] == "see this" and h.attached["s1"] == [p1], (h.drafts, h.attached)
print("send and give back: ok")
h.root.destroy()
print("ALL OK")
