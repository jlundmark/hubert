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


EMPTY_TX = {"title": "", "text": "", "question": None, "activity": [], "tasks": [], "current": ""}


def read_transcript(path):
    """What the session last said, what it is running, its task list, open question."""
    try:
        st = os.stat(path)
    except OSError:
        return EMPTY_TX
    key = (st.st_mtime_ns, st.st_size)
    hit = _tx_cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    last_text, pending, acts, tasks = "", {}, [], []
    title = ""
    creating, counter = {}, 0
    limit = 3_000_000

    def new_prompt():
        pending.clear()
        if tasks and all(t["s"] == "completed" for t in tasks):
            del tasks[:]

    try:
        with open(path, "rb") as f:
            f.seek(max(0, st.st_size - limit))
            lines = f.read().split(b"\n")
        if st.st_size > limit:
            lines = lines[1:]
        for raw in lines:
            if not raw.strip():
                continue
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            if e.get("type") == "ai-title" and e.get("aiTitle"):
                title = e["aiTitle"]
                continue
            if e.get("type") == "custom-title" and e.get("customTitle"):
                title = e["customTitle"]
                continue
            if e.get("isSidechain"):
                continue
            content = (e.get("message") or {}).get("content")
            if e.get("type") == "assistant" and isinstance(content, list):
                for c in content:
                    if c.get("type") == "text" and c.get("text", "").strip():
                        last_text = c["text"].strip()
                    elif c.get("type") == "tool_use":
                        name, inp, tid = c.get("name") or "", c.get("input") or {}, c.get("id")
                        pending[tid] = c
                        if name == "TodoWrite":
                            tasks[:] = [{"id": "", "c": t.get("content", ""), "s": t.get("status", "pending"),
                                         "a": t.get("activeForm", "")} for t in inp.get("todos") or []]
                        elif name == "TaskCreate":
                            counter += 1
                            t = {"id": str(counter), "c": inp.get("subject", ""), "s": "pending",
                                 "a": inp.get("activeForm", "")}
                            tasks.append(t)
                            creating[tid] = t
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
                            acts.append({"id": tid, "t": friendly(name, inp), "done": False})
                            del acts[:-12]
            elif e.get("type") == "user":
                if isinstance(content, str):
                    new_prompt()
                elif isinstance(content, list):
                    for c in content:
                        if c.get("type") == "tool_result":
                            tid = c.get("tool_use_id")
                            pending.pop(tid, None)
                            for a in acts:
                                if a["id"] == tid:
                                    a["done"] = True
                            if tid in creating:
                                m = re.search(r"#(\d+)", json.dumps(c.get("content"))[:300])
                                if m:
                                    creating[tid]["id"] = m.group(1)
                                    counter = max(counter, int(m.group(1)))
                                del creating[tid]
                        elif c.get("type") == "text":
                            new_prompt()
    except OSError:
        pass
    question, current = None, ""
    for c in pending.values():
        if c.get("name") == "AskUserQuestion":
            qs = (c.get("input") or {}).get("questions") or []
            if qs:
                question = qs
        elif c.get("name") not in HIDDEN_TOOLS:
            current = friendly(c.get("name") or "", c.get("input"))
    res = {"text": last_text, "question": question, "activity": acts[-8:], "tasks": tasks,
           "current": current, "title": title}
    _tx_cache[path] = (key, res)
    return res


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
