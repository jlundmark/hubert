"""The Windows side: processes, top-level windows, the keyboard, and which window is in front."""
import contextlib
import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# ---- constants -----------------------------------------------------------------
CREATE_NO_WINDOW = 0x08000000               # for subprocess: no console window flashes up
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259                          # exit code of a process that has not exited
TH32CS_SNAPPROCESS = 2
INVALID_HANDLE = wintypes.HANDLE(-1).value
MONITOR_DEFAULTTONEAREST = 2
SW_RESTORE = 9
KEYEVENTF_KEYUP = 2
VK_RETURN, VK_SHIFT, VK_CONTROL, VK_ALT, VK_LWIN, VK_RWIN, VK_V = 0x0D, 0x10, 0x11, 0x12, 0x5B, 0x5C, 0x56
MODIFIER_KEYS = (VK_SHIFT, VK_CONTROL, VK_ALT, VK_LWIN, VK_RWIN)


# ---- structures and prototypes ---------------------------------------------------
class _PROCESSENTRY(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetAncestor.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.EnumWindows.argtypes = [ENUMPROC, wintypes.LPARAM]
user32.MonitorFromPoint.restype = wintypes.HANDLE
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MONITORINFO)]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY)]
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY)]


# ---- processes -------------------------------------------------------------------
@contextlib.contextmanager
def _process(pid, access=PROCESS_QUERY_LIMITED_INFORMATION):
    """A handle to that process, or None if it cannot be opened; closed on the way out."""
    handle = kernel32.OpenProcess(access, False, int(pid))
    try:
        yield handle or None
    finally:
        if handle:
            kernel32.CloseHandle(handle)


def _running(handle):
    code = wintypes.DWORD()
    return bool(kernel32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == STILL_ACTIVE


def _exe_name(handle):
    """File name of the program behind a process handle, lower case; "" if unknown."""
    buf, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
    if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
        return ""
    return os.path.basename(buf.value).lower()


def _created(handle):
    """When the process was created (Windows file time), or None."""
    times = [wintypes.FILETIME() for _ in range(4)]
    if not kernel32.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
        return None
    return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime


def run_hidden(command):
    """Run a console program to its end without a window flashing up."""
    return subprocess.run(command, creationflags=CREATE_NO_WINDOW, capture_output=True)


def is_claude_process(pid, proc_start):
    """True only if that pid is still the same claude.exe the session file was written by."""
    with _process(pid) as handle:
        if not handle or not _running(handle) or _exe_name(handle) != "claude.exe":
            return False
        created = _created(handle)
        return created is not None and str(created) == str(proc_start)


def running_since(pid):
    """When a process that is still running was created (Windows file time), or None."""
    with _process(pid) as handle:
        return _created(handle) if handle and _running(handle) else None


def ps_quoted(text):
    """A PowerShell single-quoted string."""
    for mark in "'‘’‚‛":   # PowerShell treats curly quotes as quotes too
        text = text.replace(mark, mark * 2)
    return "'" + text + "'"


def shortcut_script(lnk, program, script, folder, icon):
    """The PowerShell command that saves a shortcut running `program "script"`."""
    q = ps_quoted
    return ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut(%s);"
            "$s.TargetPath=%s;$s.Arguments=%s;$s.WorkingDirectory=%s;"
            "$s.Description='Hubert, the VS Code and Claude hub';%s$s.Save()"
            % (q(lnk), q(program), q('"%s"' % script), q(folder),
               "$s.IconLocation=%s;" % q(icon + ",0") if os.path.exists(icon) else ""))


def process_started(pid):
    """When that process was created (Windows file time), or None."""
    with _process(pid) as handle:
        return _created(handle) if handle else None


def process_table():
    """Every running process: {pid: (parent pid, program name in lower case)}."""
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == INVALID_HANDLE:
        return {}
    table = {}
    try:
        entry = _PROCESSENTRY()
        entry.dwSize = ctypes.sizeof(entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            table[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile.lower())
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return table


def child_processes(pid):
    """Process ids started by that process (not ones that merely inherited a reused id)."""
    pid, born = int(pid), process_started(pid)
    if born is None:
        return []
    children = [child for child, (parent, _) in process_table().items() if parent == pid and child != pid]
    return [child for child in children if (process_started(child) or 0) >= born]


def end_process(pid):
    """Stop a process with a clean exit code, so whoever started it sees an ordinary
    exit and not a crash. Then stop whatever it had started. False if it could not be stopped."""
    children = child_processes(pid)
    with _process(pid, PROCESS_TERMINATE) as handle:
        if not handle or not kernel32.TerminateProcess(handle, 0):
            return False
    for child in children:
        kill_tree(child)
    return True


def kill_tree(pid):
    """Force a process and everything it started to stop."""
    run_hidden(["taskkill", "/PID", str(pid), "/T", "/F"])


EDITORS = ("code.exe", "code - insiders.exe", "cursor.exe", "windsurf.exe", "vscodium.exe")
SHELL_ROOTS = ("explorer.exe", "svchost.exe", "services.exe", "wininit.exe", "winlogon.exe",
               "sihost.exe", "system", "")


def host_processes(pid):
    """The programs a terminal chat runs inside: its parent, that one's parent, and so on
    (shell, terminal or editor), nearest first. One of them owns the window to bring forward."""
    table = process_table()
    if not table:
        return ()
    chain, at, born = [int(pid)], int(pid), process_started(pid)    # itself first: it may own the console
    while len(chain) < 10 and at in table:
        parent = table[at][0]
        if parent not in table or parent == at or table[parent][1] in SHELL_ROOTS:
            break
        started = process_started(parent)
        if born is not None and started is not None and started > born:
            break                   # that id was reused by a newer program: not really the parent
        chain.append(parent)
        at, born = parent, started if started is not None else born
    return tuple(chain)


# ---- keyboard --------------------------------------------------------------------
def tap(*keys):
    """Press the keys in order and let them go in reverse: tap(VK_CONTROL, VK_V) is Ctrl+V."""
    for key in keys:
        user32.keybd_event(key, 0, 0, 0)
    for key in reversed(keys):
        user32.keybd_event(key, 0, KEYEVENTF_KEYUP, 0)


def any_held(keys):
    """Is one of those keys down right now? A held modifier would change what a tap means."""
    return any(user32.GetAsyncKeyState(key) & 0x8000 for key in keys)


# ---- windows ---------------------------------------------------------------------
def work_area(x, y):
    """Usable area (no taskbar) of the screen containing that point."""
    try:
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        monitor = user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), MONITOR_DEFAULTTONEAREST)
        if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            area = info.rcWork
            return area.left, area.top, area.right, area.bottom
    except Exception:
        pass
    return 0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def window_pid(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def window_info(hwnd):
    """(title, program name in lower case) of a top-level window."""
    length = user32.GetWindowTextLengthW(hwnd)
    title = ctypes.create_unicode_buffer(length + 2)
    user32.GetWindowTextW(hwnd, title, length + 2)
    with _process(window_pid(hwnd)) as handle:
        return title.value, _exe_name(handle) if handle else ""


def names_folder(title, base):
    """Does an editor's title bar name that folder? As a whole part of the title
    ("x - api - Visual Studio Code", "api [WSL: Ubuntu]"), not as a piece of a longer name."""
    return bool(base) and re.search(
        r"(^|\s-\s|\]\s)%s($|\s-\s|\s[\[(])" % re.escape(base.lower()), title.lower()) is not None


def is_host_window(title, exe, s, pid=0):
    """Is this top-level window the place where that session lives?"""
    entry = s["entry"]
    if entry == "claude-desktop":
        return exe == "claude.exe" and bool(title)
    if entry == "cli":              # the terminal (or editor) the chat was started from
        return pid in s.get("hosts", ()) and (exe not in EDITORS or names_folder(title, s["base"]))
    return exe in EDITORS and names_folder(title, s["base"])


def find_window(s):
    best = []
    hosts = s.get("hosts", ())

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd):
            title, exe = window_info(hwnd)
            pid = window_pid(hwnd)
            if is_host_window(title, exe, s, pid):
                t, b = title.lower(), s["base"].lower()
                score = 2 if (" - %s - " % b) in t or t.startswith(b + " - ") else 1
                if s["entry"] == "cli":     # the nearest program up the chain wins
                    score = 20 - hosts.index(pid)
                best.append((score, hwnd))
        return True

    user32.EnumWindows(ENUMPROC(cb), 0)
    best.sort(key=lambda x: -x[0])
    return best[0][1] if best else None


def active_tab(title, base):
    """The name of the tab a VS Code window is showing, from its title bar (lower case).
    Long names are cut short there, so compare with tab_is()."""
    low = title.lower()
    i = low.rfind(" - " + base.lower() + " - ")
    return low[:i].strip(" .\u2026\u25cf") if i > 0 else ""


def tab_match(name, tab):
    """How many characters of a tab's name fit that chat's name; 0 if it is not its tab."""
    n = name.lower().strip()
    if len(tab) < 3 or not (n.startswith(tab) or tab.startswith(n)):
        return 0
    return min(len(n), len(tab)) + (n == tab)       # the exact name beats a longer one cut short


def tab_is(name, tab):
    return tab_match(name, tab) > 0


def showing(s, title, sessions):
    """Is that chat's own tab the one its VS Code window shows? When two chats' names
    start alike ("Fix login", "Fix login tests") the tab belongs to the closer match."""
    tab = active_tab(title, s["base"])
    mine = tab_match(s["name"], tab)
    return mine > 0 and not any(
        o["sid"] != s["sid"] and o["entry"] == "claude-vscode" and o["base"] == s["base"]
        and tab_match(o["name"], tab) > mine for o in sessions)


def looking_at(s, title, sessions):
    """With that chat's VS Code window in front: are you looking at that chat?
    Yes if its tab is the one showing; no if another chat's tab is; otherwise (a file is
    showing, the chat may sit beside it) assume yes, as before."""
    if showing(s, title, sessions):
        return True
    tab = active_tab(title, s["base"])
    return not any(o["sid"] != s["sid"] and o["entry"] == "claude-vscode" and o["base"] == s["base"]
                   and tab_is(o["name"], tab) for o in sessions)


def take_focus(hwnd):
    """Bring our own window back in front without tapping a key."""
    try:
        front = user32.GetForegroundWindow()
        mine = kernel32.GetCurrentThreadId()
        theirs = user32.GetWindowThreadProcessId(front, None) if front else 0
        if theirs and theirs != mine:
            user32.AttachThreadInput(mine, theirs, True)
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        if theirs and theirs != mine:
            user32.AttachThreadInput(mine, theirs, False)
    except Exception:
        pass
    if user32.GetForegroundWindow() != hwnd:
        activate(hwnd)


def activate(hwnd):
    """Bring a window forward, restoring it first if it is minimized."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    if user32.GetForegroundWindow() == hwnd:
        return      # a lone Alt in front would open its menu, and the paste would go there
    tap(VK_ALT)     # Windows only lets a program take the foreground after a key press
    user32.SetForegroundWindow(hwnd)


# ---- the clipboard, read for Ctrl+V in the reply box -----------------------------
CF_DIB, CF_UNICODETEXT, CF_HDROP = 8, 13, 15
shell32 = ctypes.windll.shell32
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [wintypes.HANDLE]
kernel32.GlobalUnlock.argtypes = [wintypes.HANDLE]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalSize.argtypes = [wintypes.HANDLE]
shell32.DragQueryFileW.restype = wintypes.UINT
shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]


def _clip_bytes(fmt):
    h = user32.GetClipboardData(fmt)
    p = kernel32.GlobalLock(h) if h else None
    if not p:
        return None
    try:
        return ctypes.string_at(p, kernel32.GlobalSize(h))
    finally:
        kernel32.GlobalUnlock(h)


def read_clipboard():
    """What is on the clipboard: {"files": [...]} for files copied in Explorer, "text": True
    when there is text, "png" bytes when an app put a PNG there, "dib" bytes for any picture.
    Empty when another program holds the clipboard open."""
    for _ in range(5):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.03)
    else:
        return {}
    try:
        out = {"text": bool(user32.IsClipboardFormatAvailable(CF_UNICODETEXT))}
        h = user32.GetClipboardData(CF_HDROP) if user32.IsClipboardFormatAvailable(CF_HDROP) else None
        if h:
            files = []
            for i in range(shell32.DragQueryFileW(h, 0xFFFFFFFF, None, 0)):
                buf = ctypes.create_unicode_buffer(shell32.DragQueryFileW(h, i, None, 0) + 1)
                shell32.DragQueryFileW(h, i, buf, len(buf))
                files.append(buf.value)
            out["files"] = files
        png = user32.RegisterClipboardFormatW("PNG")
        if png and user32.IsClipboardFormatAvailable(png):
            out["png"] = _clip_bytes(png)
        if user32.IsClipboardFormatAvailable(CF_DIB):
            out["dib"] = _clip_bytes(CF_DIB)
        return out
    finally:
        user32.CloseClipboard()
