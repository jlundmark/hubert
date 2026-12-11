"""Claude Code hook -> Hubert. Silent and harmless when the hub is not running."""
import http.client
import json
import sys

PORT = 47821


def post(path, data, timeout):
    # A closed port on Windows takes a second to refuse, and Stop and UserPromptSubmit now
    # wait for this hook, so connecting gets a fifth of a second; Hubert answers at once.
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=0.2)
    try:
        c.connect()
        c.sock.settimeout(timeout)
        c.request("POST", path, json.dumps(data), {"Content-Type": "application/json"})
        return json.loads(c.getresponse().read() or b"{}")
    finally:
        c.close()


def say(out):
    sys.stdout.write(json.dumps(out))
    sys.stdout.flush()


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except Exception:
        return
    try:
        ev = data.get("hook_event_name")
        if ev == "PermissionRequest":
            decision = post("/permission", data, 3550).get("decision")
            if decision in ("allow", "deny"):
                d = {"behavior": decision}
                if decision == "deny":
                    d["message"] = "Denied from Hubert"
                say({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": d}})
        elif ev == "PreToolUse":
            # only installed for AskUserQuestion: lets you answer from the hub
            decision = post("/question", data, 3550).get("decision")
            if isinstance(decision, dict) and decision.get("answers"):
                new_input = dict(data.get("tool_input") or {}, answers=decision["answers"])
                say({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                            "updatedInput": new_input}})
        else:
            out = post("/event", data, 1.5)
            if ev == "Stop" and out.get("block"):
                # a message from another chat arrived while this one worked: carry on with it
                say({"decision": "block", "reason": out["block"]})
            elif ev == "UserPromptSubmit" and out.get("context"):
                # the prompt tags another chat: tell Claude how to message it
                say({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                            "additionalContext": out["context"]}})
    except Exception:
        pass  # hub not running: no output, Claude carries on as normal


if __name__ == "__main__":
    main()
    sys.exit(0)
