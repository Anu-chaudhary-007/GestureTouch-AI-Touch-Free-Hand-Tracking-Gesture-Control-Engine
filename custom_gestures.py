"""Local storage and normalized landmark features for Gesture Studio."""

from __future__ import annotations

from anu_vision import landmark_ml
import json
import math
import re
import uuid
import time
from statistics import median
from collections import defaultdict, deque
from pathlib import Path
from typing import Iterable, Sequence

Point = Sequence[float]
CUSTOM_ACTIONS = {
    "DISPLAY_ONLY", "LEFT_CLICK", "RIGHT_CLICK", "DOUBLE_CLICK",
    "SCROLL_UP", "SCROLL_DOWN", "SWITCH_WINDOW", "MINIMIZE_WINDOW",
    "VOLUME_UP", "VOLUME_DOWN", "SCREENSHOT", "COPY", "PASTE", "CUT",
    "UNDO", "REDO", "SELECT_ALL", "ZOOM_IN", "ZOOM_OUT", "NEXT_SLIDE",
    "PREVIOUS_SLIDE", "MUTE", "MEDIA_PLAY_PAUSE", "MEDIA_NEXT", "MEDIA_PREVIOUS",
    "MAXIMIZE_WINDOW", "SHOW_DESKTOP", "BROWSER_BACK", "BROWSER_FORWARD",
    "BROWSER_REFRESH", "OPEN_TASKVIEW", "OPEN_CAMERA", "TAKE_PHOTO",
    "OPEN_CALCULATOR", "OPEN_FILE_EXPLORER", "SAVE_DOCUMENT", "NEW_TAB", "FIND",
}


def extract_features(points: Sequence[Point], motion=None) -> list[float]:
    """Return wrist-relative, palm-scale and palm-rotation normalized XYZ."""
    if len(points) != 21:
        raise ValueError("Expected 21 hand landmarks")
    wrist = points[0]
    vx = (points[17][0] - points[5][0], points[17][1] - points[5][1])
    scale = math.hypot(*vx)
    if scale < 1e-6:
        raise ValueError("Hand landmarks have an invalid palm scale")
    ux = (vx[0] / scale, vx[1] / scale)
    uy = (-ux[1], ux[0])
    features: list[float] = []
    for point in points:
        dx, dy = point[0] - wrist[0], point[1] - wrist[1]
        features.extend(((dx * ux[0] + dy * ux[1]) / scale,
                         (dx * uy[0] + dy * uy[1]) / scale,
                         (point[2] - wrist[2]) / scale))
    if motion is not None:
        features.extend((motion[0] / scale, motion[1] / scale, motion[2] / scale))
    return features


SAMPLE_INTERVAL = 0.1


def frame_distance(a, b):
    pose = math.sqrt(sum((x-y)**2 for x, y in zip(a[:63], b[:63])) / 63)
    if len(a) == 66:
        motion = math.dist(a[63:], b[63:])
        return math.hypot(pose, motion)
    return pose


def train_model(kind, examples):
    """Fit a class centroid and acceptance radius from independent demonstrations."""
    width = 63 if kind == "static" else 66
    if kind not in ("static", "dynamic") or len(examples) < 2:
        raise ValueError("Record at least two examples before training.")
    if any(len(example) < 8 or any(len(frame) != width or
           not all(math.isfinite(v) for v in frame) for frame in example)
           for example in examples):
        raise ValueError("Each example needs at least eight valid frames.")
    count = 1 if kind == "static" else int(median(map(len, examples)))
    aligned = ([[list(map(median, zip(*example)))] for example in examples]
               if kind == "static" else
               [CustomGestureRecognizer._resample(example, count) for example in examples])
    prototype = [list(map(median, zip(*poses))) for poses in zip(*aligned)]
    errors = [sum(frame_distance(a, b) for a, b in zip(seq, prototype))
              / count for seq in aligned]
    radius = min(0.20, max(0.08, max(errors) * 1.5))
    return {"samples": prototype, "radius": radius, "example_count": len(examples)}


class GestureLibrary:
    """Versioned local gesture recordings stored beside the app config."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.gestures: list[dict] = []
        self.load()

    def load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data.get("schemaVersion") == 1 and isinstance(data.get("gestures"), list):
                self.gestures = [g for g in data["gestures"] if self._valid(g)]
            else:
                self.gestures = []
        except (OSError, json.JSONDecodeError, AttributeError):
            self.gestures = []
        return list(self.gestures)

    @staticmethod
    def _valid(item: dict) -> bool:
        if not (isinstance(item, dict) and isinstance(item.get("id"), str)
                and isinstance(item.get("name"), str)
                and item.get("kind") in ("static", "dynamic")
                and item.get("action", "DISPLAY_ONLY") in CUSTOM_ACTIONS
                and isinstance(item.get("samples"), list) and item["samples"]):
            return False
        actions = item.get("actions", [item.get("action", "DISPLAY_ONLY")])
        if (not isinstance(actions, list) or not actions or
                not all(isinstance(a, str) and a in CUSTOM_ACTIONS for a in actions)
                or not isinstance(item.get("enabled", True), bool)):
            return False
        width = 63 if item["kind"] == "static" else 66
        return all(isinstance(frame, list) and len(frame) == width
                   and all(isinstance(value, (int, float)) and math.isfinite(value)
                           for value in frame) for frame in item["samples"])

    def save(self, name: str, description: str, kind: str,
             action: str,
             samples: Iterable[Sequence[float]], *, model=None) -> dict:
        name = name.strip()
        if not name:
            raise ValueError("Enter a gesture name")
        if kind not in ("static", "dynamic"):
            raise ValueError("Choose static or dynamic")
        if action not in CUSTOM_ACTIONS:
            raise ValueError("Choose a supported action")
        frames = [list(map(float, frame)) for frame in samples]
        width = 63 if kind == "static" else 66
        if (model is None and len(frames) < 8) or not frames or any(len(frame) != width for frame in frames):
            raise ValueError("Record at least 8 valid hand frames")
        safe_id = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "gesture"
        item = {"id": f"{safe_id}_{uuid.uuid4().hex[:8]}", "name": name,
                "description": description.strip(), "kind": kind,
                "action": action, "samples": frames}
        if model is not None:
            if "classifier" in model:
                item["classifier"] = model["classifier"]
                item["unknown_poses"] = model.get("unknown_poses", [])
            item.update(radius=model["radius"], example_count=model["example_count"])
        self.gestures.append(item)
        self._write()
        return item

    def update_mapping(self, gesture_id, *, actions=None, enabled=None):
        self.load()
        item = next((g for g in self.gestures if g["id"] == gesture_id), None)
        if item is None:
            raise ValueError("This gesture is no longer in the library.")
        changes = {}
        if actions is not None:
            if not actions or any(a not in CUSTOM_ACTIONS for a in actions):
                raise ValueError("Choose at least one supported action.")
            changes.update(actions=list(actions), action=actions[0])
        if enabled is not None:
            changes["enabled"] = enabled
        item.update(changes)
        self._write()
        return item

    def delete(self, gesture_id: str) -> None:
        self.gestures = [g for g in self.gestures if g["id"] != gesture_id]
        self._write()

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(self.path.suffix + ".tmp")
        temp.write_text(json.dumps({"schemaVersion": 1, "gestures": self.gestures},
                                   indent=2), encoding="utf-8")
        temp.replace(self.path)


class CustomGestureRecognizer:
    """Small template recognizer for saved static and temporal gestures."""

    def __init__(self, library: GestureLibrary):
        self.library = library
        self.confidence = .8
        self.models = {g["id"]: landmark_ml.restore(g["classifier"]) for g in library.gestures
                       if "classifier" in g}
        self.reset_tracking()

    def reset_tracking(self):
        self._history = defaultdict(lambda: deque(maxlen=48))
        self._last_wrist = {}
        self._timed_history = defaultdict(lambda: deque(maxlen=48))
        self._sample_time = {}
        self._sample_wrist = {}

    @staticmethod
    def _distance(a: Sequence[float], b: Sequence[float]) -> float:
        return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)) / max(1, len(a)))

    def classify(self, hand_id: str, points: Sequence[Point]) -> tuple[str, str] | None:
        if not self.library.gestures:
            return None
        wrist = points[0]
        previous = self._last_wrist.get(hand_id)
        motion = ((0.0, 0.0, 0.0) if previous is None else
                  (wrist[0] - previous[0], wrist[1] - previous[1], wrist[2] - previous[2]))
        self._last_wrist[hand_id] = wrist
        try:
            pose_feature = extract_features(points)
            scale = math.dist(points[5][:2], points[17][:2])
            dynamic_feature = pose_feature + [v/scale for v in motion]
        except ValueError:
            return None
        history = self._history[hand_id]
        history.append(dynamic_feature)
        now = time.monotonic()
        elapsed = now - self._sample_time.get(hand_id, float("-inf"))
        if elapsed >= SAMPLE_INTERVAL:
            if elapsed > SAMPLE_INTERVAL * 3:
                self._timed_history[hand_id].clear()
                self._sample_wrist.pop(hand_id, None)
            prior = self._sample_wrist.get(hand_id, wrist)
            delta = tuple(a - b for a, b in zip(wrist, prior))
            self._timed_history[hand_id].append(pose_feature + [v/scale for v in delta])
            self._sample_wrist[hand_id] = wrist
            self._sample_time[hand_id] = now
        best = None
        explicit_unknown = False
        engineered = None
        for gesture in self.library.gestures:
            if not gesture.get("enabled", True):
                continue
            if gesture["id"] in self.models:
                if engineered is None:
                    engineered = landmark_ml.features(points).reshape(1,-1)
                probability = landmark_ml.confidence(gesture["classifier"]["name"], self.models[gesture["id"]], engineered)[0]
                if probability < self.confidence:
                    if any(self._distance(pose_feature, example) <= .12
                           for example in gesture.get("unknown_poses", [])):
                        explicit_unknown = True
                    continue
            frames = gesture["samples"]
            if gesture["kind"] == "static":
                distances = [self._distance(pose_feature, frame) for frame in frames]
                score = sum(distances) / len(distances)
                threshold = 0.16
            else:
                window_size = min(48, len(frames))
                sequence = self._timed_history[hand_id] if "radius" in gesture else history
                if len(sequence) < window_size:
                    continue
                window = list(sequence)[-window_size:]
                template = self._resample(frames, len(window))
                distance = frame_distance if "radius" in gesture else self._distance
                score = sum(distance(a, b) for a, b in zip(window, template)) / len(window)
                threshold = 0.13
            threshold = gesture.get("radius", threshold)
            if score <= threshold and (best is None or score < best[0]):
                best = (score, f"custom:{gesture['id']}")
        if best:
            return best[1], f"{best[0]:.3f}"
        return ("unknown", "0") if explicit_unknown else None

    @staticmethod
    def _resample(frames: Sequence[Sequence[float]], count: int) -> list[list[float]]:
        if count <= 1 or len(frames) <= 1:
            return [list(frames[0])]
        result = []
        for i in range(count):
            pos = i * (len(frames) - 1) / (count - 1)
            lo, hi = int(pos), min(len(frames) - 1, int(pos) + 1)
            frac = pos - lo
            result.append([a * (1 - frac) + b * frac
                           for a, b in zip(frames[lo], frames[hi])])
        return result
