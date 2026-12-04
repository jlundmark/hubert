"""Start Menu shortcut, icon file and the Installed apps entry (all under test names)."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import winreg

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import install as I

tmp = tempfile.mkdtemp()
I.DEST = os.path.join(tmp, "it's home")
os.makedirs(I.DEST)
I.START_LNK = os.path.join(tmp, "Hubert test.lnk")
I.REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\HubertSelfTest"

# the icon file is a well-formed .ico with every size where its directory says
data = open(os.path.join(REPO, I.ICON_NAME), "rb").read()
zero, kind, count = struct.unpack("<HHH", data[:6])
assert (zero, kind) == (0, 1) and count == 8, (zero, kind, count)
end = 6 + 16 * count
for n in range(count):
    w, h, _, _, planes, bits, size, offset = struct.unpack("<BBBBHHII", data[6 + 16 * n:22 + 16 * n])
    assert w == h and bits == 32 and offset == end, (n, w, h, bits, offset, end)
    assert struct.unpack("<Ii", data[offset:offset + 8]) == (40, w or 256)
    end = offset + size
assert end == len(data)
assert I.ICON_NAME in I.FILES and all(os.path.exists(os.path.join(REPO, f)) for f in I.FILES)
print("icon file: ok (%d sizes)" % count)


def read(lnk):
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);"
                          "$s.TargetPath; $s.Arguments; $s.WorkingDirectory; $s.IconLocation"
                          % I.quoted(lnk)], capture_output=True, text=True).stdout
    return [x.strip() for x in out.split("\n") if x.strip()]


# without the icon file the shortcut is still made
assert I.make_shortcut(I.START_LNK)
got = read(I.START_LNK)
assert got[0] == I.PYW and got[1] == '"%s"' % os.path.join(I.DEST, "hubert.py") and got[2] == I.DEST, got
shutil.copy2(os.path.join(REPO, I.ICON_NAME), I.DEST)
assert I.make_shortcut(I.START_LNK)
got = read(I.START_LNK)
assert got[3] == os.path.join(I.DEST, I.ICON_NAME) + ",0", got
print("start menu shortcut: ok", got[3])

# installed apps entry
assert I.register_app() and I.register_app()        # twice is harmless
with winreg.OpenKey(winreg.HKEY_CURRENT_USER, I.REG_KEY) as k:
    vals = {n: winreg.QueryValueEx(k, n)[0] for n in
            ("DisplayName", "DisplayIcon", "InstallLocation", "UninstallString", "NoModify", "NoRepair")}
assert vals["DisplayName"] == "Hubert" and vals["InstallLocation"] == I.DEST
assert vals["DisplayIcon"] == os.path.join(I.DEST, I.ICON_NAME)
assert vals["NoModify"] == 1 and vals["NoRepair"] == 1
assert vals["UninstallString"].endswith('install.py" --uninstall & pause"') and "python.exe" in vals["UninstallString"]
# the command Windows will run really reaches install.py
open(os.path.join(I.DEST, "install.py"), "w").write("import sys; print('ran', sys.argv[1:])")
run = subprocess.run(vals["UninstallString"].replace("& pause", ""), capture_output=True, text=True)
assert "ran ['--uninstall']" in run.stdout, (run.stdout, run.stderr)
I.unregister_app()
I.unregister_app()
try:
    winreg.OpenKey(winreg.HKEY_CURRENT_USER, I.REG_KEY)
    raise SystemExit("entry was not removed")
except OSError:
    pass
print("installed apps entry: ok")
print(vals["UninstallString"])
shutil.rmtree(tmp, ignore_errors=True)
print("ALL OK")
