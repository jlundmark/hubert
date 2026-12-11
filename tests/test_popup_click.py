"""Real mouse click on the pop-up (through Windows input, not Tk events): does Hubert open and stay open?"""
import ctypes
import os
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import app, config, server, win32

config.PORT = 47899
app.Hub.save_cfg = lambda self: None
import tempfile
config.CONFIG_DIR = tempfile.mkdtemp(prefix="hubert-test-")     # its log, not yours
orig = app.Hub.__init__


def init(self):
    orig(self)
    self.cfg.update(tray=True, muted=True, collapsed=False)


app.Hub.__init__ = init
real_build = app.Hub.build_ui
u = win32.user32
out = []


def build(self):
    real_build(self)
    self.root.after(2500, lambda: go(self))


def real_click(x, y):
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.15)
    u.mouse_event(2, 0, 0, 0, 0)
    u.mouse_event(4, 0, 0, 0, 0)


def go(hub):
    t0 = time.time()
    r = hub.compute()[0]
    hub.show_toast([dict(r, state="needs", line="Real click test")])
    out.append(("first pop-up built in under 0.3s", time.time() - t0 < 0.3, round(time.time() - t0, 3)))
    hub.root.after(900, lambda: click_x(hub, r))


def click_x(hub, r):
    t = hub.toast
    pt = win32.wintypes.POINT()
    u.GetCursorPos(ctypes.byref(pt))
    hub.saved = (pt.x, pt.y)
    hub.before = u.GetForegroundWindow()
    real_click(t["x"] + t["w"] - int(14 * hub.scale), t["y"] + int(14 * hub.scale))   # the X
    hub.root.after(700, lambda: after_x(hub, r))


def after_x(hub, r):
    out.append(("real click on X dismisses only", hub.toast is None and hub.popup is None))
    out.append(("X left the foreground window alone", u.GetForegroundWindow() == hub.before))
    hub.show_toast([dict(r, state="needs", line="Real click test")])
    hub.root.after(900, lambda: click_card(hub, r))


def click_card(hub, r):
    t = hub.toast
    real_click(t["x"] + t["w"] // 2, t["y"] + t["h"] // 2)
    hub.root.after(3000, lambda: after_card(hub, r))


def after_card(hub, r):
    out.append(("real click opens Hubert and it stays open", hub.popup is not None
                and hub.root.state() == "normal"))
    out.append(("on that chat", hub.selected == r["sid"]))
    out.append(("Hubert has the keyboard", u.GetForegroundWindow() == hub.my_hwnd))
    hub.hide_popup()
    u.SetCursorPos(*hub.saved)
    ok = all(o[1] for o in out)
    for o in out:
        print(("PASS " if o[1] else "FAIL ") + o[0] + ("  " + repr(o[2]) if len(o) > 2 else ""))
    print("ALL OK" if ok else "FAILED", flush=True)
    try:
        hub.tray.remove()
    except Exception:
        pass
    os._exit(0 if ok else 1)


app.Hub.build_ui = build
server.main()
