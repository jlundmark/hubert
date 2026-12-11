"""The reply box: Ctrl+Z / Ctrl+Y, and @ suggesting chats to tag."""
import os
import sys
import threading
import tkinter as tk

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import app

hub = app.Hub.__new__(app.Hub)
hub.root = tk.Tk()
hub.lock = threading.Lock()
hub.drafts, hub.undos, hub.undoing, hub.tag_pop, hub.tag_reopen = {}, {}, False, None, False
hub.px = lambda n: n
hub.f_s = ("Segoe UI Variable Text", 9)
hub.sessions = {"me": {"name": "This chat"}, "b": {"name": "Fix the invoice bug"},
                "c": {"name": "Sales report"}}
hub.handles = {"me": "this-chat", "b": "fix-the-invoice", "c": "sales-report"}

var = tk.StringVar()
var.trace_add("write", lambda *a: hub.draft_changed("me", var.get()))
entry = tk.Entry(hub.root, textvariable=var)
entry.pack()
hub.root.update()

# ---- undo and redo: typing in one go is one step
var.set("h")
var.set("hello")
hub.undos["me"][2] = 0          # a pause before the next edit
var.set("hello there")
hub.undo_draft("me", var, redo=False)
assert var.get() == "hello", var.get()
hub.undo_draft("me", var, redo=False)
assert var.get() == "", var.get()
hub.undo_draft("me", var, redo=False)       # nothing left: stays put
assert var.get() == ""
hub.undo_draft("me", var, redo=True)
hub.undo_draft("me", var, redo=True)
assert var.get() == "hello there" and hub.drafts["me"] == "hello there", var.get()
hub.undo_draft("me", var, redo=False)
hub.undos["me"][2] = 0
var.set("hello you")                        # a new edit drops what could be redone
assert hub.undo_draft("me", var, redo=True) == "break" and var.get() == "hello you"
print("undo and redo: ok")

# ---- @ suggestions
def typed(text):
    var.set(text)
    entry.icursor("end")
    hub.suggest_tags(entry, var, "me")
    return hub.tag_pop[2] if hub.tag_pop else []

assert typed("ask ") == []
assert typed("ask @") == ["fix-the-invoice", "sales-report"]       # never this chat itself
assert typed("ask @sa") == ["sales-report"]
assert typed("ask @invoice") == ["fix-the-invoice"]                # part of the name works too
assert typed("mail me@sa") == []                                   # an e-mail address is not a tag
assert typed("ask @nobody") == []
assert typed("ask @vo") == []                                     # inside a word is not enough
assert typed("ask @s") == ["sales-report"] and typed("ask @b") == ["fix-the-invoice"]
hub.handles["d"], hub.sessions["d"] = "bug-hunt", {"name": "Bug hunt"}
assert typed("ask @bu") == ["bug-hunt", "fix-the-invoice"]        # handles that start with it first
del hub.handles["d"], hub.sessions["d"]
typed("ask @f")
assert hub.move_tag(1) == "break"
hub.pick_tag(entry, var)
assert var.get() == "ask @fix-the-invoice " and hub.tag_pop is None, var.get()
typed("ask @s and more")                    # cursor after the @s
entry.icursor(6)
hub.suggest_tags(entry, var, "me")
hub.pick_tag(entry, var)
assert var.get() == "ask @sales-report and more", var.get()
assert hub.pick_tag(entry, var) is None     # nothing open: Enter sends as before
print("tags: ok")
hub.root.destroy()
print("ALL OK")
