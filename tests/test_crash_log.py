"""hubert.log records why Hubert ended when it runs without a console (pythonw): an error
nobody caught, on the main thread or another, and a native crash."""
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(ending):
    home = tempfile.mkdtemp(prefix="hubert-log-")
    code = ("import sys; sys.path.insert(0, %r); sys.stderr = None\n"
            "from hubert_app import config, server; config.CONFIG_DIR = %r\n"
            "server.keep_a_record()\n%s" % (REPO, home, ending))
    subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60)
    with open(os.path.join(home, "hubert.log"), encoding="utf-8") as f:
        return f.read()


log = run("raise ValueError('boom on the main thread')")
assert "Hubert started" in log and "ValueError: boom on the main thread" in log, log
log = run("import threading; t = threading.Thread(target=lambda: 1 / 0); t.start(); t.join()")
assert "ZeroDivisionError" in log, log
log = run("import faulthandler; faulthandler._sigsegv()")
assert "Fatal Python error" in log, log
print("ALL OK")
