"""Install Hubert permanently.

  python install.py              copy to the .hubert folder in your user profile, start with Windows, launch
  python install.py --hooks      also add the hooks to ~/.claude/settings.json (backup made)
  python install.py --uninstall  remove hooks, startup shortcut and the installed copy
  python install.py --tidy       remove stand-in hook files that are no longer needed
"""
import copy
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
import winreg

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
# In the user profile rather than AppData, so every program sees the same files
DEST = os.path.join(HOME, ".hubert")
SETTINGS = os.path.join(HOME, ".claude", "settings.json")
SESSIONS = os.path.join(HOME, ".claude", "sessions")   # one <pid>.json per open chat
LNK = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup",
                   "Hubert.lnk")
# In the Start Menu, so Hubert shows up in the app list and in search
START_LNK = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs",
                         "Hubert.lnk")
# Lists Hubert under Settings > Apps > Installed apps
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Hubert"
ICON_NAME = "hubert.ico"
PYW = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
HOOK_NAME = "hubert_hook.py"
HOOK = os.path.join(DEST, HOOK_NAME)
FILES = ("hubert.py", HOOK_NAME, "hubert_speak.py", "install.py", ICON_NAME)
PACKAGE = "hubert_app"    # the program itself; hubert.py only starts it
EVENTS = ["SessionStart", "UserPromptSubmit", "PostToolUse", "Notification", "Stop", "SessionEnd"]
PORT = 47821
RETIRED = "retired.txt"   # marks a folder that only holds a stand-in hook
NO_WINDOW = 0x08000000

# Leftovers from before the app was called Hubert. Only used to tidy up an older install.
LEGACY_DIRS = [os.path.join(HOME, ".agent-hub")]
if os.environ.get("LOCALAPPDATA"):
    LEGACY_DIRS.append(os.path.join(os.environ["LOCALAPPDATA"], "AgentHub"))
LEGACY_HOOK = "hub_hook.py"
LEGACY_LNK = os.path.join(os.path.dirname(LNK), "Agent Hub.lnk")
LEGACY_BACKUP = ".agenthub-backup-"

# A hook is ours when it runs one of our hook files from one of our folders
OURS = re.compile(r"(\.hubert|\.agent-hub|AgentHub)[\\/]+(hubert_hook|hub_hook)\.py", re.I)
LEGACY = re.compile(r"(\.agent-hub|AgentHub)[\\/]+hub_hook\.py", re.I)


def powershell(command):
    return subprocess.run(["powershell", "-NoProfile", "-Command", command],
                          capture_output=True, text=True, creationflags=NO_WINDOW)


def quoted(text):
    """A PowerShell single-quoted string."""
    for mark in "'\u2018\u2019\u201a\u201b":   # PowerShell treats curly quotes as quotes too
        text = text.replace(mark, mark * 2)
    return "'" + text + "'"


# ---------------------------------------------------------------- settings.json
def hook_strings(group):
    out = []
    if isinstance(group, dict):
        for h in group.get("hooks") or []:
            if isinstance(h, dict):
                out.append(str(h.get("command") or ""))
                out.extend(str(a) for a in (h.get("args") or []))
    return out


def is_ours(group, pattern=OURS):
    return any(pattern.search(text) for text in hook_strings(group))


def read_settings():
    """The settings as a dict, {} if there is no file, None if it cannot be understood."""
    if not os.path.exists(SETTINGS):
        return {}
    try:
        with open(SETTINGS, encoding="utf-8-sig") as f:
            s = json.load(f)
    except (OSError, ValueError):
        return None
    return s if isinstance(s, dict) else None


def has_legacy_hooks():
    """True when settings.json still runs the old hook file, None if it cannot be read."""
    s = read_settings()
    if s is None:
        return None
    hooks = s.get("hooks")
    if not isinstance(hooks, dict):
        return False
    return any(is_ours(g, LEGACY) for groups in hooks.values() if isinstance(groups, list)
               for g in groups)


def edit_settings(add):
    s = read_settings()
    hooks = (s.get("hooks") or {}) if s is not None else None
    targets = EVENTS + ["PermissionRequest", "PreToolUse"]
    if not isinstance(hooks, dict) or (
            add and any(not isinstance(hooks.get(ev, []), list) for ev in targets)):
        print("Could not understand settings.json, so the hooks were left as they are.")
        return False
    before = copy.deepcopy(s)
    s["hooks"] = hooks
    for ev in list(hooks):
        if not isinstance(hooks[ev], list):
            continue
        hooks[ev] = [g for g in hooks[ev] if not is_ours(g)]
        if not hooks[ev]:
            del hooks[ev]
    if add:
        for ev in EVENTS:
            hooks.setdefault(ev, []).append({"hooks": [{
                "type": "command", "command": PYW, "args": [HOOK], "async": True, "timeout": 10}]})
        hooks.setdefault("PermissionRequest", []).append({"hooks": [{
            "type": "command", "command": PYW, "args": [HOOK], "timeout": 3600}]})
        hooks.setdefault("PreToolUse", []).append({"matcher": "AskUserQuestion", "hooks": [{
            "type": "command", "command": PYW, "args": [HOOK], "timeout": 3600}]})
    if not hooks:
        s.pop("hooks", None)
    if s == before or (not s and not os.path.exists(SETTINGS)):
        print("settings.json is already as it should be.")
        return True
    if os.path.exists(SETTINGS):
        shutil.copy2(SETTINGS, SETTINGS + ".hubert-backup-" + time.strftime("%Y%m%d-%H%M%S"))
    else:
        os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    tmp = SETTINGS + ".hubert-tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2)
    os.replace(tmp, SETTINGS)
    print("settings.json %s (backup saved next to it)" % ("updated" if add else "cleaned"))
    return True


# ---------------------------------------------------------------- running copies
def stop_running():
    """Stop Hubert and any read-aloud it started, so their files can be replaced."""
    scripts = [os.path.join(DEST, "hubert_speak.py")] + [os.path.join(d, "hub_speak.py")
                                                         for d in LEGACY_DIRS]
    powershell(
        "$p=(Get-NetTCPConnection -LocalPort %d -State Listen -ErrorAction SilentlyContinue)"
        ".OwningProcess | Select-Object -First 1; if ($p) { "
        "$c=[string](Get-CimInstance Win32_Process -Filter \"ProcessId=$p\").CommandLine; "
        "if ($c -match '(hubert|agent_hub)\\.py') "
        "{ Stop-Process -Id $p -Force -ErrorAction SilentlyContinue } }; "
        "$scripts=@(%s); Get-CimInstance Win32_Process -Filter \"Name like 'python%%'\" | "
        "Where-Object { $c=[string]$_.CommandLine; "
        "$scripts | Where-Object { $c.ToLower().Contains($_.ToLower()) } } | "
        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        % (PORT, ",".join(quoted(x) for x in scripts)))
    time.sleep(1)


def chat_starts():
    """Start times (Unix seconds) of the chats Claude Code lists as open.

    None if it keeps no such list. A listed process that has gone, or whose id now belongs
    to some other program, is left out."""
    if not os.path.isdir(SESSIONS):
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    starts = []
    for path in glob.glob(os.path.join(glob.escape(SESSIONS), "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            pid = int(d.get("pid") or os.path.splitext(os.path.basename(path))[0])
            recorded = str(d.get("procStart") or "")
        except (OSError, ValueError, AttributeError, TypeError):
            continue
        if not 0 < pid < 2 ** 32:
            continue
        h = k32.OpenProcess(0x1000, False, pid)
        if not h:
            continue
        try:
            code = wintypes.DWORD()
            t = [wintypes.FILETIME() for _ in range(4)]
            if (not k32.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259
                    or not k32.GetProcessTimes(h, *[ctypes.byref(x) for x in t])):
                continue
            created = (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime
            if recorded and recorded != str(created):
                continue   # that process id has been reused by something else
            starts.append(created // 10000000 - 11644473600)
        finally:
            k32.CloseHandle(h)
    return starts


def oldest_claude():
    """When the longest-running open chat started (Unix seconds); None if there is none.
    0 if that could not be worked out, which callers treat as 'one has been running forever'.

    Chats come from Claude Code's own list of sessions, whatever program runs them. Only when
    there is no such list does this fall back to looking for processes named claude."""
    starts = chat_starts()
    if starts is not None:
        return min(starts) if starts else None
    r = powershell("Get-Process claude -ErrorAction SilentlyContinue | ForEach-Object { "
                   "try { [DateTimeOffset]::new($_.StartTime).ToUnixTimeSeconds() } catch { 0 } }; "
                   "'done'")
    words = r.stdout.split()
    if "done" not in words:
        return 0
    try:
        times = [int(w) for w in words if w != "done"]
    except ValueError:
        return 0
    return min(times) if times else None


STAND_IN = '''"""Stand-in left by the Hubert installer.

Chats that were open when Hubert was updated or removed still run this path.
A missing file would make their prompts fail, so this stays until they are gone.
"""
import os
import runpy

target = %r
if target and os.path.exists(target):
    try:
        runpy.run_path(target, run_name="__main__")
    except Exception:
        pass
'''


def retire(folder, hook_name, forward):
    """Empty a folder that open chats may still call into. True if the folder is still there.

    Claude Code keeps the hook path a chat started with, and a missing script counts as a
    blocking failure, so while any chat is open a stand-in hook is left behind.
    tidy() or the next uninstall removes it once those chats are gone."""
    if not os.path.isdir(folder):
        return False
    if oldest_claude() is None:
        shutil.rmtree(folder, ignore_errors=True)
        return os.path.isdir(folder)
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass
    try:
        with open(os.path.join(folder, hook_name), "w", encoding="utf-8") as f:
            f.write(STAND_IN % (forward,))
        with open(os.path.join(folder, RETIRED), "w", encoding="utf-8") as f:
            f.write(str(int(time.time())))
    except OSError:
        pass
    return True


def tidy():
    """Remove stand-in folders once every open chat has started since they were left."""
    folders = list(LEGACY_DIRS)
    if not os.path.exists(os.path.join(DEST, "hubert.py")):
        folders.append(DEST)
    marked = [f for f in folders if os.path.exists(os.path.join(f, RETIRED))]
    if not marked:
        return
    oldest = oldest_claude()
    for folder in marked:
        mark = os.path.join(folder, RETIRED)
        try:
            with open(mark, encoding="utf-8") as f:
                when = int(f.read().strip())
        except (OSError, ValueError):
            try:
                when = int(os.path.getmtime(mark))
            except OSError:
                continue
        if oldest is None or oldest > when:
            shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- install steps
def migrate_legacy():
    """Bring settings over from an install made under the app's earlier name."""
    try:
        if os.path.exists(LEGACY_LNK):
            os.remove(LEGACY_LNK)
    except OSError:
        pass
    for path in glob.glob(glob.escape(SETTINGS) + LEGACY_BACKUP + "*"):
        try:   # keep the old backups, under the current name
            os.rename(path, SETTINGS + ".hubert-backup-" + path[len(SETTINGS + LEGACY_BACKUP):])
        except OSError:
            pass
    for old in LEGACY_DIRS:
        if not os.path.isdir(old) or os.path.exists(os.path.join(old, RETIRED)):
            continue
        src, dst = os.path.join(old, "config.json"), os.path.join(DEST, "config.json")
        try:
            if os.path.exists(src) and not os.path.exists(dst):
                shutil.copy2(src, dst)
        except OSError:
            pass
        retire(old, LEGACY_HOOK, HOOK)


def voice_ready(lib):
    """True when the voice library is there and was installed for this Python."""
    try:
        with open(os.path.join(lib, "python-version.txt"), encoding="utf-8") as f:
            made_for = f.read().strip()
    except OSError:
        return False
    return made_for == "%d.%d" % sys.version_info[:2] and os.path.isdir(os.path.join(lib, "edge_tts"))


def download_voice(lib):
    """Fetch the natural read-aloud voice into a folder beside lib. Returns it, or None."""
    new = lib + ".new"
    shutil.rmtree(new, ignore_errors=True)
    print("Setting up the natural read-aloud voice...")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--quiet",
                        "--disable-pip-version-check", "--target", new, "edge-tts"])
    if r.returncode != 0 or not os.path.isdir(os.path.join(new, "edge_tts")):
        shutil.rmtree(new, ignore_errors=True)
        print("Could not set up the natural voice (no internet?). Read aloud will use "
              + ("the voice already installed." if os.path.isdir(os.path.join(lib, "edge_tts"))
                 else "the built-in Windows voice until you run this installer again."))
        return None
    try:
        with open(os.path.join(new, "python-version.txt"), "w", encoding="utf-8") as f:
            f.write("%d.%d" % sys.version_info[:2])
    except OSError:
        shutil.rmtree(new, ignore_errors=True)
        print("Could not finish setting up the natural voice. Run this installer again.")
        return None
    return new


def swap_voice(lib, new):
    """Put a freshly downloaded voice in place. Nothing is lost if a file is in use."""
    old = lib + ".old"
    if os.path.isdir(lib):
        shutil.rmtree(old, ignore_errors=True)
    elif os.path.isdir(old):      # an earlier swap was cut short: put the previous voice back
        try:
            os.rename(old, lib)
        except OSError:
            pass
    try:
        if os.path.isdir(lib):
            os.rename(lib, old)
        os.rename(new, lib)
        print("Natural voice ready.")
    except OSError:
        try:
            if not os.path.isdir(lib) and os.path.isdir(old):
                os.rename(old, lib)
        except OSError:
            pass
        print("The voice files are in use, so the previous voice was kept. "
              "Run this installer again to update it.")
    if os.path.isdir(lib):
        shutil.rmtree(old, ignore_errors=True)
    shutil.rmtree(new, ignore_errors=True)


def make_shortcut(lnk=None):
    lnk = lnk or LNK
    target = os.path.join(DEST, "hubert.py")
    icon = os.path.join(DEST, ICON_NAME)
    r = powershell("$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);"
                   "$s.TargetPath=%s;$s.Arguments=%s;$s.WorkingDirectory=%s;"
                   "$s.Description='Hubert, the VS Code and Claude hub';%s$s.Save()"
                   % (quoted(lnk), quoted(PYW), quoted('"%s"' % target), quoted(DEST),
                      "$s.IconLocation=%s;" % quoted(icon + ",0") if os.path.exists(icon) else ""))
    return r.returncode == 0 and os.path.exists(lnk)


def register_app():
    """List Hubert under Installed apps, with an Uninstall button. True if that worked."""
    python = os.path.join(os.path.dirname(sys.executable), "python.exe")
    if not os.path.exists(python):
        python = sys.executable
    remove = 'cmd.exe /c ""%s" "%s" --uninstall & pause"' % (python, os.path.join(DEST, "install.py"))
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
            for name, value in (("DisplayName", "Hubert"),
                                ("DisplayIcon", os.path.join(DEST, ICON_NAME)),
                                ("Publisher", "Josh Lundmark"),
                                ("InstallLocation", DEST),
                                ("UninstallString", remove)):
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
            for name in ("NoModify", "NoRepair"):
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 1)
        return True
    except OSError:
        return False


def unregister_app():
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REG_KEY)
    except OSError:
        pass


def wants_startup():
    """False only when Start with Windows was turned off in Hubert's menu."""
    try:
        with open(os.path.join(DEST, "config.json"), encoding="utf-8") as f:
            return json.load(f).get("startup") is not False
    except (OSError, ValueError, AttributeError):
        return True


def copy_files():
    """Copy the program into DEST. The package folder is replaced whole, so a module that
    a newer version no longer has does not linger."""
    if os.path.abspath(HERE) == os.path.abspath(DEST):
        return
    package, new = os.path.join(DEST, PACKAGE), os.path.join(DEST, PACKAGE + ".new")
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, PACKAGE), new, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.rmtree(package, ignore_errors=True)
    os.rename(new, package)
    for name in FILES:
        shutil.copy2(os.path.join(HERE, name), os.path.join(DEST, name))


def install(with_hooks):
    os.makedirs(DEST, exist_ok=True)
    lib = os.path.join(DEST, "lib")
    new_voice = None
    if voice_ready(lib):
        print("Natural voice already set up.")
    else:
        new_voice = download_voice(lib)   # the slow part, done while Hubert is still running
    stop_running()
    try:
        try:
            os.remove(os.path.join(DEST, RETIRED))   # left by an uninstall
        except OSError:
            pass
        copy_files()
        if new_voice:
            swap_voice(lib, new_voice)
        if not wants_startup():
            print("Installed to", DEST + ". Start with Windows is off, as set in Hubert's menu.")
        elif make_shortcut():
            print("Installed to", DEST, "and set to start with Windows.")
        else:
            print("Installed to", DEST, "but the Startup shortcut could not be created, "
                  "so Hubert will not start with Windows.")
        if not make_shortcut(START_LNK):
            print("The Start Menu shortcut could not be created, so Hubert will not show up "
                  "in the app list or in search.")
        if not register_app():
            print("Hubert could not be added to the Installed apps list.")
        legacy = has_legacy_hooks()
        if legacy and not with_hooks:
            print("Hooks from an older install were found and are being updated.")
        if with_hooks or legacy:
            edit_settings(True)
        elif legacy is None:
            print("Could not understand settings.json, so the hooks were left as they are.")
        if has_legacy_hooks() is False:
            migrate_legacy()   # only once settings.json no longer points at the old folder
    finally:
        if os.path.exists(os.path.join(DEST, "hubert.py")):
            subprocess.Popen([PYW, os.path.join(DEST, "hubert.py")], cwd=DEST)
            print("Hubert is running.")


def uninstall():
    try:
        os.chdir(HOME)      # never stand inside the folder that is about to go
    except OSError:
        pass
    stop_running()
    cleaned = edit_settings(False)
    for lnk in (LNK, START_LNK, LEGACY_LNK):
        try:
            if os.path.exists(lnk):
                os.remove(lnk)
        except OSError:
            pass
    if not cleaned:
        print("Hubert was stopped and will not start with Windows, but its files were kept "
              "because settings.json still points at them.")
        return
    unregister_app()
    left = [f for f, name in [(DEST, HOOK_NAME)] + [(d, LEGACY_HOOK) for d in LEGACY_DIRS]
            if retire(f, name, None)]
    print("Removed.")
    if left:
        print("Claude chats are still open and would fail without the hook file,\n"
              "so an empty stand-in was left in:\n  " + "\n  ".join(left) + "\n"
              "Close VS Code and the Claude app, then run the uninstaller once more to remove it.")


def main():
    if "--tidy" in sys.argv:
        tidy()
    elif "--uninstall" in sys.argv:
        uninstall()
    else:
        install("--hooks" in sys.argv)


if __name__ == "__main__":
    main()
