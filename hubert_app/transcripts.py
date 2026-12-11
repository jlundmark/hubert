"""Reading a Claude Code transcript: title, last message, activity, tasks, open question."""
import glob
import json
import os
import re
import time

from . import config

# ----------------------------------------------------------- transcripts ---
_tx_cache = {}
_tx_path = {}
HIDDEN_TOOLS = ("TodoWrite", "TaskCreate", "TaskUpdate", "TaskList", "TaskGet")


def transcript_path(sid, hint=None):
    if hint and os.path.exists(hint):
        _tx_path[sid] = hint
    p = _tx_path.get(sid)
    if p and os.path.exists(p):
        return p
    hits = glob.glob(os.path.join(config.PROJECTS_DIR, "*", sid + ".jsonl"))
    if hits:
        _tx_path[sid] = hits[0]
        return hits[0]
    return None


def friendly(name, inp):
    """One short human line for a tool call."""
    inp = inp or {}
    base = lambda k: os.path.basename(str(inp.get(k) or "")) or "file"
    if name in ("Bash", "PowerShell"):
        return "$ " + " ".join(str(inp.get("command") or "").split())[:160]
    if name == "Read":
        return "Read " + base("file_path")
    if name in ("Edit", "MultiEdit", "NotebookEdit"):
        return "Edit " + base("file_path")
    if name == "Write":
        return "Write " + base("file_path")
    if name in ("Grep", "Glob"):
        return "Search " + str(inp.get("pattern") or "")[:80]
    if name in ("Agent", "Task"):
        return "Agent: " + str(inp.get("description") or "")[:80]
    if name == "WebFetch":
        return "Fetch " + str(inp.get("url") or "")[:80]
    if name == "WebSearch":
        return "Web search: " + str(inp.get("query") or "")[:80]
    if name == "AskUserQuestion":
        return "Ask you a question"
    return name.split("__")[-1]


BLOCK = 8_000_000       # bytes of a transcript read at a time
EMPTY_TX = {"title": "", "text": "", "question": None, "activity": [], "tasks": [], "current": ""}


class _Reader:
    """What one transcript has said so far. A transcript only grows, so each look
    reads just the lines added since the last one."""

    def __init__(self):
        self.offset, self.key, self.result = 0, None, EMPTY_TX
        self.title = self.text = ""
        self.named = False      # you named the chat yourself
        self.pending, self.acts, self.tasks = {}, [], []     # tool calls with no result yet
        self.creating, self.counter = {}, 0                  # TaskCreate calls awaiting their id

    def new_prompt(self):
        self.pending.clear()
        if self.tasks and all(t["s"] == "completed" for t in self.tasks):
            del self.tasks[:]

    def feed(self, e):
        """Take in one line of the transcript."""
        # Claude Code writes its own title again after yours, so a name you gave it always wins
        if e.get("type") == "ai-title" and e.get("aiTitle"):
            if not self.named:
                self.title = e["aiTitle"]
            return
        if e.get("type") == "custom-title" and e.get("customTitle"):
            self.title, self.named = e["customTitle"], True
            return
        if e.get("isSidechain"):
            return
        message = e.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if e.get("type") == "user" and isinstance(content, str):
            self.new_prompt()
        if not isinstance(content, list):
            return
        for c in content:
            if not isinstance(c, dict):
                continue
            if e.get("type") == "assistant":
                if c.get("type") == "text" and str(c.get("text") or "").strip():
                    self.text = str(c["text"]).strip()
                elif c.get("type") == "tool_use":
                    self.tool_use(c)
            elif e.get("type") == "user":
                if c.get("type") == "tool_result":
                    self.tool_result(c)
                elif c.get("type") == "text":
                    self.new_prompt()

    def tool_use(self, c):
        name, inp, tid = c.get("name") or "", c.get("input"), c.get("id")
        inp = inp if isinstance(inp, dict) else {}
        tasks = self.tasks
        self.pending[tid] = c
        if name == "TodoWrite":
            tasks[:] = [{"id": "", "c": t.get("content", ""), "s": t.get("status", "pending"),
                         "a": t.get("activeForm", "")} for t in inp.get("todos") or []
                        if isinstance(t, dict)]
        elif name == "TaskCreate":
            self.counter += 1
            t = {"id": str(self.counter), "c": inp.get("subject", ""), "s": "pending",
                 "a": inp.get("activeForm", "")}
            tasks.append(t)
            self.creating[tid] = t
        elif name == "TaskUpdate":
            for t in list(tasks):
                if t["id"] == str(inp.get("taskId")):
                    if inp.get("status") == "deleted":
                        tasks.remove(t)
                    elif inp.get("status"):
                        t["s"] = inp["status"]
                    if inp.get("subject"):
                        t["c"] = inp["subject"]
        if name not in HIDDEN_TOOLS:
            self.acts.append({"id": tid, "t": friendly(name, inp), "done": False})
            del self.acts[:-12]

    def tool_result(self, c):
        tid = c.get("tool_use_id")
        self.pending.pop(tid, None)
        for a in self.acts:
            if a["id"] == tid:
                a["done"] = True
        if tid in self.creating:
            m = re.search(r"#(\d+)", json.dumps(c.get("content"))[:300])
            if m:
                self.creating[tid]["id"] = m.group(1)
                self.counter = max(self.counter, int(m.group(1)))
            del self.creating[tid]

    def snapshot(self):
        """The result as copies, so the window never sees a list change under it."""
        question, current = None, ""
        for c in self.pending.values():
            inp = c.get("input") if isinstance(c.get("input"), dict) else {}
            if c.get("name") == "AskUserQuestion":
                question = inp.get("questions") or question
            elif c.get("name") not in HIDDEN_TOOLS:
                current = friendly(c.get("name") or "", inp)
        return {"text": self.text, "question": question, "title": self.title, "current": current,
                "activity": [dict(a) for a in self.acts[-8:]], "tasks": [dict(t) for t in self.tasks]}


def read_transcript(path):
    """What the session last said, what it is running, its task list, open question."""
    try:
        st = os.stat(path)
    except OSError:
        return EMPTY_TX
    key = (st.st_mtime_ns, st.st_size)
    r = _tx_cache.get(path)
    if r and r.key == key:
        return r.result
    if r is None or st.st_size < r.offset:      # new to us, or the file was rewritten
        r = _tx_cache[path] = _Reader()
    try:
        with open(path, "rb") as f:
            f.seek(r.offset)
            rest = b""
            while True:
                block = f.read(BLOCK)       # big reads: line-by-line ones stall behind busy threads
                if not block:
                    break                   # `rest` is a line still being written: read it next time
                lines = (rest + block).split(b"\n")
                rest = lines.pop()
                for raw in lines:
                    r.offset += len(raw) + 1
                    try:
                        e = json.loads(raw)
                    except ValueError:
                        continue
                    if isinstance(e, dict):
                        r.feed(e)
    except OSError:
        pass
    r.key, r.result = key, r.snapshot()
    return r.result


def workspace_base(cwd):
    """Folder name VS Code shows in its title bar for this session's folder."""
    best = ""
    c = os.path.normcase(os.path.normpath(cwd))
    for p in glob.glob(os.path.join(config.IDE_DIR, "*.lock")):
        try:
            with open(p, encoding="utf-8") as f:
                for w in json.load(f).get("workspaceFolders") or []:
                    wn = os.path.normcase(os.path.normpath(w))
                    if (c == wn or c.startswith(wn + os.sep)) and len(wn) > len(best):
                        best, shown = wn, os.path.normpath(w)
        except (OSError, ValueError):
            pass
    return os.path.basename(shown if best else os.path.normpath(cwd)) or cwd


def tool_summary(name, inp):
    inp = inp or {}
    for k in ("command", "file_path", "path", "url", "pattern", "description"):
        if inp.get(k):
            return "%s: %s" % (name, str(inp[k])[:300])
    return "%s %s" % (name, json.dumps(inp)[:200])


def ago(ms):
    s = max(0, time.time() - ms / 1000.0)
    if s < 60:
        return "now"
    if s < 3600:
        return "%dm" % (s // 60)
    if s < 86400:
        return "%dh" % (s // 3600)
    return "%dd" % (s // 86400)
