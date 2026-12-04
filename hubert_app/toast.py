"""The pop-up that appears when Hubert is in the tray and a chat needs you."""
import ctypes
import time
import tkinter as tk
from ctypes import wintypes

from . import config, mascot, theme, win32


class ToastMixin:
    # ---- pop-up shown above the taskbar corner when a chat needs you or finishes
    TOAST_SECONDS = 6.0

    def warm_toast(self):
        """Tk is slow the first time it makes a second window; get that over with early."""
        if self.toast or not self.tray_mode():
            return
        try:
            win = tk.Toplevel(self.root)
            win.withdraw()
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            win.attributes("-alpha", 0.0)
            for font in (self.f_s, self.f_b, self.f_n, self.f_is):
                tk.Label(win, text="Hubert", font=font).pack()
            win.geometry("+-2000+-2000")
            win.update_idletasks()
            win.deiconify()          # fully see-through and off screen
            win.update_idletasks()
            win.destroy()
        except Exception:
            pass

    def show_toast(self, rows):
        """Slide a small card in above the taskbar corner. It never takes the keyboard."""
        self.close_toast()
        r = min(rows, key=lambda x: theme.ORDER[x["state"]])      # a chat that needs you comes first
        win = tk.Toplevel(self.root)
        try:
            self.build_toast(win, r, len(rows) - 1)
        except Exception:
            win.destroy()      # never leave a half-made window behind
            raise

    def build_toast(self, win, r, more):
        s = self.scale
        px = lambda v: int(v * s)
        win.withdraw()
        win.title(config.APP_NAME + " notification")
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-alpha", 0.0)
        win.configure(bg=theme.CARD_HI)
        card = tk.Frame(win, bg=theme.CARD)
        card.pack(fill="both", expand=True, padx=1, pady=1)
        face = tk.Label(card, bg=theme.CARD, bd=0,   # the size the list uses, so it is ready-made
                        image=mascot.bot_image(r["color"], r["state"], int(40 * s * 1.05), theme.CARD))
        face.pack(side="left", anchor="n", padx=(px(12), px(10)), pady=px(12))
        close = tk.Label(card, text=self.G("close"), font=self.f_is, fg=theme.DIM, bg=theme.CARD,
                cursor="hand2")
        close.pack(side="right", anchor="n", padx=px(8), pady=px(8))
        text = tk.Frame(card, bg=theme.CARD)
        text.pack(side="left", fill="both", expand=True, pady=px(10))
        wrap = px(230)
        head = "Needs you" if r["state"] == "needs" else "Finished"
        if more > 0:
            head += "  \u00b7  +%d more" % more
        line = " ".join(str(r["line"] or "").split())
        line = line or ("Waiting for your answer" if r["state"] == "needs"
                        else "Ready for you to look at")
        if len(line) > 110:
            line = line[:107].rstrip() + "\u2026"
        name = str(r["name"] or "Claude")
        if len(name) > 60:
            name = name[:59].rstrip() + "\u2026"
        tk.Label(text, text=head, font=self.f_s, fg=theme.COLORS[r["state"]], bg=theme.CARD,
                 anchor="w").pack(fill="x")
        tk.Label(text, text=name, font=self.f_b, fg=theme.TEXT, bg=theme.CARD, anchor="w", justify="left",
                 wraplength=wrap).pack(fill="x")
        tk.Label(text, text=line, font=self.f_n, fg=theme.SUB, bg=theme.CARD, anchor="w", justify="left",
                 wraplength=wrap).pack(fill="x", pady=(px(2), 0))
        width = px(320)
        win.update_idletasks()
        height = win.winfo_reqheight()
        left, top, right, bottom = win32.work_area(win32.user32.GetSystemMetrics(0) - 1,
                                             win32.user32.GetSystemMetrics(1) - 1)   # main screen
        x, y = right - width - px(12), bottom - height - px(12)
        t = self.toast = {"win": win, "sid": r["sid"], "x": x, "y": y, "w": width, "h": height,
                          "alpha": 0.0, "until": time.time() + self.TOAST_SECONDS, "hover": False,
                          "closing": False}
        try:   # no taskbar button, no focus, rounded corners
            hwnd = win32.user32.GetAncestor(win.winfo_id(), 2)
            win32.user32.SetWindowLongW(hwnd, -20, win32.user32.GetWindowLongW(hwnd, -20) | 0x08000080)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), 33, ctypes.byref(ctypes.c_int(2)), 4)
        except Exception:
            pass
        win.geometry("%dx%d+%d+%d" % (width, height, x, y + px(10)))
        win.deiconify()
        win.lift()

        def enter(_e):
            t["hover"] = True

        def leave(_e):
            t["hover"] = False
            t["until"] = max(t["until"], time.time() + 1.5)

        def click(e):
            # one handler on the window: Tk hands it every click on the card's parts as well
            sid = t["sid"]
            self.close_toast()
            if e.widget is not close:
                self.select(sid)
                self.show_popup()

        win.bind("<Enter>", enter)
        win.bind("<Leave>", leave)
        win.bind("<Button-1>", click)
        for w in [win, card, face, text] + text.winfo_children():
            w.config(cursor="hand2")
        self.step_toast(t)

    def step_toast(self, t):
        """Fade in, wait, fade out. Waits while the mouse is over the card."""
        if self.toast is not t:
            return
        now = time.time()
        if not t["closing"] and now >= t["until"] and not t["hover"]:
            t["closing"] = True
        if t["closing"] and t["hover"]:
            t["closing"] = False                       # the mouse came back: stay
            t["until"] = now + 1.5
        target = 0.0 if t["closing"] else 1.0
        if t["alpha"] != target:
            step = 0.12 if t["closing"] else 0.2
            t["alpha"] = max(0.0, t["alpha"] - step) if t["closing"] else min(1.0, t["alpha"] + step)
            try:
                t["win"].attributes("-alpha", t["alpha"])
                rise = int(10 * self.scale * (1.0 - t["alpha"]))
                t["win"].geometry("+%d+%d" % (t["x"], t["y"] + rise))
            except tk.TclError:
                self.toast = None
                return
        if t["closing"] and t["alpha"] <= 0.0:
            self.close_toast()
            return
        self.root.after(30 if t["alpha"] != target else 150, lambda: self.step_toast(t))

    def close_toast(self):
        t, self.toast = self.toast, None
        if t:
            try:
                t["win"].destroy()
            except tk.TclError:
                pass
