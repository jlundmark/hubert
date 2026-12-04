"""The icon in the taskbar corner."""
import ctypes
import threading
from ctypes import wintypes

from . import win32


class _NOTIFYICONDATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT),
                ("hIcon", wintypes.HANDLE), ("szTip", wintypes.WCHAR * 128),
                ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HANDLE)]


_WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                              wintypes.WPARAM, wintypes.LPARAM)


class _WNDCLASS(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", _WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HANDLE),
                ("hIcon", wintypes.HANDLE), ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HANDLE), ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR)]


class Tray:
    """An icon in the taskbar corner. Clicks are queued for the UI thread to pick up."""
    MSG = 0x8000 + 1

    def __init__(self):
        self.clicks = []
        self.hwnd = None
        self.icons = {}
        self.current = (None, None)
        self.ready = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()
        self.ready.wait(3)

    def _run(self):
        shell32 = ctypes.windll.shell32
        win32.user32.DefWindowProcW.restype = ctypes.c_ssize_t
        win32.user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                wintypes.LPARAM]
        win32.user32.CreateWindowExW.restype = wintypes.HWND
        win32.user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                           wintypes.DWORD] + [ctypes.c_int] * 4 + [wintypes.HANDLE] * 4
        win32.kernel32.GetModuleHandleW.restype = wintypes.HANDLE
        win32.kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(_NOTIFYICONDATA)]
        self.shell32 = shell32
        self.taskbar_created = win32.user32.RegisterWindowMessageW("TaskbarCreated")
        self._proc = _WNDPROC(self._wndproc)
        wc = _WNDCLASS()
        wc.lpfnWndProc = self._proc
        wc.hInstance = win32.kernel32.GetModuleHandleW(None)
        wc.lpszClassName = "HubertTrayWindow"
        win32.user32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = win32.user32.CreateWindowExW(0, wc.lpszClassName, "HubertTray", 0, 0, 0, 0, 0,
                                           None, None, wc.hInstance, None)
        self.ready.set()
        msg = wintypes.MSG()
        while win32.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            win32.user32.TranslateMessage(ctypes.byref(msg))
            win32.user32.DispatchMessageW(ctypes.byref(msg))

    def _wndproc(self, hwnd, msg, wparam, lparam):
        if msg == self.MSG:
            if lparam & 0xFFFF == 0x0202:
                self.clicks.append("left")
            elif lparam & 0xFFFF == 0x0205:
                self.clicks.append("right")
        elif msg == getattr(self, "taskbar_created", -1):
            self._send(0, *self.current)     # Explorer restarted: put the icon back
        return win32.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _data(self):
        d = _NOTIFYICONDATA()
        d.cbSize = ctypes.sizeof(d)
        d.hWnd, d.uID = self.hwnd, 1
        return d

    def _send(self, action, icon_path, tip):
        if not self.hwnd or not icon_path:
            return
        if icon_path not in self.icons:
            win32.user32.LoadImageW.restype = wintypes.HANDLE
            win32.user32.LoadImageW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.UINT,
                                          ctypes.c_int, ctypes.c_int, wintypes.UINT]
            self.icons[icon_path] = win32.user32.LoadImageW(None, icon_path, 1, 0, 0, 0x10 | 0x40)
        d = self._data()
        d.uFlags = 0x1 | 0x2 | 0x4          # message, icon, tip
        d.uCallbackMessage = self.MSG
        d.hIcon = self.icons[icon_path]
        d.szTip = (tip or "")[:127]
        self.shell32.Shell_NotifyIconW(action, ctypes.byref(d))

    def show(self, icon_path, tip):
        if (icon_path, tip) == self.current:
            return
        self._send(1 if self.current[0] else 0, icon_path, tip)
        self.current = (icon_path, tip)

    def remove(self):
        if self.hwnd and self.current[0]:
            self.shell32.Shell_NotifyIconW(2, ctypes.byref(self._data()))
