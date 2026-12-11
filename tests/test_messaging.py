"""Messages between chats: handles, tags, /send end to end through hubert_send.py and the hook."""
import faulthandler
import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import ThreadingHTTPServer

faulthandler.dump_traceback_later(150, exit=True)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import app, mail, server

# ---- handles
mk = mail.make_handle
assert mk("Fix the invoice export bug", set()) == "fix-the-invoice"
assert mk("Fix the invoice!", {"fix-the-invoice"}) == "fix-the-invoice-2"
assert mk("Fix the invoice", {"fix-the-invoice", "fix-the-invoice-2"}) == "fix-the-invoice-3"
assert mk("", set()) == "chat" and mk("!!!", set()) == "chat"
assert mk("Überprüfe Größe", set()) == "berpr-fe-gr"          # ASCII only: safe in a shell command
assert len(mk("supercalifragilisticexpialidocious word", set())) <= 24
assert mk("Repository purpose overview", set()) == "repository-purpose"   # whole words only
print("handles: ok")

# ---- a hub with three chats, no window
import tempfile
from hubert_app import config
config.CONFIG_DIR = tempfile.mkdtemp(prefix="hubert-config-")     # not your real ~/.hubert
hub = app.Hub()
hub.root = None
pasted = []
hub.paste_mail = lambda r, text: pasted.append((r["sid"], text))
tx = {"title": "", "text": "", "question": None, "activity": [], "tasks": [], "current": ""}
chat = lambda sid, name, started, status="busy", entry="claude-vscode", titled=True: dict(
    sid=sid, name=name, base="proj", entry=entry, status=status, started=started, titled=titled, tx=tx, at=0, waiting=None)
found = {"A": chat("A", "Plan the release", 1), "B": chat("B", "Fix the invoice export bug", 2),
         "C": chat("C", "Fix the invoice export bug", 3, entry="cli"),
         "D": chat("D", "proj", 4, titled=False)}
with hub.lock:
    hub.sessions = found
    hub.assign_handles(found)
    assert hub.handles == {"A": "plan-the-release", "B": "fix-the-invoice", "C": "fix-the-invoice-2"}
    found["B"]["name"] = "Invoice export"                     # you renamed it: the handle follows
    hub.assign_handles(found)
    assert hub.handles["B"] == "invoice-export" and hub.tagged("@invoice export hi", "A") == ["B"]
    assert hub.handles["C"] == "fix-the-invoice"               # freed up, so the clash suffix goes
    assert hub.tagged("@fix-the-invoice-2 hi", "A") == ["C"]   # an old handle still reaches its chat
    assert hub.tagged("@fix-the-invoice hi", "A") == ["C"]     # a current handle beats an old alias
    found["B"]["name"] = "Fix the invoice export bug"
    hub.assign_handles(found)
    assert hub.handles["B"] == "fix-the-invoice" and hub.handles["C"] == "fix-the-invoice-2"
    assert hub.tagged("ask @fix-the-invoice about it", "A") == ["B"]
    assert hub.tagged("ask @Fix the invoice export bug, then @fix-the-invoice-2", "A") == ["B", "C"]
    assert hub.tagged("@plan-the-release hi", "A") == []        # not yourself
    assert hub.tagged("mail me at me@fix-the-invoice.com or @nobody", "A") == []
    assert hub.tagged("@fix-the-invoice-x", "A") == []          # not a prefix of another word
print("tags: ok")

srv = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(hub))
srv.daemon_threads = True
PORT = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()


def ticker():
    while True:
        hub.mail_tick()
        time.sleep(0.1)


threading.Thread(target=ticker, daemon=True).start()


def send(frm, to, text, timeout=20, port=None, extra=()):
    """hubert_send.py in its own process, as an agent's Bash tool runs it. Returns a Popen."""
    code = ("import sys; sys.path.insert(0, %r); import hubert_send as h; h.PORT = %d; "
            "sys.exit(h.main(sys.argv[1:]))" % (REPO, port or PORT))
    return subprocess.Popen([sys.executable, "-c", code, "--from", frm, "--to", to, "--timeout", str(timeout),
                             *extra],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def start(frm, to, text, **kw):
    p = send(frm, to, text, **kw)
    p.stdin.write(text.encode("utf-8"))
    p.stdin.close()
    return p


def result(p):
    out = p.stdout.read().decode("utf-8")
    return p.wait(), out


def hook(event, port=None, **d):
    """hubert_hook.py fed one event on stdin. Returns what it printed."""
    code = ("import sys; sys.path.insert(0, %r); import hubert_hook as h; h.PORT = %d; h.main()"
            % (REPO, port or PORT))
    d.update(hook_event_name=event)
    r = subprocess.run([sys.executable, "-c", code], input=json.dumps(d).encode(), capture_output=True)
    assert r.returncode == 0, r
    return json.loads(r.stdout) if r.stdout else None


def wait_for(cond, what, limit=10):
    end = time.time() + limit
    while time.time() < end:
        with hub.lock:
            if cond():
                return
        time.sleep(0.05)
    raise AssertionError("never: " + what)


def card():
    return next(p for p in hub.pending if p["type"] == "send")


# ---- B busy: approval, queued, handed out on B's Stop, reply returned
p = start("A", "fix-the-invoice", "Which test fails? ✓")
wait_for(lambda: any(x["type"] == "send" for x in hub.pending), "approval card")
c = card()
assert c["sid"] == "B" and "@plan-the-release" in c["summary"] and "Which test fails? ✓" in c["summary"]
hub.decide(c, "allow")
wait_for(lambda: hub.mail and hub.mail[0]["state"] == "queued", "queued")
out = hook("Stop", session_id="B", stop_hook_active=False, last_assistant_message="my own work")
assert out["decision"] == "block", out
assert "not from the user" in out["reason"] and "Which test fails? ✓" in out["reason"] and "hop 1/3" in out["reason"]
assert hub.hook["B"]["kind"] == "working"                       # it carries on: not finished
assert hook("Stop", session_id="B", stop_hook_active=True, last_assistant_message="test_späť fails ✓") is None
code, text = result(p)
assert code == 0 and text.strip() == "test_späť fails ✓", (code, text)
assert ("A", "B") in hub.allowed and not hub.mail and not hub.pending
print("busy delivery and reply: ok")

# ---- allowed is remembered; one message per pair at a time; a Stop that ignored the block
p = start("A", "@Fix the invoice export bug", "second")
wait_for(lambda: hub.mail and hub.mail[0]["state"] == "queued", "queued without asking")
assert not hub.pending
code, text = result(start("A", "fix-the-invoice", "third"))
assert code == 1 and "still waiting" in text, text
assert hook("Stop", session_id="B", last_assistant_message="x")["decision"] == "block"
hook("Stop", session_id="B", stop_hook_active=False, last_assistant_message="unrelated")
code, text = result(p)
assert code == 1 and "reload" in text, text                      # never passed off as the reply
print("remembered, one in flight, old hooks: ok")

# ---- one-way: the sender is released on delivery; the chat's answer goes nowhere
p = start("A", "fix-the-invoice", "FYI: tests are green", extra=("--no-reply",))
wait_for(lambda: hub.mail and hub.mail[0]["state"] == "queued", "one-way queued")
out = hook("Stop", session_id="B", last_assistant_message="mine")
assert "one-way" in out["reason"] and "sent back" in out["reason"] and "FYI" in out["reason"], out
code, text = result(p)
assert code == 0 and text.startswith("Delivered to @fix-the-invoice"), (code, text)
assert hub.mail and hub.mail[0]["state"] == "delivered"          # still counted until its turn ends
hook("Stop", session_id="B", stop_hook_active=True, last_assistant_message="noted")
assert not hub.mail
m_id = out["reason"].split("id ")[1][:10]
assert m_id not in hub.failed                                     # delivered: never stale
# while on a one-way message, the chat may message its sender back: that one is not waiting
p = start("A", "fix-the-invoice", "FYI again", extra=("--no-reply",))
wait_for(lambda: hub.mail and hub.mail[0]["state"] == "queued", "one-way queued")
hook("Stop", session_id="B", last_assistant_message="mine")
assert result(p)[0] == 0
p = start("B", "plan-the-release", "thanks, one question back")
wait_for(lambda: any(m["frm"] == "B" for m in hub.mail), "B's message to A taken")
with hub.lock:
    back = next(m for m in hub.mail if m["frm"] == "B")
    hub._finish(back, reply="answer")
assert result(p) == (0, "answer\n")
hook("Stop", session_id="B", stop_hook_active=True, last_assistant_message="done")
assert not hub.mail
print("one-way: ok")

# ---- interrupted by another prompt
p = start("A", "fix-the-invoice", "fourth")
wait_for(lambda: hub.mail and hub.mail[0]["state"] == "queued", "queued")
hook("Stop", session_id="B", last_assistant_message="x")
hook("UserPromptSubmit", session_id="B", prompt="something else from the user")
code, text = result(p)
assert code == 1 and "Interrupted" in text, text
print("interrupted: ok")

# ---- deny, unknown, self, timeout
p = start("B", "plan-the-release", "hello")
wait_for(lambda: any(x["type"] == "send" for x in hub.pending), "approval card")
hub.decide(card(), "deny")
code, text = result(p)
assert code == 1 and "did not allow" in text, text
assert ("B", "A") not in hub.allowed
# the sender is interrupted while the card is up: card and message go, nothing is delivered later
hub.show_req = False
p = start("B", "plan-the-release", "never mind")
wait_for(lambda: any(x["type"] == "send" for x in hub.pending), "approval card")
assert hub.show_req                                               # Hubert comes forward for it
p.kill()
p.wait()
wait_for(lambda: not hub.pending and not hub.mail, "card dropped once the sender hung up", 5)
code, text = result(start("A", "nobody", "hi"))
assert code == 1 and "No open chat" in text, text
code, text = result(start("A", "plan-the-release", "hi"))
assert code == 1 and "this chat" in text, text
code, text = result(start("Z", "fix-the-invoice", "hi"))
assert code == 1 and "not one Hubert lists" in text, text
started = time.time()
code, text = result(start("A", "fix-the-invoice", "slow", timeout=1.5))
assert code == 1 and "Timed out" in text and time.time() - started < 10, text
assert not hub.mail
print("deny, unknown, self, timeout: ok")

# ---- cycles, hops and the exchange cap
with hub.lock:
    hub.mail.append({"id": "m-x", "frm": "A", "to": "B", "chain": ["A"], "state": "delivered", "via": "stop",
                     "text": "", "t": time.time(), "card": None, "event": threading.Event()})
    found["B"]["status"] = "busy"
    hub.allowed.add(("B", "C"))
code, text = result(start("B", "plan-the-release", "back at you"))
assert code == 1 and "waiting on this chat" in text, text
with hub.lock:
    hub.mail[0]["state"] = "queued"                              # still queued: waiting all the same
    hub.allowed.add(("B", "A"))
code, text = result(start("B", "plan-the-release", "back at you"))
assert code == 1 and "waiting on this chat" in text, text
with hub.lock:
    hub.mail[0].update(chain=["X", "Y", "A"], state="delivered")
code, text = result(start("B", "fix-the-invoice-2", "a fourth hop"))
assert code == 1 and "more than 3" in text, text
with hub.lock:
    hub.mail.clear()
    hub.exchanges[("A", "B")] = mail.MAX_EXCHANGES
code, text = result(start("A", "fix-the-invoice", "eleventh"))
assert code == 1 and "Ask the user" in text, text
assert hook("UserPromptSubmit", session_id="A", prompt="carry on") is None     # you typed: a new count
assert ("A", "B") not in hub.exchanges
print("cycles, hops, cap: ok")

# ---- idle chats: VS Code gets it pasted, elsewhere it waits for you
with hub.lock:
    found["B"]["status"] = "idle"
    found["C"]["status"] = "idle"
p = start("A", "fix-the-invoice", "while you were idle")
wait_for(lambda: pasted, "paste")
sid, wrapped = pasted[0]
assert sid == "B" and "while you were idle" in wrapped
mid = hub.mail[0]["id"]
assert hook("UserPromptSubmit", session_id="B", prompt=wrapped) is None     # @sender in it is no tag
assert hub.mail[0]["state"] == "delivered" and ("A", "B") in hub.exchanges   # not mistaken for you
hook("Stop", session_id="B", last_assistant_message="done it")
assert result(p) == (0, "done it\n")
hub.allowed.add(("A", "C"))
# idle in the Claude app or a terminal: the sender keeps waiting while Hubert shows you the message
p = start("A", "fix-the-invoice-2", "wake up")
wait_for(lambda: "C" in hub.notes, "note")
note = hub.notes["C"]
assert "message waiting" in note["line"] and "wake up" in note["text"] and p.poll() is None
assert any(r["sid"] == "C" and r["state"] == "needs" for r in hub.compute())
time.sleep(0.5)
assert not pasted[1:] and hub.mail[0]["state"] == "queued"      # never pasted by Hubert
hook("UserPromptSubmit", session_id="C", prompt=note["text"])   # you pasted it in the Claude app
assert "C" not in hub.notes
hook("Stop", session_id="C", last_assistant_message="awake now")
assert result(p) == (0, "awake now\n")
# or you give that chat something else to do: the message goes in when it would stop
p = start("A", "fix-the-invoice-2", "and again")
wait_for(lambda: "C" in hub.notes, "note")
hook("UserPromptSubmit", session_id="C", prompt="something of my own")
assert "C" not in hub.notes and hub.mail[0]["state"] == "queued"
assert "and again" in hook("Stop", session_id="C", last_assistant_message="mine")["reason"]
hook("Stop", session_id="C", stop_hook_active=True, last_assistant_message="got it")
assert result(p) == (0, "got it\n")
# nobody passes it on: the sender is told why when its wait runs out
p = start("A", "fix-the-invoice-2", "anyone?", timeout=3)
wait_for(lambda: hub.mail, "queued")
stale = hub.mail[0]["id"]
code, text = result(p)
assert code == 1 and "was idle" in text and "C" not in hub.notes, text
# it was left in the chat and goes in later with something else: that chat is told to ignore it
out = hook("UserPromptSubmit", session_id="C", prompt="[Message ... (hop 1/3, id %s). ...]\n\nanyone?" % stale)
assert stale in out["hookSpecificOutput"]["additionalContext"], out
assert stale in mail.load_failed()          # and a restarted Hubert still knows it
print("idle delivery: ok")

# ---- an idle chat in the Claude app: pasted too, once the app has opened that exact chat
import tempfile
from hubert_app import actions, config
rec = tempfile.mkdtemp(prefix="hubert-records-")
config.DESKTOP_RECORDS = [rec]
os.makedirs(os.path.join(rec, "a", "b"))
for local, cli, focused in (("local_1", "E", 100), ("local_2", "other", 200)):
    with open(os.path.join(rec, "a", "b", local + ".json"), "w", encoding="utf-8") as f:
        json.dump({"sessionId": local, "cliSessionId": cli, "lastFocusedAt": focused}, f)
assert actions.desktop_records() == {"E": ("local_1", 100), "other": ("local_2", 200)}
assert not actions.desktop_showing("E")                          # another chat is on screen
with open(os.path.join(rec, "a", "b", "local_1.json"), "w", encoding="utf-8") as f:
    json.dump({"sessionId": "local_1", "cliSessionId": "E", "lastFocusedAt": 300}, f)
assert actions.desktop_showing("E") and not actions.desktop_showing("E", since=400)
assert not actions.desktop_showing("nobody")
with hub.lock:
    found["E"] = chat("E", "App helper", 5, status="idle", entry="claude-desktop")
    hub.assign_handles(found)
hub.allowed.add(("A", "E"))
pasted.clear()
p = start("A", "app-helper", "hello app")
wait_for(lambda: pasted, "paste into the Claude app")
assert pasted[0][0] == "E" and "E" not in hub.notes
with hub.lock:
    hub._finish(hub.mail[0], error="done with it")
    del found["E"]
result(p)
print("Claude app: ok")

# ---- a chat at a permission prompt is not idle: nothing is pasted over the prompt
with hub.lock:
    found["B"]["waiting"] = "permission"
pasted.clear()
p = start("A", "fix-the-invoice", "not now")
time.sleep(2.5)
assert not pasted and hub.mail[0]["state"] == "queued"
with hub.lock:
    found["B"]["waiting"] = None
wait_for(lambda: pasted, "paste once the prompt is answered")
assert "@fix-the-invoice-2" not in pasted[0][1]
with hub.lock:
    hub._finish(hub.mail[0], error="done with it")
result(p)

# ---- a message that tags a third chat tells the receiver how to reach it
pasted.clear()
hub.allowed.add(("A", "B"))
p = start("A", "fix-the-invoice", "ask @fix-the-invoice-2 too")
wait_for(lambda: pasted, "paste")
assert "--from B --to fix-the-invoice-2" in pasted[0][1], pasted[0][1]
with hub.lock:
    hub._finish(hub.mail[0], error="done with it")
result(p)
print("permission prompt, tags in a message: ok")

# ---- the prompt that tags a chat gets told how to message it
out = hook("UserPromptSubmit", session_id="A", prompt="ask @fix-the-invoice why it broke")
ctx = out["hookSpecificOutput"]["additionalContext"]
assert out["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
assert "--from A --to fix-the-invoice <<'EOF'" in ctx and "hubert_send.py" in ctx and "600000" in ctx, ctx
assert "\\" not in ctx                                            # forward slashes: safe in Git Bash
assert hook("UserPromptSubmit", session_id="A", prompt="write to me@fix-the-invoice.com") is None
assert hook("UserPromptSubmit", session_id="A", prompt="ask @nobody") is None
print("prompt context: ok")

# ---- Hubert not running: nothing printed, nothing waits
s = socket.socket()
s.bind(("127.0.0.1", 0))
closed = s.getsockname()[1]
s.close()
started = time.time()
assert hook("Stop", port=closed, session_id="B") is None
assert hook("UserPromptSubmit", port=closed, session_id="A", prompt="@fix-the-invoice hi") is None
code, text = result(start("A", "fix-the-invoice", "hi", port=closed))
assert code == 1 and "not running" in text, text
assert time.time() - started < 4, time.time() - started          # three Python starts, no waiting
print("not running: ok")

print("ALL OK")
