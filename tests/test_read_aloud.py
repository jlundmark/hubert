"""Read aloud: pause, resume, stop, and starting from a clicked sentence.
Drives the real window on a spare port, with a stand-in reader that makes no sound."""
import faulthandler
import os
import sys
import tempfile
import time
import types

faulthandler.dump_traceback_later(90, exit=True)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import app, config, server, speech

# ---- the click-to-sentence mapping on its own
MSG = ("# Title line\n\nFirst sentence here. Second sentence **bold** follows.\n\n"
       "```\ncode block words\n```\n\nThird one after code. Fourth and final sentence.")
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


def a(hub):
    check("detail view has the read-aloud button", hub.speak_ui and label(hub) == "Read aloud", hub.speak_ui and label(hub))
    check("Stop is hidden while idle", not halt_shown(hub))
    hub.toggle_speak(S["r"])
    check("starts with Preparing voice", label(hub).startswith("Preparing"), label(hub))
    check("whole message sent to the reader", spoken() == plain, spoken())
    hub.root.after(1500, lambda: b(hub))


def b(hub):
    check("button becomes Pause once sound starts", label(hub) == "Pause", label(hub))
    check("Stop appears beside it", halt_shown(hub))
    S["pid"] = hub.speaker[1].pid
    hub.toggle_speak(S["r"])
    check("pause: pause file written", os.path.exists(hub.pause_file))
    check("pause: same reader kept", hub.speaker and hub.speaker[1].pid == S["pid"] and hub.speaker[1].poll() is None)
    check("pause: button says Resume", label(hub) == "Resume", label(hub))
    S["marks"] = [m[0] for m in hub.speak_marks]
    hub.root.after(1200, lambda: c(hub))


def c(hub):
    check("still paused after redraws", label(hub) == "Resume" and halt_shown(hub), label(hub))
    hub.toggle_speak(S["r"])
    check("resume: pause file removed", not os.path.exists(hub.pause_file))
    moved = [m[0] - old for m, old in zip(hub.speak_marks, S["marks"])]
    check("resume: sentence times moved by the pause", moved and all(1.0 < d < 2.0 for d in moved), moved)
    check("resume: button says Pause", label(hub) == "Pause" and hub.speaker[1].pid == S["pid"], label(hub))
    hub.toggle_speak(S["r"])                          # pause again, then pick a place
    click(hub, "Third")
    check("click while paused marks the place", hub.speak_cue is not None and label(hub) == "Read from here", label(hub))
    body = hub.msg_box[1]
    rng = body.tag_ranges("cue")
    check("the picked sentence is underlined", rng and body.get(rng[0], rng[1]) == "Third one after code.",
          rng and body.get(rng[0], rng[1]))
    check("reader not restarted yet", hub.speaker[1].pid == S["pid"])
    hub.root.after(900, lambda: d(hub))


def d(hub):
    check("place survives a redraw", label(hub) == "Read from here" and hub.msg_box[1].tag_ranges("cue"), label(hub))
    hub.toggle_speak(S["r"])
    check("reads from the picked sentence", spoken().startswith("Third one after code. Fourth"), spoken())
    check("new reader, not paused", hub.speaker[1].pid != S["pid"] and not os.path.exists(hub.pause_file)
          and hub.speak_paused is None)
    shown_now = hub.msg_box[1].get("1.0", "end-1c")
    check("highlight starts from that place", hub.speak_from == shown_now.index("Third"), hub.speak_from)
    check("underline cleared", not hub.msg_box[1].tag_ranges("cue") and hub.speak_cue is None)
    hub.root.after(1500, lambda: e(hub))


def e(hub):
    check("Pause shown again", label(hub) == "Pause", label(hub))
    body = hub.msg_box[1]
    hub.hl_done = None
    hub.paint_voice()
    rng = body.tag_ranges("spoken")
    check("highlight is on the sentence being read", rng and body.get(rng[0], rng[1]).startswith("Third one"),
          rng and body.get(rng[0], rng[1]))
    S["pid"] = hub.speaker[1].pid
    click(hub, "bold")                                 # while reading: jump straight there
    check("click while reading restarts from there", spoken().startswith("Second sentence bold follows.")
          and hub.speaker[1].pid != S["pid"], spoken()[:40])
    hub.root.after(1500, lambda: f(hub))


def f(hub):
    proc = hub.speaker[1]
    hub.toggle_speak(S["r"])
    click(hub, "Fourth")
    hub.end_speaking()
    time.sleep(0.4)
    check("Stop ends the reader", hub.speaker is None and proc.poll() is not None)
    check("Stop clears pause and the picked place", not os.path.exists(hub.pause_file) and hub.speak_cue is None
          and label(hub) == "Read aloud" and not halt_shown(hub), label(hub))
    click(hub, "Fourth")                               # idle: pick a place, then start
    check("click while idle offers Read from here", label(hub) == "Read from here", label(hub))
    hub.toggle_speak(S["r"])
    check("idle start uses the place", spoken() == "Fourth and final sentence.", spoken())
    hub.stop_speaking()
    # a voice that cannot pause keeps the plain Stop button
    S["r"]["tx"] = dict(S["r"]["tx"], text=MSG)
    hub.speak_cue = None
    hub.toggle_speak(S["r"])
    hub.speak_pausable = False
    hub.speak_loading = False
    hub.update_speak_ui()
    check("built-in voice shows Stop only", label(hub) == "Stop" and not halt_shown(hub), label(hub))
    hub.toggle_speak(S["r"])
    check("and that Stop stops", hub.speaker is None)
    ok = all(o[1] for o in out)
    print("ALL OK" if ok else "FAILED", flush=True)
    try:
        hub.tray.remove()
    except Exception:
        pass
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
