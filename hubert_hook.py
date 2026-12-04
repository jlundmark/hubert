"""Claude Code hook -> Hubert. Silent and harmless when the hub is not running."""
import json
import sys
import urllib.request

PORT = 47821


def post(path, data, timeout):
    req = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (PORT, path), data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except Exception:
        return
    try:
        if data.get("hook_event_name") == "PermissionRequest":
            decision = post("/permission", data, 3550).get("decision")
            if decision in ("allow", "deny"):
                d = {"behavior": decision}
                if decision == "deny":
                    d["message"] = "Denied from Hubert"
                sys.stdout.write(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PermissionRequest", "decision": d}}))
                sys.stdout.flush()
        elif data.get("hook_event_name") == "PreToolUse":
            # only installed for AskUserQuestion: lets you answer from the hub
            decision = post("/question", data, 3550).get("decision")
            if isinstance(decision, dict) and decision.get("answers"):
                new_input = dict(data.get("tool_input") or {}, answers=decision["answers"])
                sys.stdout.write(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse", "permissionDecision": "allow",
                    "updatedInput": new_input}}))
                sys.stdout.flush()
        else:
            post("/event", data, 1.5)
    except Exception:
        pass  # hub not running: no output, Claude carries on as normal


if __name__ == "__main__":
    main()
    sys.exit(0)
