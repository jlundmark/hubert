"""Things you do to a chat: open it, reply, end it."""
import json
import os
import time
import tkinter as tk
import urllib.parse

from . import config, win32


def copy_text(root, text):
    """Put text on the clipboard. False if Windows would not let us."""
    try:
        root.clipboard_clear()
        root.clipboard_append(text)
        root.update_idletasks()
    except tk.TclError:
        return False
    return True


class ActionsMixin:
    # ---- actions ----------------------------------------------------------
    def select(self, sid):
        if sid != self.selected:
            self.stop_speaking()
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

    def open_session(self, r, prompt=""):
        """Bring the window that chat lives in forward. In VS Code that exact chat is opened
        and a reply is pasted in; elsewhere Hubert cannot pick the chat, so a reply is only
        copied for you to paste."""
        self.unseen.discard(r["sid"])
        self.dirty()
        hwnd = win32.find_window(r)
        if hwnd:
            win32.activate(hwnd)
        # VS Code will not fill a prompt into a chat that is already open, so a reply always
        # goes on the clipboard: pasted for you in VS Code, left for you to paste elsewhere.
        text = prompt.strip()
        if text and copy_text(self.root, text):
            self.drafts.pop(r["sid"], None)
        else:
            text = ""
        if r["entry"] != "claude-vscode":
            return
        uri = "vscode://anthropic.claude-code/open?" + urllib.parse.urlencode(
            {"session": r["sid"]}, quote_via=urllib.parse.quote)
        self.root.after(350 if hwnd else 0, lambda: os.startfile(uri))
        if text and hwnd:
            # Enter is only pressed for a chat that is not waiting on a prompt of its own
            submit = r["sid"] if r.get("state") != "needs" else None
            self.sending = {"sid": r["sid"], "text": text, "at": time.time(),
                            "state": "sending" if submit else "pasted"}
            if submit:
                self.shown_at = time.time() + 5     # keep the tray pop-up open meanwhile
            self.root.after(1300, lambda: self.paste_into(hwnd, submit=submit))

    def paste_mail(self, r, text):
        """Paste a message from another chat into an idle VS Code chat and press Enter, the
        way a reply is sent, but leaving your own draft and reply bar alone."""
        hwnd = win32.find_window(r)
        if not hwnd or not copy_text(self.root, text):
            return          # it stays "pasting" until Hubert shows it to you as waiting
        before = win32.user32.GetForegroundWindow()
        win32.activate(hwnd)
        uri = "vscode://anthropic.claude-code/open?" + urllib.parse.urlencode(
            {"session": r["sid"]}, quote_via=urllib.parse.quote)
        self.root.after(350, lambda: os.startfile(uri))
        # afterwards, back to whatever you were in, not to Hubert
        back = (lambda: win32.take_focus(before)) if before and before != hwnd else (lambda: None)
        self.root.after(1300, lambda: self.paste_into(hwnd, submit=r["sid"], back=back))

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
        if ok:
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
            self.drafts.setdefault(self.sending["sid"], self.sending["text"])
        self.dirty()
