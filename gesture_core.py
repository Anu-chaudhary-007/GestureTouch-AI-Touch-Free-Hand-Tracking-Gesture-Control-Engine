"""Dependency-free gesture recognition and action dispatch logic."""

from collections import deque
from dataclasses import dataclass, field
from math import hypot, atan2, degrees, dist, pi
from typing import Deque, Dict, List, Optional, Sequence, Set, Tuple


Point = Tuple[float, float, float]


# ---------------------------------------------------------------------------
# Hand-session container
# ---------------------------------------------------------------------------

@dataclass
class _HandSession:
    recognizer: "GestureRecognizer"
    dispatcher: "GestureDispatcher"
    palm_path: Deque[Tuple[float,float,float]] = field(default_factory=deque)
    last_open: float = float("-inf")
    swipe_consumed: bool = False
    last_slide: float = float("-inf")

    browser_pose: bool = False

    def navigation_motion(self, points, now, cooldown):
        path = self.palm_path
        extended = tuple(points[t][1] < points[t-2][1] for t in (8,12,16,20))
        browser_pose = extended == (True, False, False, True)
        if browser_pose != self.browser_pose:
            path.clear()
            self.swipe_consumed = False
            self.last_open = float("-inf")
            self.browser_pose = browser_pose
        fingers = sum(extended)
        if browser_pose or fingers == 4:
            self.last_open = now
        if not browser_pose and (fingers < 3 or now-self.last_open > .15):
            path.clear()
            if now-self.last_open > .15:
                self.swipe_consumed = False
            return None
        # Average the wrist and knuckles: curling or wiggling a fingertip
        # does not move this control point appreciably.
        x,y = (sum(points[k][axis] for k in (0,5,9,13,17))/5 for axis in (0,1))
        if path and now-path[-1][0] > .25:
            path.clear()
        path.append((now,x,y))
        while now-path[0][0] > .85:
            path.popleft()
        if self.swipe_consumed:
            rest = [sample for sample in path if now-sample[0] <= .34]
            if (now-rest[0][0] >= .23 and
                    all(hypot(a-x,b-y)<.022 for _,a,b in rest)):
                self.swipe_consumed = False
                path.clear()
                path.append((now,x,y))
            return None
        if len(path)<3 or now-self.last_slide < cooldown:
            return None
        dx = x-path[0][1]
        span_y = max(v[2] for v in path)-min(v[2] for v in path)
        if abs(dx) < .12 or abs(dx) < 1.4*span_y:
            return None
        self.swipe_consumed = True
        self.last_slide = now
        path.clear()
        if browser_pose:
            return "move_right" if dx>0 else "move_left"
        return "swipe_right" if dx>0 else "swipe_left"


# ---------------------------------------------------------------------------
# GestureRecognizer  — single-hand, 21-landmark
# ---------------------------------------------------------------------------

class ATMControls:
    """Turn one tracked hand into timed ATM commands."""

    def __init__(self):
        self.pose = None
        self.started = 0.0
        self.fired = False
        self.select_latched = False
        self.release_started = None
        self.last_fist = float("-inf")

    @staticmethod
    def selection_pose(pose, points):
        if pose not in ("grab", "pinch", "two_finger_pinch", "finger_snap"):
            return pose
        palm = max(dist(points[5][:2], points[17][:2]), dist(points[0][:2], points[9][:2]))
        # An extended thumb can still produce the generic grab label while
        # the wrist rotates. Require the thumb tip to rest against the fist.
        near_fingers = min(dist(points[4][:2], points[i][:2]) for i in (5, 6, 8, 9, 10, 12))
        if palm < .01 or near_fingers > .45 * palm:
            return None
        # Reject a thumb sticking above or below the folded fingers.
        finger_y = [points[i][1] for i in (6, 8, 10, 12, 14, 16, 18, 20)]
        if not min(finger_y) - .18*palm <= points[4][1] <= max(finger_y) + .18*palm:
            return None
        curled = 0
        for base in (5, 9, 13, 17):
            joint, tip = points[base+1], points[base+3]
            axis = [joint[k] - points[base][k] for k in (0, 1)]
            projection = sum((tip[k]-joint[k])*axis[k] for k in (0, 1))
            curled += projection <= .30*sum(v*v for v in axis)
        return "grab" if curled >= 3 else None

    def update(self, poses, now):
        hand, pose = next(iter(poses.items())) if len(poses) == 1 else (None, None)
        command = {"grab": "select", "thumb_up": "next",
                   "thumb_down": "previous", "open_palm": "back"}.get(pose)
        key = (hand, command)
        if command == "select":
            self.last_fist = now
        elif command is None and self.pose == (hand, "select") and now-self.last_fist < .10:
            return []
        if command == "select":
            self.release_started = None
        elif self.release_started is None:
            self.release_started = now
        elif now - self.release_started >= .18:
            self.select_latched = False
        if key != self.pose:
            self.pose, self.started, self.fired = key, now, False
        repeat = command in ("previous", "next")
        delay = {"back": .65, "select": .48}.get(command, .16)
        if command == "select" and self.select_latched:
            return []
        if self.fired:
            if not repeat:
                return []
            delay = .55
        if not command or now - self.started < delay:
            return []
        self.fired, self.started = True, now
        if command == "select":
            self.select_latched = True
        return [(hand, pose, command)]


class VolumeCircle:
    """Follow the midpoint of two joined fingertips in the mirrored camera view."""

    def __init__(self):
        self.path = deque(maxlen=120)

    @staticmethod
    def joined(p, tracking=False):
        # Measure the visible pose in the camera plane. Depth estimates for
        # curled, partly occluded fingers can make them look straight in 3D.
        dx = (p[8][0]+p[12][0]-p[5][0]-p[9][0])/2
        dy = (p[8][1]+p[12][1]-p[5][1]-p[9][1])/2
        length = hypot(dx,dy)
        if length < .025 or dist(p[8][:2],p[12][:2]) > length*(.43 if tracking else .35):
            return False
        def reach(base):
            return ((p[base+3][0]-p[base][0])*dx +
                    (p[base+3][1]-p[base][1])*dy)/(length*length)
        # Both leading fingers must be straight; ring and pinky must trail.
        for base in (5,9):
            if reach(base) < .7 or dist(p[base][:2],p[base+3][:2]) < 1.45*dist(p[base][:2],p[base+1][:2]):
                return False
        return max(reach(13),reach(17)) < .70

    def update(self, p, now):
        x,y = ((p[8][k]+p[12][k])/2 for k in (0,1))
        path = self.path
        if path and now-path[-1][0] > .45:
            path.clear()
        path.append((now,x,y))
        while path and now-path[0][0] > 2.5:
            path.popleft()
        samples = list(path)
        # Look for a closed, consistently turning loop. Sliding the start
        # allows the user to hold the pose before beginning the motion.
        minimum = max(.035, .40*dist(p[5],p[17]))
        for i in range(len(samples)-8):
            start,sx,sy = samples[i]
            if now-start < .35:
                continue
            loop = samples[i:]
            xs,ys = zip(*[(a,b) for _,a,b in loop])
            w,h = max(xs)-min(xs),max(ys)-min(ys)
            if min(w,h)<minimum or min(w,h)<.4*max(w,h):
                continue
            cx,cy = (max(xs)+min(xs))/2,(max(ys)+min(ys))/2
            angles = [atan2((b-cy)/h,(a-cx)/w) for _,a,b in loop]
            turns = [(b-a+pi)%(2*pi)-pi for a,b in zip(angles,angles[1:])]
            total = sum(turns)
            # Allow a slightly open loop: the hand naturally drifts between
            # its first and last positions. Require consistent curvature.
            if (abs(total) >= 1.45*pi and abs(total) >= .82*sum(map(abs,turns))
                    and max(map(abs,turns)) < .65*pi
                    and hypot((x-sx)/w,(y-sy)/h) < .82):
                path.clear()
                path.append((now,x,y))
                return "circle_clockwise" if total>0 else "circle_counterclockwise"
        return "joined_fingers"


class GestureRecognizer:
    """Classify a single hand's pose from 21 normalized MediaPipe landmarks."""

    def __init__(self, swipe_distance: float = 0.25, swipe_window: float = 0.6) -> None:
        self.volume_circle = VolumeCircle()
        self.swipe_distance = swipe_distance
        self.swipe_window   = swipe_window
        self._wrist_history: Deque[Tuple[float, float, float]] = deque()
        self._last_swipe_at  = float("-inf")
        self._angle_history: Deque[Tuple[float, float, float, float]] = deque()
        self._turned = False
        self._depth_history: Deque[Tuple[float, float]] = deque()
        self._last_depth_at  = float("-inf")

    def reset(self, *, preserve_circle=False) -> None:
        if not preserve_circle:
            self.volume_circle.path.clear()
        self._wrist_history.clear()
        self._last_swipe_at  = float("-inf")
        self._angle_history.clear()
        self._turned = False
        self._depth_history.clear()
        self._last_depth_at  = float("-inf")

    @staticmethod
    def _finger_extended(pts: Sequence[Point], tip: int, pip: int) -> bool:
        return pts[tip][1] < pts[pip][1]

    def _thumb_extended(self, pts: Sequence[Point]) -> bool:
        # Joint-relative curl works with the knuckles facing up or down.
        palm = max(hypot(pts[5][0]-pts[17][0], pts[5][1]-pts[17][1]),
                   hypot(pts[9][0]-pts[0][0], pts[9][1]-pts[0][1]))
        dx, dy = pts[4][0]-pts[2][0], pts[4][1]-pts[2][1]
        if palm <= 0 or abs(dy) < max(abs(dx), 0.55*palm):
            return False
        for base in (5, 9, 13, 17):
            joint, tip = pts[base+1], pts[base+3]
            axis = [joint[k]-pts[base][k] for k in range(3)]
            if sum((tip[k]-joint[k])*axis[k] for k in range(3)) > 0.12*sum(v*v for v in axis):
                return False
        return True

    @staticmethod
    def _downward_thumb(pts):
        # Check that the thumb actually protrudes below the curled fingers.
        # A sideways wrist makes a vertical-tip curl test unreliable.
        palm = max(dist(pts[5], pts[17]), dist(pts[0], pts[9]))
        dx = pts[4][0] - pts[2][0]
        dy = pts[4][1] - pts[2][1]
        if palm < .01 or dy < max(.40*palm, .70*abs(dx)):
            return False
        tips = (8, 12, 16, 20)
        if pts[4][1] < max(pts[i][1] for i in tips) + .12*palm:
            return False
        curled = [dist(pts[i], pts[i-3]) <= 1.55*dist(pts[i-2], pts[i-3])
                  for i in tips]
        return curled[0] and sum(curled) >= 3

    def wrist_turn(self, points, now, single_hand):
        # Measure roll from the wrist to the middle knuckle so the direction
        # is the same for either hand in the mirrored camera image.
        wrist, knuckle = points[0], points[9]
        axis = (knuckle[0]-wrist[0], knuckle[1]-wrist[1])
        size = hypot(*axis)
        if (not single_hand or size < .025 or any(
                dist(points[b], points[b+3]) < 1.5*max(.001,dist(points[b], points[b+1]))
                for b in (5,9,13,17))):
            self._angle_history.clear()
            self._turned = False
            return None
        if self._turned:
            return None
        history = self._angle_history
        if history and now-history[-1][0] > .25:
            history.clear()
        angle = degrees(atan2(axis[1],axis[0]))
        history.append((now,angle,wrist[0],wrist[1]))
        while history and now-history[0][0] > 1.2:
            history.popleft()
        start,base,x,y = history[0]
        delta = (angle-base+180)%360-180
        if (len(history)>=4 and now-start>=.15 and abs(delta)>=35
                and hypot(x-wrist[0],y-wrist[1]) < size*.8):
            self._turned = True
            return "rotate_wrist_right" if delta>0 else "rotate_wrist_left"
        return None

    def classify(self, points: Sequence[Point], now: float) -> Optional[str]:
        if len(points) != 21:
            raise ValueError("Expected exactly 21 hand landmarks.")

        tracking_circle = bool(self.volume_circle.path and now-self.volume_circle.path[-1][0] <= .45)
        if self.volume_circle.joined(points, tracking_circle):
            self._wrist_history.clear()
            return self.volume_circle.update(points, now)
        if tracking_circle:
            return "joined_fingers"
        self.volume_circle.path.clear()
        wx, wy = points[0][:2]
        self._wrist_history.append((now, wx, wy))
        while self._wrist_history and now - self._wrist_history[0][0] > self.swipe_window:
            self._wrist_history.popleft()

        # ── Swipe ───────────────────────────────────────────────────────────
        if now - self._last_swipe_at > self.swipe_window and len(self._wrist_history) >= 2:
            dx = wx - self._wrist_history[0][1]
            dy = wy - self._wrist_history[0][2]
            if max(abs(dx), abs(dy)) >= self.swipe_distance:
                self._last_swipe_at = now
                self._wrist_history.clear()
                if abs(dx) >= abs(dy):
                    return "swipe_right" if dx > 0 else "swipe_left"
                return "swipe_down" if dy > 0 else "swipe_up"

        palm_w = hypot(points[5][0] - points[17][0], points[5][1] - points[17][1])

        # ── Pinch (thumb tip close to index tip) — checked FIRST ────────────
        # Threshold 0.50 = easy to trigger, won't miss normal pinches
        if self._downward_thumb(points):
            return "thumb_down"
        if self._thumb_extended(points):
            return "thumb_up" if points[4][1] < points[2][1] else "thumb_down"

        ti_gap = hypot(points[4][0] - points[8][0], points[4][1] - points[8][1])
        if palm_w > 0 and ti_gap / palm_w < 0.50:
            return "pinch"

        # ── Finger extension flags  (needed before thumb check) ──────────────
        index  = self._finger_extended(points, 8,  6)
        middle = self._finger_extended(points, 12, 10)
        ring   = self._finger_extended(points, 16, 14)
        pinky  = self._finger_extended(points, 20, 18)
        ext    = sum((index, middle, ring, pinky))

        # Shaka / hang-loose: thumb and pinky extended, center fingers curled.
        # Use a lateral thumb check here because _thumb_extended intentionally
        # requires all four fingers to be curled (for thumbs-up/down).
        thumb_out = (palm_w > 0 and
                     hypot(points[4][0] - points[5][0], points[4][1] - points[5][1])
                     / palm_w > 0.70)
        if thumb_out and index and pinky and not middle and not ring:
            return "shaka"

        # ── Open palm  (before thumb_up so 5-finger open doesn't misfire) ────
        if ext == 4:
            return "open_palm"

        # ── Two-finger pinch (thumb+middle) — only if index is NOT extended ──
        if not index:
            tm_gap = hypot(points[4][0] - points[12][0], points[4][1] - points[12][1])
            if palm_w > 0 and tm_gap / palm_w < 0.45:
                return "two_finger_pinch"

        # ── Finger-snap — only when other fingers are closed ─────────────────
        if ext == 0:
            loop = hypot(points[4][0] - points[6][0], points[4][1] - points[6][1])
            if palm_w > 0 and loop / palm_w < 0.28:
                return "finger_snap"

        # ── Multi-finger counts ───────────────────────────────────────────────
        if index and middle and not ring and not pinky:
            return "two_fingers_up"
        if index and middle and ring and not pinky:
            return "three_fingers_up"
        if index and middle and ring and pinky:
            return "four_fingers_up"
        if index and ext == 1:
            return "point"
        if ext == 0:
            return "grab"

        # ── Hand wave ────────────────────────────────────────────────────────
        if ext >= 3 and len(self._wrist_history) >= 4:
            xs = [h[1] for h in self._wrist_history]
            changes = sum(
                1 for i in range(1, len(xs) - 1)
                if (xs[i] - xs[i-1]) * (xs[i+1] - xs[i]) < 0
            )
            if changes >= 2:
                return "hand_wave"

        wz = points[0][2]
        self._depth_history.append((now, wz))
        while self._depth_history and now - self._depth_history[0][0] > self.swipe_window:
            self._depth_history.popleft()
        if now - self._last_depth_at > self.swipe_window and len(self._depth_history) >= 2:
            zdelta = wz - self._depth_history[0][1]
            if abs(zdelta) >= 0.10:
                self._last_depth_at = now
                self._depth_history.clear()
                return "move_closer" if zdelta < 0 else "move_farther"

        return None


# ---------------------------------------------------------------------------
# GestureDispatcher  — debounce + cooldown per hand
# ---------------------------------------------------------------------------

class GestureDispatcher:
    """Map recognized gestures to configured actions with debounce and cooldown."""

    def __init__(
        self,
        mappings: Dict[str, str],
        cooldown_seconds: float = 0.25,
        stable_frames: int = 3,
        release_frames: int = 3,
        disabled: Optional[Set[str]] = None,
    ) -> None:
        if cooldown_seconds < 0:
            raise ValueError("Cooldown must not be negative.")
        if stable_frames < 1 or release_frames < 1:
            raise ValueError("Frame counts must be at least 1.")
        self.mappings        = mappings
        self.cooldown_seconds = cooldown_seconds
        self.stable_frames   = stable_frames
        self.release_frames  = release_frames
        self.disabled: Set[str] = disabled or set()
        self._candidate: Optional[str] = None
        self._candidate_frames = 0
        self._armed         = True
        self._neutral_frames = 0
        self._last_action_at = float("-inf")

    def process(self, gesture: Optional[str], now: float) -> Optional[Tuple[str, str]]:
        if gesture is None:
            self._candidate        = None
            self._candidate_frames = 0
            if not self._armed:
                self._neutral_frames += 1
                if self._neutral_frames >= self.release_frames:
                    self._armed = True
            return None

        if not self._armed:
            self._candidate        = None
            self._candidate_frames = 0
            self._neutral_frames   = 0
            return None

        self._neutral_frames = 0
        if gesture == self._candidate:
            self._candidate_frames += 1
        else:
            self._candidate        = gesture
            self._candidate_frames = 1

        if (
            self._candidate_frames < self.stable_frames
            or not self._armed
            or now - self._last_action_at < self.cooldown_seconds
        ):
            return None

        # Check disabled set
        if gesture in self.disabled:
            return None

        self._armed          = False
        self._neutral_frames = 0
        self._last_action_at = now
        action = self.mappings.get(gesture)
        return (gesture, action) if action else None


# ---------------------------------------------------------------------------
# ActionGate  — pause / resume
# ---------------------------------------------------------------------------

class ActionGate:
    def __init__(self) -> None:
        self.paused = False
        self._waiting_for_neutral = False

    def toggle(self) -> None:
        self.paused = not self.paused
        if not self.paused:
            self._waiting_for_neutral = True

    @property
    def ready(self) -> bool:
        return not self.paused and not self._waiting_for_neutral

    def filter_events(
        self,
        recognized: Dict[str, Optional[str]],
        events: List[Tuple[str, str, str]],
    ) -> List[Tuple[str, str, str]]:
        if self.paused:
            return []
        if self._waiting_for_neutral:
            if not any(recognized.values()):
                self._waiting_for_neutral = False
            return []
        return events


# ---------------------------------------------------------------------------
# PointerSmoother
# ---------------------------------------------------------------------------

class PointerSmoother:
    def __init__(self, alpha: float = 0.35) -> None:
        if not 0 < alpha <= 1:
            raise ValueError("Smoothing alpha must be in (0, 1].")
        self.alpha = alpha
        self._pos: Optional[Tuple[float, float]] = None

    def reset(self) -> None:
        self._pos = None

    def update(self, x: float, y: float) -> Tuple[float, float]:
        if self._pos is None:
            self._pos = (x, y)
        else:
            px, py = self._pos
            self._pos = (px + self.alpha * (x - px), py + self.alpha * (y - py))
        return self._pos


# ---------------------------------------------------------------------------
# GrabDragController
# ---------------------------------------------------------------------------

class GrabDragController:
    def __init__(self, stable_frames: int = 3, release_after: float = 0.15) -> None:
        if stable_frames < 1 or release_after < 0:
            raise ValueError("Invalid grab drag params.")
        self.stable_frames   = stable_frames
        self.release_after   = release_after
        self._grab_frames    = 0
        self._release_at: Optional[float] = None
        self._dragging       = False

    @property
    def dragging(self) -> bool:
        return self._dragging

    def update(self, grabbing: bool, now: float) -> Optional[str]:
        if grabbing:
            self._release_at = None
            if not self._dragging:
                self._grab_frames += 1
                if self._grab_frames >= self.stable_frames:
                    self._dragging = True
                    return "LEFT_BUTTON_DOWN"
            return None
        self._grab_frames = 0
        if not self._dragging:
            return None
        if self._release_at is None:
            self._release_at = now
        if now - self._release_at < self.release_after:
            return None
        self._dragging   = False
        self._release_at = None
        return "LEFT_BUTTON_UP"

    def cancel(self) -> Optional[str]:
        ev = "LEFT_BUTTON_UP" if self._dragging else None
        self._dragging   = False
        self._grab_frames = 0
        self._release_at = None
        return ev


# ---------------------------------------------------------------------------
# LongHoldDetector  — gesture held for N seconds fires a one-shot action
# ---------------------------------------------------------------------------

class PinchClick:
    """Resolve a tracked pinch into one tap on release or one hold action."""

    def __init__(self):
        self.reset()
        self.last_click = float("-inf")

    def reset(self):
        self.hand = None
        self.start = 0
        self.frames = self.released = 0
        self.fired = False

    def update(self, poses, now, mappings, disabled, cooldown):
        if len(poses) != 1:
            self.reset()
            return []
        hand, pose = next(iter(poses.items()))
        if self.hand != hand:
            self.reset()
        gesture = None
        if pose == "pinch":
            if self.hand is None:
                self.hand, self.start = hand, now
            self.frames += 1
            self.released = 0
            if now - self.start >= .8 and self.frames >= 2 and not self.fired:
                gesture = "pinch_hold"
                self.fired = True
        elif self.hand is not None:
            self.released += 1
            if pose in ("point", "open_palm") or self.released >= 2:
                if self.frames >= 2 and not self.fired:
                    gesture = "pinch"
                self.reset()
        if gesture and gesture not in disabled and mappings.get(gesture) and now-self.last_click >= cooldown:
            self.last_click = now
            return [(hand, gesture, mappings[gesture])]
        return []


class DesktopClickControl:
    """Own click events before drag arbitration in Windows mode."""

    def __init__(self):
        self.pinch = PinchClick()
        self.open_hand = None
        self.open_at = float("-inf")
        self.closed = False

    def update(self, poses, points, now, mappings, disabled, cooldown):
        if len(poses) != 1:
            self.__init__()
            return [], False
        hand, pose = next(iter(poses.items()))
        if hand != self.open_hand or now-self.open_at > 1.0 and not self.closed:
            self.open_hand = None
            self.closed = False
        if pose == "open_palm":
            self.open_hand, self.open_at, self.closed = hand, now, False
        elif pose == "point":
            self.open_hand, self.closed = None, False
        pts = points[hand]
        folded = pose == "grab" or (pose in ("pinch","two_finger_pinch","finger_snap")
                  and all(pts[t][1] >= pts[t-2][1] for t in (8,12,16,20)))
        if hand == self.open_hand and folded and "palm_to_fist" not in disabled:
            first = not self.closed
            self.closed = True
            self.pinch.reset()
            action = mappings.get("palm_to_fist")
            return ([(hand,"palm_to_fist",action)] if first and action else []), bool(action)
        if self.closed:
            self.open_hand, self.closed = None, False
        events = self.pinch.update(poses, now, mappings, disabled, cooldown)
        return events, bool(events) or pose == "pinch" or self.pinch.hand is not None


class LongHoldDetector:
    """
    Fires a one-shot action when a specific gesture is held for hold_time
    seconds without interruption.  Used for right-click (long pinch).
    After firing, the gesture must be released and re-held before firing again.
    """

    def __init__(self, gesture: str, hold_time: float = 0.8) -> None:
        self.gesture   = gesture
        self.hold_time = hold_time
        # hand_id -> (hold_since, has_fired)
        self._state: Dict[str, Tuple[float, bool]] = {}

    def update(
        self,
        recognized: Dict[str, Optional[str]],
        now: float,
        disabled: Set[str],
    ) -> List[Tuple[str, str, str]]:
        events: List[Tuple[str, str, str]] = []

        if self.gesture in disabled:
            self._state.clear()
            return events

        for hand_id, gesture in recognized.items():
            if gesture != self.gesture:
                self._state.pop(hand_id, None)
                continue
            if hand_id not in self._state:
                self._state[hand_id] = (now, False)
                continue
            hold_since, has_fired = self._state[hand_id]
            if not has_fired and now - hold_since >= self.hold_time:
                self._state[hand_id] = (hold_since, True)
                events.append((hand_id, f"{self.gesture}_hold", "RIGHT_CLICK"))

        for hand_id in list(self._state):
            if hand_id not in recognized:
                del self._state[hand_id]

        return events


# ---------------------------------------------------------------------------
# HoldRepeatController  — fire action repeatedly while gesture is held
# ---------------------------------------------------------------------------

class HoldRepeatController:
    """
    For gestures like thumb_up / thumb_down: fire the mapped action once on
    first detection, then fire again every `repeat_interval` seconds as long
    as the gesture is continuously held.
    """

    def __init__(self, repeat_interval: float = 0.8) -> None:
        if repeat_interval <= 0:
            raise ValueError("repeat_interval must be positive.")
        self.repeat_interval  = repeat_interval
        self._hold_since: Dict[str, float] = {}   # hand_id -> time gesture first seen
        # (action, last_fired_at)
        self._state: Dict[str, Tuple[str, float]] = {}

    def update(
        self,
        recognized: Dict[str, Optional[str]],
        mappings: Dict[str, str],
        hold_gestures: Set[str],
        now: float,
        initial_delay: float = 0.6,   # must hold THIS long before first fire
        scroll_interval: Optional[float] = None,
    ) -> List[Tuple[str, str, str]]:
        """
        Returns list of (hand_id, gesture, action) events.
        Does NOT fire until the gesture has been held for ``initial_delay``
        seconds, then fires every ``repeat_interval`` seconds after that.
        """
        events: List[Tuple[str, str, str]] = []

        active_now: Dict[str, str] = {
            hid: g for hid, g in recognized.items() if g in hold_gestures
        }

        # Remove hands that dropped the gesture
        gone = [k for k in self._state if k not in active_now]
        for k in gone:
            del self._state[k]
            self._hold_since.pop(k, None)

        for hand_id, gesture in active_now.items():
            action = mappings.get(gesture)
            if not action or action in ("NONE", "DISPLAY_ONLY", "POINTER", "DRAG"):
                continue

            # Track when this hand first showed the gesture
            if hand_id not in self._hold_since:
                self._hold_since[hand_id] = now

            held_for = now - self._hold_since[hand_id]

            if hand_id not in self._state:
                # First time seeing it — only fire after initial_delay
                if held_for >= initial_delay:
                    self._state[hand_id] = (action, now)
                    events.append((hand_id, gesture, action))
            else:
                prev_action, last_fired = self._state[hand_id]
                interval = self.repeat_interval
                if scroll_interval is not None and action in ("SCROLL_UP", "SCROLL_DOWN"):
                    interval = scroll_interval
                if now - last_fired >= interval:
                    self._state[hand_id] = (action, now)
                    events.append((hand_id, gesture, action))

        return events


# ---------------------------------------------------------------------------
# TwoHandPinchZoom  — two-index-finger spread/pinch gesture
# ---------------------------------------------------------------------------

class TwoHandPinchZoom:
    """
    Detects zoom-in / zoom-out by tracking the distance between the
    LEFT hand's index fingertip (landmark 8) and the RIGHT hand's index
    fingertip across frames.

    - Both hands must have index finger extended and all others curled.
    - Spread apart  → "pinch_zoom_in"
    - Come together → "pinch_zoom_out"
    """

    # How much normalised distance change triggers a zoom event
    THRESHOLD     = 0.08
    # Minimum history length before we can compare
    MIN_FRAMES    = 4
    # How long (s) to keep history
    WINDOW        = 0.5
    # Cooldown between zoom events
    COOLDOWN      = 0.4

    def __init__(self) -> None:
        self._history: Deque[Tuple[float, float]] = deque()  # (time, dist)
        self._last_zoom_at = float("-inf")

    @staticmethod
    def _index_only(pts: Sequence[Point]) -> bool:
        """True if only index finger is extended (others curled)."""
        index  = pts[8][1]  < pts[6][1]
        middle = pts[12][1] < pts[10][1]
        ring   = pts[16][1] < pts[14][1]
        pinky  = pts[20][1] < pts[18][1]
        return index and not middle and not ring and not pinky

    def classify(
        self,
        hands: Dict[str, Sequence[Point]],
        now: float,
    ) -> Optional[str]:
        left  = hands.get("Left")
        right = hands.get("Right")
        if left is None or right is None:
            self._history.clear()
            return None

        # Both hands must be in "point" pose for this gesture
        if not (self._index_only(left) and self._index_only(right)):
            self._history.clear()
            return None

        # Distance between index fingertips
        dist = hypot(left[8][0] - right[8][0], left[8][1] - right[8][1])
        self._history.append((now, dist))
        while self._history and now - self._history[0][0] > self.WINDOW:
            self._history.popleft()

        if len(self._history) < self.MIN_FRAMES:
            return None
        if now - self._last_zoom_at < self.COOLDOWN:
            return None

        delta = dist - self._history[0][1]
        if abs(delta) < self.THRESHOLD:
            return None

        self._last_zoom_at = now
        self._history.clear()
        return "pinch_zoom_in" if delta > 0 else "pinch_zoom_out"


# ---------------------------------------------------------------------------
# PalmSlapDetector  — open palm slap up/down = scroll up/down
# ---------------------------------------------------------------------------

class PalmSlapDetector:
    """
    Detects a fast vertical slap with an open palm:

      • palm_slap_up   — open palm + wrist moves UP   quickly → SCROLL_UP
      • palm_slap_down — open palm + wrist moves DOWN quickly → SCROLL_DOWN

    Rules:
      - Only active when all 4 fingers are extended (open_palm).
      - Slap = wrist moves >= SLAP_DIST vertically within SLAP_WINDOW seconds.
      - Each slap fires one scroll event. Holding and re-slapping fires again.
      - COOLDOWN prevents double-firing from a single motion.
    """

    SLAP_DIST   = 0.14  # normalised — vertical travel needed
    SLAP_WINDOW = 0.4   # s — must complete within this time
    COOLDOWN    = 0.35  # s — min gap between events

    def __init__(self) -> None:
        # hand_id -> (start_time, start_wrist_y, last_fired_at)
        self._state: Dict[str, Tuple[float, float, float]] = {}

    def update(
        self,
        recognized: Dict[str, Optional[str]],
        hands_by_id: Dict[str, Sequence[Point]],
        now: float,
        disabled: Set[str],
    ) -> List[Tuple[str, str, str]]:
        events: List[Tuple[str, str, str]] = []

        for hand_id, gesture in recognized.items():
            if gesture != "open_palm":
                self._state.pop(hand_id, None)
                continue

            pts = hands_by_id.get(hand_id)
            if pts is None:
                continue

            wrist_y = pts[0][1]   # landmark 0 = wrist, Y axis

            if hand_id not in self._state:
                self._state[hand_id] = (now, wrist_y, 0.0)
                continue

            start_t, start_y, last_fired = self._state[hand_id]
            dy           = wrist_y - start_y   # positive = moved DOWN (Y increases downward)
            elapsed      = now - start_t
            cooldown_ok  = now - last_fired >= self.COOLDOWN

            if elapsed > self.SLAP_WINDOW:
                # Window expired — reset anchor to current position
                self._state[hand_id] = (now, wrist_y, last_fired)
                continue

            # ── Slap down → scroll down ──────────────────────────────────────
            if (dy >= self.SLAP_DIST
                    and cooldown_ok
                    and "palm_slap_down" not in disabled):
                self._state[hand_id] = (now, wrist_y, now)
                events.append((hand_id, "palm_slap_down", "SCROLL_DOWN"))
                continue

            # ── Slap up → scroll up ──────────────────────────────────────────
            if (dy <= -self.SLAP_DIST
                    and cooldown_ok
                    and "palm_slap_up" not in disabled):
                self._state[hand_id] = (now, wrist_y, now)
                events.append((hand_id, "palm_slap_up", "SCROLL_UP"))

        # Clean up disappeared hands
        for hand_id in list(self._state):
            if hand_id not in recognized:
                del self._state[hand_id]

        return events


# ---------------------------------------------------------------------------
# TwoFingerSwipeDetector  — V-sign held, then slap left/right
# ---------------------------------------------------------------------------

class TwoFingerSwipeDetector:
    """
    Three gestures driven by holding up two fingers (index + middle, V / peace sign):

      • two_finger_hold   — V-sign held still for HOLD_TIME seconds → SWITCH_WINDOW
      • two_finger_slap_left  — V-sign + fast leftward wrist movement  → prev window
      • two_finger_slap_right — V-sign + fast rightward wrist movement → next window

    Rules:
      - Only active when exactly index + middle are extended (two_fingers_up).
      - Slap = wrist moves >= SLAP_DIST (normalised) within SLAP_WINDOW seconds
        while both fingers are still up.
      - Hold = two_fingers_up sustained for >= HOLD_TIME with NO big lateral move.
      - After any event fires, cooldown before next event.
    """

    HOLD_TIME = .7
    SLAP_WINDOW = .5
    SLAP_DIST = .115

    def __init__(self):
        self._tracks = {}
        self._last_seen = {}
        self._consumed = set()
        self._last_swipe = {}
        self._steady = {}

    def update(self, recognized, hands_by_id, now, disabled, hold_action="OPEN_TASKVIEW"):
        events = []
        for hand, seen in list(self._last_seen.items()):
            if now-seen >= .35:
                self._consumed.discard(hand)
                self._tracks.pop(hand, None)
                self._steady.pop(hand, None)
                self._last_swipe.pop(hand, None)
                del self._last_seen[hand]

        for hand, pose in recognized.items():
            pts = hands_by_id.get(hand)
            previous = self._last_seen.get(hand, float("-inf"))
            if pts is None:
                continue
            # The generic wrist-swipe detector can win on the fastest frame.
            # Keep that frame only when a V is already tracked and still visible.
            moving_v = (pose in ("swipe_left", "swipe_right") and now-previous < .15
                        and all(pts[t][1] < pts[t-2][1] for t in (8,12))
                        and all(pts[t][1] >= pts[t-2][1] for t in (16,20)))
            narrow = pose == "joined_fingers"
            if pose != "two_fingers_up" and not moving_v and not narrow:
                if now-previous > .15:
                    self._tracks.pop(hand, None)
                self._steady.pop(hand, None)
                continue
            self._last_seen[hand] = now
            x,y = pts[0][:2]
            track = self._tracks.setdefault(hand, deque())
            track.append((now,x,y))
            while now-track[0][0] > self.SLAP_WINDOW:
                track.popleft()
            _,start_x,start_y = track[0]
            dx,dy = x-start_x,y-start_y
            since,hx,hy = self._steady.setdefault(hand,(now,x,y))
            event = None
            # A foreshortened V can look like joined fingers. In that case
            # require a broad, horizontal wrist sweep to exclude volume circles.
            threshold = .19 if narrow else self.SLAP_DIST
            vertical_span = max(t[2] for t in track)-min(t[2] for t in track)
            last_time, last_direction = self._last_swipe.get(hand, (float("-inf"),0))
            direction = 1 if dx>0 else -1
            ready = now-last_time >= .55 and (direction != last_direction or now-last_time >= 1.1)
            if ready and len(track)>=3 and abs(dx)>=threshold and abs(dx)>max(1.5*abs(dy), (2.5 if narrow else 1.3)*vertical_span):
                event = (("two_finger_slap_left","SWITCH_WINDOW_LEFT") if dx<0 else
                         ("two_finger_slap_right","SWITCH_WINDOW_RIGHT"))
            elif hypot(x-hx,y-hy)>.045:
                self._steady[hand] = (now,x,y)
            elif not narrow and hand not in self._consumed and now-since>=self.HOLD_TIME and hold_action:
                event = ("two_fingers_up",hold_action)
            if event and event[0] not in disabled:
                events.append((hand,*event))
                self._consumed.add(hand)
                if event[0].startswith("two_finger_slap"):
                    self._last_swipe[hand] = now,direction
                    track.clear()
        return events


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------

class PalmToFistDetector:
    """
    Detects ANY open hand → fist (grab) within a short window = LEFT_CLICK.
    Triggers from open_palm, point, two_fingers_up, three_fingers_up, or
    four_fingers_up — any pose where at least one finger is extended.
    Closing quickly into a grab fires the click.
    """

    # Any gesture with at least one finger up counts as "open"
    OPEN_GESTURES = {
        "open_palm", "point", "two_fingers_up",
        "three_fingers_up", "four_fingers_up",
    }

    CLOSE_WINDOW = 0.5   # open→fist must complete within this time
    COOLDOWN     = 0.5   # minimum gap between two clicks

    def __init__(self) -> None:
        # hand_id -> (last_open_time, last_fired_time)
        self._state: Dict[str, Tuple[float, float]] = {}

    def update(
        self,
        recognized: Dict[str, Optional[str]],
        now: float,
        disabled: Set[str],
    ) -> List[Tuple[str, str, str]]:
        events: List[Tuple[str, str, str]] = []

        if "palm_to_fist" in disabled:
            return events

        for hand_id, gesture in recognized.items():
            last_open, last_fired = self._state.get(hand_id, (0.0, 0.0))

            if gesture in self.OPEN_GESTURES:
                # Keep updating open time so the most recent open is tracked
                self._state[hand_id] = (now, last_fired)

            elif gesture == "grab":
                time_since_open  = now - last_open
                time_since_fired = now - last_fired
                if (0 < time_since_open <= self.CLOSE_WINDOW
                        and time_since_fired >= self.COOLDOWN):
                    self._state[hand_id] = (last_open, now)
                    events.append((hand_id, "palm_to_fist", "LEFT_CLICK"))

        gone = [h for h in self._state if h not in recognized]
        for h in gone:
            del self._state[h]

        return events




class DualHandGestureRecognizer:
    """Detect gestures that require two hands simultaneously."""

    def __init__(self, pinch_threshold: float = 0.20) -> None:
        self.pinch_threshold = pinch_threshold

    def classify(self, hands: Dict[str, Sequence[Point]]) -> Optional[str]:
        if len(hands) < 2:
            return None
        hand_list = list(hands.values())
        left, right = hand_list[0], hand_list[1]

        def _pinched(p):
            gap    = hypot(p[4][0]-p[8][0], p[4][1]-p[8][1])
            palm_w = hypot(p[5][0]-p[17][0], p[5][1]-p[17][1])
            return palm_w > 0 and gap/palm_w < self.pinch_threshold + 0.05

        def _open(p):
            return all(p[t][1] < p[q][1] for t, q in ((8,6),(12,10),(16,14),(20,18)))

        def _fist(p):
            return all(p[t][1] >= p[q][1] for t, q in ((8,6),(12,10),(16,14),(20,18)))

        wrist_gap = hypot(left[0][0]-right[0][0], left[0][1]-right[0][1])

        if _pinched(left) and _pinched(right):
            return "both_hands_pinch_in"
        if wrist_gap > 0.35 and _open(left) and _open(right):
            return "both_hands_pinch_out"
        if _open(left) and _open(right):
            return "both_hands_open"
        if _fist(left) and _fist(right):
            return "both_hands_grab"
        return None


# ---------------------------------------------------------------------------
# MultiHandGestureController
# ---------------------------------------------------------------------------

class MultiHandGestureController:
    """Keep per-hand gesture history, debounce, and cooldown independent."""

    def __init__(
        self,
        mappings: Dict[str, str],
        cooldown_seconds: float = 0.35,
        stable_frames: int = 4,
        disabled: Optional[Set[str]] = None,
    ) -> None:
        self.mappings         = mappings
        self.cooldown_seconds = cooldown_seconds
        self.stable_frames    = stable_frames
        self.disabled         = disabled or set()
        self._sessions: Dict[str, _HandSession] = {}

    def _get_session(self, hand_id: str) -> _HandSession:
        s = self._sessions.get(hand_id)
        if s is None:
            s = _HandSession(
                recognizer=GestureRecognizer(),
                dispatcher=GestureDispatcher(
                    self.mappings,
                    cooldown_seconds=self.cooldown_seconds,
                    stable_frames=self.stable_frames,
                    disabled=self.disabled,
                ),
            )
            self._sessions[hand_id] = s
        return s

    def process(
        self,
        hands: Dict[str, Sequence[Point]],
        now: float,
    ) -> Tuple[Dict[str, Optional[str]], List[Tuple[str, str, str]]]:
        recognized: Dict[str, Optional[str]] = {}
        events: List[Tuple[str, str, str]] = []

        for hand_id, points in hands.items():
            session = self._get_session(hand_id)
            turn = session.recognizer.wrist_turn(points, now, len(hands)==1)
            gesture = turn or session.recognizer.classify(points, now)
            recognized[hand_id] = gesture
            if len(hands) == 1 and not turn:
                slide = session.navigation_motion(points, now, self.cooldown_seconds)
            else:
                session.palm_path.clear()
                session.last_open = float("-inf")
                slide = None
            if slide:
                recognized[hand_id] = slide
                action = self.mappings.get(slide)
                if action and slide not in self.disabled:
                    events.append((hand_id, slide, action))
                continue
            if gesture in ("swipe_left", "swipe_right"):
                continue  # A slide requires a validated open-palm trajectory.
            if turn or gesture in ("circle_clockwise", "circle_counterclockwise"):
                # The completed trajectory supplies temporal validation.
                action = self.mappings.get(gesture)
                if action and gesture not in self.disabled:
                    events.append((hand_id, gesture, action))
                continue
            if gesture == "two_fingers_up" and self.mappings.get(gesture) in ("OPEN_TASKVIEW", "SWITCH_WINDOW"):
                continue  # The timed V-sign detector owns the window chooser.
            ev = session.dispatcher.process(gesture, now)
            if ev:
                gesture_name, action = ev
                events.append((hand_id, gesture_name, action))

        for hand_id in self._sessions.keys() - hands.keys():
            s = self._sessions[hand_id]
            s.palm_path.clear()
            s.last_open = float("-inf")
            s.swipe_consumed = False
            path = s.recognizer.volume_circle.path
            s.recognizer.reset(preserve_circle=bool(path and now-path[-1][0] <= .45))
            s.dispatcher.process(None, now)

        return recognized, events


# ---------------------------------------------------------------------------
# load_config
# ---------------------------------------------------------------------------

def load_config(path: str) -> Tuple[Dict[str, str], float]:
    """Load and validate gesture mappings and cooldown from a JSON config."""
    import json

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    mappings    = data.get("mappings")
    cooldown_ms = data.get("cooldownMs", 250)

    if not isinstance(mappings, dict) or not mappings:
        raise ValueError("'mappings' must be a non-empty JSON object.")
    if not all(
        isinstance(g, str) and g and isinstance(a, str) and a
        for g, a in mappings.items()
    ):
        raise ValueError("Each mapping must have non-empty gesture and action strings.")
    if isinstance(cooldown_ms, bool) or not isinstance(cooldown_ms, (int, float)) or cooldown_ms < 0:
        raise ValueError("'cooldownMs' must be a non-negative number.")

    return mappings, float(cooldown_ms) / 1000

class RegionDrag:
    """Track one snipping drag from a pointed corner until the hand opens."""

    def __init__(self):
        self.active = False
        self.owner = None
        self.anchor = None
        self.corner = None
        self.frames = 0
        self.open_frames = 0
        self.thumb_down_frames = 0
        self.held = False

    def start(self):
        self.__init__()
        self.active = True

    def stop(self):
        event = "LEFT_BUTTON_UP" if self.held else None
        self.__init__()
        return event

    def update(self, hands, recognized, *, desktop=False):
        if self.owner is not None and (self.owner not in hands or len(hands) != 1):
            return None, self.stop()
        if len(hands) != 1:
            return None, None
        hand, points = next(iter(hands.items()))
        pose = recognized.get(hand)
        palm = points[9][:2]
        if self.held:
            opened = all(points[t][1] < points[t-2][1] for t in (8,12,16,20))
            self.open_frames = self.open_frames + 1 if opened else 0
            self.thumb_down_frames = self.thumb_down_frames + 1 if desktop and pose == "thumb_down" else 0
            if self.open_frames >= 2 or self.thumb_down_frames >= 3:
                return None, self.stop()
            return tuple(self.corner[i] + palm[i] - self.anchor[i] for i in (0,1)), None
        if pose == "point":
            self.owner, self.corner = hand, points[8][:2]
        closing = pose in ("grab", "pinch")
        if desktop:
            # A closed fist can briefly classify as a pinch when the index
            # curls across the thumb. A pinch with extended fingers is a click.
            curled = all(points[t][1] >= points[t-2][1] for t in (8,12,16,20))
            closing = pose == "grab" or (pose in ("two_finger_pinch","finger_snap") and curled)
            if closing and self.corner is None:
                self.owner, self.corner = hand, palm
            if not closing and pose != "point":
                self.frames = 0
                return None, None
        self.frames = self.frames + 1 if closing and self.corner else 0
        if self.frames >= 3:
            self.anchor, self.held = palm, True
            return self.corner, "LEFT_BUTTON_DOWN"
        return self.corner, None
