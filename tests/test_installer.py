"""Exercise install.py's pieces against a throwaway home. Never calls install()/uninstall()."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import install as I

home = tempfile.mkdtemp(prefix="hubert-test-")
J = os.path.join
I.DEST = J(home, ".hubert")
I.HOOK = J(I.DEST, I.HOOK_NAME)
I.SETTINGS = J(home, ".claude", "settings.json")
I.LEGACY_DIRS = [J(home, ".agent-hub"), J(home, "AppData", "AgentHub")]
I.LEGACY_LNK = J(home, "Agent Hub.lnk")
os.makedirs(J(home, ".claude"))
os.makedirs(I.DEST)

old = I.LEGACY_DIRS[0]
os.makedirs(J(old, "lib", "edge_tts"))
open(J(old, "config.json"), "w").write('{"tray": true}')
open(J(old, "hub_hook.py"), "w").write("raise SystemExit(7)")
open(J(old, "agent_hub.py"), "w").write("")
open(I.SETTINGS + ".agenthub-backup-20260101-000000", "w").write("{}")

pyw = "C:\\Python311\\pythonw.exe"
legacy = {"hooks": [{"type": "command", "command": pyw, "args": [J(old, "hub_hook.py")]}]}
decoy = {"hooks": [{"type": "command", "command": "python C:\\tools\\github_hook.py"}]}
decoy2 = {"hooks": [{"type": "command", "command": "python", "args": ["D:\\x\\hub_hook.py"]}]}
other = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo hi"}]}
json.dump({"model": "x", "hooks": {"Stop": [legacy, decoy], "PreToolUse": [other, legacy, decoy2],
                                   "Weird": "not a list"}}, open(I.SETTINGS, "w"))

assert I.is_ours(legacy) and not I.is_ours(decoy) and not I.is_ours(decoy2) and not I.is_ours(other)
assert not I.is_ours("junk") and not I.is_ours({"hooks": ["junk", None]})
assert I.has_legacy_hooks()
assert I.edit_settings(True)
s = json.load(open(I.SETTINGS))
assert not I.has_legacy_hooks()
assert decoy in s["hooks"]["Stop"] and decoy2 in s["hooks"]["PreToolUse"] and other in s["hooks"]["PreToolUse"]
assert s["model"] == "x" and s["hooks"]["Weird"] == "not a list"
assert sum(I.is_ours(g) for gs in s["hooks"].values() if isinstance(gs, list) for g in gs) == 8
quick = [h for ev in ("Stop", "UserPromptSubmit") for g in s["hooks"][ev] if I.is_ours(g) for h in g["hooks"]]
assert len(quick) == 2 and all(not h.get("async") and h["timeout"] == 5 for h in quick), quick  # they answer back
assert all(h.get("async") for ev in I.EVENTS for g in s["hooks"][ev] if I.is_ours(g) for h in g["hooks"])
assert "hubert_send.py" in I.FILES
import glob
n = len(glob.glob(I.SETTINGS + ".hubert-backup-*"))
assert I.edit_settings(True) and len(glob.glob(I.SETTINGS + ".hubert-backup-*")) == n   # no change: no backup
keep = open(I.SETTINGS).read()
bad = json.loads(keep); bad["hooks"]["Stop"] = {"oops": 1}
json.dump(bad, open(I.SETTINGS, "w")); raw = open(I.SETTINGS).read()
assert I.edit_settings(True) is False and open(I.SETTINGS).read() == raw   # odd shape: untouched, no crash
assert I.edit_settings(False) is True                                       # removing still works
assert json.load(open(I.SETTINGS))["hooks"]["Stop"] == {"oops": 1}
open(I.SETTINGS, "w").write(keep)
print("hooks: ok")

# open chats come from Claude Code's session list
real_sessions = I.SESSIONS
I.SESSIONS = J(home, ".claude", "sessions")
assert I.chat_starts() is None
os.makedirs(I.SESSIONS)
assert I.chat_starts() == [] and I.oldest_claude() is None
import time as _t
me = os.getpid()
json.dump({"pid": me}, open(J(I.SESSIONS, "%d.json" % me), "w"))            # no start recorded
open(J(I.SESSIONS, "junk.json"), "w").write("{ nope")
json.dump([1], open(J(I.SESSIONS, "99999999.json"), "w"))                    # not a process
json.dump({"pid": -5}, open(J(I.SESSIONS, "x.json"), "w"))
got = I.chat_starts()
assert len(got) == 1 and abs(got[0] - _t.time()) < 600, got
assert abs(I.oldest_claude() - _t.time()) < 600
json.dump({"pid": me, "procStart": "123"}, open(J(I.SESSIONS, "%d.json" % me), "w"))   # id reused
assert I.chat_starts() == [] and I.oldest_claude() is None
real = [json.load(open(p)) for p in glob.glob(J(real_sessions, "*.json"))]
I.SESSIONS = real_sessions
live = I.chat_starts()
assert live and len(live) <= len(real), (live, len(real))    # the real list: this session at least
print("sessions: ok (%d live of %d listed)" % (len(live), len(real)))

# stop_running only stops read-aloud started from the installed copy
I.PORT = 47999
os.makedirs(J(home, "elsewhere"))
for d in (I.DEST, J(home, "elsewhere")):
    open(J(d, "hubert_speak.py"), "w").write("import time; time.sleep(60)")
ours = subprocess.Popen([sys.executable, J(I.DEST, "hubert_speak.py")])
theirs = subprocess.Popen([sys.executable, J(home, "elsewhere", "hubert_speak.py")])
_t.sleep(1.5)
I.stop_running()
_t.sleep(1)
assert ours.poll() is not None and theirs.poll() is None, (ours.poll(), theirs.poll())
theirs.kill()
os.remove(J(I.DEST, "hubert_speak.py"))
# the listener on Hubert's port is only stopped if it is Hubert
listen = "import socket,time; s=socket.socket(); s.bind(('127.0.0.1', 47999)); s.listen(1); time.sleep(60)"
open(J(home, "elsewhere", "other.py"), "w").write(listen)
open(J(home, "elsewhere", "hubert.py"), "w").write(listen)
other = subprocess.Popen([sys.executable, J(home, "elsewhere", "other.py")])
_t.sleep(1.5)
I.stop_running()
assert other.poll() is None, "an unrelated program on the port was stopped"
other.kill(); other.wait()
mine = subprocess.Popen([sys.executable, J(home, "elsewhere", "hubert.py")])
_t.sleep(1.5)
I.stop_running()
_t.sleep(0.5)
assert mine.poll() is not None, "Hubert on the port was not stopped"
print("stop_running: ok")

# "hooks": null is simply no hooks
keep2 = open(I.SETTINGS).read()
json.dump({"model": "x", "hooks": None}, open(I.SETTINGS, "w"))
assert I.has_legacy_hooks() is False and I.edit_settings(False) is True
assert I.edit_settings(True) is True and I.is_ours(json.load(open(I.SETTINGS))["hooks"]["Stop"][0])
open(I.SETTINGS, "w").write(keep2)
print("null hooks: ok")

# migration while Claude is running (it is: this session) leaves a forwarding stand-in
assert I.oldest_claude() not in (None, 0), I.oldest_claude()
I.migrate_legacy()
assert sorted(os.listdir(old)) == ["hub_hook.py", "retired.txt"], os.listdir(old)
assert json.load(open(J(I.DEST, "config.json"))) == {"tray": True}
assert os.path.exists(I.SETTINGS + ".hubert-backup-20260101-000000")
assert not os.path.exists(I.SETTINGS + ".agenthub-backup-20260101-000000")
r = subprocess.run([sys.executable, J(old, "hub_hook.py")], input=b"{}")
assert r.returncode == 0, r.returncode          # new hook missing: quiet success
open(I.HOOK, "w").write("import sys; sys.stdout.write('fwd:' + sys.stdin.read())")
r = subprocess.run([sys.executable, J(old, "hub_hook.py")], input=b"{}", capture_output=True)
assert r.returncode == 0 and r.stdout == b"fwd:{}", r
open(I.HOOK, "w").write("raise ValueError('boom')")
assert subprocess.run([sys.executable, J(old, "hub_hook.py")], input=b"{}").returncode == 0
I.migrate_legacy()   # second run leaves the stand-in alone
assert sorted(os.listdir(old)) == ["hub_hook.py", "retired.txt"]
print("migration + stand-in: ok")

# tidy keeps it while an older Claude process exists, removes it otherwise
I.tidy()
assert os.path.isdir(old)
real = I.oldest_claude
I.oldest_claude = lambda: None
I.tidy()
assert not os.path.isdir(old)
os.makedirs(old); open(J(old, I.RETIRED), "w").write("100")
I.oldest_claude = lambda: 0
I.tidy(); assert os.path.isdir(old)
I.oldest_claude = lambda: 200
I.tidy(); assert not os.path.isdir(old)
print("tidy: ok")

# retire with nothing running removes the folder outright
os.makedirs(old); open(J(old, "x"), "w").write("")
I.oldest_claude = lambda: None
assert I.retire(old, "hub_hook.py", None) is False and not os.path.isdir(old)
I.oldest_claude = real

# voice: stamp check, and a swap that cannot happen keeps the old one
lib = J(I.DEST, "lib")
os.makedirs(J(lib, "edge_tts"))
assert not I.voice_ready(lib)
open(J(lib, "python-version.txt"), "w").write("%d.%d" % sys.version_info[:2])
assert I.voice_ready(lib)
os.makedirs(J(lib + ".new", "edge_tts")); open(J(lib + ".new", "marker"), "w").write("")
held = open(J(lib, "edge_tts", "held.pyd"), "w")
cwd = os.getcwd(); os.chdir(J(lib, "edge_tts"))     # a folder in use cannot be renamed
I.swap_voice(lib, lib + ".new")
os.chdir(cwd); held.close()
assert os.path.isdir(J(lib, "edge_tts")) and not os.path.exists(J(lib, "marker"))
os.makedirs(J(lib + ".new", "edge_tts")); open(J(lib + ".new", "marker"), "w").write("")
I.swap_voice(lib, lib + ".new")
assert os.path.exists(J(lib, "marker")) and not os.path.exists(lib + ".old") and not os.path.exists(lib + ".new")
# a swap cut short earlier (only lib.old left) is repaired, not thrown away
os.rename(lib, lib + ".old")
os.makedirs(J(lib + ".new", "edge_tts")); open(J(lib + ".new", "second"), "w").write("")
I.swap_voice(lib, lib + ".new")
assert os.path.exists(J(lib, "second")) and not os.path.exists(lib + ".old")
os.rename(lib, lib + ".old")
I.swap_voice(lib, lib + ".new")          # nothing new to put in place: the old one comes back
assert os.path.exists(J(lib, "second")) and not os.path.exists(lib + ".old"), os.listdir(I.DEST)
# tidy survives a marker it cannot read
os.makedirs(J(I.LEGACY_DIRS[0], I.RETIRED))      # a folder where the note should be
I.tidy()
shutil.rmtree(I.LEGACY_DIRS[0])
print("voice: ok")

# unreadable settings are never overwritten
open(I.SETTINGS, "w").write("{ not json")
assert I.edit_settings(True) is False and I.has_legacy_hooks() is None
assert open(I.SETTINGS).read() == "{ not json"
os.remove(I.SETTINGS)
assert I.edit_settings(False) is True and not os.path.exists(I.SETTINGS)
assert I.quoted("O'B") == "'O''B'" and I.quoted("a" + chr(0x2019) + "b") == "'a" + chr(0x2019) * 2 + "b'"
print("settings safety: ok")
shutil.rmtree(home, ignore_errors=True)
print("ALL OK")
