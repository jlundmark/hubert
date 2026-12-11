"""The transcript reader against small made-up transcripts. Opens no windows."""
import json
import os
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import transcripts

path = os.path.join(tempfile.mkdtemp(prefix="hubert-test-"), "chat.jsonl")


def add(*entries, raw=""):
    with open(path, "ab") as f:
        for e in entries:
            f.write(json.dumps(e).encode() + b"\n")
        f.write(raw.encode())
    return transcripts.read_transcript(path)


def said(*content):
    return {"type": "assistant", "message": {"content": list(content)}}


def use(tid, name, **inp):
    return {"type": "tool_use", "id": tid, "name": name, "input": inp}


def result(tid, content="ok"):
    return {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": tid, "content": content}]}}


assert transcripts.read_transcript(path + ".missing") == transcripts.EMPTY_TX

# a title, a message, a task list and a command that is still running
tx = add({"type": "ai-title", "aiTitle": "Fix the date picker"},
         {"type": "user", "message": {"content": "please fix it"}},
         said({"type": "text", "text": " On it. "}, use("t1", "TaskCreate", subject="Find the bug"),
              use("t2", "TaskCreate", subject="Write a test", activeForm="Writing a test")),
         result("t1", "Task #1 created"), result("t2", "Task #2 created"),
         said(use("t3", "TaskUpdate", taskId="1", status="completed"),
              use("t4", "Bash", command="npm   test")))
assert tx["title"] == "Fix the date picker" and tx["text"] == "On it."
assert [(t["id"], t["c"], t["s"]) for t in tx["tasks"]] == [
    ("1", "Find the bug", "completed"), ("2", "Write a test", "pending")], tx["tasks"]
assert tx["current"] == "$ npm test" and tx["question"] is None
assert [(a["t"], a["done"]) for a in tx["activity"]] == [("$ npm test", False)], tx["activity"]
print("title, message, tasks, running command: ok")

# a name you gave the chat wins, even when Claude Code writes its own title again afterwards
named = path + ".named"
with open(named, "w", encoding="utf-8") as f:
    for e in ({"type": "custom-title", "customTitle": "compatible TVs"},
              {"type": "ai-title", "aiTitle": "Claude in Chrome compatible TVs"}):
        f.write(json.dumps(e) + "\n")
assert transcripts.read_transcript(named)["title"] == "compatible TVs"
with open(named, "a", encoding="utf-8") as f:
    f.write(json.dumps({"type": "custom-title", "customTitle": "TV list"}) + "\n")
assert transcripts.read_transcript(named)["title"] == "TV list"   # renamed again: the newest name
os.remove(named)
print("your name beats the generated title: ok")

# only the new lines are read, and what was read before is kept
before = transcripts._tx_cache[path].offset
assert before == os.path.getsize(path)
tx2 = add(result("t4"), result("t3"), said(use("q1", "AskUserQuestion", questions=[{"question": "Which one?"}])))
assert tx2["title"] == "Fix the date picker" and len(tx2["tasks"]) == 2
assert tx2["current"] == "" and tx2["question"] == [{"question": "Which one?"}]
assert tx2["activity"][0]["done"] is True
assert tx["question"] is None and tx["activity"][0]["done"] is False      # an earlier result is not changed
print("reads only what was added: ok")

# lines that are not what the reader expects are skipped, not fatal
tx3 = add(raw='[1, 2]\n"text"\n{not json}\n\n')
tx3 = add({"type": "assistant", "message": {"content": ["plain", None, {"type": "text", "text": "Still here"}]}},
          {"type": "assistant", "message": "odd"}, {"type": "user"},
          said(use("t5", "TodoWrite", todos=["junk", {"content": "One", "status": "in_progress"}]),
               {"type": "tool_use", "id": "t6", "name": "Read", "input": "odd"}))
assert tx3["text"] == "Still here" and [t["c"] for t in tx3["tasks"]] == ["One"], tx3
print("odd lines are skipped: ok")

# a line that is still being written waits for its end
size = os.path.getsize(path)
half = json.dumps(said({"type": "text", "text": "Finished"}))
assert add(raw=half[:20])["text"] == "Still here" and transcripts._tx_cache[path].offset == size
assert add(raw=half[20:] + "\n")["text"] == "Finished"
print("half-written line: ok")

# a new prompt clears a finished task list and the open question
add(said(use("t7", "TodoWrite", todos=[{"content": "One", "status": "completed"}])), result("t7"))
tx4 = add({"type": "user", "message": {"content": [{"type": "text", "text": "thanks, next"}]}})
assert tx4["tasks"] == [] and tx4["question"] is None
print("new prompt: ok")

# a transcript that was rewritten shorter is read again from the start
with open(path, "wb") as f:
    f.write(json.dumps(said({"type": "text", "text": "Fresh"})).encode() + b"\n")
tx5 = transcripts.read_transcript(path)
assert tx5["text"] == "Fresh" and tx5["title"] == ""
print("rewritten file: ok")

# a long transcript keeps the title and tasks from its start
path = path.replace("chat.jsonl", "long.jsonl")
with open(path, "wb") as f:
    f.write(json.dumps({"type": "custom-title", "customTitle": "Long one"}).encode() + b"\n")
    f.write(json.dumps(said(use("a1", "TaskCreate", subject="Early task"))).encode() + b"\n")
    filler = json.dumps(said({"type": "text", "text": "x" * 4000})).encode() + b"\n"
    for _ in range(900):                    # about 3.6 MB
        f.write(filler)
tx6 = transcripts.read_transcript(path)
assert tx6["title"] == "Long one" and [t["c"] for t in tx6["tasks"]] == ["Early task"]
print("long transcript: ok")

print("ALL OK")
