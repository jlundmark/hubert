"""Send a message to another Claude Code chat through Hubert and print its reply.

  python hubert_send.py --from <your session id> --to <handle or chat name> [--timeout 480] ["message"]

Without a message argument the message is read from stdin. Waits for the other chat's
reply (8 minutes by default, under the Bash tool's 10) and prints it. Prints an error and
exits 1 if the chat is unknown or closed, the message is refused or not allowed, the wait
times out, or Hubert is not running. Standard library only, like the hook.
"""
import argparse
import http.client
import json
import socket
import sys

PORT = 47821


def fail(text):
    sys.stdout.write("Hubert: %s\n" % text)
    return 1


def main(argv=None):
    p = argparse.ArgumentParser(description="Message another Claude Code chat through Hubert.")
    p.add_argument("--from", dest="frm", required=True, help="your own session id")
    p.add_argument("--to", required=True, help="the chat's @handle or name, as Hubert shows it")
    p.add_argument("--timeout", type=float, default=480, help="seconds to wait for the reply")
    p.add_argument("--no-reply", action="store_true",
                   help="one-way: return once it is delivered, and do not wait for an answer")
    p.add_argument("message", nargs="?")
    a = p.parse_args(argv)
    text = a.message if a.message is not None else sys.stdin.buffer.read().decode("utf-8", "replace")
    if not text.strip():
        return fail("nothing to send.")
    body = json.dumps({"from": a.frm, "to": a.to, "text": text, "timeout": a.timeout,
                       "oneway": a.no_reply})
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=0.5)   # a closed port refuses slowly
    try:
        try:
            c.connect()
        except OSError:
            return fail("Hubert is not running, so the message was not sent.")
        c.sock.settimeout(a.timeout + 15)
        try:
            c.request("POST", "/send", body.encode("utf-8"), {"Content-Type": "application/json"})
            out = json.loads(c.getresponse().read() or b"{}")
        except socket.timeout:
            return fail("no answer from Hubert in time.")
        except (OSError, http.client.HTTPException, ValueError):
            return fail("Hubert stopped before the reply arrived.")
    finally:
        c.close()
    if out.get("error") or "reply" not in out:
        return fail(out.get("error") or "unexpected answer from Hubert.")
    sys.stdout.buffer.write(out["reply"].encode("utf-8") + b"\n")
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
