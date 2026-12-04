"""Regression coverage for zone re-entry and held-out static model training."""
import tempfile
import unittest
from pathlib import Path; import sys; sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from anu_vision.custom_gestures import CustomGestureRecognizer, GestureLibrary, extract_features, train_model
from kunal_backend.interaction_zone import AirRectangle, InteractionZone
from anu_vision.landmark_ml import train


class TrackingValidationTests(unittest.TestCase):
    def test_zone_requires_all_landmarks_and_continuous_presence(self):
        zone = InteractionZone({"enabled": True})
        hand = [(0.5, 0.4, 0)] * 21
        self.assertFalse(zone.check({"Left": hand}, 0)[0])
        self.assertTrue(zone.check({"Left": hand}, .5)[0])
        self.assertFalse(zone.check({"Left": hand, "Right": hand}, .6)[0])
        hand[-1] = (0.99, 0.4, 0)
        self.assertFalse(zone.check({"Left": hand}, 2)[0])
        self.assertFalse(zone.check({}, 3)[0])
        hand[-1] = hand[0]
        self.assertFalse(zone.check({"Left": hand}, 4)[0])

    def test_drs_requires_tracing_the_rectangle(self):
        air = AirRectangle()
        def pose(lx, rx, y):
            return {"L": [(lx,y,0)]*21, "R": [(rx,y,0)]*21}
        # Holding a wide pose cannot complete setup.
        for t in range(3):
            self.assertFalse(air.check(pose(.2,.8,.2),t)[0])
        self.assertIsNone(air.zone)
        for t, (left,right,y) in enumerate(((.48,.52,.2),(.3,.7,.2),
                (.2,.8,.22),(.2,.8,.5),(.22,.78,.71),(.35,.65,.7),(.48,.52,.7)),3):
            self.assertFalse(air.check(pose(left,right,y),t)[0])
        self.assertEqual(air.zone.rect,(.2,.2,.8,.71))
        self.assertFalse(air.check({},10)[0])
        hand = {"L": [(.5,.5,0)]*21}
        self.assertFalse(air.check(hand,11)[0])
        self.assertTrue(air.check(hand,12)[0])
        self.assertFalse(air.check({"L":[(.9,.5,0)]*21},13)[0])

    def test_models_round_trip_and_reject_unknown(self):
        rng = np.random.default_rng(42)
        positive, negative = rng.normal(size=(2,21,3))
        demos = [[pose+rng.normal(0,.005,(21,3)) for _ in range(10)]
                 for pose in (positive,negative,positive,negative)]
        labels = [False,True,False,True]
        model = train_model("static", [[extract_features(p) for p in demo]
                                       for demo,neg in zip(demos,labels) if not neg])
        model["classifier"] = train(demos,labels,.8)
        self.assertEqual(set(model["classifier"]["scores"]), {"Forest","MLP"})
        model["unknown_poses"] = [extract_features(negative)]
        with tempfile.TemporaryDirectory() as folder:
            library = GestureLibrary(Path(folder)/"gestures.json")
            item = library.save("Test","","static","DISPLAY_ONLY",model["samples"],model=model)
            loaded = CustomGestureRecognizer(GestureLibrary(library.path))
            self.assertEqual(loaded.classify("Left",positive)[0], "custom:"+item["id"])
            self.assertEqual(loaded.classify("Left",negative)[0], "unknown")
