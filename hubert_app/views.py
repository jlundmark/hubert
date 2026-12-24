"""What is drawn: the chat cards, held prompts and the chat view."""
import os
import re
import time
import tkinter as tk

from . import config, mascot, theme, widgets


class ViewsMixin:
    def render_card(self, r, detail=False):
        card = self.build_card(r, detail)
        widgets.round_corners(card, self.px(10), theme.CARD, theme.BG,
                              theme.COLORS["needs"] if r["state"] == "needs" else None)
        return card

    def build_card(self, r, detail):
        sid, st, k = r["sid"], r["state"], self.scale
        needs = st == "needs"
        card = tk.Frame(self.body, bg=theme.CARD, highlightthickness=1,
                        highlightbackground=theme.COLORS["needs"] if needs else theme.CARD)
        card.pack(fill="x", padx=int(8 * k), pady=int(4 * k))
        if st == "idle" and not detail and self.confirm_end != sid:
            # resting chats take one slim line
            bot = tk.Canvas(card, bg=theme.CARD, highlightthickness=0, width=int(26 * k), height=int(28 * k))
            bot.pack(side="left", padx=(int(12 * k), int(8 * k)), pady=int(4 * k))
            mascot.draw_bot(bot, r["color"], st, k * 0.58, 0, int(1 * k))
            self.icon(card, self.G("close"), lambda: self.ask_end(sid), side="right", bg=theme.CARD, pad=(0, 4), small=True)
            self.icon(card, self.G("open"), lambda: self.open_session(r), side="right", bg=theme.CARD,
                    pad=(0, 0), small=True)
            nm = r["name"] if len(r["name"]) < 26 else r["name"][:24] + "…"
            l1 = tk.Label(card, text=nm, bg=theme.CARD, fg=theme.SUB, font=self.f_b, anchor="w")
            l1.pack(side="left")
            line = ("@%s  \u00b7  %s" % (r["handle"], r["line"])) if r.get("handle") else r["line"]
            l2 = tk.Label(card, text=line, bg=theme.CARD, fg=theme.DIM, font=self.f_s, anchor="w")
            l2.pack(side="left", padx=self.px(8))
            for w in (card, bot, l1, l2):
                w.bind("<Button-1>", lambda e: self.select(sid))
                w.config(cursor="hand2")
            return card
        top = tk.Frame(card, bg=theme.CARD)
        top.pack(fill="x")
        bot = tk.Canvas(top, bg=theme.CARD, highlightthickness=0, width=int(46 * k), height=int(48 * k))
        bot.pack(side="left", padx=(int(12 * k), int(8 * k)), pady=int(8 * k))
        mascot.draw_bot(bot, r["color"], st, k * 1.05, 0, int(1 * k))
        side = tk.Frame(top, bg=theme.CARD)
        side.pack(side="right", padx=(0, int(4 * k)))
        self.icon(side, self.G("open"), lambda: self.open_session(r), side="top", bg=theme.CARD)
        self.icon(side, self.G("close"), lambda: self.ask_end(sid), side="top", bg=theme.CARD)
        mid = tk.Frame(top, bg=theme.CARD)
        mid.pack(side="left", fill="x", expand=True, pady=int(8 * k))
        name = r["name"] if len(r["name"]) < 30 else r["name"][:28] + "…"
        l1 = tk.Label(mid, text=name, bg=theme.CARD, fg=theme.TEXT, font=self.f_b, anchor="w")
        l1.pack(fill="x")
        line = r["line"] if len(r["line"]) < 46 else r["line"][:44] + "…"
        l2 = tk.Label(mid, text=line, bg=theme.CARD, anchor="w",
                      fg=theme.COLORS[st] if st in ("needs", "done") else theme.SUB,
                      font=self.f_b if needs else self.f_n)
        l2.pack(fill="x")
        click = [card, top, bot, mid, l1, l2]
        tasks = r["tx"]["tasks"]
        if tasks:
            done = sum(1 for t in tasks if t["s"] == "completed")
            cur = next((t for t in tasks if t["s"] == "in_progress"), None) or \
                next((t for t in tasks if t["s"] != "completed"), None)
            label = (cur["a"] or cur["c"]) if cur else "All tasks done"
            pl = tk.Frame(mid, bg=theme.CARD)
            pl.pack(fill="x")
            a = tk.Label(pl, text="%d/%d" % (done, len(tasks)), bg=theme.CARD, fg=theme.ACCENT, font=self.f_b)
            a.pack(side="left")
            b = tk.Label(pl, text=label[:34], bg=theme.CARD, fg=theme.SUB, font=self.f_s, anchor="w")
            b.pack(side="left", padx=self.px(4))
            bw = int(230 * k)
            bar = tk.Canvas(mid, bg=theme.CARD, highlightthickness=0, width=bw, height=int(4 * k))
            bar.pack(anchor="w", pady=(self.px(4), 0))
            h = int(4 * k)      # a line with round ends, filled as far as the tasks are done
            bar.create_line(h / 2, h / 2, bw - h / 2, h / 2, width=h, capstyle="round", fill=theme.CARD_HI)
            if done:
                bar.create_line(h / 2, h / 2, max(h / 2, bw * done / len(tasks) - h / 2), h / 2,
                                width=h, capstyle="round", fill=theme.ACCENT)
            click += [pl, a, b, bar]
        else:
            place = "" if r["entry"] == "claude-vscode" else "  \u00b7  " + config.PLACES[r["entry"]][0]
            tag = "@%s  \u00b7  " % r["handle"] if r.get("handle") else ""
            where = tk.Label(mid, text=tag + r["base"] + place, bg=theme.CARD, fg=theme.DIM, font=self.f_s,
                    anchor="w")
            where.pack(fill="x")
            click.append(where)
        if not detail:
            for w in click:
                w.bind("<Button-1>", lambda e: self.select(sid))
                w.config(cursor="hand2")
        if self.confirm_end == sid:
            bar = tk.Frame(card, bg=theme.CARD)
            bar.pack(fill="x", padx=int(12 * k), pady=(0, int(12 * k)))
            tk.Label(bar, text="End this session? It stops whatever it is doing.", bg=theme.CARD,
                     fg=theme.TEXT, font=self.f_n, anchor="w").pack(fill="x", pady=(0, self.px(8)))
            self.button(bar, "End session", lambda: self.end_session(r), danger=True)
            self.button(bar, "Cancel", lambda: self.ask_end(None))
        elif needs:
            self.render_needs(card, r)
        return card

    def render_needs(self, card, r):
        k, p = self.scale, r["pend"]
        box = tk.Frame(card, bg=theme.INSET)
        box.pack(fill="x", padx=int(12 * k), pady=(0, int(12 * k)))
        pad = dict(padx=int(12 * k))
        if p and p["type"] in ("perm", "send"):
            tk.Label(box, text=p["summary"][:400], bg=theme.INSET, fg=theme.TEXT, font=self.f_m, anchor="w",
                     justify="left", wraplength=self.wrap(60)).pack(fill="x", pady=(self.px(8), self.px(8)), **pad)
            bar = tk.Frame(box, bg=theme.INSET)
            bar.pack(fill="x", pady=(0, self.px(12)), **pad)
            self.button(bar, "Allow", lambda: self.decide(p, "allow"), primary=True)
            self.button(bar, "Deny", lambda: self.decide(p, "deny"))
            if p["type"] == "perm":
                self.button(bar, "In " + config.PLACES[r["entry"]][0],
                            lambda: (self.decide(p, "pass"), self.open_session(r)))
            widgets.round_corners(box, self.px(6), theme.INSET, theme.CARD)
            return
        note = r.get("note")
        if not p and note:      # a message from another chat that could not be delivered
            tk.Label(box, text=note["text"][:400], bg=theme.INSET, fg=theme.TEXT, font=self.f_n, anchor="w",
                     justify="left", wraplength=self.wrap(60)).pack(fill="x", pady=(self.px(8), self.px(8)), **pad)
            bar = tk.Frame(box, bg=theme.INSET)
            bar.pack(fill="x", pady=(0, self.px(12)), **pad)
            self.button(bar, "Send it" if r["entry"] in config.SENDABLE else "Copy & open",
                        lambda: self.open_session(r, note["text"]), primary=True)
            if r["entry"] not in config.SENDABLE:
                tk.Label(box, text="Paste it into this chat there with Ctrl+V and its reply goes back.",
                         bg=theme.INSET, fg=theme.DIM, font=self.f_s, anchor="w").pack(fill="x", pady=(0, self.px(8)), **pad)
            widgets.round_corners(box, self.px(6), theme.INSET, theme.CARD)
            return
        questions = p["questions"] if p else (r["tx"]["question"] or [])
        if not questions:
            tk.Label(box, text="Claude is waiting on you %s" % config.PLACES[r["entry"]][1], bg=theme.INSET, fg=theme.TEXT,
                     font=self.f_n, anchor="w").pack(fill="x", pady=(self.px(8), self.px(8)), **pad)
        for i, q in enumerate(questions):
            if q.get("header"):
                tk.Label(box, text=q["header"], bg=theme.INSET, fg=theme.SUB,
                         font=self.f_s).pack(anchor="w", pady=(self.px(8), 0), **pad)
            tk.Label(box, text=q.get("question", ""), bg=theme.INSET, fg=theme.TEXT, font=self.f_b, anchor="w",
                     justify="left", wraplength=self.wrap(60)).pack(fill="x", pady=(self.px(4), self.px(4)), **pad)
            for o in q.get("options") or []:
                label = o.get("label", "")
                on = bool(p) and label in (p["picks"].get(i) or [])
                row = tk.Label(box, text=("●  " if on else "○  ") + label, bg=theme.CARD_HI if on else theme.CARD,
                               fg=theme.TEXT if on else theme.SUB, font=self.f_n, anchor="w", padx=self.px(8), pady=self.px(4),
                               highlightthickness=1, highlightbackground=theme.ACCENT if on else theme.CARD,
                               justify="left", wraplength=self.wrap(80))
                row.pack(fill="x", pady=self.px(2), **pad)
                widgets.round_corners(row, self.px(6), theme.CARD_HI if on else theme.CARD, theme.INSET,
                                      theme.ACCENT if on else None)
                if p:
                    row.config(cursor="hand2")
                    row.bind("<Button-1>", lambda e, i=i, l=label: self.pick(p, i, l))
        bar = tk.Frame(box, bg=theme.INSET)
        bar.pack(fill="x", pady=(self.px(8), self.px(12)), **pad)
        if p:
            self.button(bar, "Send", lambda: self.send_answers(p), primary=True)
            self.button(bar, "Type " + config.PLACES[r["entry"]][1],
                        lambda: (self.decide(p, "pass"), self.open_session(r)))
        else:
            self.button(bar, "Answer " + config.PLACES[r["entry"]][1], lambda: self.open_session(r),
                    primary=True)
        widgets.round_corners(box, self.px(6), theme.INSET, theme.CARD)

    def render_detail(self, r):
        k, tx = self.scale, r["tx"]
        nav = tk.Frame(self.body, bg=theme.BG)
        nav.pack(fill="x", padx=int(8 * k))
        self.icon_text(nav, self.G("back"), "All chats", lambda: self.select(None), theme.SUB,
                       side="left", pad=(4, 0))
        self.render_card(r, detail=True)
        sec = tk.Frame(self.body, bg=theme.BG)
        sec.pack(fill="x", padx=int(12 * k))

        def heading(t):
            tk.Label(sec, text=t, bg=theme.BG, fg=theme.DIM, font=self.f_s, anchor="w").pack(
                fill="x", pady=(self.px(12), self.px(4)))

        def item(glyph, color, text, fg):
            row = tk.Frame(sec, bg=theme.BG)
            row.pack(fill="x")
            tk.Label(row, text=self.G(glyph), bg=theme.BG, fg=color, font=self.f_is, width=2,
                    pady=self.px(2)).pack(side="left", anchor="n")
            tk.Label(row, text=text, bg=theme.BG, fg=fg, font=self.f_n, anchor="w", justify="left",
                     wraplength=self.wrap(70)).pack(side="left", fill="x")

        if tx["tasks"]:
            heading("Tasks")
            for t in tx["tasks"][:14]:
                if t["s"] == "completed":
                    item("check", theme.COLORS["done"], t["c"], theme.SUB)
                elif t["s"] == "in_progress":
                    item("run", theme.ACCENT, t["a"] or t["c"], theme.TEXT)
                else:
                    item("todo", theme.DIM, t["c"], theme.SUB)
        if tx["activity"]:
            shown = self.cfg.get("activity", True)
            fold = tk.Label(sec, text="%s  Recent activity%s" % (
                "\u25be" if shown else "\u25b8", "" if shown else "  (%d)" % len(tx["activity"])),
                bg=theme.BG, fg=theme.DIM, font=self.f_s, anchor="w", cursor="hand2")
            fold.pack(fill="x", pady=(self.px(12), self.px(4)))
            fold.bind("<Button-1>", lambda e: (self.toggle_activity(), "break")[1])
            for a in tx["activity"] if shown else ():
                running = not a["done"] and r["state"] in ("working", "needs")
                item("run" if running else "check", theme.ACCENT if running else theme.DIM, a["t"][:110],
                     theme.TEXT if running else theme.SUB)
        if tx["text"]:
            hrow = tk.Frame(sec, bg=theme.BG)
            hrow.pack(fill="x", pady=(self.px(12), self.px(4)))
            tk.Label(hrow, text="Last message", bg=theme.BG, fg=theme.DIM, font=self.f_s).pack(side="left")
            btn = self.icon_text(hrow, self.G("play"), "Read aloud", lambda: self.toggle_speak(r),
                    theme.ACCENT)
            halt = self.icon_text(hrow, self.G("stop"), "Stop", self.end_speaking, theme.SUB, pad=(0, 12))
            halt.pack_forget()
            self.speak_ui = (r["sid"], btn, halt)
            self.update_speak_ui()
            vname = config.VOICES[self.cfg.get("voice", 0) % len(config.VOICES)][0]
            self.icon_text(hrow, self.G("voice"), vname, self.next_voice, theme.SUB, pad=(0, 12))
            box = tk.Frame(sec, bg=theme.INSET)
            box.pack(fill="x")
            body = tk.Text(box, bg=theme.INSET, fg=theme.TEXT, font=self.f_n, wrap="word", relief="flat",
                           borderwidth=0, highlightthickness=0, padx=self.px(12), pady=self.px(8), height=16,
                           width=10, cursor="arrow", spacing1=1, spacing3=3,
                           selectbackground=theme.CARD_HI, insertwidth=0)
            bar = widgets.SlimScroll(box, body, int(9 * k))
            body.config(yscrollcommand=bar.set)
            bar.pack(side="right", fill="y")
            body.pack(side="left", fill="both", expand=True)
            widgets.round_corners(box, self.px(6), theme.INSET, theme.BG)
            ind = int(16 * k)
            body.tag_config("b", font=self.f_b)
            body.tag_config("h", font=self.f_t, spacing1=8, spacing3=4)
            body.tag_config("li", lmargin1=self.px(4), lmargin2=ind + self.px(4))
            body.tag_config("li2", lmargin1=ind + self.px(4), lmargin2=2 * ind + self.px(4))
            body.tag_config("ic", font=self.f_m, foreground=theme.INLINE_CODE)
            body.tag_config("code", font=self.f_m, foreground=theme.CODE_FG, background=theme.CODE_BG,
                            lmargin1=self.px(8), lmargin2=self.px(8), wrap="none")
            body.tag_config("link", foreground=theme.LINK)
            body.tag_config("dim", foreground=theme.DIM)
            body.tag_config("spoken", background=theme.SPOKEN)
            body.tag_config("cue", underline=True)
            body.tag_raise("spoken")
            widgets.fill_markdown(body, tx["text"])
            body.delete("end-1c")           # its height is set in fit_message, once it has a width
            body.config(state="disabled")
            key = (r["sid"], hash(tx["text"]))
            if self.msg_pos[0] == key:
                body.yview_moveto(self.msg_pos[1])
            self.msg_box = (key, body)
            if self.speak_cue and self.speak_cue[0] != key:
                self.speak_cue = None       # the message changed
            self.show_cue()
            body.bind("<ButtonRelease-1>", lambda e, body=body: self.click_message(r, body, e), add="+")
            self.update_speak_ui()
        foot = self.foot = tk.Frame(self.root, bg=theme.BG)       # stays put while the view above scrolls
        tk.Frame(foot, bg=theme.CARD_HI, height=1).pack(fill="x")
        sec = tk.Frame(foot, bg=theme.BG)
        sec.pack(fill="x", padx=int(12 * k), pady=(0, int(8 * k)))
        sid = r["sid"]
        top = tk.Frame(sec, bg=theme.BG)
        top.pack(fill="x", pady=(self.px(12), self.px(4)))
        tk.Label(top, text="Reply", bg=theme.BG, fg=theme.DIM, font=self.f_s, anchor="w").pack(side="left")
        plus = tk.Label(top, text="+ Attach", bg=theme.BG, fg=theme.SUB, font=self.f_s, cursor="hand2")
        plus.pack(side="right")
        plus.bind("<Button-1>", lambda e: self.pick_attachments(sid))
        plus.bind("<Enter>", lambda e: plus.config(fg=theme.TEXT))
        plus.bind("<Leave>", lambda e: plus.config(fg=theme.SUB))
        box = tk.Frame(sec, bg=theme.BG)
        box.pack(fill="x")
        send = lambda: self.open_session(r, self.drafts.get(sid, ""), self.attached.get(sid, ()))
        var = tk.StringVar(value=self.drafts.get(sid, ""))
        var.trace_add("write", lambda *a: self.draft_changed(sid, var.get()))
        field = tk.Frame(box, bg=theme.INSET)     # the box drawn round the text field
        field.pack(side="left", fill="x", expand=True, padx=(0, self.px(8)))
        entry = tk.Entry(field, textvariable=var, bg=theme.INSET, fg=theme.TEXT, relief="flat",
                         insertbackground=theme.TEXT, font=self.f_n)
        entry.pack(fill="x", ipady=self.px(6), padx=self.px(8))
        widgets.round_corners(field, self.px(6), theme.INSET, theme.BG)
        entry.bind("<Return>", lambda e: self.pick_tag(entry, var) or send())
        entry.bind("<Button-1>", lambda e: entry.focus_force())
        entry.bind("<<Paste>>", lambda e: self.paste_attachment(sid))     # an image or files attach
        entry.bind("<Control-z>", lambda e: self.undo_draft(sid, var, redo=False))
        for key in ("<Control-y>", "<Control-Z>"):      # Ctrl+Shift+Z arrives as Control-Z
            entry.bind(key, lambda e: self.undo_draft(sid, var, redo=True))
        entry.bind("<KeyRelease>", lambda e: e.keysym in ("Up", "Down", "Tab", "Return", "Escape")
                   or self.suggest_tags(entry, var, sid))
        entry.bind("<Down>", lambda e: self.move_tag(1))
        entry.bind("<Up>", lambda e: self.move_tag(-1))
        entry.bind("<Tab>", lambda e: self.pick_tag(entry, var))
        entry.bind("<Escape>", lambda e: self.close_tags())
        entry.bind("<FocusOut>", lambda e: self.root.after(200, self.close_tags))   # after a click on it
        entry.bind("<Destroy>", lambda e: self.close_tags(redraw=True), add="+")
        entry.resuggest = lambda: self.suggest_tags(entry, var, sid)
        in_editor = r["entry"] in config.SENDABLE
        where = config.PLACES[r["entry"]][1]
        self.button(box, "Send" if in_editor else "Copy & open", send, primary=True)
        if self.attached.get(sid):         # listed above the box, one to a line
            chips = tk.Frame(sec, bg=theme.BG)
            chips.pack(fill="x", pady=(0, self.px(4)), before=box)
            for path in self.attached[sid]:
                chip = tk.Frame(chips, bg=theme.CARD_HI)
                chip.pack(anchor="w", pady=(0, self.px(2)))
                tk.Label(chip, text=os.path.basename(path), bg=theme.CARD_HI, fg=theme.TEXT,
                         font=self.f_s, padx=self.px(6)).pack(side="left")
                x = tk.Label(chip, text="\u00d7", bg=theme.CARD_HI, fg=theme.DIM, font=self.f_s,
                             padx=self.px(4), cursor="hand2")
                x.pack(side="left")
                x.bind("<Button-1>", lambda e, p=path: self.remove_attachment(sid, p))
        sent = self.sending if self.sending and self.sending["sid"] == sid else None
        note, tone = "Sends your reply to this chat %s and brings you back here." % where, theme.DIM
        if sent:
            sent["drawn"] = sent["state"]
            note, tone = {"sending": ("Sending to the chat %s…" % where, theme.SUB),
                          "sent": ("Sent", theme.COLORS["done"]),
                          "pasted": ("Pasted into the chat %s. Press Enter there to send it." % where, theme.SUB),
                          "unsure": ("Could not confirm that it was sent. Your text is still on the "
                                     "clipboard; look at the chat %s." % where, theme.COLORS["needs"])}[sent["state"]]
        elif not in_editor:
            note = ("Copies your text and brings the %s forward. Paste it into this chat there "
                    "with Ctrl+V." % config.PLACES[r["entry"]][0])
        elif r.get("state") == "needs":
            note = ("This chat is waiting on an answer, so your text is pasted into the chat "
                    "%s for you to send there." % where)
        tk.Label(sec, text=note,
                 bg=theme.BG, fg=tone, font=self.f_s, anchor="w", justify="left",
                 wraplength=self.wrap(40)).pack(fill="x", pady=(self.px(4), 0))
        return entry

    # ---- the reply box: undo and redo, and @ to tag another chat ---------------
    def draft_changed(self, sid, text):
        """Keep the draft, and what it was before for Ctrl+Z. Typing in one go is one step."""
        old = self.drafts.get(sid, "")
        self.drafts[sid] = text
        past, future, last = self.undos.setdefault(sid, [[], [], 0])
        if self.undoing or old == text:
            return
        if time.time() - last > 1 or not past:
            past.append(old)
        future.clear()
        self.undos[sid][2] = time.time()

    def undo_draft(self, sid, var, redo):
        past, future, _ = self.undos.setdefault(sid, [[], [], 0])
        take, keep = (future, past) if redo else (past, future)
        if take:
            keep.append(var.get())
            self.undoing = True
            var.set(take.pop())
            self.undoing = False
            self.undos[sid][2] = 0      # the next thing typed starts a new step
        return "break"

    def suggest_tags(self, entry, var, sid):
        """Under an @ being typed, the chats it could tag, narrowed as you type."""
        m = re.search(r"(?<![\w.@])@([^@\n]*)$", var.get()[:entry.index("insert")])
        found = []
        if m and len(m.group(1)) <= 40:
            part = m.group(1).lower()
            with self.lock:
                for other, h in sorted(self.handles.items(), key=lambda x: (not x[1].startswith(part), x[1])):
                    s = self.sessions.get(other)     # a handle's start, or the start of a word in the name
                    if s and other != sid and (h.startswith(part) or (" " + s["name"].lower()).find(" " + part) >= 0):
                        found.append((h, s["name"]))
        if not found:
            return self.close_tags()
        if self.tag_pop is None:
            pop = tk.Toplevel(self.root)
            pop.overrideredirect(True)
            pop.attributes("-topmost", True)
            box = tk.Listbox(pop, bg=theme.CARD_HI, fg=theme.TEXT, selectbackground=theme.ACCENT,
                             selectforeground=theme.ON_ACCENT, relief="flat", highlightthickness=0,
                             activestyle="none", font=self.f_s, exportselection=False)
            box.pack(fill="both", expand=True)
            box.bind("<ButtonRelease-1>", lambda e: self.pick_tag(entry, var))
            self.tag_pop = (pop, box, [])
        pop, box, _ = self.tag_pop
        self.tag_pop = (pop, box, [h for h, _ in found[:8]])
        box.delete(0, "end")
        for h, name in found[:8]:
            box.insert("end", "  @%s   %s" % (h, name))
        box.selection_set(0)
        box.config(height=len(found[:8]))
        pop.update_idletasks()
        w = entry.winfo_width() + self.px(16)
        pop.geometry("%dx%d+%d+%d" % (w, box.winfo_reqheight(), entry.winfo_rootx() - self.px(8),
                                      entry.winfo_rooty() - box.winfo_reqheight() - self.px(8)))
        pop.lift()

    def move_tag(self, step):
        if self.tag_pop is None:
            return None
        box, n = self.tag_pop[1], len(self.tag_pop[2])
        i = ((box.curselection() or (0,))[0] + step) % n
        box.selection_clear(0, "end")
        box.selection_set(i)
        return "break"

    def pick_tag(self, entry, var):
        """Put the chosen chat's @handle in place of what was typed after the @."""
        if self.tag_pop is None:
            return None
        box, handles = self.tag_pop[1], self.tag_pop[2]
        h = handles[(box.curselection() or (0,))[0]]
        end = entry.index("insert")
        text = var.get()
        start = text.rfind("@", 0, end)
        var.set(text[:start] + "@" + h + " " + text[end:].lstrip(" "))
        entry.icursor(start + len(h) + 2)
        entry.focus_force()
        self.close_tags()
        return "break"

    def close_tags(self, redraw=False):
        self.tag_reopen = redraw and self.tag_pop is not None     # the view is being redrawn
        if self.tag_pop is not None:
            try:
                self.tag_pop[0].destroy()
            except tk.TclError:
                pass
            self.tag_pop = None
