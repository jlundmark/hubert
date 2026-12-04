"""Run Hubert's checks.   python tests/run.py [name ...]

Each check is a plain script that prints "ALL OK" when it passes. They run one at a
time, each in its own process, because several of them drive real windows.

These are integration checks for a Windows desktop, not unit tests for CI:
  * they open real (small) windows and send real keystrokes and clicks to them;
  * some need at least one Claude Code chat open on this PC;
  * test_reader_pause needs the read-aloud voice installed (run the installer once)
    and an internet connection.
Leave the mouse and keyboard alone while they run.
"""
import glob
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIMIT = 180     # seconds per check


def run(path):
    started = time.time()
    try:
        done = subprocess.run([sys.executable, "-u", path], capture_output=True, text=True,
                              errors="replace", timeout=LIMIT)
        output, passed = done.stdout + done.stderr, done.returncode == 0 and "ALL OK" in done.stdout
    except subprocess.TimeoutExpired as late:
        output, passed = "%s\n(timed out after %ds)" % (late.stdout or "", LIMIT), False
    print("%s  %-34s %5.1fs" % ("PASS" if passed else "FAIL", os.path.basename(path), time.time() - started),
          flush=True)
    if not passed:
        print("\n".join("      " + line for line in output.strip().splitlines()[-25:]), flush=True)
    return passed


def main():
    wanted = sys.argv[1:]
    checks = sorted(glob.glob(os.path.join(HERE, "test_*.py")))
    if wanted:
        checks = [c for c in checks if any(w in os.path.basename(c) for w in wanted)]
    failed = [os.path.basename(c) for c in checks if not run(c)]
    print("\n%d of %d passed" % (len(checks) - len(failed), len(checks)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
