"""Things you do to a chat: open it, reply, end it."""
import glob
import json
import os
import time
import tkinter as tk
import urllib.parse
from tkinter import filedialog

from . import attachments, config, win32


def copy_text(root, text):
    """Put text on the clipboard. False if Windows would not let us."""
    try:
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update_idletasks()
    except tk.TclError:
        return False
    return True


def desktop_records():
    """The Claude app's record of its Claude Code chats: session id -> (the app's own id for
    it, when it was last on screen in ms)."""
    out = {}
    for root in config.DESKTOP_RECORDS:
        for p in glob.glob(os.path.join(root, "**", "local_*.json"), recursive=True):
            try:
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(d, dict) and d.get("cliSessionId") and d.get("sessionId"):
                out[d["cliSessionId"]] = (d["sessionId"], d.get("lastFocusedAt") or 0)
    return out


def desktop_showing(sid, since=0):
    """Is the Claude app showing that chat? Its record is the one focused last (and after
    `since`). The window title is only "Claude", so this is the one way to tell."""
    recs = desktop_records()
    mine = recs.get(sid)
    return bool(mine) and mine[1] >= since and mine[1] >= max(v[1] for v in recs.values())


class ActionsMixin:
    # ---- actions ----------------------------------------------------------
    def select(self, sid):
        if sid != self.selected:
            self.stop_speaking()
            self.tag_reopen = False     # the @ list belonged to the chat being left
        self.selected = sid
        self.confirm_end = None
        if sid:
            self.unseen.discard(sid)
        self.canvas.yview_moveto(0)
        self.dirty()

    def ask_end(self, sid):
        self.confirm_end = sid
        self.dirty()

    def end_session(self, r):
        """Stop the Claude process behind this chat (the conversation itself is kept)."""
        self.confirm_end = None
        self.dirty()
        try:  # make sure that process id still belongs to this session
            with open(os.path.join(config.SESSIONS_DIR, "%s.json" % r["pid"]), encoding="utf-8") as f:
                d = json.load(f)
            if d.get("sessionId") != r["sid"] or not win32.is_claude_process(r["pid"], d.get("procStart")):
                return
        except (OSError, ValueError):
            return
        for p in [p for p in self.pending if p["sid"] == r["sid"]]:
            self.decide(p, "pass")
        if not win32.end_process(r["pid"]):
            win32.kill_tree(r["pid"])
        if self.selected == r["sid"]:
            self.selected = None

    def attach(self, sid, paths):
        mine = self.attached.setdefault(sid, [])
        mine.extend(p for p in (os.path.normpath(p) for p in paths) if p not in mine)
        if not mine:
            self.attached.pop(sid, None)
        self.refocus = True
        self.dirty()

    def pick_attachments(self, sid):
        """The + above the reply box: pick images or notes to go with the reply. The tray
        pop-up would hide once the picker is in front, so it stays while the picker is open
        and takes the keyboard back afterwards."""
        self.picking = True
        try:
            got = filedialog.askopenfilenames(parent=self.root, title="Attach to your reply",
                                              filetypes=attachments.PICK_TYPES)
        finally:
            self.picking = False
        self.shown_at = time.time()
        win32.take_focus(self.my_hwnd)
        self.attach(sid, got)

    def paste_attachment(self, sid):
        """Ctrl+V in the reply box: attach a copied image, screenshot or files. "break" stops
        the usual text paste; text on the clipboard is pasted as usual."""
        got = attachments.from_clipboard()
        if not got:
            return None
        self.attach(sid, got)
        return "break"

    def remove_attachment(self, sid, path):
        mine = self.attached.get(sid, [])
        if path in mine:
            mine.remove(path)
        if not mine:
            self.attached.pop(sid, None)
        self.dirty()

    def give_back(self, sent):
        """A send we could not confirm: put its text and attachments back in the reply box."""
        self.drafts.setdefault(sent["sid"], sent["text"])
        if sent.get("files"):
            self.attached.setdefault(sent["sid"], list(sent["files"]))

    def open_session(self, r, prompt="", files=()):
        """Bring the window that chat lives in forward. In VS Code and the Claude app that
        exact chat is opened and a reply is pasted in; in a terminal Hubert cannot pick the
        chat, so a reply is only copied for you to paste."""
        self.unseen.discard(r["sid"])
        self.dirty()
        hwnd = win32.find_window(r)
        if hwnd:
            win32.activate(hwnd)
        # VS Code will not fill a prompt into a chat that is already open, so a reply always
        # goes on the clipboard: pasted for you where Hubert can open the chat, left elsewhere.
        draft, files = prompt.strip(), list(files)
        text = attachments.with_attachments(draft, files)
        if text and copy_text(self.root, text):
            self.drafts.pop(r["sid"], None)
            self.attached.pop(r["sid"], None)
        else:
            text = ""
        rec = desktop_records().get(r["sid"]) if r["entry"] == "claude-desktop" else None
        if rec:
            since = time.time() * 1000
            uri = "claude://code/continue?session=" + urllib.parse.quote(rec[0])
            self.root.after(150 if hwnd else 0, lambda: os.startfile(uri))
        elif r["entry"] == "claude-vscode":
            uri = "vscode://anthropic.claude-code/open?" + urllib.parse.urlencode(
                {"session": r["sid"]}, quote_via=urllib.parse.quote)
            self.root.after(350 if hwnd else 0, lambda: os.startfile(uri))
        else:
            return
        if text and hwnd:
            # Enter is only pressed for a chat that is not waiting on a prompt of its own
            submit = r["sid"] if r.get("state") != "needs" else None
            self.sending = {"sid": r["sid"], "text": draft, "files": files, "at": time.time(),
                            "state": "sending" if submit else "pasted"}
            if submit:
                self.shown_at = time.time() + 5     # keep the tray pop-up open meanwhile
            paste = lambda: self.paste_into(hwnd, submit=submit)
            if rec:     # the app takes a moment to switch to that chat; paste once it has
                self.root.after(600, lambda: self.paste_when_showing(r["sid"], since, paste))
            else:
                self.root.after(1300, paste)

    def paste_mail(self, r, text):
        """Paste a message from another chat into an idle chat in VS Code or the Claude app and
        press Enter, the way a reply is sent, but leaving your own draft and reply bar alone."""
        hwnd = win32.find_window(r)
        rec = desktop_records().get(r["sid"]) if r["entry"] == "claude-desktop" else None
        if not hwnd or (r["entry"] == "claude-desktop" and not rec) or not copy_text(self.root, text):
            return          # it stays "pasting" until Hubert shows it to you as waiting
        before = win32.user32.GetForegroundWindow()
        win32.activate(hwnd)
        # afterwards, back to whatever you were in, not to Hubert
        back = (lambda: win32.take_focus(before)) if before and before != hwnd else (lambda: None)
        paste = lambda: self.paste_into(hwnd, submit=r["sid"], back=back)
        if rec:     # the app opens that exact chat from its own id; paste only once it shows it
            since = time.time() * 1000
            uri = "claude://code/continue?session=" + urllib.parse.quote(rec[0])
            self.root.after(150, lambda: os.startfile(uri))
            self.root.after(600, lambda: self.paste_when_showing(r["sid"], since, paste))
            return
        uri = "vscode://anthropic.claude-code/open?" + urllib.parse.urlencode(
            {"session": r["sid"]}, quote_via=urllib.parse.quote)
        self.root.after(350, lambda: os.startfile(uri))
        self.root.after(1300, paste)

    def paste_when_showing(self, sid, since, paste, tries=20):
        """Paste once the Claude app's record says it switched to that chat, looking every
        200 ms since a slower PC takes a while. The app records a switch only when it makes
        one, so if the record never moves the chat was already on screen: paste if it is the
        last one the app focused. shortcut: that last step trusts the record, upgrade by
        reading the app's header through UI Automation if a paste ever lands elsewhere."""
        if desktop_showing(sid, since) or (tries == 0 and desktop_showing(sid)):
            self.root.after(250, paste)     # give the page a moment to draw its message box
        elif tries > 0:
            self.root.after(200, lambda: self.paste_when_showing(sid, since, paste, tries - 1))

    def paste_into(self, hwnd, tries=14, submit=None, back=None):
        """Press Ctrl+V once that window is in front. If it never is, nothing is pressed
        and the reply simply stays on the clipboard. With submit (a chat id) Enter follows."""
        held = win32.any_held((win32.VK_SHIFT, win32.VK_ALT, win32.VK_LWIN, win32.VK_RWIN))
        if win32.user32.GetForegroundWindow() != hwnd or held:      # those would change the key
            if tries > 0:
                self.root.after(150, lambda: self.paste_into(hwnd, tries - 1, submit, back))
            elif submit:
                self.send_unsure()
            return
        win32.tap(win32.VK_CONTROL, win32.VK_V)
        if submit:
            self.root.after(400, lambda: self.press_enter(hwnd, submit, back))

    def press_enter(self, hwnd, sid, back=None):
        """Submit the pasted reply, but only if that chat is plainly the one in front."""
        with self.lock:
            s, sessions = self.sessions.get(sid), list(self.sessions.values())
        held = win32.any_held(win32.MODIFIER_KEYS)
        ok = bool(s) and not held and win32.user32.GetForegroundWindow() == hwnd
        if ok and s["entry"] == "claude-desktop":
            ok = desktop_showing(sid)
        elif ok:
            ok = win32.showing(s, win32.window_info(hwnd)[0], sessions)
        if not ok:      # stay in VS Code with the text pasted, as before
            if self.sending and self.sending["sid"] == sid:
                self.sending.update(state="pasted", at=time.time())
            self.dirty()
            return
        win32.tap(win32.VK_RETURN)
        self.root.after(300, back or self.come_back)

    def come_back(self):
        self.shown_at = time.time()
        self.refocus = True
        win32.take_focus(self.my_hwnd)
        self.dirty()

    def send_unsure(self):
        if self.sending and self.sending["state"] == "sending":
            self.sending.update(state="unsure", at=time.time())
            self.give_back(self.sending)
        self.dirty()
