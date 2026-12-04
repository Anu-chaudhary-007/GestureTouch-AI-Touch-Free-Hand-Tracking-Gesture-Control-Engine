"""
Routes gesture action events to the currently active mode.
Modes: "windows" | "atm" | "none"
"""

import sys
import threading
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))


class ModeDispatcher:
    """
    Single point of dispatch.  The active mode determines what happens
    when a gesture fires:
      - "windows"  → real desktop_actions.dispatch_action()
      - "atm"      → atm_callback (provided by ATM simulator page)
      - "none"     → drop all events
    """

    def __init__(self, camera_action=None, window_chooser=None) -> None:
        self._camera_action = camera_action
        self._window_chooser = window_chooser
        self._mode: str = "none"
        self._atm_cb: Optional[Callable[[str, str, str], None]] = None
        self._lock = threading.RLock()
        self._epoch = 0

    @property
    def mode(self) -> str:
        with self._lock:
            return self._mode

    @property
    def epoch(self) -> int:
        with self._lock:
            return self._epoch

    def set_mode(self, mode: str) -> None:
        assert mode in ("windows", "atm", "none")
        with self._lock:
            previous = self._mode
            if previous == mode:
                return
            self._mode = mode
            self._epoch += 1
        if previous == "windows":
            # A mode switch must never leave a mouse button held down.
            self._dispatch_windows("LEFT_BUTTON_UP")

    def set_atm_callback(self, cb: Callable[[str, str, str], None]) -> None:
        with self._lock:
            self._atm_cb = cb

    def dispatch(self, hand_id: str, gesture: str, action: str,
                 expected_epoch: Optional[int] = None) -> str:
        """Called by GestureEngine for every recognised event."""
        with self._lock:
            mode = self._mode
            atm_cb = self._atm_cb
            epoch = self._epoch
        if expected_epoch is not None and expected_epoch != epoch:
            return "inactive"
        if mode == "windows":
            if action == "OPEN_TASKVIEW" and gesture == "two_fingers_up" and self._window_chooser:
                return self._window_chooser()
            if action in ("OPEN_CAMERA", "TAKE_PHOTO") and self._camera_action:
                return self._camera_action(action)
            return self._dispatch_windows(action, gesture)
        elif mode == "atm" and atm_cb:
            atm_cb(hand_id, gesture, action)
            return f"ATM: {action}"
        return "inactive"

    def dispatch_pointer(self, x: float, y: float) -> bool:
        """Move the OS pointer only while Windows mode is active."""
        with self._lock:
            if self._mode != "windows":
                return False
        from kunal_backend.desktop_actions import move_pointer
        move_pointer(x, y, margin=0)
        return True

    @staticmethod
    def _dispatch_windows(action: str, gesture: str = "") -> str:
        from kunal_backend.desktop_actions import dispatch_action, move_pointer
        try:
            return dispatch_action(action, gesture=gesture)
        except OSError as exc:
            return f"Error: {exc}"
