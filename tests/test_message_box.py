"""The message box in the chat view: sized to its text, capped at 16 lines, and giving
way on a short screen so the window and its reply bar stay on screen."""
import faulthandler
import os
import sys
import tempfile
import types

faulthandler.dump_traceback_later(90, exit=True)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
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
path = sys.argv[1]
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
            rows[0]["tx"] = dict(rows[0]["tx"], text=MSG, tasks=[], activity=[])     # only the message
        return rows

    hub.compute = compute
    S["r"] = compute()[0]
    hub.select(S["r"]["sid"])
    hub.root.after(1200, lambda: a(hub))


def state(hub):
    body = hub.msg_box[1]
    hub.root.update_idletasks()
    entry = [w for w in hub.body.winfo_children()[-2].winfo_children()] if False else None
    return dict(height=int(body.cget("height")), lines=body.count("1.0", "end", "displaylines")[0],
                content=hub.body.winfo_reqheight(), canvas=hub.canvas.winfo_height(),
                win=hub.root.winfo_height(), y=hub.root.winfo_y())


def a(hub):
    st = state(hub)
    # just its size: the last line shows, and no more than a heading's extra height is spare
    body = hub.msg_box[1]
    check("short message gets a box just its size", st["lines"] <= st["height"] <= st["lines"] + 1
          and st["height"] < 16 and body.yview() == (0.0, 1.0), (st, body.yview()))
    check("everything fits without scrolling", st["canvas"] >= st["content"], st)
    S["r"]["tx"]["text"] = LONG
    globals()["MSG"] = LONG
    hub.dirty()
    hub.root.after(900, lambda: b(hub))


def b(hub):
    st = state(hub)
    bottom = win32.work_area(hub.root.winfo_x(), st["y"])[3]
    full = st["height"] == 16 or (3 <= st["height"] < 16 and st["y"] + st["win"] >= bottom - 40)
    check("long message is capped at 16 lines (fewer only when the screen is full)",
          full and st["lines"] > 16, (st, bottom))
    check("still fits on a normal screen", st["canvas"] >= st["content"], st)
    real = win32.work_area
    S["real"] = real
    S["full"] = st
    S["bot"] = st["y"] + st["win"] - 110
    win32.work_area = lambda x, y: (real(x, y)[0], real(x, y)[1], real(x, y)[2], S["bot"])   # 110px too short
    hub._geom = None
    hub.dirty()
    hub.root.after(900, lambda: c(hub))


def c(hub):
    st = state(hub)
    check("short screen: message box gives way", 3 <= st["height"] < 16, st)
    check("short screen: window and reply bar still on screen", st["y"] + st["win"] <= S["bot"]
          and hub.foot is not None and hub.foot.winfo_ismapped(), (st, S["bot"]))
    win32.work_area = lambda x, y: (S["real"](x, y)[0], S["real"](x, y)[1], S["real"](x, y)[2], st["y"] + 330)   # hardly any room
    hub._geom = None
    hub.dirty()
    hub.root.after(900, lambda: d(hub))


def d(hub):
    st = state(hub)
    check("tiny screen: box stops at 3 lines and the list scrolls", st["height"] == 3, st)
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
