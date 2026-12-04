"""The real reader, muted: a pause really holds the sound and it carries on afterwards."""
import os
import sys
import tempfile
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(os.path.expanduser("~"), ".hubert", "lib"))
import hubert_speak as R

tmp = tempfile.mkdtemp()
mp3 = os.path.join(tmp, "a.mp3")
R.synthesize("This is a short test sentence for the pause check. It has a second part too.",
             "en-US-AvaNeural", mp3)

R.play(mp3, silent=True)      # first play pays a one-time start-up cost
t = time.time()
R.play(mp3, silent=True)
plain = time.time() - t
print("plays straight through in %.2fs" % plain)
assert 2 < plain < 15

flag = os.path.join(tmp, "x.pause")
held = []
modes = []


def driver():
    time.sleep(1.0)
    open(flag, "w").close()
    time.sleep(2.5)
    os.remove(flag)


threading.Thread(target=driver, daemon=True).start()
t = time.time()
R.play(mp3, silent=True, pause_file=flag, on_resume=held.append)
total = time.time() - t
print("with a 2.5s pause: %.2fs, reported hold %s" % (total, held))
assert len(held) == 1 and 2.3 < held[0] < 2.8, held
assert abs(total - (plain + held[0])) < 0.5, (total, plain, held)

# paused before it starts: nothing plays until released
open(flag, "w").close()
threading.Thread(target=lambda: (time.sleep(1.5), os.remove(flag)), daemon=True).start()
held[:] = []
t = time.time()
R.play(mp3, silent=True, pause_file=flag, on_resume=held.append)
total = time.time() - t
print("paused from the start: %.2fs, hold %s" % (total, held))
assert len(held) == 1 and abs(total - (plain + held[0])) < 0.5, (total, plain, held)
print("ALL OK")
