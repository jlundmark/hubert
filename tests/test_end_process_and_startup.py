"""End a process cleanly (exit code 0, children gone) and the Start with Windows switch."""
import os
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from hubert_app import app, config, win32

tmp = tempfile.mkdtemp()

# --- end_process: parent reports exit code 0, and what it started is gone too
child_code = ("import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)']);"
              "print(p.pid, flush=True); time.sleep(120)")
p = subprocess.Popen([sys.executable, "-c", child_code], stdout=subprocess.PIPE, text=True)
grand = int(p.stdout.readline())
assert win32.child_processes(p.pid) == [grand], win32.child_processes(p.pid)
assert win32.end_process(p.pid) is True
assert p.wait(5) == 0, p.returncode
time.sleep(0.5)
assert win32.process_started(grand) is None or not win32.kernel32.GetExitCodeProcess, "grandchild check"
out = subprocess.run(["tasklist", "/FI", "PID eq %d" % grand], capture_output=True, text=True).stdout
assert str(grand) not in out, out
assert win32.end_process(p.pid) is False            # already gone
assert win32.child_processes(99999999) == []
print("end_process: ok (exit code 0, child stopped)")

# --- startup switch
config.STARTUP_LNK = os.path.join(tmp, "It's Hubert.lnk")


class Stub:
    cfg = {}
    saved = 0

    def save_cfg(self):
        Stub.saved += 1


s = Stub()
app.Hub.set_startup(s, True)
for _ in range(100):
    if os.path.exists(config.STARTUP_LNK):
        break
    time.sleep(0.1)
assert os.path.exists(config.STARTUP_LNK) and s.cfg["startup"] is True
read = subprocess.run(["powershell", "-NoProfile", "-Command",
                       "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');"
                       "$s.TargetPath; $s.Arguments; $s.WorkingDirectory"
                       % config.STARTUP_LNK.replace("'", "''")], capture_output=True, text=True).stdout.split("\n")
read = [x.strip() for x in read if x.strip()]
assert read[0].lower().endswith("pythonw.exe"), read
assert read[1] == '"%s"' % os.path.abspath(config.LAUNCHER), read
assert read[2] == os.path.dirname(os.path.abspath(config.LAUNCHER)), read
app.Hub.set_startup(s, False)
assert not os.path.exists(config.STARTUP_LNK) and s.cfg["startup"] is False
app.Hub.set_startup(s, False)                     # twice is harmless
assert Stub.saved == 3
print("startup switch: ok", read)

# --- the installer keeps the choice
import install as I
I.DEST = tmp
assert I.wants_startup() is True                # no config yet
for text, want in (('{"startup": false}', False), ('{"startup": true}', True), ('{}', True),
                   ('[1]', True), ('{ nope', True)):
    open(os.path.join(tmp, "config.json"), "w").write(text)
    assert I.wants_startup() is want, text
print("installer choice: ok")
print("ALL OK")
