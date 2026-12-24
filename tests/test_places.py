"""Claude Code chats outside VS Code: which are listed, which window is theirs, how a reply goes."""
import faulthandler
import json
import os
import subprocess
import sys
import tempfile

faulthandler.dump_traceback_later(80, exit=True)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import app, config, transcripts, win32

# ---- the chain of programs a terminal chat runs inside
code = "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); print(p.pid, flush=True); time.sleep(60)"
mid = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
leaf = int(mid.stdout.readline())
chain = win32.host_processes(leaf)
assert chain[:3] == (leaf, mid.pid, os.getpid()), (chain, leaf, mid.pid, os.getpid())
assert len(chain) <= 11 and len(set(chain)) == len(chain)
assert win32.host_processes(99999999) in ((), (99999999,))
print("chain: ok", len(chain), "programs")

term = {"entry": "cli", "base": "My Project", "hosts": chain}
assert win32.is_host_window("Windows PowerShell", "windowsterminal.exe", term, mid.pid)
assert not win32.is_host_window("Windows PowerShell", "windowsterminal.exe", term, 4242)
assert win32.is_host_window("x - My Project - Visual Studio Code", "code.exe", term, mid.pid)        # editor terminal
assert not win32.is_host_window("x - Other - Visual Studio Code", "code.exe", term, mid.pid)        # another window of it
desk = {"entry": "claude-desktop", "base": "b", "hosts": ()}
assert win32.is_host_window("Claude", "claude.exe", desk, 1) and not win32.is_host_window("Claude", "code.exe", desk, 1)
code_s = {"entry": "claude-vscode", "base": "My Project", "hosts": ()}
assert win32.is_host_window("a - My Project - Visual Studio Code", "code.exe", code_s, 1)
assert not win32.is_host_window("My Project", "windowsterminal.exe", code_s, 1)
print("window rules: ok")

# a real window owned by a program in the chain is found; the nearest one wins
import tkinter as tk
root = tk.Tk()
root.title("places test")
root.geometry("200x60+50+50")
root.update()
hwnd = win32.find_window(term)
assert hwnd and win32.window_pid(hwnd) in chain, hwnd
assert win32.find_window({"entry": "cli", "base": "x", "hosts": (99999999,)}) is None
print("find window: ok (owner is program %d in the chain)" % chain.index(win32.window_pid(hwnd)))
mid.kill()
subprocess.run(["taskkill", "/PID", str(leaf), "/F"], capture_output=True)

# ---- which session files are listed
tmp = tempfile.mkdtemp()
real_sessions = config.SESSIONS_DIR
mine = None
for path in os.listdir(real_sessions):
    try:
        d = json.load(open(os.path.join(real_sessions, path), encoding="utf-8"))
    except (OSError, ValueError):
        continue
    if isinstance(d, dict) and d.get("pid") and win32.is_claude_process(d.get("pid"), d.get("procStart")) and transcripts.transcript_path(d.get("sessionId")):
        mine = d
        break
assert mine, "no live session with a transcript to copy from"
config.SESSIONS_DIR = tmp
for n, (entry, extra) in enumerate([("claude-vscode", {}), ("claude-desktop", {}), ("cli", {}),
                                    ("sdk-ts", {}), ("local-agent", {}), ("cli", {"kind": "background"}),
                                    ("cli", {"spare": True}), (None, {})]):
    d = dict(mine, entrypoint=entry, **extra)
    d["sessionId"] = mine["sessionId"]          # same transcript; told apart below by file order
    if entry is None:
        d.pop("entrypoint")
    json.dump(d, open(os.path.join(tmp, "%d.json" % n), "w"))
app.Hub.save_cfg = lambda self: None
hub = app.Hub.__new__(app.Hub)
import threading
hub.lock, hub.hook, hub.sessions, hub.host_cache, hub.handles = threading.Lock(), {}, {}, {}, {}
hub.seen, hub.aliases = {}, {}
seen = []
for n in range(8):
    for f in os.listdir(tmp):
        os.rename(os.path.join(tmp, f), os.path.join(tmp, f + ".off")) if f.endswith(".json") else None
    os.rename(os.path.join(tmp, "%d.json.off" % n), os.path.join(tmp, "%d.json" % n))
    hub.poll_once()
    seen.append([(v["entry"], bool(v["hosts"])) for v in hub.sessions.values()])
assert seen[0] == [("claude-vscode", False)] and seen[1] == [("claude-desktop", False)], seen
assert seen[2] == [("cli", True)], seen[2]
assert seen[3:] == [[], [], [], [], []], seen[3:]
print("listing: ok (VS Code, Claude app and terminal chats; not agents, background or spare ones)")
config.SESSIONS_DIR = real_sessions

# ---- reply outside VS Code: copied, window brought forward, nothing typed or opened
started, front = [], []
os.startfile = lambda uri: started.append(uri)
win32.find_window = lambda s_: 1234
win32.activate = lambda h: front.append(h)


class Stub:
    unseen, drafts, attached = set(), {"s1": "draft"}, {}

    def dirty(self):
        pass

    def paste_into(self, *a):
        raise AssertionError("must not paste outside VS Code")


st = Stub()
st.root = root
app.Hub.open_session(st, {"sid": "s1", "entry": "cli", "base": "b", "hosts": ()}, "  run the tests  ")
root.update()
assert root.clipboard_get() == "run the tests" and front == [1234] and started == [] and "s1" not in st.drafts
app.Hub.open_session(st, {"sid": "s1", "entry": "claude-desktop", "base": "b", "hosts": ()})
assert front == [1234, 1234] and started == [] and root.clipboard_get() == "run the tests"
print("reply outside VS Code: ok")
print("ALL OK")
os._exit(0)
