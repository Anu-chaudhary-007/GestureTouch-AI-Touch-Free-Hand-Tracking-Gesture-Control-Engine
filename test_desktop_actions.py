"""Tests for the allowlisted operating-system action adapter and find the error of the os."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from unittest.mock import call, patch

from kunal_backend.desktop_actions import dispatch_action, move_pointer
from anu_vision.gesture_core import GestureDispatcher, load_config


class DesktopActionTests(unittest.TestCase):
    def test_other_mappings_remain_display_only(self):
        result = dispatch_action("POINTER", platform_name="win32")

        self.assertEqual(result, "POINTER (display only)")

    def test_app_launch_mappings_do_not_open_applications(self):
        self.assertEqual(
            dispatch_action("OPEN_NOTEPAD", platform_name="win32"),
            "OPEN_NOTEPAD (display only)",
        )
        self.assertEqual(
            dispatch_action("OPEN_FILE_MANAGER", platform_name="win32"),
            "OPEN_FILE_MANAGER (display only)",
        )

    @patch("kunal_backend.desktop_actions._user32")
    def test_pointer_coordinates_map_to_screen(self, user32):
        user32.return_value.GetSystemMetrics.side_effect = [1920, 1080]
        user32.return_value.SetCursorPos.return_value = 1

        self.assertTrue(move_pointer(0.5, 1.2, platform_name="win32"))

        user32.return_value.SetCursorPos.assert_called_once_with(960, 1079)

    @patch("kunal_backend.desktop_actions._user32")
    def test_left_click_sends_down_and_up(self, user32):
        result = dispatch_action("LEFT_CLICK", platform_name="win32")

        self.assertEqual(result, "Left click")
        self.assertEqual(
            user32.return_value.mouse_event.call_args_list,
            [
                call(0x0002, 0, 0, 0, 0),
                call(0x0004, 0, 0, 0, 0),
            ],
        )

    @patch("kunal_backend.desktop_actions._user32")
    def test_right_click_sends_right_button_down_and_up(self, user32):
        result = dispatch_action("RIGHT_CLICK", platform_name="win32")

        self.assertEqual(result, "Right click")
        self.assertEqual(
            user32.return_value.mouse_event.call_args_list,
            [call(0x0008, 0, 0, 0, 0), call(0x0010, 0, 0, 0, 0)],
        )

    @patch("kunal_backend.desktop_actions._user32")
    def test_drag_events_hold_then_release_left_button(self, user32):
        self.assertEqual(
            dispatch_action("LEFT_BUTTON_DOWN", platform_name="win32"),
            "Drag started",
        )
        self.assertEqual(
            dispatch_action("LEFT_BUTTON_UP", platform_name="win32"),
            "Drag released",
        )
        self.assertEqual(
            user32.return_value.mouse_event.call_args_list,
            [
                call(0x0002, 0, 0, 0, 0),
                call(0x0004, 0, 0, 0, 0),
            ],
        )

    @patch("kunal_backend.desktop_actions._user32")
    def test_horizontal_swipes_send_arrow_keys(self, user32):
        self.assertEqual(
            dispatch_action("NEXT_SLIDE", platform_name="win32"),
            "Pressed right arrow",
        )
        self.assertEqual(
            dispatch_action("PREVIOUS_SLIDE", platform_name="win32"),
            "Pressed left arrow",
        )
        self.assertEqual(
            user32.return_value.keybd_event.call_args_list,
            [
                call(0x27, 0, 0, 0),
                call(0x27, 0, 0x0002, 0),
                call(0x25, 0, 0, 0),
                call(0x25, 0, 0x0002, 0),
            ],
        )

    @patch("kunal_backend.desktop_actions._user32")
    def test_vertical_swipes_send_mouse_wheel_events(self, user32):
        self.assertEqual(
            dispatch_action("SCROLL_UP", platform_name="win32"), "Scrolled up"
        )
        self.assertEqual(
            dispatch_action("SCROLL_DOWN", platform_name="win32"),
            "Scrolled down",
        )
        self.assertEqual(
            user32.return_value.mouse_event.call_args_list,
            [call(0x0800, 0, 0, 120, 0), call(0x0800, 0, 0, -120, 0)],
        )

    def test_default_hand_mappings_use_mouse_controls(self):
        mappings, cooldown = load_config(str(Path(__file__).with_name("config.json")))
        dispatcher = GestureDispatcher(
            mappings, cooldown_seconds=cooldown, stable_frames=1
        )

        self.assertEqual(
            dispatcher.process("grab", 1.0),
            ("grab", "DRAG"),
        )
        self.assertEqual(mappings["point"], "POINTER")
        self.assertEqual(mappings["pinch"], "LEFT_CLICK")
        self.assertEqual(mappings["swipe_up"], "SCROLL_UP")
        self.assertEqual(mappings["swipe_down"], "SCROLL_DOWN")
        self.assertEqual(mappings["open_palm"], "RIGHT_CLICK")


if __name__ == "__main__":
    unittest.main()
