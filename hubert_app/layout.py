"""The redraw loop, and sizing and placing the window."""
import json
import time
import tkinter as tk
import tkinter.font as tkfont

from . import config, mascot, theme, win32


class LayoutMixin:
    def dirty(self):
        """Something visible changed: redraw as soon as the current click is handled."""
        self.sig = None
        if getattr(self, "root", None) is not None and not getattr(self, "_redraw_queued", False):
            self._redraw_queued = True
            self.root.after_idle(self.redraw_now)

    def redraw_now(self):
        self._redraw_queued = False
        try:
            self.tick_inner()
        except Exception:
            config.log_error()

    def tick(self):
        try:
            self.tick_inner()
        except Exception:
            config.log_error()
        self.root.after(500, self.tick)

    def tick_inner(self):
        if self.show_req:
            self.show_req = False
            sid, self.show_sid = self.show_sid, None
            typing = isinstance(self.root.focus_get(), tk.Entry) and self.drafts.get(self.selected)
            if sid and self.selected not in (None, sid) and not typing:
                self.select(sid)        # another chat's view would hide the Allow / Deny card
            if self.tray_mode():
                self.show_popup()
                return
            self.root.deiconify()
            self.root.lift()
        with self.lock:
            ready = bool(self.sessions) or not self.first
            pending = list(self.pending)
            sessions = dict(self.sessions)
        # You switched to the window yourself: hand the prompt back to it.
        for p in pending:
            s = sessions.get(p["sid"])
            if s and p["type"] != "send" and time.time() - p["at"] > 1.5 and self.host_in_front(s):
                self.decide(p, "pass")
        sent = self.sending
        if sent:
            age, live = time.time() - sent["at"], sessions.get(sent["sid"])
            if sent["state"] == "sending" and age > 1.5 and live and live["status"] == "busy" \
                    and live["at"] >= sent["at"] * 1000 - 500:
                sent["state"], sent["at"] = "sent", time.time()      # chats without the hooks
                self.dirty()
            elif sent["state"] == "sending" and age > 9:
                sent["state"], sent["at"] = "unsure", time.time()
                self.drafts.setdefault(sent["sid"], sent["text"])    # give the text back
                self.dirty()
            elif sent["state"] != "sending" and age > (4 if sent["state"] == "sent" else 25):
                self.sending = None
                self.dirty()
            elif sent["state"] != sent.get("drawn"):
                self.dirty()
        if self.wanted_theme() != self.theme:
            self.restyle()
        if self.speaker and self.speaker[1].poll() is not None:
            self.speaker, self.speak_paused = None, None
        self.mail_tick()
        rows = self.compute()
        if self.tray:
            n = {}
            for r in rows:
                n[r["state"]] = n.get(r["state"], 0) + 1
            tip = "%s \u2013 %s" % (config.APP_NAME, ", ".join(
                "%d %s" % (n[k2], lab) for k2, lab in (("needs", "need you"), ("done", "finished"),
                                                      ("working", "working"), ("idle", "idle"))
                if n.get(k2)) or "no chats open")
            self.tray_tip = tip
            self.pulsing = bool(n.get("needs"))
            if not self.pulsing:
                self.tray.show(self.tray_icons["done" if n.get("done") else "working"], tip)
        if (self.tray_mode() and self.popup and time.time() - self.shown_at > 1.0
                and time.time() - getattr(self, 'menu_open', 0) > 1.5
                and win32.user32.GetForegroundWindow() != self.my_hwnd):
            self.hide_popup()        # clicked somewhere else, like the OneDrive popup
        changed = []
        for r in rows:
            old = self.prev_state.get(r["sid"])
            if not self.first and old != r["state"] and r["state"] in ("needs", "done"):
                self.beep(r["state"])
                self.flash(theme.COLORS[r["state"]])
                changed.append(r)
            self.prev_state[r["sid"]] = r["state"]
        if changed and self.tray_mode() and not self.popup:
            # no pop-up for a chat whose VS Code window you are already looking at
            changed = [r for r in changed
                       if not (sessions.get(r["sid"]) and self.host_in_front(sessions[r["sid"]]))]
        if changed and self.tray_mode() and not self.popup:
            try:
                self.show_toast(changed)
            except Exception:      # a pop-up that cannot be drawn must not stop the list updating
                config.log_error()
        elif self.toast and self.toast["sid"] not in sessions:
            self.close_toast()
        if ready:
            self.first = False
        if self.selected and self.selected not in sessions:
            self.selected = None
        sig = (self.cfg["collapsed"], self.selected, self.confirm_end,
               self.cfg.get("voice"), tuple(
            (r["sid"], r["state"], r["name"], r.get("handle"), r["line"], r["color"], r["tx"]["text"][:600],
             json.dumps([r["tx"]["tasks"], r["tx"]["activity"]]),
             r["pend"] and (r["pend"]["id"], json.dumps(r["pend"]["picks"]))) for r in rows))
        if sig != self.sig:
            self.sig = sig
            self.render(rows)
        if not getattr(self, "menu_showing", False) and self.tag_pop is None:
            self.root.attributes("-topmost", True)   # (re-raising now would cover an open menu or @ list)

    # ---- drawing ----------------------------------------------------------
    def render(self, rows):
        had_focus = isinstance(self.root.focus_get(), tk.Entry)
        k = self.scale
        self.count_lbl.config(text=str(len(rows)) if rows else "")
        minis = (theme.BG, id(self.minis), tuple((r["color"], r["state"]) for r in rows[:7]))
        if minis != self._minis:
            self._minis = minis
            self.minis.delete("all")
            mpx = int(16 * k)
            step = mpx + int(4 * k)
            self.minis.config(width=max(10, step * min(len(rows), 7)))
            for i, r in enumerate(rows[:7]):
                self.minis.create_image(i * step, int(2 * k), anchor="nw",
                                        image=mascot.bot_image(r["color"], r["state"], mpx, theme.BG))
        self.col_lbl.config(text=self.G("down" if self.cfg["collapsed"] else "up"))
        if self.msg_box is not None:
            try:
                self.msg_pos = (self.msg_box[0], self.msg_box[1].yview()[0])
            except tk.TclError:
                pass
            self.msg_box = None
        old, scroll = self.body, self.canvas.yview()[0]
        old_foot, self.foot, self.foot_h = self.foot, None, 0
        self.body = tk.Frame(self.canvas, bg=theme.BG)
        if self.cfg["collapsed"]:
            if old_foot is not None:
                old_foot.destroy()
            self.layout(0)
            self.canvas.itemconfigure(self.body_item, window=self.body)
            old.destroy()
            return
        entry = None
        sel = next((r for r in rows if r["sid"] == self.selected), None)
        if sel:
            entry = self.render_detail(sel)
        elif not rows:
            tk.Label(self.body, text="No Claude Code chats are open", bg=theme.BG, fg=theme.SUB,
                     font=self.f_n, pady=self.px(16)).pack(fill="x")
        else:
            for r in rows:
                self.render_card(r)
        tk.Frame(self.body, bg=theme.BG, height=int(4 * k)).pack()
        try:      # out of sight but really laid out, so the wrapped text can be measured
            self.body.place(x=0, y=-30000, width=self.W)
        except tk.TclError:
            pass
        self.body.update_idletasks()         # measures the new (still hidden) contents
        if self.foot is not None:
            self.foot.update_idletasks()
            self.foot_h = self.foot.winfo_reqheight()
        content_h = self.fit_message()
        self.body.place_forget()
        if old_foot is not None:
            old_foot.destroy()
        self.layout(content_h)
        self.canvas.itemconfigure(self.body_item, window=self.body)
        self.canvas.yview_moveto(scroll)
        old.destroy()                        # size, position and contents now change together
        self.hl_done = None
        self.paint_voice()       # keep the read-aloud highlight through the redraw
        if entry is not None and (had_focus or self.refocus):
            self.refocus = False
            entry.focus_force()
            entry.icursor("end")
            if self.tag_reopen:
                entry.after_idle(entry.resuggest)
        self.tag_reopen = False     # used once, by the redraw that closed the @ list

    def text_font(self):
        """The message font as an object that can be measured."""
        if getattr(self, "_text_font", None) is None or self._text_font[0] != self.f_n:
            self._text_font = (self.f_n, tkfont.Font(root=self.root, font=self.f_n))
        return self._text_font[1]

    def room(self):
        """How tall the list may be where the window is now (None if it is not showing)."""
        head_h = self.head_h
        if self.tray_mode():
            if not self.popup:
                return None
            x, edge = self.popup
            top = win32.work_area(x + self.W // 2, edge - 5)[1]
            return edge - top - head_h - 12 - self.foot_h
        x, edge = self.cfg["x"], self.cfg["y"]
        bottom = self.cfg.get("anchor") == "bottom"
        left, top, right, bot = win32.work_area(x + self.W // 2, edge)
        edge = max(min(edge, bot), top + head_h) if bottom else min(max(edge, top), bot - head_h)
        here = (edge - top if bottom else bot - edge) - head_h - self.foot_h
        other = (bot - edge if bottom else edge - top) - head_h - self.foot_h
        return here if here >= 220 else max(here, other)     # layout() opens the other way then

    def fit_message(self):
        """Give the message box the height its text needs (16 lines at most; it scrolls),
        then shrink it until the reply box under it fits on screen.
        Returns the height of the contents afterwards."""
        try:
            if self.msg_box is None:
                return self.body.winfo_reqheight()
            body = self.msg_box[1]
            have = int(body.cget("height"))
            if body.winfo_width() > 50:
                # by height, not by line count: headings and code lines are taller than plain ones
                tall = body.count("1.0", "end", "update", "ypixels")
                line = self.text_font().metrics("linespace") + 4     # with the box's line spacing
                tall = tall[0] if isinstance(tall, tuple) else tall     # Tk gives either form
                want = max(2, min(16, -(-tall // line) if tall else 16))
                if want != have:
                    body.config(height=want)
                    self.body.update_idletasks()
                    have = want
            content_h, room = self.body.winfo_reqheight(), self.room()
            if room is not None and content_h > room:
                line = self.text_font().metrics("linespace") + 4
                want = max(3, have - (-(-(content_h - room) // line)))
                if want < have:
                    body.config(height=want)
                    self.body.update_idletasks()
        except (tk.TclError, TypeError, ValueError):
            pass
        return self.body.winfo_reqheight()

    def layout(self, content_h):
        """Size and place the window. The header stays where you put it; the list opens
        downward from it, or upward when the header sits in the lower half of the screen."""
        head_h = self.head_h
        if self.tray_mode():
            if not self.popup:
                return
            x, edge = self.popup
            left, top, right, bot = win32.work_area(x + self.W // 2, edge - 5)
            foot_h = self.foot_h
            ch = max(60, min(content_h, edge - top - head_h - 12 - foot_h))
            self.arrange("top", ch, content_h, "%dx%d+%d+%d" % (self.W, head_h + ch + foot_h, x,
                                                                edge - head_h - ch - foot_h))
            return
        foot_h = 0 if self.cfg["collapsed"] else self.foot_h
        x, edge = self.cfg["x"], self.cfg["y"]
        bottom = self.cfg.get("anchor") == "bottom"
        left, top, right, bot = win32.work_area(x + self.W // 2, edge)
        x = min(max(x, left), right - self.W)
        edge = max(min(edge, bot), top + head_h) if bottom else min(max(edge, top), bot - head_h)
        self.cfg["x"], self.cfg["y"] = x, edge
        room = (edge - top if bottom else bot - edge) - head_h - foot_h
        other = (bot - edge if bottom else edge - top) - foot_h
        if not self.cfg["collapsed"] and room < min(content_h, 220) and other > room + head_h:
            # not enough space on this side of the header: open the other way
            edge = edge - head_h if bottom else edge + head_h
            bottom = not bottom
            self.cfg["anchor"] = "bottom" if bottom else "top"
            room = (edge - top if bottom else bot - edge) - head_h - foot_h
        self.cfg["x"], self.cfg["y"] = x, edge
        ch = 0 if self.cfg["collapsed"] else max(60, min(content_h, room))
        total = head_h + ch + foot_h
        self.arrange("bottom" if bottom else "top", ch, content_h,
                     "%dx%d+%d+%d" % (self.W, total, x, edge - total if bottom else edge))

    def arrange(self, side, ch, content_h, geom):
        """Apply packing, list height and window position, skipping anything unchanged."""
        foot = self.foot if ch > 0 else None
        arr = (side, ch > 0, id(self.head), id(foot))
        if arr != self._arr:
            self._arr = arr
            self.head.pack_forget()
            self.canvas.pack_forget()
            self.head.pack(side=side, fill="x")
            if foot is not None:        # under the list; above the header when that sits at the bottom
                foot.pack(side="bottom", fill="x")
            if ch > 0:
                self.canvas.pack(side="top", fill="both", expand=True)
        if ch > 0 and (ch, content_h) != self._cv:
            self._cv = (ch, content_h)
            self.canvas.config(height=ch, scrollregion=(0, 0, self.W, content_h))
        if geom != self._geom:
            self._geom = geom
            self.root.geometry(geom)

    def on_drop(self, e=None):
        """After a drag: remember the header's spot and which way the list should open."""
        if self.tray_mode():
            self.dirty()      # the popup stays docked above the taskbar
            return
        self.root.update_idletasks()
        head_h = self.head.winfo_reqheight()
        x, y, h = self.root.winfo_x(), self.root.winfo_y(), self.root.winfo_height()
        was_bottom = self.cfg.get("anchor") == "bottom"
        head_top = y + h - head_h if was_bottom else y
        left, top, right, bot = win32.work_area(x + self.W // 2, head_top)
        bottom = head_top + head_h / 2 > (top + bot) / 2
        self.cfg["anchor"] = "bottom" if bottom else "top"
        self.cfg["x"], self.cfg["y"] = x, head_top + head_h if bottom else head_top
        self.save_cfg()
        self.dirty()

    def wrap(self, pad=44):
        return self.W - int(pad * self.scale)
