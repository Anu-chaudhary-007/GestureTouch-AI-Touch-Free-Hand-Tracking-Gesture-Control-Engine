"""Focused tests for gesture recognition and mapping behavior."""

import json
import tempfile
import unittest
from pathlib import Path; import sys; sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from anu_vision.gesture_core import (
    ActionGate,
    GestureDispatcher,
    GestureRecognizer,
    MultiHandGestureController,
    GrabDragController,
    PointerSmoother,
    load_config,
)


def make_hand(extended):
    """Build synthetic landmarks with fingers either extended or curled."""
    points = [(0.5, 0.8, 0.0) for _ in range(21)]
    points[0] = (0.5, 0.9, 0.0)
    points[5] = (0.4, 0.6, 0.0)
    points[17] = (0.6, 0.6, 0.0)
    for tip, pip, is_extended in zip(
        (8, 12, 16, 20), (6, 10, 14, 18), extended
    ):
        points[pip] = (0.4, 0.55, 0.0)
        points[tip] = (0.4, 0.35 if is_extended else 0.65, 0.0)
    points[4] = (0.25, 0.6, 0.0)
    return points


class GestureCoreTests(unittest.TestCase):
    def test_grab_drag_starts_after_stable_pose_and_releases_on_open(self):
        controller = GrabDragController(stable_frames=3, release_after=0.15)

        self.assertIsNone(controller.update(True, 1.0))
        self.assertIsNone(controller.update(True, 1.03))
        self.assertEqual(controller.update(True, 1.06), "LEFT_BUTTON_DOWN")
        self.assertTrue(controller.dragging)
        self.assertIsNone(controller.update(False, 1.10))
        self.assertEqual(controller.update(False, 1.26), "LEFT_BUTTON_UP")
        self.assertFalse(controller.dragging)

    def test_cancel_grab_drag_releases_immediately(self):
        controller = GrabDragController(stable_frames=1)
        self.assertEqual(controller.update(True, 1.0), "LEFT_BUTTON_DOWN")
        self.assertEqual(controller.cancel(), "LEFT_BUTTON_UP")
        self.assertIsNone(controller.update(False, 1.1))

    def test_pointer_smoother_interpolates_and_resets(self):
        smoother = PointerSmoother(alpha=0.5)
        self.assertEqual(smoother.update(0.2, 0.4), (0.2, 0.4))
        smoothed = smoother.update(0.6, 0.8)
        self.assertAlmostEqual(smoothed[0], 0.4)
        self.assertAlmostEqual(smoothed[1], 0.6)

        smoother.reset()
        self.assertEqual(smoother.update(0.9, 0.1), (0.9, 0.1))

    def test_pointer_smoother_validates_alpha(self):
        with self.assertRaises(ValueError):
            PointerSmoother(alpha=0)

    def test_action_gate_pauses_and_waits_for_neutral_after_resume(self):
        gate = ActionGate()
        event = [("Left", "open_palm", "PAUSE")]

        gate.toggle()
        self.assertTrue(gate.paused)
        self.assertEqual(gate.filter_events({"Left": "open_palm"}, event), [])

        gate.toggle()
        self.assertFalse(gate.paused)
        self.assertEqual(gate.filter_events({"Left": "open_palm"}, event), [])
        self.assertEqual(gate.filter_events({"Left": None}, []), [])
        self.assertEqual(gate.filter_events({"Left": "open_palm"}, event), event)

    def test_recognizes_open_palm_and_grab(self):
        recognizer = GestureRecognizer()
        self.assertEqual(
            recognizer.classify(make_hand((True, True, True, True)), 1.0),
            "open_palm",
        )
        self.assertEqual(
            recognizer.classify(make_hand((False, False, False, False)), 2.0),
            "grab",
        )

    def test_recognizes_pinch(self):
        points = make_hand((True, True, True, True))
        points[4] = points[8]
        self.assertEqual(GestureRecognizer().classify(points, 1.0), "pinch")

    def test_swipe_direction(self):
        recognizer = GestureRecognizer()
        points = make_hand((True, True, True, True))
        recognizer.classify(points, 1.0)
        points[0] = (0.85, 0.9, 0.0)
        self.assertEqual(recognizer.classify(points, 1.2), "swipe_right")

    def test_vertical_swipe_direction(self):
        up_recognizer = GestureRecognizer()
        points = make_hand((True, True, True, True))
        up_recognizer.classify(points, 1.0)
        points[0] = (0.5, 0.55, 0.0)
        self.assertEqual(up_recognizer.classify(points, 1.2), "swipe_up")

        down_recognizer = GestureRecognizer()
        points[0] = (0.5, 0.2, 0.0)
        down_recognizer.classify(points, 1.0)
        points[0] = (0.5, 0.55, 0.0)
        self.assertEqual(down_recognizer.classify(points, 1.2), "swipe_down")

    def test_dispatch_requires_stability_and_release_before_retrigger(self):
        dispatcher = GestureDispatcher({"point": "POINTER"}, stable_frames=2)
        self.assertIsNone(dispatcher.process("point", 1.0))
        self.assertEqual(dispatcher.process("point", 1.1), ("point", "POINTER"))
        self.assertIsNone(dispatcher.process("point", 1.2))
        dispatcher.process(None, 1.3)
        self.assertIsNone(dispatcher.process("point", 1.31))
        dispatcher.process(None, 1.4)
        dispatcher.process(None, 1.5)
        dispatcher.process(None, 1.6)
        self.assertIsNone(dispatcher.process("point", 1.7))
        self.assertEqual(dispatcher.process("point", 1.8), ("point", "POINTER"))

    def test_noisy_release_does_not_retrigger_action(self):
        dispatcher = GestureDispatcher(
            {"open_palm": "RIGHT_CLICK"},
            cooldown_seconds=0,
            stable_frames=1,
            release_frames=3,
        )
        self.assertEqual(
            dispatcher.process("open_palm", 1.0),
            ("open_palm", "RIGHT_CLICK"),
        )
        dispatcher.process(None, 1.1)
        self.assertIsNone(dispatcher.process("open_palm", 1.2))
        dispatcher.process(None, 1.3)
        dispatcher.process(None, 1.4)
        dispatcher.process(None, 1.5)
        self.assertEqual(
            dispatcher.process("open_palm", 1.6),
            ("open_palm", "RIGHT_CLICK"),
        )

    def test_two_hands_recognize_and_dispatch_independently(self):
        controller = MultiHandGestureController(
            {"open_palm": "PAUSE"}, stable_frames=2
        )
        hands = {
            "Left": make_hand((True, True, True, True)),
            "Right": make_hand((True, True, True, True)),
        }
        recognized, events = controller.process(hands, 1.0)
        self.assertEqual(recognized, {"Left": "open_palm", "Right": "open_palm"})
        self.assertEqual(events, [])

        _, events = controller.process(hands, 1.1)
        self.assertEqual(
            events,
            [
                ("Left", "open_palm", "PAUSE"),
                ("Right", "open_palm", "PAUSE"),
            ],
        )

    def test_missing_hand_rearms_only_that_hand(self):
        controller = MultiHandGestureController(
            {"open_palm": "PAUSE"},
            cooldown_seconds=0,
            stable_frames=1,
        )
        left = {"Left": make_hand((True, True, True, True))}
        right = {"Right": make_hand((True, True, True, True))}
        _, first_events = controller.process(left | right, 1.0)
        self.assertEqual(len(first_events), 2)

        _, events_without_left = controller.process(right, 1.1)
        self.assertEqual(events_without_left, [])
        controller.process(right, 1.11)
        controller.process(right, 1.12)
        _, left_returned = controller.process(left | right, 1.2)
        self.assertEqual(left_returned, [("Left", "open_palm", "PAUSE")])

    def test_load_config_validates_and_converts_cooldown(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text(
                json.dumps({"mappings": {"pinch": "SELECT"}, "cooldownMs": 500}),
                encoding="utf-8",
            )
            mappings, cooldown = load_config(str(path))
        self.assertEqual(mappings, {"pinch": "SELECT"})
        self.assertEqual(cooldown, 0.5)


if __name__ == "__main__":
    unittest.main()
