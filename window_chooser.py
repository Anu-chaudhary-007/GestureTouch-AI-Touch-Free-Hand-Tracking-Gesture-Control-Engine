"""List and activate ordinary Windows application windows for the gesture chooser."""
import ctypes
from ctypes import wintypes


def _user():
    user = ctypes.windll.user32
    user.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetWindow.restype = wintypes.HWND
    for name in ("IsWindowVisible", "IsIconic", "SetForegroundWindow"):
        getattr(user, name).argtypes = [wintypes.HWND]
    user.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    return user


def open_windows():
    user = _user()
    result = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @callback_type
    def visit(hwnd, unused):
        if not user.IsWindowVisible(hwnd) or user.GetWindow(hwnd, 4):
            return True
        length = user.GetWindowTextLengthW(hwnd)
        if length:
            title = ctypes.create_unicode_buffer(length + 1)
            user.GetWindowTextW(hwnd, title, len(title))
            if title.value and title.value != "Program Manager":
                result.append((hwnd, title.value))
        return True

    user.EnumWindows(visit, 0)
    return result


def activate(hwnd):
    user = _user()
    if user.IsIconic(hwnd):
        user.ShowWindow(hwnd, 9)
    return bool(user.SetForegroundWindow(hwnd))
