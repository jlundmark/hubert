"""What the chats are doing: session files, hook events and held prompts."""
import glob
import json
import os
import threading
import time

from . import config, theme, transcripts, win32


class StateMixin:
    # ---- background: read session files ---------------------------------
    def poll_loop(self):
        while True:
            try:
                self.poll_once()
            except Exception:
                config.log_error()
            time.sleep(1.0)

    def poll_once(self):
        found, bases = {}, {}
        for p in glob.glob(os.path.join(config.SESSIONS_DIR, "*.json")):
            try:
                s = self.read_session(p, bases)
            except Exception:       # one chat that cannot be read must not stop the others
                config.log_error()
                continue
            if s:
                found[s["sid"]] = s
        with self.lock:
            self.sessions = found
            self.assign_handles(found)
            # events for chats that never showed up (or are long gone) are not kept
            cutoff = time.time() - 60
            self.hook = {sid: h for sid, h in self.hook.items() if sid in found or h["at"] > cutoff}

    def read_session(self, path, bases):
        """One open chat from its session file, or None if it is not one to show."""
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(d, dict):
            return None
        sid, pid = d.get("sessionId"), d.get("pid")
        # chats a person is having on this PC right now: in VS Code, the Claude app or a terminal
        entry = d.get("entrypoint")
        if entry not in config.PLACES or d.get("spare") or d.get("kind", "interactive") != "interactive":
            return None
        if not sid or not pid or not win32.is_claude_process(pid, d.get("procStart")):
            return None
        cwd = d.get("cwd") or ""
        if cwd not in bases:
            bases[cwd] = transcripts.workspace_base(cwd)
        with self.lock:
            hint = (self.hook.get(sid) or {}).get("transcript")
        tp = transcripts.transcript_path(sid, hint)
        if not tp and d.get("status") != "busy":
            return None  # a chat panel that was opened but never used
        tx = transcripts.read_transcript(tp) if tp else transcripts.EMPTY_TX
        hosts = ()
        if entry == "cli":
            key = (pid, d.get("procStart"))
            if key not in self.host_cache:
                self.host_cache = {k: v for k, v in self.host_cache.items() if k[0] != pid}
                self.host_cache[key] = win32.host_processes(pid)
            hosts = self.host_cache[key]
        # the tab title VS Code shows; a name you typed yourself wins
        name = d.get("name") if d.get("nameSource") == "user" else None
        return {
            "sid": sid, "pid": pid, "cwd": cwd, "base": bases[cwd],
            "name": name or tx["title"] or d.get("name") or bases[cwd], "entry": entry,
            "titled": bool(name or tx["title"]),     # a name of its own, not just its folder
            "hosts": hosts,
            "status": d.get("status") or "idle", "waiting": d.get("waitingFor"),
            "started": d.get("startedAt") or 0,
            "proc_start": d.get("procStart"),
            "at": d.get("statusUpdatedAt") or d.get("updatedAt") or d.get("startedAt") or 0,
            "tx": tx,
        }

    # ---- hook events (HTTP threads) --------------------------------------
    def on_event(self, d):
        """Note a hook event. Returns what that hook should tell Claude, if anything."""
        sid = d.get("session_id")
        if not sid:
            return {}
        ev = d.get("hook_event_name")
        sent = self.sending
        if ev == "UserPromptSubmit" and sent and sent["sid"] == sid and sent["state"] == "sending":
            sent["state"], sent["at"] = "sent", time.time()
        kind, msg = "working", ""
        if ev == "Notification":
            nt = d.get("notification_type") or ""
            msg = d.get("message") or ""
            if nt in ("permission_prompt", "elicitation_dialog", "elicitation_url_dialog",
                      "agent_needs_input"):
                kind = "needs"
            elif nt == "idle_prompt":
                with self.lock:
                    if (self.hook.get(sid) or {}).get("kind") == "done":
                        return {}
                kind = "done"
            else:
                return {}
        elif ev == "Stop":
            kind, msg = "done", d.get("last_assistant_message") or ""
        elif ev == "SessionEnd":
            kind = "ended"
        with self.lock:
            out = self.mail_event(sid, ev, d)
            if out.get("block"):
                kind = "working"        # it carries on with a message instead of stopping
            self.hook[sid] = {"kind": kind, "msg": msg, "at": time.time(),
                              "transcript": d.get("transcript_path")}
            # the turn is over: anything we were holding is stale
            for p in self.pending:
                if (ev in ("Stop", "SessionEnd", "UserPromptSubmit") and p["sid"] == sid
                        and p["decision"] is None and p["type"] != "send"):
                    p["decision"] = "pass"
                    p["event"].set()
        return out

    def on_hold(self, d, kind):
        """A hook is waiting for you: a permission request or a question."""
        sid = d.get("session_id") or ""
        inp = d.get("tool_input") or {}
        p = {"id": "%s-%f" % (sid, time.time()), "type": kind, "sid": sid,
             "summary": transcripts.tool_summary(d.get("tool_name") or "Tool", inp),
             "questions": inp.get("questions") or [], "picks": {},
             "event": threading.Event(), "decision": None, "at": time.time()}
        if kind == "ask" and not p["questions"]:
            return "pass"
        with self.lock:
            s = self.sessions.get(sid)
        # Unknown session, or you are already looking at that window: normal prompt.
        if not s or self.host_in_front(s):
            return "pass"
        with self.lock:
            self.pending.append(p)
            self.show_sid = sid         # open that chat in Hubert, where the card shows
        p["event"].wait(3500)
        with self.lock:
            if p in self.pending:
                self.pending.remove(p)
        return p["decision"] or "pass"

    def host_in_front(self, s):
        """Are you looking at that chat right now? Its window must be in front, and in
        VS Code another chat's tab must not be the one showing."""
        hwnd = win32.user32.GetForegroundWindow()
        if not hwnd:
            return False
        title, exe = win32.window_info(hwnd)
        if not win32.is_host_window(title, exe, s, win32.window_pid(hwnd)):
            return False
        if s["entry"] != "claude-vscode":
            return True
        with self.lock:
            sessions = list(self.sessions.values())
        return win32.looking_at(s, title, sessions)

    def decide(self, p, decision):
        p["decision"] = decision
        p["event"].set()
        with self.lock:
            if p in self.pending:
                self.pending.remove(p)
        self.dirty()

    def send_answers(self, p):
        answers = {}
        for i, q in enumerate(p["questions"]):
            picked = p["picks"].get(i) or []
            if not picked:
                return
            answers[q.get("question", "")] = ", ".join(picked)
        self.decide(p, {"answers": answers})

    def pick(self, p, i, label):
        cur = p["picks"].setdefault(i, [])
        if p["questions"][i].get("multiSelect"):
            cur.remove(label) if label in cur else cur.append(label)
        else:
            p["picks"][i] = [label]
        self.dirty()

    # ---- state ------------------------------------------------------------
    def color_for(self, sid, live):
        if sid not in self.colors:
            used = {self.colors[s] for s in live if s in self.colors}
            start = sum(sid.encode()) % len(theme.BOT_COLORS)
            order = theme.BOT_COLORS[start:] + theme.BOT_COLORS[:start]
            self.colors[sid] = next((c for c in order if c not in used), order[0])
        return self.colors[sid]

    def compute(self):
        with self.lock:
            sessions = dict(self.sessions)
            hooks = dict(self.hook)
            pending = list(self.pending)
            handles, notes = dict(self.handles), dict(self.notes)
        rows = []
        for sid, s in sorted(sessions.items(), key=lambda kv: kv[1]["started"]):
            h = hooks.get(sid) or {}
            if h.get("kind") == "ended":
                continue
            tx = s["tx"]
            prev = self.prev_status.get(sid)
            if s["status"] == "busy":
                self.unseen.discard(sid)
            elif prev == "busy" and not self.first:
                self.unseen.add(sid)
            if h.get("kind") == "done" and not h.get("counted"):
                with self.lock:
                    if sid in self.hook:
                        self.hook[sid]["counted"] = True
                if not self.first:
                    self.unseen.add(sid)
            self.prev_status[sid] = s["status"]
            pend = next((p for p in pending if p["sid"] == sid), None)
            hook_fresh = h.get("at", 0) * 1000 >= s["at"] - 2000
            if pend and pend["type"] == "perm":
                state, line = "needs", "needs permission"
            elif pend and pend["type"] == "send":
                state, line = "needs", "a chat wants to send it a message"
            elif sid in notes:
                state, line = "needs", notes[sid]["line"]
            elif pend or tx["question"]:
                state, line = "needs", "asks a question"
            elif s["waiting"] or (h.get("kind") == "needs" and hook_fresh):
                state, line = "needs", "needs you: %s" % (s["waiting"] or "permission")
            elif s["status"] == "busy":
                state, line = "working", tx["current"] or "Thinking…"
            elif sid in self.unseen:
                state, line = "done", "finished · ready for you"
            else:
                state, line = "idle", "idle · %s" % transcripts.ago(s["at"])
            rows.append(dict(s, state=state, line=line, pend=pend, handle=handles.get(sid, ""),
                             note=notes.get(sid),
                             color=self.color_for(sid, sessions)))
        for sid in list(self.prev_status):
            if sid not in sessions:
                self.prev_status.pop(sid, None)
                self.unseen.discard(sid)
                self.colors.pop(sid, None)
        rows.sort(key=lambda r: theme.ORDER[r["state"]])
        return rows
