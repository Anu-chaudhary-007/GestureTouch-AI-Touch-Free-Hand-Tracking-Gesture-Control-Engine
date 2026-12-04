"""Webcam demo for touchless hand_gesture control."""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional, Set
from urllib.error import URLError
from urllib.request import urlopen

import cv2
import mediapipe as mp
import numpy as np; sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kunal_backend.desktop_actions import dispatch_action, move_pointer
from anu_vision.gesture_core import (
    GestureRecognizer,
    ActionGate,
    DualHandGestureRecognizer,
    GrabDragController,
    HoldRepeatController,
    LongHoldDetector,
    MultiHandGestureController,
    PalmSlapDetector,
    PalmToFistDetector,
    PointerSmoother,
    TwoFingerSwipeDetector,
    TwoHandPinchZoom,
    load_config,
)

CONFIG_PATH     = Path(__file__).with_name("config.json")
SETTINGS_SCRIPT = Path(__file__).resolve().parent.parent / "aditya_frontend" / "settings_ui.py"
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)

# Gestures that trigger once on first detection then repeat while held
HOLD_REPEAT_GESTURES = {"thumb_up", "thumb_down"}

# Gaming mode override map
GAMING_MAP = {
    "swipe_up":       "ARROW_UP",
    "swipe_down":     "ARROW_DOWN",
    "swipe_left":     "ARROW_LEFT",
    "swipe_right":    "ARROW_RIGHT",
    "point":          "ARROW_UP",
    "two_fingers_up": "ARROW_UP",
    "grab":           "ARROW_DOWN",
    "open_palm":      "ARROW_LEFT",
    "pinch":          "ARROW_RIGHT",
}

GESTURE_DISPLAY = {
    "point":               "Point (index up)",
    "pinch":               "Pinch",
    "open_palm":           "Open Palm",
    "grab":                "Grab / Fist",
    "swipe_left":          "Swipe Left",
    "swipe_right":         "Swipe Right",
    "swipe_up":            "Swipe Up",
    "swipe_down":          "Swipe Down",
    "two_fingers_up":      "Two Fingers Up",
    "three_fingers_up":    "Three Fingers Up",
    "four_fingers_up":     "Four Fingers Up",
    "thumb_up":            "Thumb Up",
    "thumb_down":          "Thumb Down",
    "two_finger_pinch":    "Two-Finger Pinch",
    "finger_snap":         "Finger Snap",
    "hand_wave":           "Hand Wave",
    "rotate_wrist_left":   "Rotate Wrist Left",
    "rotate_wrist_right":  "Rotate Wrist Right",
    "move_left":           "Move Hand Left",
    "move_right":          "Move Hand Right",
    "move_up":             "Move Hand Up",
    "move_down":           "Move Hand Down",
    "move_closer":         "Move Hand Closer",
    "move_farther":        "Move Hand Farther",
    "both_hands_pinch_in": "Both Hands Pinch In",
    "both_hands_pinch_out":"Both Hands Pinch Out",
    "both_hands_open":     "Both Hands Open",
    "both_hands_grab":     "Both Hands Grab",
    "pinch_zoom_in":       "Pinch Zoom In (2 index fingers spread)",
    "pinch_zoom_out":      "Pinch Zoom Out (2 index fingers close)",
    "palm_to_fist":        "Palm → Fist  (open hand, close fast)",
    "two_finger_slap_left":  "V-sign Slap Left  (switch window back)",
    "two_finger_slap_right": "V-sign Slap Right  (switch window forward)",
    "palm_slap_up":          "Palm Slap Up  (scroll up)",
    "palm_slap_down":        "Palm Slap Down  (scroll down)",
    "pinch_hold":            "Pinch Hold  (hold pinch 0.8s = right click)",
    "circle_clockwise":    "Clockwise circle (volume up)",
    "circle_counterclockwise":  "Counterclockwise circle (volume down)",
}


# ---------------------------------------------------------------------------
# Model download
# ---------------------------------------------------------------------------

def get_model_path() -> Path:
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    path  = local / "TouchlessGesture" / "hand_landmarker.task"
    if path.is_file():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".task.download")
    try:
        with urlopen(MODEL_URL, timeout=30) as r:
            with tmp.open("wb") as f:
                shutil.copyfileobj(r, f)
        tmp.replace(path)
    except (OSError, URLError) as exc:
        raise RuntimeError(
            "Could not download the hand-tracking model. "
            "Check your internet connection."
        ) from exc
    return path


# ---------------------------------------------------------------------------
# Config reload
# ---------------------------------------------------------------------------

def reload_config(config_path: Path):
    """Returns (mappings, cooldown_sec, gaming_mode, disabled_set, controller)."""
    try:
        with open(config_path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        data = {}

    raw = data.get("mappings", {
        "point": "POINTER", "pinch": "LEFT_CLICK",
        "open_palm": "RIGHT_CLICK", "grab": "DRAG",
        "swipe_left": "PREVIOUS_SLIDE", "swipe_right": "NEXT_SLIDE",
        "swipe_up": "SCROLL_UP", "swipe_down": "SCROLL_DOWN",
        "pinch_zoom_in": "ZOOM_IN", "pinch_zoom_out": "ZOOM_OUT",
    })
    cooldown_ms  = float(data.get("cooldownMs", 250))
    gaming_mode  = bool(data.get("gamingMode", False))
    disabled     = set(data.get("disabled", []))

    effective = dict(raw)
    if gaming_mode:
        effective.update(GAMING_MAP)

    controller = MultiHandGestureController(
        effective,
        cooldown_seconds=cooldown_ms / 1000,
        disabled=disabled,
    )
    return effective, cooldown_ms / 1000, gaming_mode, disabled, controller


# ---------------------------------------------------------------------------
# Draw helpers
# ---------------------------------------------------------------------------

def draw_pointer_zone(frame: np.ndarray, margin: float = 0.20) -> None:
    """Draw a dashed rectangle showing the active pointer control zone."""
    h, w = frame.shape[:2]
    x1 = int(margin * w)
    y1 = int(margin * h)
    x2 = int((1.0 - margin) * w)
    y2 = int((1.0 - margin) * h)

    # Dashed rectangle: draw short segments
    color  = (80, 200, 255)
    dash   = 12
    gap    = 6
    thick  = 1

    def _dashes(p1, p2):
        lx, ly = p2[0] - p1[0], p2[1] - p1[1]
        length = max(1, int((lx**2 + ly**2) ** 0.5))
        step   = dash + gap
        for start in range(0, length, step):
            end = min(start + dash, length)
            sx  = p1[0] + int(lx * start / length)
            sy  = p1[1] + int(ly * start / length)
            ex  = p1[0] + int(lx * end   / length)
            ey  = p1[1] + int(ly * end   / length)
            cv2.line(frame, (sx, sy), (ex, ey), color, thick, cv2.LINE_AA)

    _dashes((x1, y1), (x2, y1))  # top
    _dashes((x2, y1), (x2, y2))  # right
    _dashes((x2, y2), (x1, y2))  # bottom
    _dashes((x1, y2), (x1, y1))  # left

    cv2.putText(frame, "POINTER ZONE", (x1 + 4, y1 - 5),
                cv2.FONT_HERSHEY_SIMPLEX, 0.32, color, 1, cv2.LINE_AA)


def draw_hand(frame, landmarks, hand_id, connections) -> None:
    h, w = frame.shape[:2]
    for c in connections:
        s, e = landmarks[c.start], landmarks[c.end]
        cv2.line(frame, (int(s.x*w), int(s.y*h)), (int(e.x*w), int(e.y*h)),
                 (80, 220, 80), 2)
    for lm in landmarks:
        cv2.circle(frame, (int(lm.x*w), int(lm.y*h)), 4, (40, 80, 255), -1)
    wrist = landmarks[0]
    cv2.putText(frame, hand_id,
                (int(wrist.x*w), max(24, int(wrist.y*h)-12)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 220, 60), 2)


def _alpha_rect(frame, x1, y1, x2, y2, bgr, alpha=0.78):
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(frame.shape[1]-1, x2), min(frame.shape[0]-1, y2)
    if x2 <= x1 or y2 <= y1:
        return
    roi = frame[y1:y2, x1:x2]
    cv2.addWeighted(np.full_like(roi, bgr), alpha, roi, 1-alpha, 0, roi)
    frame[y1:y2, x1:x2] = roi


# ---------------------------------------------------------------------------
# Settings button
# ---------------------------------------------------------------------------

_BTN_W, _BTN_H = 130, 42
_BTN_GAP = 10


def draw_settings_button(frame: np.ndarray, hovered: bool, gaming_on: bool) -> tuple:
    fh, fw = frame.shape[:2]
    x2 = fw - _BTN_GAP
    y1 = _BTN_GAP
    x1 = x2 - _BTN_W
    y2 = y1 + _BTN_H

    _alpha_rect(frame, x1, y1, x2, y2,
                (80, 60, 190) if hovered else (35, 28, 90), 0.88)
    bdr = (255, 200, 80) if gaming_on else (160, 110, 255)
    cv2.rectangle(frame, (x1, y1), (x2, y2), bdr, 2, cv2.LINE_AA)

    # Gear icon
    cx, cy = x1 + 20, (y1 + y2) // 2
    cv2.circle(frame, (cx, cy), 8, bdr, 2, cv2.LINE_AA)
    cv2.circle(frame, (cx, cy), 3, bdr, -1)
    for a in range(0, 360, 45):
        r = math.radians(a)
        cv2.circle(frame, (int(cx + 12*math.cos(r)), int(cy + 12*math.sin(r))), 2, bdr, -1)

    (tw, th), _ = cv2.getTextSize("SETTINGS", cv2.FONT_HERSHEY_SIMPLEX, 0.46, 1)
    cv2.putText(frame, "SETTINGS", (x1+36, (y1+y2)//2 + th//2),
                cv2.FONT_HERSHEY_SIMPLEX, 0.46, (255, 255, 255), 1, cv2.LINE_AA)

    if gaming_on:
        (bw, bh), _ = cv2.getTextSize("GAMING ON", cv2.FONT_HERSHEY_SIMPLEX, 0.32, 1)
        _alpha_rect(frame, x1, y2+1, x2, y2+bh+6, (20, 100, 20), 0.85)
        cv2.putText(frame, "GAMING ON", (x1+(_BTN_W-bw)//2, y2+bh+2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.32, (100, 255, 100), 1, cv2.LINE_AA)
    else:
        cv2.putText(frame, "press S", (x1+38, y2+13),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.33, bdr, 1, cv2.LINE_AA)

    return (x1, y1, x2, y2)


# ---------------------------------------------------------------------------
# Gesture guide panel  — slides up (collapsed) / down (expanded)
# ---------------------------------------------------------------------------

class GuidePanel:
    """
    Slide-up / slide-down gesture guide drawn on the right side of the frame.
    Press G to toggle. The panel animates between collapsed (just a tab showing)
    and fully expanded.
    """

    PANEL_W    = 285
    ROW_H      = 17
    PAD        = 9
    ANIM_SPEED = 30   # pixels per frame to animate

    def __init__(self) -> None:
        self._expanded   = True
        self._anim_y     = 0      # current top offset from target (for animation)
        self._tab_h      = 22     # height of the collapsed "show guide ▲" tab

    def toggle(self) -> None:
        self._expanded = not self._expanded

    @property
    def expanded(self) -> bool:
        return self._expanded

    def draw(self, frame: np.ndarray, mappings: dict,
             gaming_on: bool, disabled: Set[str]) -> None:
        fh, fw = frame.shape[:2]
        px1 = fw - self.PANEL_W - _BTN_GAP
        px2 = fw - _BTN_GAP

        active = [
            (g, a) for g, a in mappings.items()
            if a not in ("NONE", "", "DISPLAY_ONLY") and g not in disabled
        ]

        full_h = (self.PAD * 2
                  + self.ROW_H * (len(active) + 2)
                  + 14)

        # Target Y of the panel top (below settings button area)
        base_y = _BTN_H + _BTN_GAP * 3

        if self._expanded:
            py1 = base_y
            py2 = py1 + full_h
            _alpha_rect(frame, px1, py1, px2, py2, (8, 8, 35), 0.84)
            bdr = (80, 180, 80) if gaming_on else (90, 70, 180)
            cv2.rectangle(frame, (px1, py1), (px2, py2), bdr, 1, cv2.LINE_AA)

            # Header
            hdr = "GAMING MODE  (arrow keys)" if gaming_on else "GESTURE  ->  ACTION"
            hcol = (80, 220, 80) if gaming_on else (160, 120, 255)
            cv2.putText(frame, hdr,
                        (px1+self.PAD, py1+self.PAD+self.ROW_H),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.37, hcol, 1, cv2.LINE_AA)
            cv2.line(frame,
                     (px1+self.PAD, py1+self.PAD+self.ROW_H+3),
                     (px2-self.PAD, py1+self.PAD+self.ROW_H+3),
                     (60, 50, 120), 1)

            y = py1 + self.PAD + self.ROW_H * 2 + 8
            font = cv2.FONT_HERSHEY_SIMPLEX
            for gkey, action in active:
                if y + self.ROW_H > py2:
                    break
                label = GESTURE_DISPLAY.get(gkey, gkey)
                astr  = action.replace("_", " ")
                cv2.putText(frame, label, (px1+self.PAD, y),
                            font, 0.34, (180, 220, 255), 1, cv2.LINE_AA)
                (aw, _), _ = cv2.getTextSize(astr, font, 0.34, 1)
                acol = (80, 220, 160) if gaming_on else (80, 220, 255)
                cv2.putText(frame, astr, (px2-self.PAD-aw, y),
                            font, 0.34, acol, 1, cv2.LINE_AA)
                y += self.ROW_H

            # Collapse tab at bottom
            cv2.putText(frame, "G: collapse ^",
                        (px1+self.PAD, py2-4),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.29, (120, 90, 180), 1, cv2.LINE_AA)
        else:
            # Collapsed: just a small tab at the right edge
            tab_y1 = base_y
            tab_y2 = tab_y1 + self._tab_h
            _alpha_rect(frame, px1, tab_y1, px2, tab_y2, (20, 15, 60), 0.88)
            bdr = (80, 180, 80) if gaming_on else (90, 70, 180)
            cv2.rectangle(frame, (px1, tab_y1), (px2, tab_y2), bdr, 1, cv2.LINE_AA)
            cv2.putText(frame, "G: show guide v",
                        (px1+self.PAD, tab_y1+14),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.30, bdr, 1, cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Status bar
# ---------------------------------------------------------------------------

def draw_status(frame, recognized, last_action, latency, fps,
                paused, gaming_on) -> None:
    mode_text  = "GAMING" if gaming_on else ("PAUSED" if paused else "ACTIVE")
    mode_color = ((80,220,80) if gaming_on
                  else ((0,165,255) if paused else (40,220,40)))
    gestures = (", ".join(f"{h}:{g or '?'}" for h, g in recognized.items())
                or "none")

    lines = [
        (f"Control: {mode_text}",
         (14, 28), mode_color, 0.52, 2),
        (f"Gesture: {gestures}",
         (14, 52), (40, 220, 40), 0.44, 1),
        (f"Action : {last_action}",
         (14, 72), (255, 220, 60), 0.44, 1),
        ("P:pause  S:settings  G:guide  F:full  Q:quit",
         (14, frame.shape[0]-10), (180, 180, 180), 0.34, 1),
    ]
    for text, pos, color, scale, thick in lines:
        cv2.putText(frame, text, (pos[0]+1, pos[1]+1),
                    cv2.FONT_HERSHEY_SIMPLEX, scale, (0,0,0), thick+1, cv2.LINE_AA)
        cv2.putText(frame, text, pos,
                    cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Mouse state
# ---------------------------------------------------------------------------

class _Mouse:
    x: int = 0
    y: int = 0
    clicked: bool = False

def _make_cb(m: _Mouse):
    def cb(event, x, y, flags, param):
        m.x = x; m.y = y
        if event == cv2.EVENT_LBUTTONDOWN:
            m.clicked = True
    return cb

def _in_rect(px, py, rect) -> bool:
    x1, y1, x2, y2 = rect
    return x1 <= px <= x2 and y1 <= py <= y2


# ---------------------------------------------------------------------------
# Settings subprocess
# ---------------------------------------------------------------------------

_settings_proc: Optional[subprocess.Popen] = None

def open_settings(config_path: Path) -> None:
    global _settings_proc
    if _settings_proc is not None and _settings_proc.poll() is None:
        return
    # DETACHED_PROCESS lets the child own its own window station so tkinter
    # can create GUI windows normally. CREATE_NO_WINDOW was silently hiding
    # the tkinter window on many Windows + Python builds.
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        flags = 0
    _settings_proc = subprocess.Popen(
        [sys.executable, str(SETTINGS_SCRIPT), str(config_path)],
        creationflags=flags,
    )


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def run(camera_index: int, config_path: Path) -> None:
    from kunal_backend.interaction_zone import InteractionZone

    def load_zone():
        try:
            data = json.loads(config_path.read_text(encoding="utf8"))
        except (ValueError, OSError):
            data = {}
        return InteractionZone(data.get("calibration", {}).get("interactionZone", {}))

    zone = load_zone()
    entry_pose = None
    entering = True
    mappings, cooldown_sec, gaming_mode, disabled, controller = reload_config(config_path)
    config_mtime = config_path.stat().st_mtime if config_path.exists() else 0.0

    action_gate      = ActionGate()
    pointer_smoother = PointerSmoother()
    grab_drag        = GrabDragController()
    dual_rec         = DualHandGestureRecognizer()
    zoom_rec         = TwoHandPinchZoom()
    hold_rep         = HoldRepeatController(repeat_interval=0.8)
    palm_fist        = PalmToFistDetector()
    palm_slap        = PalmSlapDetector()
    long_hold        = LongHoldDetector(gesture="pinch", hold_time=0.8)
    two_finger_swipe = TwoFingerSwipeDetector()
    guide_panel      = GuidePanel()
    model_path       = get_model_path()

    fullscreen  = False
    mouse       = _Mouse()
    last_action = "Waiting for a gesture"

    capture = cv2.VideoCapture(camera_index)
    if not capture.isOpened():
        capture.release()
        raise RuntimeError(
            f"Could not open camera {camera_index}. "
            "Check connection or pass --camera N."
        )

    vision      = mp.tasks.vision
    connections = vision.HandLandmarksConnections.HAND_CONNECTIONS
    fps = 0.0
    last_frame_at: Optional[float] = None
    last_ts_ms      = 0
    last_latency_ms = 0.0
    win_name        = "Touchless Gesture Control"

    try:
        opts = vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.6,
            min_hand_presence_confidence=0.6,
            min_tracking_confidence=0.6,
        )
        with vision.HandLandmarker.create_from_options(opts) as hands:
            cv2.namedWindow(win_name, cv2.WINDOW_NORMAL)
            cv2.resizeWindow(win_name, 920, 580)
            try:
                cv2.setWindowProperty(win_name, cv2.WND_PROP_TOPMOST, 1)
            except cv2.error:
                pass
            cv2.setMouseCallback(win_name, _make_cb(mouse))

            while True:
                ok, frame = capture.read()
                if not ok:
                    raise RuntimeError("Camera frame capture failed.")

                frame      = cv2.flip(frame, 1)
                t_start    = time.perf_counter()
                rgb        = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                now        = time.monotonic()
                ts_ms      = max(time.monotonic_ns() // 1_000_000, last_ts_ms + 1)
                last_ts_ms = ts_ms

                img    = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                result = hands.detect_for_video(img, ts_ms)

                # ── Build hands_by_id with strict Left/Right labels ───────────
                # MediaPipe gives handedness per detected hand.
                # We enforce at most one "Left" and one "Right" — if two hands
                # have the same label (ambiguous detection), we keep only the
                # one with higher confidence to prevent double-firing.
                candidate: dict = {}
                for hi, hand in enumerate(result.hand_landmarks):
                    hness = result.handedness[hi]
                    if not hness:
                        continue
                    label = hness[0].category_name   # "Left" or "Right"
                    score = hness[0].score
                    if label in candidate:
                        # Keep the one with higher confidence
                        if score <= candidate[label][2]:
                            continue
                    points = [(lm.x, lm.y, lm.z) for lm in hand]
                    candidate[label] = (hand, points, score)

                hands_by_id: dict = {}
                for label, (hand, points, _) in candidate.items():
                    hands_by_id[label] = points
                    draw_hand(frame, hand, label, connections)

                allowed, status = zone.check(hands_by_id, now)
                if zone.enabled:
                    h,w = frame.shape[:2]
                    l,t,r,b = zone.rect
                    cv2.rectangle(frame,(int(l*w),int(t*h)),(int(r*w),int(b*h)),(80,190,240),2)
                    cv2.putText(frame,status,(8,h-16),cv2.FONT_HERSHEY_SIMPLEX,.45,(80,190,240),1)
                    if not allowed:
                        entering = True
                        if grab_drag.cancel():
                            dispatch_action("LEFT_BUTTON_UP")
                        hands_by_id = {}
                    else:
                        # Read the starting pose independently of the action controller.
                        pose = {hid: GestureRecognizer().classify(pts,now)
                                for hid,pts in hands_by_id.items()}
                        if entering:
                            entry_pose = pose
                            entering = False
                        if pose == entry_pose:
                            hands_by_id = {}
                        else:
                            entry_pose = None

                # ── Two-hand pinch-spread zoom ────────────────────────────────
                zoom_gest = zoom_rec.classify(hands_by_id, now)
                if zoom_gest and action_gate.ready and zoom_gest not in disabled:
                    zoom_action = mappings.get(zoom_gest)
                    if zoom_action and zoom_action not in ("NONE","DISPLAY_ONLY","POINTER","DRAG"):
                        try:
                            rs = dispatch_action(zoom_action)
                        except OSError as exc:
                            rs = str(exc)
                        last_action = f"Zoom: {GESTURE_DISPLAY.get(zoom_gest, zoom_gest)} -> {rs}"

                # ── Other dual-hand gestures ──────────────────────────────────
                dual = dual_rec.classify(hands_by_id)
                if dual and action_gate.ready and dual not in disabled:
                    da = mappings.get(dual)
                    if da and da not in ("NONE","DISPLAY_ONLY","POINTER","DRAG"):
                        try:
                            rs = dispatch_action(da)
                        except OSError as exc:
                            rs = str(exc)
                        last_action = f"Both: {GESTURE_DISPLAY.get(dual, dual)} -> {rs}"

                # ── Single-hand gestures ──────────────────────────────────────
                if action_gate.paused:
                    recognized: dict = {}
                    _, events = controller.process({}, now)
                else:
                    recognized, events = controller.process(hands_by_id, now)

                events = action_gate.filter_events(recognized, events)

                # ── Palm → Fist click detector ───────────────────────────────
                if action_gate.ready:
                    pf_events = palm_fist.update(recognized, now, disabled)
                    for hid, gesture, action in pf_events:
                        try:
                            rs = dispatch_action(action)
                        except OSError as exc:
                            rs = str(exc)
                        last_action = f"{hid}: {GESTURE_DISPLAY.get(gesture, gesture)} -> {rs}"

                # ── Long pinch hold → right click ─────────────────────────────
                if action_gate.ready:
                    lh_events = long_hold.update(recognized, now, disabled)
                    for hid, gesture, action in lh_events:
                        try:
                            rs = dispatch_action(action)
                        except OSError as exc:
                            rs = str(exc)
                        last_action = f"{hid}: {GESTURE_DISPLAY.get(gesture, gesture)} -> {rs}"

                # ── Two-finger V-sign swipe detector ─────────────────────────
                if action_gate.ready:
                    tf_events = two_finger_swipe.update(
                        recognized, hands_by_id, now, disabled,
                        mappings.get("two_fingers_up") if mappings.get("two_fingers_up") in ("OPEN_TASKVIEW", "SWITCH_WINDOW") else None
                    )
                    for hid, gesture, action in tf_events:
                        try:
                            rs = dispatch_action(action)
                        except OSError as exc:
                            rs = str(exc)
                        last_action = f"{hid}: {GESTURE_DISPLAY.get(gesture, gesture)} -> {rs}"

                # ── Palm slap up/down scroll detector ────────────────────────
                if action_gate.ready:
                    ps_events = palm_slap.update(
                        recognized, hands_by_id, now, disabled
                    )
                    for hid, gesture, action in ps_events:
                        try:
                            rs = dispatch_action(action)
                        except OSError as exc:
                            rs = str(exc)
                        last_action = f"{hid}: {GESTURE_DISPLAY.get(gesture, gesture)} -> {rs}"

                # ── Hold-repeat for volume gestures ───────────────────────────
                # Filter out gestures that are disabled or not in hold set
                active_hold = {g for g in HOLD_REPEAT_GESTURES if g not in disabled}
                if action_gate.ready and active_hold:
                    hold_events = hold_rep.update(
                        recognized, mappings, active_hold, now
                    )
                    # Don't double-fire if dispatcher already fired this frame
                    already_fired = {g for _, g, _ in events}
                    for hid, gesture, action in hold_events:
                        if gesture not in already_fired:
                            events.append((hid, gesture, action))

                # ── Drag / pointer ────────────────────────────────────────────
                grab_hands  = [h for h, g in recognized.items() if g == "grab"]
                drag_ev     = (grab_drag.update(len(grab_hands) == 1, now)
                               if action_gate.ready else grab_drag.cancel())

                point_hands = [h for h, g in recognized.items() if g == "point"]
                ptr_hand, ptr_lm = None, 8
                if action_gate.ready and grab_drag.dragging and len(grab_hands) == 1:
                    ptr_hand, ptr_lm = grab_hands[0], 9
                elif (action_gate.ready and len(point_hands) == 1
                      and not grab_hands and "point" not in disabled):
                    ptr_hand = point_hands[0]

                if ptr_hand:
                    ax, ay = hands_by_id[ptr_hand][ptr_lm][:2]
                    px, py = pointer_smoother.update(ax, ay)
                    try:
                        move_pointer(px, py)
                    except OSError as exc:
                        last_action = f"Pointer error: {exc}"
                else:
                    pointer_smoother.reset()

                if drag_ev:
                    events.append(("System", "grab_drag", drag_ev))

                for hid, gesture, action in events:
                    if gesture == "grab":
                        continue
                    if action in ("POINTER", "DRAG", "NONE", "DISPLAY_ONLY"):
                        continue
                    try:
                        rs = dispatch_action(action, gesture=gesture)
                    except OSError as exc:
                        rs = str(exc)
                    last_action = (
                        f"{hid}: {GESTURE_DISPLAY.get(gesture, gesture)} -> {rs}"
                    )

                # ── Timing ────────────────────────────────────────────────────
                last_latency_ms = (time.perf_counter() - t_start) * 1000
                if last_frame_at is not None:
                    ifps = 1.0 / max(now - last_frame_at, 1e-6)
                    fps  = ifps if fps == 0 else fps * 0.85 + ifps * 0.15
                last_frame_at = now

                # ── Overlays ──────────────────────────────────────────────────
                draw_pointer_zone(frame)   # dashed box shows active cursor area
                draw_status(frame, recognized, last_action,
                            last_latency_ms, fps, action_gate.paused, gaming_mode)

                guide_panel.draw(frame, mappings, gaming_mode, disabled)

                fh, fw = frame.shape[:2]
                btn_hover = _in_rect(
                    mouse.x, mouse.y,
                    (fw-_BTN_W-_BTN_GAP, _BTN_GAP, fw-_BTN_GAP, _BTN_GAP+_BTN_H),
                )
                btn_rect = draw_settings_button(frame, btn_hover, gaming_mode)

                if mouse.clicked:
                    mouse.clicked = False
                    if _in_rect(mouse.x, mouse.y, btn_rect):
                        open_settings(config_path)

                cv2.imshow(win_name, frame)

                # ── Hot-reload ────────────────────────────────────────────────
                try:
                    new_mtime = config_path.stat().st_mtime
                    if new_mtime != config_mtime:
                        config_mtime = new_mtime
                        zone = load_zone()
                        entering = True
                        mappings, cooldown_sec, gaming_mode, disabled, controller = (
                            reload_config(config_path)
                        )
                        last_action = "Settings reloaded"
                except OSError:
                    pass

                # ── Keys ──────────────────────────────────────────────────────
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), 27):
                    break
                elif key == ord("p"):
                    action_gate.toggle()
                elif key == ord("s"):
                    open_settings(config_path)
                elif key == ord("g"):
                    guide_panel.toggle()
                elif key == ord("f"):
                    fullscreen = not fullscreen
                    mode = cv2.WINDOW_FULLSCREEN if fullscreen else cv2.WINDOW_NORMAL
                    cv2.setWindowProperty(win_name, cv2.WND_PROP_FULLSCREEN, mode)
                    if not fullscreen:
                        cv2.resizeWindow(win_name, 920, 580)

    finally:
        ev = grab_drag.cancel()
        if ev:
            try:
                dispatch_action(ev)
            except OSError:
                pass
        global _settings_proc
        if _settings_proc and _settings_proc.poll() is None:
            _settings_proc.terminate()
        capture.release()
        cv2.destroyAllWindows()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Recognize hand gestures from a webcam and dispatch actions."
    )
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    args = parser.parse_args()
    try:
        run(args.camera, args.config)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
