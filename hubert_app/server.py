"""The local listener the hooks talk to, and the program's entry point."""
import faulthandler
import json
import os
import select
import socket
import subprocess
import sys
import threading
import traceback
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


def keep_a_record():
    """Make an unexpected end of Hubert leave a trace in hubert.log: uncaught errors on any
    thread, and a native crash (faulthandler). Only under pythonw, which has no console:
    run from a console, errors print there as usual."""
    config.log_line("Hubert started (pid %d, %s)" % (os.getpid(), config.APP_DIR))
    if sys.stderr is not None:
        return None
    try:
        log = open(config.log_path(), "a", encoding="utf-8", buffering=1)   # kept open for faulthandler
    except OSError:
        return None
    faulthandler.enable(file=log)
    sys.stderr = sys.stdout = log
    sys.excepthook = lambda t, v, tb: config.log_error("".join(traceback.format_exception(t, v, tb)))
    threading.excepthook = lambda a: config.log_error(
        "".join(traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
    return log


def main():
    log = keep_a_record()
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
        config.log_line("Hubert was already running; this copy stops")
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
    if log:     # errors in Tk callbacks, which would otherwise print to a missing console
        hub.root.report_callback_exception = lambda *a: config.log_error()
    hub.root.after(1500, hub.warm_toast)
    try:
        hub.root.mainloop()
    finally:
        config.log_line("Hubert stopped: its window closed")
        if log:
            log.close()
