"""Read aloud: pause, resume, stop, and starting from a clicked sentence.
Drives the real window on a spare port, with a stand-in reader that makes no sound."""
import faulthandler
import os
import sys
import tempfile
import types

faulthandler.dump_traceback_later(90, exit=True)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import tkinter as tk
from hubert_app import app, config, server, speech, win32

# ---- the click-to-sentence mapping on its own
MSG0 = ("# Title line\n\nFirst sentence here. Second sentence **bold** follows.\n\n"
       "```\ncode block words\n```\n\nThird one after code. Fourth and final sentence.")
MSG = MSG0
LONG = " ".join("Sentence number %d is here to fill the box up." % n for n in range(80))
plain = speech.speakable(MSG)
shown = "Title line\nFirst sentence here. Second sentence bold follows.\ncode block words\nThird one after code. Fourth and final sentence."
for word, want in (("First", "First sentence here."), ("here", "First sentence here."),
                   ("bold", "Second sentence bold follows."), ("block", "Third one after code."),
                   ("final", "Fourth and final sentence."), ("Title", "Title line")):
    at = speech.spoken_start(shown, plain, shown.index(word) + 1)
    assert at and plain[at[0]:].startswith(want), (word, at, plain[at[0]:][:40] if at else None)
    assert shown[at[1]:].startswith(want.split()[0]), (word, shown[at[1]:][:30])
assert speech.spoken_start("", plain, 0) is None and speech.spoken_start(shown, "", 3) is None
assert speech.spoken_start(shown, plain, 10 ** 6) is not None
print("click mapping: ok")

# ---- the window
tmp = tempfile.mkdtemp()
config.CONFIG_DIR = tmp
config.PORT = 47899
app.Hub.save_cfg = lambda self: None
reader = os.path.join(tmp, "reader.py")
open(reader, "w").write('''import json, re, sys, time
path = REPO
text = open(path, encoding="utf-8").read()
marks = [[i * 5.0, s] for i, s in enumerate(x for x in re.split(r"(?<=[.])\\s+|\\n+", text) if x.strip())]
time.sleep(0.6)
json.dump({"segments": [{"start": time.time(), "marks": marks}], "pausable": "--plain" not in text},
          open(path + ".playing", "w"))
time.sleep(120)
''')
config.SPEAK_SCRIPT = reader
orig = app.Hub.__init__


def init(self):
    orig(self)
    self.cfg.update(tray=False, muted=True, collapsed=False)


app.Hub.__init__ = init
real_build = app.Hub.build_ui
out = []
S = {}


def check(name, ok, extra=None):
    out.append((name, bool(ok), extra))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  " + repr(extra)), flush=True)


def label(hub):
    return hub.speak_ui[1].parts[-1].cget("text")


def halt_shown(hub):
    return bool(hub.speak_ui[2].winfo_manager())


def spoken():
    return open(os.path.join(tmp, "speak.txt"), encoding="utf-8").read()


def click(hub, word):
    body = hub.msg_box[1]
    text = body.get("1.0", "end-1c")
    box = body.bbox("1.0+%dc" % (text.index(word) + 1))
    hub.click_message(S["r"], body, types.SimpleNamespace(x=box[0] + 1, y=box[1] + 2))


def build(self):
    real_build(self)
    hubs.append(self)
    self.root.report_callback_exception = report
    self.root.after(2500, lambda: go(self))


def go(hub):
    real = hub.compute

    def compute():
        rows = real()
        if rows:
            rows[0]["tx"] = dict(rows[0]["tx"], text=MSG)
        return rows

    hub.compute = compute
    S["r"] = compute()[0]
    hub.select(S["r"]["sid"])
    hub.root.after(1200, lambda: a(hub))


def state(hub):
    hub.root.update()
    body = hub.msg_box[1]
    foot = hub.foot
    row = foot.winfo_children()[1].winfo_children()[1]          # the rounded field holds the entry
    entry = [w for box in row.winfo_children() for w in [box] + box.winfo_children() if isinstance(w, tk.Entry)][0]
    wy, wh = hub.root.winfo_rooty(), hub.root.winfo_height()
    asked = int(hub._geom.split("+")[2])      # where the window was told to be (the report of it can lag)
    return dict(height=int(body.cget("height")), content=hub.body.winfo_reqheight(), canvas=hub.canvas.winfo_height(),
                win=wh, y=asked, foot_h=foot.winfo_height(), foot_top=foot.winfo_rooty() - wy,
                head_top=hub.head.winfo_rooty() - wy, head_h=hub.head.winfo_height(),
                canvas_top=hub.canvas.winfo_rooty() - wy,
                entry_ok=entry.winfo_ismapped() and entry.winfo_rooty() >= wy
                and entry.winfo_rooty() + entry.winfo_height() <= wy + wh, entry=entry,
                feet=len([w for w in hub.root.winfo_children() if w is not hub.head and w is not hub.canvas
                          and isinstance(w, tk.Frame) and w.winfo_manager() == "pack"]))


def fold_label(hub):
    for sec in hub.body.winfo_children():
        for w in sec.winfo_children():
            if isinstance(w, tk.Label) and "Recent activity" in str(w.cget("text")):
                return w


def a(hub):
    hub.cfg["anchor"], hub.cfg["y"], hub.cfg["activity"] = "top", 80, True
    hub._geom = hub._arr = None
    S["r"]["tx"]["text"] = LONG
    hub.dirty()
    hub.root.after(900, lambda: b(hub))


def b(hub):
    st = state(hub)
    check("reply bar is in the window, under the list", st["entry_ok"] and st["foot_top"] == st["canvas_top"] + st["canvas"]
          and st["foot_top"] + st["foot_h"] == st["win"] and st["feet"] == 1, st)
    check("header on top, list fits", st["head_top"] == 0 and st["canvas"] >= st["content"], st)
    check("window height adds up", st["win"] == st["head_h"] + st["canvas"] + st["foot_h"], st)
    lab = fold_label(hub)
    check("activity heading is shown open", lab is not None and lab.cget("text").startswith("▾"), lab and lab.cget("text"))
    S["open"] = st
    lab.event_generate("<Button-1>", x=3, y=3)
    hub.root.after(900, lambda: c(hub))


def c(hub):
    st = state(hub)
    lab = fold_label(hub)
    check("click folds the activity away and shows the count", hub.cfg["activity"] is False and lab is not None
          and lab.cget("text").startswith("▸") and "(" in lab.cget("text")
          and st["content"] < S["open"]["content"], (lab and lab.cget("text"), st["content"], S["open"]["content"]))
    check("reply bar still there after the redraw, only one", st["entry_ok"] and st["feet"] == 1, st)
    fold_label(hub).event_generate("<Button-1>", x=3, y=3)
    hub.root.after(900, lambda: d(hub))


def d(hub):
    st = state(hub)
    check("click again opens it", hub.cfg["activity"] is True and st["content"] == S["open"]["content"], st)
    real = S["real"] = win32.work_area
    S["bot"] = st["y"] + 330
    win32.work_area = lambda x, y: (real(x, y)[0], real(x, y)[1], real(x, y)[2], S["bot"])   # hardly any room
    hub._geom = None
    hub.dirty()
    hub.root.after(900, lambda: e(hub))


def e(hub):
    st = state(hub)
    check("tiny screen: list scrolls but the reply box stays visible", st["canvas"] < st["content"] and st["entry_ok"]
          and st["y"] + st["win"] <= S["bot"] and st["height"] == 3, (st, S["bot"]))
    # typing survives redraws and Send still works
    st["entry"].focus_force()
    st["entry"].insert(0, "hello there")
    hub.dirty()
    hub.root.after(900, lambda: f(hub))


def f(hub):
    st = state(hub)
    check("draft and focus kept through a redraw", st["entry"].get() == "hello there"
          and hub.root.focus_get() is st["entry"], (st["entry"].get(), hub.root.focus_get()))
    sent = []
    hub.open_session = lambda r, prompt="", files=(): sent.append((prompt, list(files)))
    hub.attached[S["r"]["sid"]] = [r"C:\pics\site one.jpg", r"C:\notes\plan.md"]
    hub.dirty()
    hub.root.update()
    sec = hub.foot.winfo_children()[1]
    chips = [lab.cget("text") for f in sec.winfo_children()[2:3] for chip in f.winfo_children()
             for lab in chip.winfo_children()][0::2]
    check("attachments are listed above the reply box", chips == ["site one.jpg", "plan.md"]
          and sec.winfo_children()[2].winfo_y() < sec.winfo_children()[1].winfo_y(), chips)
    plus = [w for w in sec.winfo_children()[0].winfo_children() if "Attach" in w.cget("text")]
    check("+ Attach sits above the reply box", len(plus) == 1, plus)
    st = state(hub)
    st["entry"].focus_force()
    st["entry"].event_generate("<Return>")
    hub.root.update()
    check("Enter sends the reply with its attachments",
          sent == [("hello there", [r"C:\pics\site one.jpg", r"C:\notes\plan.md"])], sent)
    hub.attached.clear()
    del hub.open_session
    # header at the bottom: the reply bar sits between the list and the header
    win32.work_area = S["real"]
    left, top, right, bot = win32.work_area(hub.cfg["x"] + 50, hub.cfg["y"])
    hub.cfg["anchor"], hub.cfg["y"] = "bottom", bot - 20
    hub._geom = hub._arr = None
    hub.dirty()
    hub.root.after(900, lambda: g(hub))


def g(hub):
    st = state(hub)
    check("header at the bottom: list, reply bar, header", st["canvas_top"] == 0 and st["foot_top"] == st["canvas"]
          and st["head_top"] == st["foot_top"] + st["foot_h"] and st["entry_ok"], st)
    hub.select(None)
    hub.root.after(900, lambda: h(hub))


def h(hub):
    hub.root.update()
    packed = [w for w in hub.root.winfo_children() if isinstance(w, tk.Frame) and w is not hub.head
              and w.winfo_manager() == "pack"]
    check("back on the list of chats the reply bar is gone", hub.foot is None and hub.foot_h == 0 and not packed, packed)
    check("window is just header and list", hub.root.winfo_height() == hub.head.winfo_height() + hub.canvas.winfo_height())
    hub.select(S["r"]["sid"])
    hub.cfg["collapsed"] = True
    hub.dirty()
    hub.root.after(900, lambda: i(hub))


def i(hub):
    hub.root.update()
    check("collapsed: header only", hub.foot is None and hub.root.winfo_height() == hub.head.winfo_height(),
          (hub.root.winfo_height(), hub.head.winfo_height()))
    # tray pop-up
    hub.cfg["collapsed"], hub.cfg["tray"] = False, True
    hub.hide_popup = lambda: None      # the pop-up closes itself when another window is in front
    hub.root.deiconify()
    left, top, right, bot = win32.work_area(100, 100)
    hub.popup = (right - hub.W - 12, bot - 12)
    hub._geom = hub._arr = None
    hub.dirty()
    hub.root.after(900, lambda: j(hub))


def j(hub):
    print("tray", bool(hub.tray), hub.tray_mode(), "geom", hub.root.geometry(), "_geom", hub._geom, "state", hub.root.state(), flush=True)
    st = state(hub)
    print("after", hub.root.geometry(), hub.root.winfo_rooty(), flush=True)
    check("tray pop-up: reply bar at the bottom, inside the screen", st["entry_ok"] and st["foot_top"] + st["foot_h"] == st["win"]
          and st["y"] + st["win"] == hub.popup[1], (st, hub.popup))
    ok = all(o[1] for o in out)
    print("ALL OK" if ok else "FAILED", flush=True)
    os._exit(0 if ok else 1)


def report(*args):
    import traceback
    traceback.print_exception(*args)
    print("FAILED", flush=True)
    for h in hubs:
        try:
            h.stop_speaking()
        except Exception:
            pass
    os._exit(1)


hubs = []
app.Hub.build_ui = build
server.main()
