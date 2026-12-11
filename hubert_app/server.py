"""The local listener the hooks talk to, and the program's entry point."""
import json
import os
import select
import socket
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import app, config, win32


# ------------------------------------------------------------------ http ---
def make_handler(hub):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def hung_up(self):
            """Has the client closed its end? (It sends nothing more while it waits.)"""
            try:
                if not select.select([self.connection], [], [], 0)[0]:
                    return False
                return not self.connection.recv(1, socket.MSG_PEEK)
            except OSError:
                return True

        def do_POST(self):
            if self.headers.get("Origin"):      # a web page; the hooks never send this
                self.send_error(403)
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                d = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                d = {}
            if not isinstance(d, dict):
                d = {}
            out = {"ok": True}
            if self.path == "/permission":
                out = {"decision": hub.on_hold(d, "perm")}
            elif self.path == "/question":
                out = {"decision": hub.on_hold(d, "ask")}
            elif self.path == "/event":
                out = hub.on_event(d) or out
            elif self.path == "/send":
                out = hub.on_send(d, self.hung_up)       # waits for the other chat's reply
            elif self.path == "/show":
                hub.show_req = True
            body = json.dumps(out).encode()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass

    return H


def main():
    hub = app.Hub()
    try:
        ThreadingHTTPServer.daemon_threads = True
        srv = ThreadingHTTPServer(("127.0.0.1", config.PORT), make_handler(hub))
    except OSError:
        # already running: ask that copy to show itself
        try:
            req = urllib.request.Request("http://127.0.0.1:%d/show" % config.PORT, data=b"{}")
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=1)
        except Exception:
            pass
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    if os.path.exists(config.INSTALLER):   # clear out stand-in files an update left for open chats
        try:
            subprocess.Popen([sys.executable, config.INSTALLER, "--tidy"],
                    creationflags=win32.CREATE_NO_WINDOW)
        except OSError:
            pass
    threading.Thread(target=hub.poll_loop, daemon=True).start()
    hub.build_ui()
    hub.root.after(1500, hub.warm_toast)
    hub.root.mainloop()
