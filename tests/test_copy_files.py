"""The installer copies the whole program, and leaves nothing stale behind."""
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import install as I

I.DEST = os.path.join(tempfile.mkdtemp(), ".hubert")
package = os.path.join(I.DEST, I.PACKAGE)
os.makedirs(package)
open(os.path.join(package, "gone_in_this_version.py"), "w").close()
open(os.path.join(I.DEST, "config.json"), "w").write("{}")

I.copy_files()
I.copy_files()                                                    # twice is harmless
have = set(os.listdir(I.DEST))
assert set(I.FILES) <= have and "config.json" in have, have       # settings are left alone
assert I.PACKAGE + ".new" not in have, have
modules = set(os.listdir(package))
want = set(os.listdir(os.path.join(REPO, I.PACKAGE))) - {"__pycache__"}     # its modules and EGM.md
assert modules == want, modules ^ want                            # no stale module, no __pycache__

# the copy starts on its own, away from the repository
done = subprocess.run([sys.executable, "-c", "import hubert, hubert_app.config as c; print(c.APP_DIR)"],
                      cwd=I.DEST, capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=""))
assert done.returncode == 0 and os.path.samefile(done.stdout.strip(), I.DEST), (done.stdout, done.stderr)
print("ALL OK")
