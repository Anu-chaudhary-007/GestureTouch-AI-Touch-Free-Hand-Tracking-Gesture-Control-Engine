"""Normalized interaction-zone geometry and camera-entry stabilization."""

import math


class InteractionZone:
    def __init__(self, config):
        self.enabled = bool(config.get("enabled", False))
        self.rect = tuple(config.get("rect", (.15, .15, .85, .85)))
        if len(self.rect) != 4 or not all(math.isfinite(v) and 0 <= v <= 1 for v in self.rect):
            self.rect = (.15, .15, .85, .85)
        self.since = None
        self.ids = set()

    def check(self, hands, now):
        if not self.enabled:
            return True, ""
        x1, y1, x2, y2 = self.rect
        inside = bool(hands) and all(x1 <= x <= x2 and y1 <= y <= y2
                                     for pts in hands.values() for x,y,_ in pts)
        if not inside or set(hands) != self.ids:
            self.since = None
        self.ids = set(hands)
        if not inside:
            return False, "HAND OUTSIDE INTERACTION ZONE" if hands else "SHOW HAND IN ZONE"
        if self.since is None:
            self.since = now
        if now - self.since < .45:
            return False, "INSIDE - STABILIZING"
        return True, "HAND INSIDE INTERACTION ZONE"

class AirRectangle:
    """Recognize a two-handed TV review signal from a sequence of fingertip positions."""

    def __init__(self):
        self.zone = None
        self.release = False
        self.interrupt()

    def interrupt(self):
        self.phase = "start"
        self.preview = None
        self.started = None
        self.center = None
        self.edges = None
        self.bottom = None
        if self.zone:
            self.zone.check({}, 0)

    def check(self, hands, now):
        if self.zone:
            if self.release:
                if hands:
                    return False, "Area saved - lower both hands"
                self.release = False
            return self.zone.check(hands, now)

        start_hint = "DRS: bring both index fingertips together at the top"
        if len(hands) != 2 or (self.started is not None and now-self.started > 8):
            self.interrupt()
            return False, start_hint
        (lx, ly), (rx, ry) = sorted(points[8][:2] for points in hands.values())
        if not all(0 <= v <= 1 for v in (lx, ly, rx, ry)):
            self.interrupt()
            return False, start_hint
        cx, cy = (lx+rx)/2, (ly+ry)/2
        together = rx-lx <= .11 and abs(ly-ry) <= .09
        if self.phase == "start":
            if together:
                self.center = (cx, cy)
                self.started = now
                self.phase = "top"
            else:
                return False, start_hint

        mid, top = self.center
        if self.phase == "top":
            if max(abs(ly-top), abs(ry-top)) > .14:
                self.interrupt()
                return False, start_hint
            if lx <= mid-.13 and rx >= mid+.13:
                self.edges = (lx, rx)
                self.phase = "sides"
            self.preview = (lx,top,rx,top)
            return False, "DRS: trace the top edge outward"

        left, right = self.edges
        if self.phase == "sides":
            # The hands can keep widening before turning down the sides.
            if max(ly, ry) < top+.10:
                self.edges = left,right = min(left,lx),max(right,rx)
            if abs(lx-left) > .13 or abs(rx-right) > .13:
                self.interrupt()
                return False, start_hint
            self.preview = (left, top, right, max(top, min(ly,ry)))
            if min(ly,ry) >= top+.23 and abs(ly-ry) <= .12:
                self.bottom = cy
                self.phase = "bottom"
            return False, "DRS: trace both sides downward"

        if abs(lx-left) < .10 and abs(rx-right) < .10:
            self.bottom = max(self.bottom, cy)
        if max(abs(ly-self.bottom), abs(ry-self.bottom)) > .14:
            self.interrupt()
            return False, start_hint
        self.preview = (left, top, right, self.bottom)
        if together and abs(cx-(left+right)/2) <= (right-left)*.32:
            self.zone = InteractionZone({"enabled": True, "rect": self.preview})
            self.release = True
            return False, "DRS area saved - lower both hands"
        return False, "DRS: bring fingertips together along the bottom"
