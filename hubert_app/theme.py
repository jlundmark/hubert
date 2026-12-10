"""Colours, icons and the light/dark switch.

The colour names below are module attributes that apply_theme() replaces, so always read
them as theme.BG, theme.TEXT and so on, never with 'from theme import BG'."""
import winreg

BRAND = "#d97757"

# Warm palettes in the spirit of Claude Code. ACCENT is for things you press and pick;
# COLORS["needs"] is the gold kept for a chat that is waiting on you.
THEMES = {
    "dark": dict(
        BG="#1f1e1d", CARD="#2a2927", CARD_HI="#3a3835", INSET="#191817", TEXT="#f3f1ea",
        SUB="#a8a49a", DIM="#959188", ACCENT="#d97757", ON_ACCENT="#1f1e1d", DANGER="#b5524a",
        CODE_BG="#121110", CODE_FG="#cfcbc0", INLINE_CODE="#e6b89c", LINK="#8fb8e8",
        THUMB="#56524c", SPOKEN="#5a3b2c",
        COLORS={"needs": "#ecbd3a", "done": "#86c17e", "working": "#a8a49a", "idle": "#959188"}),
    "light": dict(
        BG="#f4f2ea", CARD="#ffffff", CARD_HI="#e6e3d8", INSET="#ebe8de", TEXT="#1f1e1d",
        SUB="#66635b", DIM="#706d64", ACCENT="#ad5233", ON_ACCENT="#ffffff", DANGER="#c0463c",
        CODE_BG="#dfdcd1", CODE_FG="#3a3835", INLINE_CODE="#a8502f", LINK="#2f6fb5",
        THUMB="#c2beb2", SPOKEN="#f6d5c3",
        COLORS={"needs": "#9b6500", "done": "#327c37", "working": "#66635b", "idle": "#706d64"})}


def mix(a, b, t):
    """Colour a with a share t of colour b blended in."""
    pair = [[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b)]
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(*pair))


def apply_theme(name):
    globals().update(THEMES[name])


def windows_theme():
    """What Windows is set to for apps: 'light' or 'dark'."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "dark"


apply_theme("dark")

# Windows' own icon font (Fluent on 11, MDL2 on 10); plain symbols if neither exists
ICONS = {"open": ("", "↗"), "close": ("", "✕"), "up": ("", "–"),
         "down": ("", "+"), "play": ("", "▶"), "stop": ("", "■"),
         "pause": ("", "‖"), "back": ("", "‹"), "check": ("", "✓"),
         "run": ("", "◐"), "todo": ("", "○"), "voice": ("", ""),
         "gear": ("", "⚙")}

# one brightness and one softness, eight hues: they tell chats apart without shouting
BOT_COLORS = ["#68b2ef", "#db8dc2", "#e59567", "#aa9eee", "#6ac08b", "#a8b35a", "#ea8c8d", "#34c1c1"]
ORDER = {"needs": 0, "done": 1, "working": 2, "idle": 3}
