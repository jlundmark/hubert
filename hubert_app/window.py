"""The window itself: header, menus, tray mode, settings and small widgets."""
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import winsound
from ctypes import wintypes

from . import config, mascot, theme, tray, widgets, win32


class WindowMixin:
    # ---- window -----------------------------------------------------------
    def build_ui(self):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        root = self.root = tk.Tk()
        root.title(config.APP_NAME)
        root.overrideredirect(True)          # borderless tool window: shows on every desktop
        root.attributes("-topmost", True)
        root.protocol("WM_DELETE_WINDOW", self.quit)     # a close request hides or quits on purpose
        self.theme = self.wanted_theme()
        theme.apply_theme(self.theme)
        root.configure(bg=theme.BG)
        self.scale = root.winfo_fpixels("1i") / 96.0
        self.W = int(400 * self.scale)
        self.f_t = ("Segoe UI Variable Display Semib", 11)
        self.f_b = ("Segoe UI Variable Text Semibold", 10)
        self.f_n = ("Segoe UI Variable Text", 9)
        self.f_s = ("Segoe UI Variable Text", 9)
        self.f_m = ("Cascadia Mono", 9)
        fams = set(tkfont.families())
        fam = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in fams), None)
        self.icon_set = 0 if fam else 1
        self.f_i = (fam or "Segoe UI Symbol", 10)
        self.f_is = (fam or "Segoe UI Symbol", 8)

        self.build_header()
        self.canvas = tk.Canvas(root, bg=theme.BG, highlightthickness=0, width=self.W, height=10)
        self.body = tk.Frame(self.canvas, bg=theme.BG)
        self.body_item = self.canvas.create_window((0, 0), window=self.body, anchor="nw", width=self.W)
        self._arr = self._geom = self._cv = self._minis = None   # what is on screen now
        root.bind_all("<MouseWheel>", self.on_wheel)
        root.geometry("%dx%d+%d+%d" % (self.W, 40, self.cfg["x"], self.cfg["y"]))
        root.update_idletasks()
        try:  # rounded corners on Windows 11
            hwnd = win32.user32.GetAncestor(root.winfo_id(), 2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), 33, ctypes.byref(ctypes.c_int(2)), 4)
        except Exception:
            pass
        self.my_hwnd = win32.user32.GetAncestor(root.winfo_id(), 2)
        self.popup = None            # (x, bottom edge) while the taskbar popup is open
        self.toast = None            # the little pop-up shown when only the taskbar icon is visible
        self.shown_at = 0.0
        self.tray = None
        try:
            os.makedirs(config.CONFIG_DIR, exist_ok=True)
            self.tray_icons = {}
            for st in ("working", "needs", "done"):
                path = os.path.join(config.CONFIG_DIR, "tray_%s.ico" % st)
                mascot.write_ico(path, theme.BRAND, st)
                self.tray_icons[st] = path
            # frames for a gentle fade in and out while a chat needs you
            self.pulse_frames, self.pulse_i, self.pulsing, self.tray_tip = [], 0, False, config.APP_NAME
            for i, al in enumerate((1.0, .88, .72, .56, .42, .32)):
                path = os.path.join(config.CONFIG_DIR, "tray_needs_%d.ico" % i)
                mascot.write_ico(path, theme.BRAND, "needs", alpha=al)
                self.pulse_frames.append(path)
            self.pulse_frames += self.pulse_frames[-2:0:-1]     # and back up again
            self.tray = tray.Tray()
            self.tray.show(self.tray_icons["working"], config.APP_NAME)
        except Exception:
            self.tray = None
        if self.cfg.get("tray") and self.tray:
            root.withdraw()
        root.after(100, self.tick)
        root.after(80, self.tray_poll)
        root.after(120, self.tray_pulse)
        root.after(200, self.follow_voice)
        threading.Thread(target=mascot.prewarm_bots, args=(self.scale,), daemon=True).start()

    # ---- taskbar-corner icon ----------------------------------------------
    def tray_mode(self):
        return bool(self.cfg.get("tray") and self.tray)

    def tray_pulse(self):
        try:
            if self.tray and self.pulsing:
                self.pulse_i = (self.pulse_i + 1) % len(self.pulse_frames)
                self.tray.show(self.pulse_frames[self.pulse_i], self.tray_tip)
        except Exception:
            pass
        self.root.after(120, self.tray_pulse)

    def tray_poll(self):
        try:
            while self.tray and self.tray.clicks:
                kind = self.tray.clicks.pop(0)
                if kind == "right":
                    self.tray_menu()
                elif self.tray_mode():
                    self.hide_popup() if self.popup else self.show_popup()
                else:
                    self.root.deiconify()
                    self.root.lift()
        except Exception:
            config.log_error()
        self.root.after(80, self.tray_poll)

    def show_popup(self):
        pt = wintypes.POINT()
        win32.user32.GetCursorPos(ctypes.byref(pt))
        left, top, right, bot = win32.work_area(pt.x, pt.y)
        m = int(12 * self.scale)
        self._geom = None
        self.popup = (right - self.W - m, bot - m)
        self.shown_at = time.time()
        self.close_toast()
        self.dirty()
        self.root.deiconify()
        self.tick_inner()
        self.root.lift()
        self.root.focus_force()

    def hide_popup(self):
        self.popup = None
        self.root.withdraw()

    def tray_menu(self):
        m = tk.Menu(self.root, tearoff=0)
        if self.tray_mode():
            m.add_command(label="Show as floating window", command=self.toggle_tray)
        else:
            m.add_command(label="Show only in the taskbar corner", command=self.toggle_tray)
        m.add_separator()
        m.add_command(label="Quit %s" % config.APP_NAME, command=self.really_quit)
        pt = wintypes.POINT()
        win32.user32.GetCursorPos(ctypes.byref(pt))
        win32.user32.SetForegroundWindow(self.my_hwnd)
        self.menu_showing = True
        try:
            m.tk_popup(pt.x, pt.y)
        finally:
            m.grab_release()
            self.menu_showing = False
            self.menu_open = time.time()

    def toggle_tray(self):
        self.cfg["tray"] = not self.cfg.get("tray")
        self.cfg["collapsed"] = False
        self.save_cfg()
        self.popup = None
        if self.tray_mode():
            self.root.withdraw()
        else:
            self.root.deiconify()
        self.build_header()
        self.dirty()

    def px(self, n):
        """A length in pixels at this screen's scaling, so spacing grows with the text."""
        return int(n * self.scale)

    def G(self, name):
        return theme.ICONS[name][self.icon_set]

    def wanted_theme(self):
        t = self.cfg.get("theme", "auto")
        return t if t in theme.THEMES else theme.windows_theme()

    def build_header(self):
        old = getattr(self, "head", None)
        head = self.head = tk.Frame(self.root, bg=theme.BG)
        head.pack(side="bottom" if self.cfg.get("anchor") == "bottom" else "top", fill="x")
        if old is not None:
            old.destroy()
        self.dot = tk.Label(head, text="●", bg=theme.BG, fg=theme.ACCENT, font=self.f_s)
        self.dot.pack(side="left", padx=(self.px(12), self.px(4)), pady=self.px(8))
        self.title_lbl = tk.Label(head, text=config.APP_NAME, bg=theme.BG, fg=theme.TEXT, font=self.f_t)
        self.title_lbl.pack(side="left")
        self.count_lbl = tk.Label(head, text="", bg=theme.BG, fg=theme.SUB, font=self.f_b)
        self.count_lbl.pack(side="left", padx=(self.px(8), 0))
        self.minis = tk.Canvas(head, bg=theme.BG, highlightthickness=0, height=int(20 * self.scale), width=10)
        self.minis.pack(side="left", padx=self.px(8))
        self.icon(head, self.G("close"), self.quit, side="right", pad=(0, 8))
        self.col_lbl = self.icon(head, self.G("up"), self.toggle_collapse, side="right", pad=(0, 0))
        self.icon(head, self.G("gear"), self.settings_menu, side="right", pad=(0, 0))
        for w in (head, self.title_lbl, self.count_lbl, self.dot, self.minis):
            w.bind("<ButtonPress-1>", self.drag_start)
            w.bind("<B1-Motion>", self.drag_move)
            w.bind("<ButtonRelease-1>", self.on_drop)
            w.bind("<Double-Button-1>", lambda e: self.toggle_collapse())
        head.update_idletasks()
        self.head_h = head.winfo_reqheight()

    def restyle(self):
        """Switch between light and dark without restarting."""
        self.theme = self.wanted_theme()
        theme.apply_theme(self.theme)
        self.close_toast()
        self.root.configure(bg=theme.BG)
        self.canvas.config(bg=theme.BG)
        self.body.config(bg=theme.BG)
        self.build_header()
        self.dirty()

    def set_theme(self, mode):
        self.cfg["theme"] = mode
        self.save_cfg()
        self.restyle()

    def toggle_activity(self):
        self.cfg["activity"] = not self.cfg.get("activity", True)
        self.save_cfg()
        self.dirty()

    def set_voice(self, i):
        self.stop_speaking()
        self.cfg["voice"] = i
        self.save_cfg()
        self.dirty()

    def set_startup(self, on):
        """Add or remove the shortcut in the Windows Startup folder."""
        self.cfg["startup"] = bool(on)      # the installer reads this, so an update keeps the choice
        self.save_cfg()
        if not on:
            try:
                os.remove(config.STARTUP_LNK)
            except OSError:
                pass
            return
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        if not os.path.exists(pyw):
            pyw = sys.executable
        make = win32.shortcut_script(config.STARTUP_LNK, pyw, config.LAUNCHER, config.APP_DIR,
                                     config.ICON_PATH)
        try:      # takes a moment, so not on the window's own thread
            threading.Thread(target=lambda: subprocess.run(
                ["powershell", "-NoProfile", "-Command", make],
                creationflags=win32.CREATE_NO_WINDOW, capture_output=True), daemon=True).start()
        except OSError:
            pass

    def settings_menu(self):
        style = dict(tearoff=0, bg=theme.CARD, fg=theme.TEXT, activebackground=theme.ACCENT, activeforeground=theme.ON_ACCENT,
                     selectcolor=theme.TEXT, font=self.f_n, relief="flat", borderwidth=0)
        m = tk.Menu(self.root, **style)
        sound = tk.BooleanVar(value=not self.cfg["muted"])
        m.add_checkbutton(label="Sound alerts", variable=sound, command=self.toggle_mute)
        m.add_separator()
        look = tk.StringVar(value=self.cfg.get("theme", "auto"))
        for label, mode in (("Match Windows", "auto"), ("Light", "light"), ("Dark", "dark")):
            m.add_radiobutton(label=label, value=mode, variable=look,
                              command=lambda mode=mode: self.set_theme(mode))
        m.add_separator()
        voices = tk.Menu(m, **style)
        voice = tk.IntVar(value=self.cfg.get("voice", 0) % len(config.VOICES))
        for i, (name, _) in enumerate(config.VOICES):
            voices.add_radiobutton(label=name, value=i, variable=voice,
                                   command=lambda i=i: self.set_voice(i))
        m.add_cascade(label="Read-aloud voice", menu=voices)
        if self.tray:
            m.add_separator()
            where = tk.StringVar(value="tray" if self.cfg.get("tray") else "float")
            m.add_radiobutton(label="Floating window", value="float", variable=where,
                              command=lambda: self.cfg.get("tray") and self.toggle_tray())
            m.add_radiobutton(label="Taskbar corner only", value="tray", variable=where,
                              command=lambda: self.cfg.get("tray") or self.toggle_tray())
        m.add_separator()
        startup = tk.BooleanVar(value=os.path.exists(config.STARTUP_LNK))
        m.add_checkbutton(label="Start with Windows", variable=startup,
                          command=lambda: self.set_startup(startup.get()))
        m.add_separator()
        m.add_command(label="Quit %s" % config.APP_NAME, command=self.really_quit)
        self._menu_vars = (sound, look, voice, startup, m, voices)
        self.menu_open = time.time()
        self.menu_showing = True
        try:
            m.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
        finally:
            m.grab_release()
            self.menu_showing = False
            self.menu_open = time.time()

    def on_wheel(self, e):
        if isinstance(e.widget, tk.Text):
            return  # the message box scrolls itself
        self.canvas.yview_scroll(-e.delta // 120, "units")

    def icon(self, parent, text, cmd, side="left", pad=(2, 2), fg=None, bg=None, small=False):
        b = tk.Label(parent, text=text, bg=bg or theme.BG, fg=fg or theme.SUB,
                     font=self.f_is if small else self.f_i, cursor="hand2", padx=self.px(6), pady=self.px(4))
        b.pack(side=side, padx=(self.px(pad[0]), self.px(pad[1])))
        b.bind("<Button-1>", lambda e: (cmd(), "break")[1])
        b.bind("<Enter>", lambda e: b.config(fg=theme.TEXT))
        b.bind("<Leave>", lambda e: b.config(fg=fg or theme.SUB))
        return b

    def icon_text(self, parent, glyph, text, cmd, fg, side="right", pad=(0, 0)):
        """A small clickable icon + caption."""
        f = tk.Frame(parent, bg=theme.BG, cursor="hand2")
        f.pack(side=side, padx=(self.px(pad[0]), self.px(pad[1])))
        parts = [f]
        parts.append(tk.Label(f, text=glyph, bg=theme.BG, fg=fg, font=self.f_is))
        if glyph:
            parts[-1].pack(side="left", padx=(0, self.px(4)))
        parts.append(tk.Label(f, text=text, bg=theme.BG, fg=fg, font=self.f_s))
        parts[-1].pack(side="left")
        for w in parts:
            w.bind("<Button-1>", lambda e: (cmd(), "break")[1])
        f.parts = parts
        return f

    def button(self, parent, text, cmd, primary=False, danger=False):
        bg = theme.ACCENT if primary else (theme.DANGER if danger else theme.CARD_HI)
        fg = theme.ON_ACCENT if primary else ("#ffffff" if danger else theme.TEXT)
        b = tk.Label(parent, text=text, bg=bg, fg=fg, font=self.f_b, padx=self.px(12), pady=self.px(4),
                     cursor="hand2")
        b.pack(side="left", padx=(0, self.px(8)))
        outside = parent.cget("bg")

        def paint(color):
            b.config(bg=color)
            widgets.round_corners(b, self.px(6), color, outside)

        paint(bg)
        b.bind("<Button-1>", lambda e: (cmd(), "break")[1])
        b.bind("<Enter>", lambda e: paint(theme.mix(bg, fg, .12)))      # a small step toward the text colour
        b.bind("<Leave>", lambda e: paint(bg))
        return b

    def drag_start(self, e):
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def drag_move(self, e):
        self._geom = None
        self.root.geometry("+%d+%d" % (e.x_root - self._dx, e.y_root - self._dy))

    def save_cfg(self):
        try:
            os.makedirs(config.CONFIG_DIR, exist_ok=True)
            with open(config.CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f)
        except OSError:
            pass

    def quit(self):
        if self.tray_mode():
            self.hide_popup()
        else:
            self.really_quit()

    def really_quit(self):
        config.log_line("Hubert stopped: Quit")
        self.save_cfg()
        if self.tray:
            self.tray.remove()
        self.stop_speaking()
        for p in list(self.pending):
            self.decide(p, "pass")
        self.root.after(150, lambda: os._exit(0))

    def toggle_collapse(self):
        self.cfg["collapsed"] = not self.cfg["collapsed"]
        self.dirty()
        self.save_cfg()

    def toggle_mute(self):
        self.cfg["muted"] = not self.cfg["muted"]
        self.save_cfg()

    def beep(self, kind):
        if self.cfg["muted"]:
            return
        try:
            winsound.MessageBeep(0x30 if kind == "needs" else 0x40)
        except Exception:
            pass

    def flash(self, color, n=6):
        self.dot.config(fg=color if n % 2 == 1 else theme.ACCENT)
        self.title_lbl.config(fg=color if n % 2 == 1 else theme.TEXT)
        if n > 0:
            self.root.after(250, lambda: self.flash(color, n - 1))
