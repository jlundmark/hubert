"""The reply goes on the clipboard and is pasted only into the window it was meant for."""
import os
import faulthandler
faulthandler.dump_traceback_later(25, exit=True)
import sys
import tkinter as tk

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import app, win32

root = tk.Tk()
root.geometry("300x80+200+200")
entry = tk.Entry(root)
entry.pack()
root.update()
win32.user32.GetParent.restype = win32.wintypes.HWND
win32.user32.GetParent.argtypes = [win32.wintypes.HWND]
hwnd = win32.user32.GetParent(root.winfo_id())
opened = []
os.startfile = lambda uri: opened.append(uri)
win32.find_window = lambda s_: found[0]
found = [hwnd]
win32.activate = lambda h: win32.user32.SetForegroundWindow(h)   # the real one taps Alt, which opens this test window's own menu


class Stub:
    unseen = set()
    drafts, attached = {"abc": "draft"}, {}
    sending = None

    def dirty(self):
        pass


s = Stub()
s.root = root
s.paste_into = lambda h, tries=14, submit=None, back=None: app.Hub.paste_into(s, h, tries, submit, back)
r = {"sid": "abc", "entry": "claude-vscode", "base": "", "state": "needs"}
out = []


def step1():
    entry.focus_force()
    app.Hub.open_session(s, r, "  Hello it's a reply & more  ")
    root.after(2600, check1)


def check1():
    out.append(("link names the chat and carries no prompt",
                opened == ["vscode://anthropic.claude-code/open?session=abc"], opened))
    out.append(("reply is on the clipboard", root.clipboard_get() == "Hello it's a reply & more"))
    out.append(("reply was pasted into the window in front", entry.get() == "Hello it's a reply & more",
                entry.get()))
    out.append(("draft cleared", "abc" not in s.drafts))
    # a window that is not in front gets nothing
    entry.delete(0, "end")
    found[0] = win32.user32.GetDesktopWindow()
    app.Hub.open_session(s, r, "second")
    root.after(4200, check2)


def check2():
    out.append(("nothing pasted when the target is not in front", entry.get() == "", entry.get()))
    out.append(("second reply still on the clipboard", root.clipboard_get() == "second"))
    entry.delete(0, "end")
    del opened[:]
    app.Hub.open_session(s, r)            # plain jump: clipboard untouched, nothing pasted
    root.after(1800, check3)


def check3():
    out.append(("plain jump leaves the clipboard alone", root.clipboard_get() == "second" and entry.get() == ""))
    ok = all(o[1] for o in out)
    for o in out:
        print(("PASS " if o[1] else "FAIL ") + o[0] + ("  " + repr(o[2]) if len(o) > 2 and not o[1] else ""))
    print("ALL OK" if ok else "FAILED", flush=True)
    os._exit(0 if ok else 1)


def report(*a):
    import traceback
    traceback.print_exception(*a)
    print("FAILED", flush=True)
    os._exit(1)


root.report_callback_exception = report
root.after(300, step1)
root.after(20000, lambda: (print("TIMED OUT", out, flush=True), os._exit(1)))
root.mainloop()
