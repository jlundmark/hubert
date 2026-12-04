"""Where things live, and the few settings every part of Hubert shares."""
import os
import traceback

PORT = 47821      # the hooks post here; hubert_hook.py and install.py carry the same number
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


def log_error():
    """Called from an except block that must not stop the app: prints the error when
    HUBERT_DEBUG is set (run with python, not pythonw, to see it) and is silent otherwise."""
    if os.environ.get("HUBERT_DEBUG"):
        traceback.print_exc()
