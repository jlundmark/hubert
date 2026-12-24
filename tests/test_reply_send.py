"""Reply without leaving Hubert: paste, Enter, come back, confirm; and which chat counts as in view."""
import faulthandler
import os
import sys
import threading
import tkinter as tk

faulthandler.dump_traceback_later(70, exit=True)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import app, win32

# ---- which tab is showing
T = "Project review and clari… - Phone-App - Visual Studio Code"
assert win32.active_tab(T, "Phone-App") == "project review and clari"
assert win32.active_tab("Aging summary – Q3 - Sales-Reporting - Visual Studio Code", "Sales-Reporting") == "aging summary – q3"
assert win32.active_tab("Sales-Reporting - Visual Studio Code", "Sales-Reporting") == ""
assert win32.active_tab("report.py - a - b - Sales-Reporting - Visual Studio Code", "sales-reporting") == "report.py - a - b"
assert win32.tab_is("Project review and clarifying questions", "project review and clari")
assert not win32.tab_is("Sales revenue report spec", "sales testing report spec") and not win32.tab_is("abc", "")
mk = lambda sid, name, base="Sales-Reporting", entry="claude-vscode": dict(sid=sid, name=name, base=base, entry=entry)
a, b, c = mk("a", "Sales revenue report spec"), mk("b", "Sales testing report spec"), mk("c", "Other", "Else")
every = [a, b, c, mk("d", "Sales revenue report spec", "Sales-Reporting", "cli")]
title = lambda tab: "%s - Sales-Reporting - Visual Studio Code" % tab
assert win32.looking_at(a, title("Sales revenue report spec"), every) is True          # its own tab
assert win32.looking_at(b, title("Sales revenue report spec"), every) is False         # another chat's tab
assert win32.looking_at(b, title("report.py"), every) is True                        # a file: may be beside it
assert win32.looking_at(a, title("Sales testing report s…"), every) is False
assert win32.looking_at(c, "x - Else - Visual Studio Code", every) is True
print("tab rules: ok")

# ---- the send itself, against a stand-in for the VS Code window
root = tk.Tk()                      # plays Hubert
root.title("hubert stand-in")
root.geometry("260x60+80+80")
mine = tk.Entry(root)
mine.pack()
code = tk.Toplevel(root)            # plays VS Code showing the chat
code.geometry("360x80+400+80")
box = tk.Entry(code, width=40)
box.pack()
got = []
box.bind("<Return>", lambda e: got.append(box.get()))
other = tk.Toplevel(root)           # plays whatever else you were working in
other.geometry("200x60+80+200")
other_box = tk.Entry(other)
other_box.pack()
root.update()
win32.user32.GetParent.restype = win32.wintypes.HWND
win32.user32.GetParent.argtypes = [win32.wintypes.HWND]
code_hwnd, my_hwnd = win32.user32.GetParent(code.winfo_id()), win32.user32.GetParent(root.winfo_id())
other_hwnd = win32.user32.GetParent(other.winfo_id())

hub = app.Hub.__new__(app.Hub)
hub.root, hub.lock, hub.my_hwnd = root, threading.Lock(), my_hwnd
hub.unseen, hub.drafts, hub.attached, hub.sending, hub.refocus, hub.shown_at = set(), {}, {}, None, False, 0
hub.dirty = lambda: None
hub.mail, hub.handles, hub.exchanges, hub.notes, hub.failed = [], {}, {}, {}, set()
chat = dict(sid="s1", name="Fix the invoice export bug", base="proj", entry="claude-vscode", status="idle", at=0)
hub.sessions = {"s1": chat, "s2": dict(chat, sid="s2", name="Another chat")}
opened = []
os.startfile = lambda uri: opened.append(uri)
win32.find_window = lambda s_: code_hwnd


def front(win, entry):
    win32.take_focus(win32.user32.GetParent(win.winfo_id()))
    entry.focus_force()
    root.update()


out = []


def check(name, ok, extra=None):
    out.append(ok)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else "  " + repr(extra)), flush=True)


def step1():
    code.title("Fix the invoice export b… - proj - Visual Studio Code")
    win32.activate = lambda h: front(code, box)
    hub.drafts["s1"] = "please also add tests"
    app.Hub.open_session(hub, dict(chat, state="done"), "please also add tests")
    check("marked as sending", hub.sending and hub.sending["state"] == "sending", hub.sending)
    root.after(3300, check1)


def check1():
    check("pasted and submitted in the chat", got == ["please also add tests"], (got, box.get()))
    check("came back to Hubert", win32.user32.GetForegroundWindow() == my_hwnd and hub.refocus)
    check("draft cleared", "s1" not in hub.drafts)
    hub.hook, hub.pending = {}, []
    app.Hub.on_event(hub, {"session_id": "s2", "hook_event_name": "UserPromptSubmit"})
    check("another chat's prompt does not confirm it", hub.sending["state"] == "sending")
    app.Hub.on_event(hub, {"session_id": "s1", "hook_event_name": "UserPromptSubmit"})
    check("the chat's own prompt confirms: Sent", hub.sending["state"] == "sent", hub.sending)
    # wrong tab showing: text is pasted but Enter is not pressed, and we stay there
    del got[:]
    box.delete(0, "end")
    code.title("Another chat - proj - Visual Studio Code")
    app.Hub.open_session(hub, dict(chat, state="idle"), "second reply")
    root.after(3300, check2)


def check2():
    check("other tab showing: pasted, not submitted", got == [] and box.get() == "second reply", (got, box.get()))
    check("and says so", hub.sending["state"] == "pasted" and win32.user32.GetForegroundWindow() == code_hwnd, hub.sending)
    # a chat waiting on its own prompt never gets Enter
    box.delete(0, "end")
    code.title("Fix the invoice export b… - proj - Visual Studio Code")
    app.Hub.open_session(hub, dict(chat, state="needs"), "third")
    check("waiting chat: pasted mode from the start", hub.sending["state"] == "pasted")
    root.after(3300, check3)


def check3():
    check("waiting chat: pasted, Enter not pressed", got == [] and box.get() == "third", (got, box.get()))
    # the window never comes forward: nothing typed, text handed back
    box.delete(0, "end")
    win32.activate = lambda h: front(root, mine)
    win32.find_window = lambda s_: code_hwnd
    hub.drafts.pop("s1", None)
    app.Hub.open_session(hub, dict(chat, state="idle"), "fourth")
    root.after(4600, check4)


def check4():
    check("window never in front: nothing typed anywhere", got == [] and box.get() == "" and mine.get() == "",
          (got, box.get(), mine.get()))
    check("marked unsure and the text is given back", hub.sending["state"] == "unsure" and hub.drafts.get("s1") == "fourth",
          (hub.sending, hub.drafts))
    check("text is on the clipboard", root.clipboard_get() == "fourth")
    # a message from another chat: pasted and sent, your draft and reply bar untouched, and you
    # are put back in the window you were using
    box.delete(0, "end")
    code.title("Fix the invoice export b… - proj - Visual Studio Code")
    win32.activate = lambda h: front(code, box)
    hub.sending, hub.drafts["s1"] = None, "my own draft"
    front(other, other_box)
    app.Hub.paste_mail(hub, chat, "[Message from chat @plan] hello")
    root.after(3300, check5)


def check5():
    check("mail pasted and submitted", got == ["[Message from chat @plan] hello"], (got, box.get()))
    check("mail leaves your draft and reply bar alone", hub.drafts.get("s1") == "my own draft" and hub.sending is None,
          (hub.drafts, hub.sending))
    check("back in the window you were using", win32.user32.GetForegroundWindow() == other_hwnd)
    print("ALL OK" if all(out) else "FAILED", flush=True)
    os._exit(0 if all(out) else 1)


def report(*args):
    import traceback
    traceback.print_exception(*args)
    print("FAILED", flush=True)
    os._exit(1)


root.report_callback_exception = report
root.after(400, step1)
root.mainloop()
