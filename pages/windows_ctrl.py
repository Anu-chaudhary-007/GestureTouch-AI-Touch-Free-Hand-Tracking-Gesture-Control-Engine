"""Windows Control page — live camera + real OS gesture control."""

import sys
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from aditya_frontend.theme import COLORS as C

CONTROL_GROUPS = {
    "Mouse": [
        ("☝  Point",       "Move cursor"),
        ("✊  Palm to fist",  "Left click"),
        ("🤌  Pinch hold",  "Right click"),
        ("✊  Grab + move", "Drag"),
    ],
    "Scroll": [
        ("👍  Thumb up",   "Scroll up"),
        ("👎  Thumb down", "Scroll down"),
    ],
    "Volume": [
        ("✌  Joined fingers: clockwise",   "Volume up"),
        ("✌  Joined fingers: counterclockwise", "Volume down"),
    ],
    "Windows": [
        ("3️⃣  Three fingers",    "Minimize"),
        ("✌  V-sign hold",       "Choose window"),
        ("✌  V slap left/right", "Switch window"),
    ],
    "Browser": [
        ("Index + pinky, swipe left", "Back"),
        ("Index + pinky, swipe right", "Forward"),
    ],
    "Zoom": [
        ("🤏  Index spread",  "Zoom in"),
        ("🤏  Index close",   "Zoom out"),
    ],
}


class WindowsControlPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._active = False
        self._build()

    def _build(self):
        hf = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        bf = tkfont.Font(family="Segoe UI", size=9)
        sf = tkfont.Font(family="Segoe UI", size=8)
        tf = tkfont.Font(family="Segoe UI", size=16, weight="bold")
        mf = tkfont.Font(family="Consolas",  size=9)

        # Header
        hdr = tk.Frame(self, bg=C["bg"], padx=28, pady=14)
        hdr.pack(fill="x")
        tk.Label(hdr, text="⊞  Windows Control", font=tf,
                 bg=C["bg"], fg=C["accent"]).pack(side="left")
        self._lbl_status = tk.Label(
            hdr, text="  ● INACTIVE", font=bf,
            bg=C["bg"], fg=C["muted"]
        )
        self._lbl_status.pack(side="left", padx=12)

        # Control buttons
        ctrl = tk.Frame(hdr, bg=C["bg"])
        ctrl.pack(side="right")
        self._btn_start = tk.Button(
            ctrl, text="▶  Start Control",
            font=hf, bg=C["accent"], fg=C["bg"],
            relief="flat", padx=14, pady=5, cursor="hand2",
            command=self._start,
        )
        self._btn_start.pack(side="left", padx=4)
        self._btn_pause = tk.Button(
            ctrl, text="⏸  Pause",
            font=bf, bg=C["card2"], fg=C["text"],
            relief="flat", padx=10, pady=5, cursor="hand2",
            command=self.app.engine.toggle_pause,
        )
        self._btn_pause.pack(side="left", padx=4)
        tk.Button(
            ctrl, text="⏹  Stop",
            font=bf, bg=C["red"], fg="white",
            relief="flat", padx=10, pady=5, cursor="hand2",
            command=self._stop,
        ).pack(side="left", padx=4)

        # Body
        body = tk.Frame(self, bg=C["bg"], padx=20)
        body.pack(fill="both", expand=True)

        left  = tk.Frame(body, bg=C["bg"])
        right = tk.Frame(body, bg=C["bg"], width=300)
        left.pack(side="left",  fill="both", expand=True, padx=(0, 12))
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        # Camera
        cam = tk.Frame(left, bg=C["card"], padx=10, pady=10)
        cam.pack(fill="both", expand=True)
        tk.Label(cam, text="Live Hand Tracking", font=hf,
                 bg=C["card"], fg=C["accent"]).pack(anchor="w")

        self._cam_lbl = tk.Label(cam, bg="#000", text="Start control to see feed",
                                 fg=C["muted"])
        self._cam_lbl.pack(fill="both", expand=True, pady=6)

        # Live status
        status_row = tk.Frame(cam, bg=C["card"])
        status_row.pack(fill="x")
        self._lbl_gesture = tk.Label(status_row, text="Gesture: —",
                                     font=mf, bg=C["card"], fg=C["green"])
        self._lbl_gesture.pack(side="left")
        self._lbl_action = tk.Label(status_row, text="  |  Action: —",
                                    font=sf, bg=C["card"], fg=C["yellow"])
        self._lbl_action.pack(side="left")
        self._lbl_fps = tk.Label(status_row, text="",
                                 font=sf, bg=C["card"], fg=C["muted"])
        self._lbl_fps.pack(side="right")

        # Right: control reference cards
        for group, items in CONTROL_GROUPS.items():
            card = tk.Frame(right, bg=C["card"], padx=12, pady=8)
            card.pack(fill="x", pady=(0, 6))
            tk.Label(card, text=group, font=hf, bg=C["card"],
                     fg=C["accent2"]).pack(anchor="w")
            for gesture, action in items:
                row = tk.Frame(card, bg=C["card"])
                row.pack(fill="x", pady=1)
                tk.Label(row, text=gesture, font=sf, bg=C["card"],
                         fg=C["text"], width=20, anchor="w").pack(side="left")
                tk.Label(row, text=f"→ {action}", font=sf, bg=C["card"],
                         fg=C["muted"]).pack(side="left")

        # Settings shortcut
        tk.Button(
            right,
            text="⚙  Open Gesture Settings",
            font=bf, bg=C["card2"], fg=C["text"],
            relief="flat", padx=10, pady=6, cursor="hand2",
            command=lambda: self.app._show_page("settings"),
        ).pack(fill="x", pady=(4, 0))

    # ------------------------------------------------------------------
    def _start(self):
        self._active = True
        self.app.engine.resume()
        self.app.dispatcher.set_mode("windows")
        self._lbl_status.configure(text="  ● ACTIVE", fg=C["green"])
        self._btn_start.configure(bg=C["card2"], fg=C["text"])

    def _stop(self):
        self._active = False
        self.app.dispatcher.set_mode("none")
        self._lbl_status.configure(text="  ● INACTIVE", fg=C["muted"])
        self._btn_start.configure(bg=C["accent"], fg=C["bg"])

    def on_show(self):
        self._start()

    def on_engine_tick(self):
        s = self.app.engine.state
        with s.lock:
            gesture = s.last_gesture
            action  = s.last_action
            fps     = s.fps
            latency = s.latency_ms
            frame   = s.frame
            paused  = s.paused

        self._btn_pause.configure(text="Resume" if paused else "Pause")
        if not self._active:
            return

        self._lbl_gesture.configure(text=f"Gesture: {gesture or '—'}")
        self._lbl_action.configure(text=f"  |  Action: {action or '—'}")
        self._lbl_fps.configure(text=f"{fps:.0f} FPS  {latency:.0f}ms")

        if frame is not None:
            try:
                import cv2
                from PIL import Image, ImageTk
                h, w = frame.shape[:2]
                scale = min(560/w, 340/h)
                nw, nh = int(w*scale), int(h*scale)
                resized = cv2.resize(frame, (nw, nh))
                rgb     = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
                img     = ImageTk.PhotoImage(Image.fromarray(rgb))
                self._cam_lbl.configure(image=img, text="")
                self._cam_lbl._img = img
            except Exception:
                pass
