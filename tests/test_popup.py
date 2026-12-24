"""Drive the real window on a spare port and check the pop-up end to end.
optional argument: light or dark"""
import os
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import tkinter as tk
from hubert_app import actions, app, config, server, theme, win32

look = sys.argv[1] if len(sys.argv) > 1 else "dark"
config.PORT = 47899                       # leave the installed copy alone
app.Hub.save_cfg = lambda self: None
import tempfile
config.CONFIG_DIR = tempfile.mkdtemp(prefix="hubert-test-")     # its log, not yours
orig = app.Hub.__init__


def init(self):
    orig(self)
    self.cfg.update(theme=look, tray=True, muted=True, collapsed=False)


app.Hub.__init__ = init
out = []
hub_box = []
real_build = app.Hub.build_ui


def build(self):
    real_build(self)
    hub_box.append(self)
    self.root.after(2500, lambda: step1(self))


def fg():
    return win32.user32.GetForegroundWindow()


def step1(hub):
    before = fg()
    real = [r["sid"] for r in hub.compute()]
    out.append(("real chats found", len(real) >= 2, len(real))); print(out[-1], flush=True)
    rows = [dict(sid=real[0], name="Fix invoice export", color=theme.BOT_COLORS[1],
                 state="done", line="All tests pass."),
            dict(sid=real[1], name="Sales reporting dashboard with a rather long tab title that goes on",
                 color=theme.BOT_COLORS[3], state="needs",
                 line="Allow Bash: npm run build && npm test -- --watch=false, then deploy the preview "
                      "to staging so that you can look at it before the meeting tomorrow morning?")]
    hub.show_toast(rows)
    t = hub.toast
    out.append(("created", t is not None and t["sid"] == real[1])); print(out[-1], flush=True)
    hub.root.update()
    out.append(("focus not taken", fg() == before)); print(out[-1], flush=True)
    left, top, right, bottom = win32.work_area(win32.user32.GetSystemMetrics(0) - 1, win32.user32.GetSystemMetrics(1) - 1)
    out.append(("inside work area", t["x"] >= left and t["y"] >= top and t["x"] + t["w"] <= right
                and t["y"] + t["h"] <= bottom, (t["x"], t["y"], t["w"], t["h"], right, bottom)))
    hub.root.after(900, lambda: step2(hub, t))


def step2(hub, t):
    out.append(("faded in", t["alpha"] == 1.0, t["alpha"])); print(out[-1], flush=True)
    out.append(("main window still hidden", hub.root.state() == "withdrawn", hub.root.state())); print(out[-1], flush=True)
    # hovering keeps it open past the normal time
    t["hover"] = True
    hub.root.after(int(hub.TOAST_SECONDS * 1000), lambda: step3(hub, t))


def step3(hub, t):
    out.append(("stays while hovered", hub.toast is t and t["alpha"] == 1.0)); print(out[-1], flush=True)
    t["hover"] = False
    t["until"] = time.time() + 0.3
    hub.root.after(1600, lambda: step4(hub, t))


def step4(hub, t):
    out.append(("went away by itself", hub.toast is None)); print(out[-1], flush=True)
    try:
        gone = not t["win"].winfo_exists()
    except Exception:
        gone = True
    out.append(("window destroyed", gone)); print(out[-1], flush=True)
    RS = hub.compute()[0]["sid"]
    # a second one replaces the first; the close button removes it
    hub.show_toast([dict(sid=RS, name="One", color="#5b8def", state="done", line="")])
    first = hub.toast
    hub.show_toast([dict(sid=RS, name="Two", color="#5b8def", state="needs", line="")])
    out.append(("replaced", hub.toast is not first and hub.toast["sid"] == RS)); print(out[-1], flush=True)
    hub.close_toast()
    out.append(("closed", hub.toast is None)); print(out[-1], flush=True)
    hub.close_toast()   # twice is harmless
    # the X only dismisses: Hubert must not open
    hub.show_toast([dict(sid=RS, name="X", color="#5b8def", state="needs", line="x")])
    hub.root.update()
    parts = hub.toast["win"].winfo_children()[0].winfo_children()
    x_btn = [w for w in parts if w.winfo_class() == "Label" and not w.cget("image")][0]
    x_btn.event_generate("<Button-1>", x=2, y=2)
    hub.root.update()
    out.append(("X dismisses without opening Hubert", hub.toast is None and hub.popup is None
                and hub.root.state() == "withdrawn")); print(out[-1], flush=True)
    opened = []
    real_popup = hub.show_popup
    hub.show_popup = lambda: (opened.append(1), real_popup())
    # clicking opens Hubert on that chat
    hub.show_toast([dict(sid=RS, name="Three", color="#5b8def", state="needs", line="x")])
    win = hub.toast["win"]
    hub.root.update()
    card = win.winfo_children()[0]
    card.event_generate("<Button-1>", x=5, y=5)
    hub.root.update()
    out.append(("click opens Hubert", hub.toast is None and hub.popup is not None
                and hub.root.state() == "normal"))
    hub.show_popup = real_popup
    out.append(("click opens it exactly once", len(opened) == 1, len(opened))); print(out[-1], flush=True)
    out.append(("click selects the chat (cleared again if it is not a real one)",
                hub.selected == RS))
    # opening Hubert from the taskbar closes a pop-up
    hub.hide_popup()
    hub.show_toast([dict(sid=RS, name="Four", color="#5b8def", state="done", line="")])
    hub.show_popup()
    out.append(("opening Hubert closes it", hub.toast is None)); print(out[-1], flush=True)
    hub.hide_popup()
    # theme change closes it
    hub.show_toast([dict(sid=RS, name="Five", color="#5b8def", state="done", line="")])
    hub.restyle()
    out.append(("theme change closes it", hub.toast is None)); print(out[-1], flush=True)
    # a pop-up for a chat that has gone is removed on the next tick
    hub.show_toast([dict(sid="gone", name="Six", color="#5b8def", state="done", line="")])
    # and the real trigger: a chat that changes to finished raises one by itself
    settled = [x for x in hub.compute() if x["state"] != "working"]
    if not settled:
        print("(every chat is busy: skipping the live state change)", flush=True)
        return hub.root.after(2500, lambda: step5(hub, None))
    r = settled[0]
    hub.unseen.add(r["sid"])
    hub.prev_state[r["sid"]] = "working"
    hub.sig = None
    hub.root.after(2500, lambda: step5(hub, r["sid"]))


def step5(hub, sid):
    if sid:
        now = [x for x in hub.compute() if x["sid"] == sid]
        state = now[0]["state"] if now else "?"
        out.append(("real state change raises a pop-up", hub.toast is not None and hub.toast["sid"] == sid, state)); print(out[-1], flush=True)
    out.append(("stale pop-up was replaced or removed", hub.toast is None or hub.toast["sid"] != "gone")); print(out[-1], flush=True)
    pick(hub)


def pick(hub):
    """+ Attach in taskbar mode: Hubert stays up while the file picker is in front."""
    hub.show_popup()
    hub.root.update()
    during = []

    def picker(**kw):           # stands in for the Windows file picker: in front for 2.5 s
        w = tk.Toplevel(hub.root)
        w.geometry("300x100+300+300")
        w.update()
        win32.take_focus(int(w.wm_frame(), 16))
        end = time.time() + 2.5
        while time.time() < end:
            hub.root.update()
            time.sleep(0.05)
        during.append((fg() != hub.my_hwnd, hub.popup is not None and hub.root.state() == "normal"))
        w.destroy()
        return (r"C:\pics\site.png",)

    real = actions.filedialog.askopenfilenames
    actions.filedialog.askopenfilenames = picker
    hub.pick_attachments("pick-test")
    actions.filedialog.askopenfilenames = real
    out.append(("Hubert stays up while the picker is in front", during == [(True, True)], during)); print(out[-1], flush=True)
    hub.root.after(2000, lambda: pick2(hub))


def pick2(hub):
    out.append(("and afterwards, with the file attached", hub.popup is not None and hub.root.state() == "normal"
                and hub.attached.pop("pick-test", None) == [r"C:\pics\site.png"], (hub.popup, fg() == hub.my_hwnd)))
    print(out[-1], flush=True)
    finish(hub)


def finish(hub):
    ok = all(o[1] for o in out)
    for o in out:
        print(("PASS " if o[1] else "FAIL ") + o[0] + ("  " + repr(o[2]) if len(o) > 2 else ""))
    print("ALL OK" if ok else "FAILED")
    sys.stdout.flush()
    try:
        if hub.tray:
            hub.tray.remove()
    except Exception:
        pass
    os._exit(0 if ok else 1)


app.Hub.build_ui = build
server.main()
