"""Colours, icons and the light/dark switch.

The colour names below are module attributes that apply_theme() replaces, so always read
them as theme.BG, theme.TEXT and so on, never with 'from theme import BG'."""
import winreg

BRAND = "#d97757"

# Warm palettes in the spirit of Claude Code
THEMES = {
    "dark": dict(
        BG="#1f1e1d", CARD="#2a2927", CARD_HI="#3a3835", INSET="#191817", TEXT="#f3f1ea",
        SUB="#a8a49a", DIM="#6f6c64", ACCENT="#d97757", ON_ACCENT="#1f1e1d", DANGER="#b5524a",
        CODE_BG="#121110", CODE_FG="#cfcbc0", INLINE_CODE="#e6b89c", LINK="#8fb8e8",
        THUMB="#56524c", SPOKEN="#5a3b2c",
        COLORS={"needs": "#e9a23b", "done": "#86c17e", "working": "#a8a49a", "idle": "#6f6c64"}),
    "light": dict(
        BG="#f4f2ea", CARD="#ffffff", CARD_HI="#e6e3d8", INSET="#ebe8de", TEXT="#1f1e1d",
        SUB="#66635b", DIM="#9a968b", ACCENT="#c96442", ON_ACCENT="#ffffff", DANGER="#c0463c",
        CODE_BG="#dfdcd1", CODE_FG="#3a3835", INLINE_CODE="#a8502f", LINK="#2f6fb5",
        THUMB="#c2beb2", SPOKEN="#f6d5c3",
        COLORS={"needs": "#b76a00", "done": "#3a8a3f", "working": "#66635b", "idle": "#9a968b"})}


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

BOT_COLORS = ["#5b8def", "#f0719b", "#f29b4b", "#9a7cf0", "#3fc1a3", "#e8c547", "#ef6f6c", "#5cc3e8"]
ORDER = {"needs": 0, "done": 1, "working": 2, "idle": 3}
