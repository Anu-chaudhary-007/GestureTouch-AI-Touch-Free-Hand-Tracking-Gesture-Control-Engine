"""
Shared gesture recognition engine — runs in a background thread.
Provides live frame + gesture data to any UI that subscribes to it.
"""

import os
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from urllib.error import URLError
from urllib.request import urlopen

import cv2
import mediapipe as mp
import numpy as np

# Add project root to path so package imports work when run as a script.
sys.path.insert(0, str(Path(__file__).parent.parent))

from anu_vision.gesture_core import (
    RegionDrag, DesktopClickControl,
    ActionGate,
    DualHandGestureRecognizer, ATMControls,
    GestureDispatcher,
    GrabDragController,
    HoldRepeatController,
    LongHoldDetector,
    MultiHandGestureController,
    PalmSlapDetector,
    PalmToFistDetector,
    PointerSmoother,
    TwoFingerSwipeDetector,
    TwoHandPinchZoom,
)
from kunal_backend.interaction_zone import AirRectangle, InteractionZone
from anu_vision.custom_gestures import CustomGestureRecognizer, GestureLibrary

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)

HOLD_REPEAT_GESTURES = {"thumb_up", "thumb_down"}

GESTURE_DISPLAY = {
    "joined_fingers": "Volume ready - trace a circle",
    "point":               "Point",
    "pinch":               "Pinch",
    "open_palm":           "Open Palm",
    "grab":                "Grab / Fist",
    "swipe_left":          "Swipe Left",
    "swipe_right":         "Swipe Right",
    "swipe_up":            "Swipe Up",
    "swipe_down":          "Swipe Down",
    "two_fingers_up":      "V-Sign",
    "shaka":               "Shaka",
    "three_fingers_up":    "Three Fingers",
    "four_fingers_up":     "Four Fingers",
    "thumb_up":            "Thumb Up",
    "thumb_down":          "Thumb Down",
    "palm_to_fist":        "Palm → Fist",
    "pinch_hold":          "Pinch Hold",
    "palm_slap_up":        "Palm Slap Up",
    "palm_slap_down":      "Palm Slap Down",
    "circle_clockwise":  "Clockwise circle",
    "circle_counterclockwise":"Counterclockwise circle",
    "two_finger_slap_left":"V-Sign Slap Left",
    "two_finger_slap_right":"V-Sign Slap Right",
    "pinch_zoom_in":       "Zoom In",
    "pinch_zoom_out":      "Zoom Out",
}


def get_model_path() -> Path:
    bundled = Path(__file__).resolve().parent.parent / "hand_landmarker.task"
    if bundled.is_file():
        return bundled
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
        raise RuntimeError(f"Could not download hand-tracking model: {exc}") from exc
    return path


class EngineState:
    """Snapshot of one frame's recognition results — shared with UI threads."""
    def __init__(self):
        self.zone_allowed = False
        self.zone_generation = 0
        self.photo_frame = None
        self.frame:        Optional[np.ndarray] = None
        self.recognized:   Dict[str, Optional[str]] = {}
        self.landmarks:    Dict[str, list] = {}
        self.pointer:      Optional[Tuple[float, float]] = None
        self.pointer_epoch: Optional[int] = None
        self.last_gesture: str  = ""
        self.last_action:  str  = "Waiting..."
        self.fps:          float = 0.0
        self.latency_ms:   float = 0.0
        self.paused:       bool  = False
        self.camera_ok:    bool  = False
        self.commands_total: int = 0
        self.lock = threading.Lock()


# Callback type: (hand_id, gesture_name, action_string[, mode_epoch]) -> None
ActionCallback = Callable[..., None]


class GestureEngine:
    """
    Runs MediaPipe hand tracking in a background thread.
    Callers register an action_callback to receive gesture events.
    The active_mode controls where events are routed.
    """

    def __init__(self, config_path: Path, camera_index: int = 0) -> None:
        self.config_path   = config_path
        self.camera_index  = camera_index
        self.state         = EngineState()
        self._thread: Optional[threading.Thread] = None
        self._stop_event   = threading.Event()
        self.redraw_windows_zone = threading.Event()
        self.windows_control_active = lambda: False
        self.atm_control_active = lambda: False
        self._action_cb: Optional[ActionCallback] = None
        self._action_context_provider: Optional[Callable[[], int]] = None
        self._reload_flag  = threading.Event()
        self._mappings:  dict = {}
        self._disabled:  set  = set()
        self._gaming:    bool = False
        self._cooldown:  float = 0.35
        self._load_config()
        self._custom_library = GestureLibrary(
            self.config_path.with_name("custom_gestures.json")
        )
        self._custom_recognizer = CustomGestureRecognizer(self._custom_library)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_action_callback(self, cb: ActionCallback) -> None:
        self._action_cb = cb

    def set_action_context_provider(self, provider: Callable[[], int]) -> None:
        """Tag each frame's events with the active dispatch-mode generation."""
        self._action_context_provider = provider

    def _notify_action(self, hand_id: str, gesture: str, action: str,
                       mode_epoch: Optional[int] = None) -> None:
        if not self._action_cb:
            return
        if self._action_context_provider is None:
            self._action_cb(hand_id, gesture, action)
            return
        if mode_epoch is None:
            mode_epoch = self._action_context_provider()
        self._action_cb(hand_id, gesture, action, mode_epoch)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def toggle_pause(self) -> None:
        with self.state.lock:
            self.state.paused = not self.state.paused

    def resume(self) -> None:
        with self.state.lock:
            self.state.paused = False

    def pause(self) -> None:
        with self.state.lock:
            self.state.paused = True

    def reload_config(self) -> None:
        self._reload_flag.set()

    # ------------------------------------------------------------------
    # Config
    # ------------------------------------------------------------------

    def _load_config(self) -> None:
        import json
        from anu_vision.gesture_core import MultiHandGestureController

        GAMING_MAP = {
            "swipe_up": "ARROW_UP", "swipe_down": "ARROW_DOWN",
            "swipe_left": "ARROW_LEFT", "swipe_right": "ARROW_RIGHT",
            "point": "ARROW_UP", "two_fingers_up": "ARROW_UP",
            "grab": "ARROW_DOWN", "open_palm": "ARROW_LEFT",
            "pinch": "ARROW_RIGHT",
        }
        try:
            with open(self.config_path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            data = {}

        self._mappings  = data.get("mappings", {})
        self._disabled  = set(data.get("disabled", []))
        self._gaming    = bool(data.get("gamingMode", False))
        self._cooldown  = float(data.get("cooldownMs", 350)) / 1000

        drs_enabled = bool(data.get("drsEnabled", True))
        if getattr(self, "drs_enabled", drs_enabled) != drs_enabled:
            self.redraw_windows_zone.set()
        self.drs_enabled = drs_enabled
        calibration = data.get("calibration", {})
        self._stable_frames = max(2, int(calibration.get("stableFrames", 4)))
        self._confidence = float(calibration.get("confidencePct", 80)) / 100
        zone_config = calibration.get("interactionZone", {})
        if getattr(self, "_zone_config", None) != zone_config:
            self._zone_config = zone_config
            self._zone = InteractionZone(zone_config)

        effective = dict(self._mappings)
        if self._gaming:
            effective.update(GAMING_MAP)

        self._controller = MultiHandGestureController(
            effective, cooldown_seconds=self._cooldown, disabled=self._disabled, stable_frames=self._stable_frames
        )
        self._effective_mappings = effective

    # ------------------------------------------------------------------
    # Background thread
    # ------------------------------------------------------------------

    def _run(self) -> None:
        try:
            model_path = get_model_path()
        except RuntimeError:
            with self.state.lock:
                self.state.camera_ok = False
            return

        clicks = DesktopClickControl()
        drawing = RegionDrag()
        region = RegionDrag()
        air = AirRectangle()
        # Build all detectors
        action_gate  = ActionGate()
        atm_controls = ATMControls()
        ptr_smoother = PointerSmoother()
        grab_drag    = GrabDragController()
        dual_rec     = DualHandGestureRecognizer()
        zoom_rec     = TwoHandPinchZoom()
        hold_rep     = HoldRepeatController(repeat_interval=0.8)
        custom_dispatchers: dict = {}
        custom_path = self.config_path.with_name("custom_gestures.json")
        try:
            custom_mtime = custom_path.stat().st_mtime_ns
        except OSError:
            custom_mtime = 0
        palm_fist    = PalmToFistDetector()
        palm_slap    = PalmSlapDetector()
        long_hold    = LongHoldDetector(gesture="pinch", hold_time=0.8)
        tf_swipe     = TwoFingerSwipeDetector()

        cap = cv2.VideoCapture(self.camera_index)
        if not cap.isOpened():
            with self.state.lock:
                self.state.camera_ok = False
            return

        # Ask for a low-latency 60 FPS camera mode. Backends may ignore these
        # hints when the webcam or driver does not support the requested mode.
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 60)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        with self.state.lock:
            self.state.camera_ok = True

        vision      = mp.tasks.vision
        connections = vision.HandLandmarksConnections.HAND_CONNECTIONS
        fps         = 0.0
        last_at: Optional[float] = None
        last_ts     = 0
        entry_pose = None
        needs_entry_pose = True
        dual_dispatcher = None
        dual_mapping = {}
        cfg_mtime   = (self.config_path.stat().st_mtime
                       if self.config_path.exists() else 0.0)
        with self.state.lock:
            was_paused = self.state.paused

        opts = vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_path=str(model_path)
            ),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.6,
            min_hand_presence_confidence=0.6,
            min_tracking_confidence=0.6,
        )

        try:
            with vision.HandLandmarker.create_from_options(opts) as hands:
                while not self._stop_event.is_set():

                    # Hot-reload config
                    if self._reload_flag.is_set():
                        self._reload_flag.clear()
                        self._load_config()
                        action_gate  = ActionGate()
                        ptr_smoother = PointerSmoother()

                    try:
                        new_mtime = self.config_path.stat().st_mtime
                        if new_mtime != cfg_mtime:
                            cfg_mtime = new_mtime
                            self._load_config()
                    except OSError:
                        pass

                    try:
                        new_custom_mtime = custom_path.stat().st_mtime_ns
                        if new_custom_mtime != custom_mtime:
                            custom_mtime = new_custom_mtime
                            self._custom_library.load()
                            self._custom_recognizer = CustomGestureRecognizer(
                                self._custom_library
                            )
                            custom_dispatchers.clear()
                    except OSError:
                        pass

                    ok, frame = cap.read()
                    if not ok:
                        clicks = DesktopClickControl()
                        air.interrupt()
                        self._zone.check({}, time.monotonic())
                        with self.state.lock:
                            self.state.zone_allowed = False
                            self.state.zone_generation += 1
                            self.state.camera_ok = False
                            self.state.pointer = None
                            self.state.landmarks = {}
                        drawing_release = drawing.stop()
                        region_release = region.stop()
                        release = grab_drag.cancel() or region_release or drawing_release
                        if release:
                            self._notify_action("System", "grab_drag", release)
                        was_paused = needs_entry_pose = True
                        time.sleep(0.05)
                        continue

                    # Keep inference input bounded even if a driver ignores
                    # the capture-size request; this cuts CPU cost on HD cams.
                    height, width = frame.shape[:2]
                    scale = min(640 / width, 480 / height, 1.0)
                    if scale < 1.0:
                        frame = cv2.resize(
                            frame, (int(width * scale), int(height * scale)),
                            interpolation=cv2.INTER_AREA,
                        )

                    frame    = cv2.flip(frame, 1)
                    t_start  = time.perf_counter()
                    now      = time.monotonic()
                    action_epoch = (self._action_context_provider()
                                    if self._action_context_provider else None)
                    ts_ms    = max(time.monotonic_ns() // 1_000_000, last_ts + 1)
                    last_ts  = ts_ms

                    rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    img    = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    result = hands.detect_for_video(img, ts_ms)

                    # Build hands_by_id (strict Left/Right)
                    candidate: dict = {}
                    for hi, hand in enumerate(result.hand_landmarks):
                        hness = result.handedness[hi]
                        if not hness:
                            continue
                        label = hness[0].category_name
                        score = hness[0].score
                        if label in candidate and score <= candidate[label][2]:
                            continue
                        pts = [(lm.x, lm.y, lm.z) for lm in hand]
                        candidate[label] = (hand, pts, score)

                    photo_frame = frame.copy()
                    hands_by_id: dict = {}
                    for label, (hand, pts, _) in candidate.items():
                        hands_by_id[label] = pts
                        # Draw skeleton on frame
                        h, w = frame.shape[:2]
                        for c in connections:
                            s, e = hand[c.start], hand[c.end]
                            cv2.line(frame,
                                     (int(s.x*w), int(s.y*h)),
                                     (int(e.x*w), int(e.y*h)),
                                     (80, 220, 80), 2)
                        for lm in hand:
                            cv2.circle(frame,
                                       (int(lm.x*w), int(lm.y*h)),
                                       4, (40, 80, 255), -1)

                    with self.state.lock:
                        paused = self.state.paused
                    windows = self.windows_control_active()
                    atm = self.atm_control_active()
                    if self.redraw_windows_zone.is_set():
                        self.redraw_windows_zone.clear()
                        air = AirRectangle()
                    use_drs = windows and self.drs_enabled
                    if use_drs and not paused:
                        allowed, zone_status = air.check(hands_by_id, now)
                        rect = air.zone.rect if air.zone else air.preview
                    elif atm:
                        air.interrupt()
                        allowed, zone_status, rect = True, "", None
                    else:
                        air.interrupt()
                        allowed, zone_status = self._zone.check(hands_by_id, now)
                        rect = self._zone.rect if self._zone.enabled else None
                    paused = paused or not allowed
                    if zone_status:
                        height,width = frame.shape[:2]
                        color = (90,210,100) if allowed else (50,165,245)
                        if rect:
                            x1,y1,x2,y2 = rect
                            cv2.rectangle(frame,(int(x1*width),int(y1*height)),(int(x2*width),int(y2*height)),color,2)
                        cv2.rectangle(frame,(0,0),(width,30),(22,29,35),-1)
                        cv2.putText(frame,zone_status,(8,22),cv2.FONT_HERSHEY_SIMPLEX,.52,color,1)
                    with self.state.lock:
                        if self.state.zone_allowed and paused:
                            self.state.zone_generation += 1
                        self.state.zone_allowed = not paused
                    if paused:
                        needs_entry_pose = True
                        entry_pose = None
                    if was_paused and not paused:
                        # Clear held-gesture debounce and temporal detector
                        # history so the next gesture can fire after resume.
                        self._load_config()
                        action_gate = ActionGate()
                        ptr_smoother = PointerSmoother()
                        grab_drag = GrabDragController()
                        dual_rec = DualHandGestureRecognizer()
                        zoom_rec = TwoHandPinchZoom()
                        hold_rep = HoldRepeatController(repeat_interval=0.8)
                        palm_fist = PalmToFistDetector()
                        palm_slap = PalmSlapDetector()
                        long_hold = LongHoldDetector(gesture="pinch", hold_time=0.8)
                        tf_swipe = TwoFingerSwipeDetector()
                        self._custom_recognizer.reset_tracking()
                        custom_dispatchers.clear()
                    was_paused = paused

                    # Recognition
                    if paused:
                        recognized: dict = {}
                        events: list = []
                    else:
                        recognized, events = self._controller.process(
                            hands_by_id, now
                        )
                        if atm:
                            atm_poses = recognized.copy()
                            for hand_id, points in hands_by_id.items():
                                atm_poses[hand_id] = atm_controls.selection_pose(atm_poses.get(hand_id), points)
                        custom_by_id = {
                            f"custom:{item['id']}": item
                            for item in self._custom_library.gestures
                        }
                        self._custom_recognizer.confidence = self._confidence
                        veto_dual = False
                        for hand_id, points in hands_by_id.items():
                            match = self._custom_recognizer.classify(hand_id, points)
                            dispatcher = custom_dispatchers.get(hand_id)
                            if match is None:
                                if dispatcher is not None:
                                    dispatcher.process(None, now)
                                continue
                            custom_id, _confidence = match
                            veto_dual = True
                            if custom_id == "unknown":
                                recognized[hand_id] = None
                                events = [event for event in events if event[0] != hand_id]
                                if dispatcher is not None:
                                    dispatcher.process(None, now)
                                continue
                            item = custom_by_id.get(custom_id)
                            if item is None:
                                continue
                            recognized[hand_id] = custom_id
                            # A custom template takes priority over a built-in
                            # pose for this hand on the same frame.
                            events = [event for event in events if event[0] != hand_id]
                            if (dispatcher is None
                                    or dispatcher.mappings != {custom_id: item.get("action", "DISPLAY_ONLY")}):
                                dispatcher = GestureDispatcher(
                                    {custom_id: item.get("action", "DISPLAY_ONLY")},
                                    cooldown_seconds=self._cooldown,
                                    stable_frames=self._stable_frames,
                                )
                                custom_dispatchers[hand_id] = dispatcher
                            event = dispatcher.process(custom_id, now)
                            if event:
                                events.append((hand_id, event[0], event[1]))
                        for hand_id in custom_dispatchers.keys() - hands_by_id.keys():
                            custom_dispatchers[hand_id].process(None, now)
                        events = action_gate.filter_events(recognized, events)

                    # All special detectors
                    all_events: List[Tuple[str, str, str]] = list(events)
                    if not paused and action_gate.ready:
                        m = self._effective_mappings
                        d = self._disabled

                        eligible_dual = {} if veto_dual else hands_by_id
                        zoom_g = zoom_rec.classify(eligible_dual, now)
                        if zoom_g and zoom_g not in d:
                            za = m.get(zoom_g)
                            if za:
                                all_events.append(("Both", zoom_g, za))

                        dual_g = dual_rec.classify(eligible_dual)
                        if dual_g and dual_g not in d:
                            da = m.get(dual_g)
                            if da:
                                all_events.append(("Both", dual_g, da))

                        if not windows:
                            all_events += palm_fist.update(recognized, now, d)
                            all_events += long_hold.update(recognized, now, d)
                        all_events += palm_slap.update(recognized, hands_by_id, now, d)
                        all_events += tf_swipe.update(recognized, hands_by_id, now, d,
                            m.get("two_fingers_up") if m.get("two_fingers_up") in ("OPEN_TASKVIEW", "SWITCH_WINDOW") else None)

                        active_hold = {g for g in HOLD_REPEAT_GESTURES if g not in d}
                        scroll_mappings = {
                            gid: item["action"] for gid, item in custom_by_id.items()
                            if item.get("actions", [item.get("action")]) in (["SCROLL_UP"], ["SCROLL_DOWN"])
                        }
                        active_hold.update(scroll_mappings)
                        if active_hold:
                            hr = hold_rep.update(recognized, {**m, **scroll_mappings}, active_hold, now,
                                                 scroll_interval=0.45 if self.windows_control_active() else None)
                            already = {g for _, g, _ in events}
                            for ev in hr:
                                if ev[1] not in already:
                                    all_events.append(ev)

                    click_owns_hand = False
                    if (windows and not paused and action_gate.ready and not region.active
                            and not drawing.held and entry_pose is None
                            and not (use_drs and needs_entry_pose)):
                        all_events = [ev for ev in all_events if ev[1] != "pinch"]
                        click_events, click_owns_hand = clicks.update(
                            recognized, hands_by_id, now, self._effective_mappings,
                            self._disabled, self._cooldown)
                        if click_owns_hand:
                            all_events = click_events
                    else:
                        clicks = DesktopClickControl()

                    if (use_drs or self._zone.enabled) and not paused:
                        if needs_entry_pose:
                            entry_pose = dict(recognized)
                            needs_entry_pose = False
                        if entry_pose is not None and entry_pose != recognized:
                            entry_pose = None
                        if entry_pose is not None:
                            all_events.clear()

                    # Multiple detectors can report the same gesture in one
                    # frame (for example V-sign hold and its pose mapping).
                    all_events = list(dict.fromkeys(all_events))

                    # Select one semantic command per hand and debounce special
                    # detectors that emit the same event on every camera frame.
                    chosen = {}
                    for hid, gesture, action in all_events:
                        if hid not in chosen or gesture.startswith("custom:"):
                            chosen[hid] = (hid, gesture, action)
                    if "Both" in chosen:
                        chosen = {"Both": chosen["Both"]}
                    dual_event = chosen.pop("Both", None)
                    all_events = list(chosen.values())
                    if dual_event and dual_event[1] in ("pinch_zoom_in", "pinch_zoom_out"):
                        # The motion detector has already validated a temporal sequence.
                        all_events.append(dual_event)
                        dual_event = None
                    if dual_event:
                        hid, gesture, action = dual_event
                        dual_mapping[gesture] = action
                    if dual_dispatcher is None:
                        dual_dispatcher = GestureDispatcher(dual_mapping,
                            cooldown_seconds=self._cooldown, stable_frames=self._stable_frames)
                    stable_dual = dual_dispatcher.process(dual_event[1] if dual_event else None, now)
                    if stable_dual:
                        all_events.append(("Both", *stable_dual))

                    # Pointer
                    grab_hands  = [h for h, g in recognized.items() if g == "grab"]
                    point_hands = [h for h, g in recognized.items() if g == "point"]
                    drag_ev     = (grab_drag.update(len(grab_hands)==1, now)
                                   if not windows and action_gate.ready and not paused and entry_pose is None
                                   else grab_drag.cancel())
                    if drag_ev:
                        all_events.append(("System", "grab_drag", drag_ev))

                    ptr_hand, ptr_lm = None, 8
                    if action_gate.ready and not paused:
                        if grab_drag.dragging and len(grab_hands)==1:
                            ptr_hand, ptr_lm = grab_hands[0], 9
                        elif len(point_hands)==1 and not grab_hands:
                            ptr_hand = point_hands[0]

                    region_point = None
                    if (windows and not click_owns_hand and not region.active and action_gate.ready and not paused
                            and entry_pose is None and "grab" not in self._disabled
                            and self._effective_mappings.get("grab") == "DRAG"):
                        was_held = drawing.held
                        region_point, draw_event = drawing.update(hands_by_id, recognized, desktop=True)
                        if was_held or drawing.frames:
                            all_events.clear()
                            ptr_hand = None
                        if draw_event:
                            all_events.append(("System", "grab_drag", draw_event))
                    else:
                        release = drawing.stop()
                        if release:
                            all_events.append(("System", "grab_drag", release))
                    if region.active:
                        # The selection owns mouse input; classifiers may report
                        # swipes and thumb poses while the closed hand moves.
                        grab_drag.cancel()
                        all_events.clear()
                        ptr_hand = None
                        if paused or not windows:
                            region_event = region.stop()
                        else:
                            region_point, region_event = region.update(hands_by_id, recognized)
                        if region_event:
                            all_events.append(("System", "region_drag", region_event))

                    ptr_x = ptr_y = None
                    if region_point is not None or (ptr_hand and ptr_hand in hands_by_id):
                        ax, ay = region_point if region_point is not None else hands_by_id[ptr_hand][ptr_lm][:2]
                        if use_drs and air.zone:
                            left, top, right, bottom = air.zone.rect
                            ax, ay = (ax-left)/(right-left), (ay-top)/(bottom-top)
                        ptr_x, ptr_y = ptr_smoother.update(ax, ay)
                    else:
                        ptr_smoother.reset()

                    # Timing
                    latency = (time.perf_counter() - t_start) * 1000
                    if last_at is not None:
                        ifps = 1.0 / max(now - last_at, 1e-6)
                        fps  = ifps if fps == 0 else fps*0.85 + ifps*0.15
                    last_at = now

                    # Gesture label
                    gesture_label = ""
                    for g in recognized.values():
                        if g:
                            gesture_label = GESTURE_DISPLAY.get(g, g)
                            break

                    # Fire callback for each event
                    if atm:
                        swipes = [ev for ev in all_events if ev[1] in
                                  ("two_finger_slap_left", "two_finger_slap_right")]
                        all_events = atm_controls.update({} if paused else atm_poses, now)
                        if not paused and len(atm_poses) == 1:
                            all_events.extend(swipes[:1])
                    else:
                        atm_controls.update({}, now)
                    if self._action_cb:
                        for hid, gesture, action in all_events:
                            # ATM mode needs semantic gestures like grab/DRAG
                            # and DISPLAY_ONLY (for back/navigation). The mode
                            # dispatcher makes these inert on the real desktop.
                            if action in ("POINTER", "NONE"):
                                continue
                            try:
                                steps = (custom_by_id[gesture].get("actions", [action])
                                         if gesture.startswith("custom:") else [action])
                                for step in steps:
                                    if windows and step == "SCREENSHOT":
                                        if grab_drag.cancel():
                                            self._notify_action("System", "grab_drag", "LEFT_BUTTON_UP", action_epoch)
                                        region.start()
                                    self._notify_action(hid, gesture, step, action_epoch)
                            except Exception:
                                pass

                    # Update shared state
                    with self.state.lock:
                        self.state.photo_frame = photo_frame
                        self.state.frame = frame
                        self.state.recognized   = dict(recognized)
                        self.state.landmarks    = {
                            hand_id: list(points) for hand_id, points in hands_by_id.items()
                        }
                        self.state.pointer      = ((ptr_x, ptr_y)
                                                   if ptr_x is not None and not paused else None)
                        self.state.pointer_epoch = action_epoch
                        self.state.last_gesture = gesture_label
                        self.state.fps          = fps
                        self.state.latency_ms   = latency
                        self.state.camera_ok    = True
                        if all_events:
                            last_ev = all_events[-1]
                            self.state.last_action = (
                                f"{last_ev[0]}: "
                                f"{GESTURE_DISPLAY.get(last_ev[1], last_ev[1])}"
                                f" → {last_ev[2]}"
                            )
                            self.state.commands_total += 1

                    # Expose pointer coords for Windows mode
                    self._last_ptr = (ptr_x, ptr_y)

        finally:
            region_release = region.stop()
            drawing_release = drawing.stop()
            ev = grab_drag.cancel() or region_release or drawing_release
            if ev and self._action_cb:
                try:
                    self._notify_action("System", "grab_drag", ev)
                except Exception:
                    pass
            cap.release()
            with self.state.lock:
                self.state.camera_ok = False
