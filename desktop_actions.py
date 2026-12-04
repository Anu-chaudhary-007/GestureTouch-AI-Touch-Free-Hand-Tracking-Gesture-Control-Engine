"""Allowlisted desktop actions for the Windows gesture demo."""

import ctypes
import os
import sys
from typing import Optional

# Virtual-key codes used by keybd_event
_VK = {
    "RIGHT":            0x27,
    "LEFT":             0x25,
    "UP":               0x26,
    "DOWN":             0x28,
    "VOLUME_UP":        0xAF,
    "VOLUME_DOWN":      0xAE,
    "VOLUME_MUTE":      0xAD,
    "MEDIA_PLAY_PAUSE": 0xB3,
    "MEDIA_NEXT":       0xB0,
    "MEDIA_PREV":       0xB1,
    "SNAPSHOT":         0x2C,  # Print Screen
}

# Extended keys that need KEYEVENTF_EXTENDEDKEY flag
_EXTENDED = {0xAF, 0xAE, 0xAD, 0xB3, 0xB0, 0xB1, 0x2C}

# Win32 mouse-event flags
_MOUSEEVENTF_MOVE        = 0x0001
_MOUSEEVENTF_LEFTDOWN    = 0x0002
_MOUSEEVENTF_LEFTUP      = 0x0004
_MOUSEEVENTF_RIGHTDOWN   = 0x0008
_MOUSEEVENTF_RIGHTUP     = 0x0010
_MOUSEEVENTF_MIDDLEDOWN  = 0x0020
_MOUSEEVENTF_MIDDLEUP    = 0x0040
_MOUSEEVENTF_WHEEL       = 0x0800
_MOUSEEVENTF_HWHEEL      = 0x01000
_KEYEVENTF_KEYUP         = 0x0002
_KEYEVENTF_EXTENDEDKEY   = 0x0001


def _user32():
    return ctypes.windll.user32


def _shell32():
    return ctypes.windll.shell32


def move_pointer(
    normalized_x: float,
    normalized_y: float,
    platform_name: Optional[str] = None,
    margin: float = 0.20,
) -> bool:
    """Move the Windows pointer from normalized, mirrored camera coordinates.

    The ``margin`` parameter defines a dead-zone border on each side of the
    camera frame (default 20%).  Only the inner (1 - 2*margin) region of the
    camera image is used for cursor control, but it maps to the FULL screen.
    This means small hand movements near the centre cover the whole screen,
    and you no longer need to reach the edges of the camera frame.

    Example with margin=0.20:
        camera x in [0.20 .. 0.80]  →  screen x in [0 .. screen_width]
    """
    if (platform_name or sys.platform) != "win32":
        return False

    user32 = _user32()
    width  = user32.GetSystemMetrics(0)
    height = user32.GetSystemMetrics(1)
    if width < 1 or height < 1:
        return False

    # Remap from the active zone to [0, 1], then clamp
    active = 1.0 - 2.0 * margin
    if active <= 0:
        active = 0.6
        margin = 0.2

    rx = (normalized_x - margin) / active
    ry = (normalized_y - margin) / active
    rx = min(1.0, max(0.0, rx))
    ry = min(1.0, max(0.0, ry))

    x = round(rx * (width  - 1))
    y = round(ry * (height - 1))
    return bool(user32.SetCursorPos(x, y))


def _press_key(vk: int) -> None:
    """Send a single key press + release via keybd_event."""
    flags = _KEYEVENTF_EXTENDEDKEY if vk in _EXTENDED else 0
    _user32().keybd_event(vk, 0, flags, 0)
    _user32().keybd_event(vk, 0, flags | _KEYEVENTF_KEYUP, 0)


def _combo(*vks: int) -> None:
    """Press a sequence of keys simultaneously, then release in reverse."""
    for vk in vks:
        _user32().keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        _user32().keybd_event(vk, 0, _KEYEVENTF_KEYUP, 0)


def dispatch_action(action: str, platform_name: Optional[str] = None, *, gesture: str = "") -> str:
    """Run an allowlisted desktop action. Returns a human-readable result string."""
    platform_name = platform_name or sys.platform

    # Actions that are handled directly in main.py — not routed here
    if action in ("POINTER", "DRAG", "DISPLAY_ONLY", "NONE"):
        return f"{action} (handled externally)"

    if platform_name != "win32":
        return "This desktop action is available only on Windows"

    user32 = _user32()

    # ── Mouse actions ────────────────────────────────────────────────────────
    if action == "OPEN_CALCULATOR":
        os.startfile("calculator:")
        return "Opened Calculator"
    shortcuts = {"OPEN_FILE_EXPLORER": (0x5B, 0x45), "SAVE_DOCUMENT": (0x11, 0x53),
                 "NEW_TAB": (0x11, 0x54), "FIND": (0x11, 0x46)}
    if action in shortcuts:
        _combo(*shortcuts[action])
        return action.replace("_", " ").title()

    if action == "LEFT_CLICK":
        user32.mouse_event(_MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        user32.mouse_event(_MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        return "Left click"

    if action == "RIGHT_CLICK":
        user32.mouse_event(_MOUSEEVENTF_RIGHTDOWN, 0, 0, 0, 0)
        user32.mouse_event(_MOUSEEVENTF_RIGHTUP, 0, 0, 0, 0)
        return "Right click"

    if action == "MIDDLE_CLICK":
        user32.mouse_event(_MOUSEEVENTF_MIDDLEDOWN, 0, 0, 0, 0)
        user32.mouse_event(_MOUSEEVENTF_MIDDLEUP, 0, 0, 0, 0)
        return "Middle click"

    if action == "DOUBLE_CLICK":
        for _ in range(2):
            user32.mouse_event(_MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
            user32.mouse_event(_MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        return "Double click"

    if action == "LEFT_BUTTON_DOWN":
        user32.mouse_event(_MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        return "Drag started"

    if action == "LEFT_BUTTON_UP":
        user32.mouse_event(_MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        return "Drag released"

    if action == "SCROLL_UP":
        user32.mouse_event(_MOUSEEVENTF_WHEEL, 0, 0, 120, 0)
        return "Scrolled up"

    if action == "SCROLL_DOWN":
        user32.mouse_event(_MOUSEEVENTF_WHEEL, 0, 0, -120, 0)
        return "Scrolled down"

    if action == "SCROLL_LEFT":
        user32.mouse_event(_MOUSEEVENTF_HWHEEL, 0, 0, -120, 0)
        return "Scrolled left"

    if action == "SCROLL_RIGHT":
        user32.mouse_event(_MOUSEEVENTF_HWHEEL, 0, 0, 120, 0)
        return "Scrolled right"

    # ── Navigation / slide keys ──────────────────────────────────────────────
    if action == "NEXT_SLIDE":
        _press_key(_VK["RIGHT"])
        return "Next slide"

    if action == "PREVIOUS_SLIDE":
        _press_key(_VK["LEFT"])
        return "Previous slide"

    # ── Media / volume ───────────────────────────────────────────────────────
    if action in ("VOLUME_UP", "VOLUME_DOWN"):
        steps = 3 if gesture in ("circle_clockwise", "circle_counterclockwise") else 1
        for _ in range(steps):
            _press_key(_VK[action])
        return "Volume up" if action == "VOLUME_UP" else "Volume down"

    if action == "MUTE":
        _press_key(_VK["VOLUME_MUTE"])
        return "Muted"

    if action == "MEDIA_PLAY_PAUSE":
        _press_key(_VK["MEDIA_PLAY_PAUSE"])
        return "Play/Pause"

    if action == "MEDIA_NEXT":
        _press_key(_VK["MEDIA_NEXT"])
        return "Next track"

    if action == "MEDIA_PREVIOUS":
        _press_key(_VK["MEDIA_PREV"])
        return "Previous track"

    # ── Zoom (Ctrl + / Ctrl -) ───────────────────────────────────────────────
    if action == "ZOOM_IN":
        _combo(0x11, 0xBB)   # Ctrl + Plus
        return "Zoom in"

    if action == "ZOOM_OUT":
        _combo(0x11, 0xBD)   # Ctrl + Minus
        return "Zoom out"

    # ── Clipboard ────────────────────────────────────────────────────────────
    if action == "COPY":
        _combo(0x11, 0x43)   # Ctrl+C
        return "Copy"

    if action == "PASTE":
        _combo(0x11, 0x56)   # Ctrl+V
        return "Paste"

    if action == "CUT":
        _combo(0x11, 0x58)   # Ctrl+X
        return "Cut"

    if action == "UNDO":
        _combo(0x11, 0x5A)   # Ctrl+Z
        return "Undo"

    if action == "REDO":
        _combo(0x11, 0x59)   # Ctrl+Y
        return "Redo"

    if action == "SELECT_ALL":
        _combo(0x11, 0x41)   # Ctrl+A
        return "Select all"

    # ── Window management ────────────────────────────────────────────────────
    if action == "CLOSE_WINDOW":
        _combo(0x12, 0xF4)   # Alt+F4
        return "Close window"

    if action == "MINIMIZE_WINDOW":
        _combo(0x5B, 0x28)   # Win+Down
        return "Minimised window"

    if action == "MAXIMIZE_WINDOW":
        _combo(0x5B, 0x26)   # Win+Up
        return "Maximised window"

    if action == "SWITCH_WINDOW":
        _combo(0x12, 0x09)   # Alt+Tab
        return "Switch window"

    if action == "SWITCH_WINDOW_RIGHT":
        # Alt+Tab = move forward through open windows
        _combo(0x12, 0x09)
        return "Switch window right"

    if action == "SWITCH_WINDOW_LEFT":
        # Alt+Shift+Tab = move backward through open windows
        _combo(0x12, 0x10, 0x09)
        return "Switch window left"

    if action == "SHOW_DESKTOP":
        _combo(0x5B, 0x44)   # Win+D
        return "Show desktop"

    if action == "SCREENSHOT":
        _combo(0x5B, 0x10, 0x53)  # Win+Shift+S
        return "Point at a corner, close your hand to drag, then open to capture"

    if action == "BROWSER_BACK":
        _combo(0x12, _VK["LEFT"])    # Alt+Left
        return "Browser back"

    if action == "BROWSER_FORWARD":
        _combo(0x12, _VK["RIGHT"])   # Alt+Right
        return "Browser forward"

    if action == "BROWSER_REFRESH":
        _press_key(0x74)             # F5
        return "Browser refresh"

    if action == "OPEN_TASKVIEW":
        _combo(0x5B, 0x09)          # Win+Tab
        return "Task view"

    if action == "VIRTUAL_DESKTOP_LEFT":
        _combo(0x11, 0x5B, _VK["LEFT"])    # Ctrl+Win+Left
        return "Virtual desktop left"

    if action == "VIRTUAL_DESKTOP_RIGHT":
        _combo(0x11, 0x5B, _VK["RIGHT"])   # Ctrl+Win+Right
        return "Virtual desktop right"

    # ── Arrow keys (used by Gaming Mode) ─────────────────────────────────────
    if action == "ARROW_UP":
        _press_key(_VK["UP"])
        return "Arrow Up"

    if action == "ARROW_DOWN":
        _press_key(_VK["DOWN"])
        return "Arrow Down"

    if action == "ARROW_LEFT":
        _press_key(_VK["LEFT"])
        return "Arrow Left"

    if action == "ARROW_RIGHT":
        _press_key(_VK["RIGHT"])
        return "Arrow Right"

    return f"{action} (unknown action)"
