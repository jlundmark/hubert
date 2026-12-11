"""Where things live, and the few settings every part of Hubert shares."""
import os
import time
import traceback

PORT = 47821      # the hooks post here; hubert_hook.py carries the same number
HOME = os.path.expanduser("~")
SESSIONS_DIR = os.path.join(HOME, ".claude", "sessions")
PROJECTS_DIR = os.path.join(HOME, ".claude", "projects")
IDE_DIR = os.path.join(HOME, ".claude", "ide")

# kept in the user profile, not AppData: apps installed from the Store get a private
# copy of AppData, which would hide these files from VS Code
CONFIG_DIR = os.path.join(HOME, ".hubert")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
APP_NAME = "Hubert"
STARTUP_LNK = os.path.join(os.environ.get("APPDATA", HOME),
                           r"Microsoft\Windows\Start Menu\Programs\Startup", "Hubert.lnk")

# Where a Claude Code chat can live: session-file entrypoint -> (name, "in ..." wording)
PLACES = {"claude-vscode": ("VS Code", "in VS Code"),
          "claude-desktop": ("Claude app", "in the Claude app"),
          "cli": ("Terminal", "in the terminal")}
SENDABLE = ("claude-vscode", "claude-desktop")     # Hubert can open the exact chat there
VOICES = [("Ava", "en-US-AvaNeural"), ("Andrew", "en-US-AndrewNeural"),
          ("Emma", "en-US-EmmaNeural"), ("Brian", "en-US-BrianNeural"),
          ("Aria", "en-US-AriaNeural"), ("Guy", "en-US-GuyNeural"),
          ("Jenny", "en-US-JennyNeural")]

# The folder Hubert runs from: the repository, or the installed copy in CONFIG_DIR
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCHER = os.path.join(APP_DIR, "hubert.py")
SPEAK_SCRIPT = os.path.join(APP_DIR, "hubert_speak.py")
INSTALLER = os.path.join(APP_DIR, "install.py")
ICON_PATH = os.path.join(APP_DIR, "hubert.ico")

# The Claude app's own record of each Claude Code chat (local_*.json): the Store app keeps
# it under LOCALAPPDATA, the other installer under APPDATA
DESKTOP_RECORDS = [os.path.join(os.environ.get("LOCALAPPDATA", HOME), "Claude-Data", "*", "claude-code-sessions"),
                   os.path.join(os.environ.get("APPDATA", HOME), "Claude", "claude-code-sessions")]


LOG_LIMIT = 200_000     # bytes; the log starts over past this
_last_error = None


def log_path():
    return os.path.join(CONFIG_DIR, "hubert.log")


def log_error(text=None):
    """Called from an except block that must not stop the app (or with a traceback already
    formatted). The error goes into hubert.log (once, however often it repeats) and is
    printed when HUBERT_DEBUG is set."""
    global _last_error
    text = text or traceback.format_exc()
    if os.environ.get("HUBERT_DEBUG"):
        print(text, end="")
    if text == _last_error:
        return
    _last_error = text
    log_line(text)


def log_line(text):
    """One timestamped entry in hubert.log; the log starts over once it is big."""
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        path = log_path()
        big = os.path.exists(path) and os.path.getsize(path) > LOG_LIMIT
        with open(path, "w" if big else "a", encoding="utf-8") as f:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), text, file=f)
    except OSError:
        pass
