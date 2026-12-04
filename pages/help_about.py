"""Help & About page."""
import tkinter as tk
from tkinter import font as tkfont, ttk

from aditya_frontend.theme import COLORS as C


class HelpPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._build()

    def _build(self):
        hf = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        bf = tkfont.Font(family="Segoe UI", size=9)
        tf = tkfont.Font(family="Segoe UI", size=16, weight="bold")

        tk.Label(self, text="?  Help & About", font=tf,
                 bg=C["bg"], fg=C["accent"]).pack(anchor="w", padx=28, pady=(20,4))

        canvas = tk.Canvas(self, bg=C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        sf = tk.Frame(canvas, bg=C["bg"], padx=28, pady=8)
        sf.bind("<Configure>",
                lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0), window=sf, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>",
                        lambda e: canvas.yview_scroll(int(-1*e.delta/120), "units"))

        sections = [
            ("About GestureTouch AI", C["accent"], [
                "GestureTouch AI is a touchless interaction platform built with",
                "Python, OpenCV, and MediaPipe.",
                "It allows you to control your Windows 11 desktop entirely through",
                "hand gestures detected by a standard webcam.",
                "",
                "Version: 1.0.0",
                "Engine: MediaPipe Hand Landmarker",
            ]),
            ("Core Gestures", C["green"], [
                "☝  Point (index finger)     →  Move cursor",
                "✊  Close fist quickly       →  Left click",
                "🤌  Pinch + hold 0.8s        →  Right click",
                "✊  Grab + move              →  Drag",
                "👍  Thumb up                 →  Scroll up",
                "👎  Thumb down               →  Scroll down",
                "✌  Joined fingers clockwise         →  Volume up",
                "✌  Joined fingers counterclockwise       →  Volume down",
                "✌  V-sign hold 0.7s         →  Open window chooser",
                "✌  V-sign slap left/right   →  Cycle windows",
                "3️⃣  Three fingers up         →  Minimize window",
            ]),
            ("ATM Simulator Gestures", C["accent3"], [
                "☝  Point                →  Highlight option",
                "✊  Close fist           →  Select / Confirm",
                "👍  Thumb up             →  Scroll up / Confirm",
                "👎  Thumb down           →  Scroll down / Cancel",
                "✌  V-sign slap left     →  Previous option",
                "✌  V-sign slap right    →  Next option",
                "👋  Wave                 →  Go back",
            ]),
            ("Tips for best recognition", C["yellow"], [
                "• Use in good lighting — avoid bright backlight behind you.",
                "• Keep your hand 30–60 cm from the camera.",
                "• Make gestures deliberately — hold for ~0.3 s.",
                "• Your hand must be fully within the POINTER ZONE rectangle.",
                "• Press P (or use topbar) to pause gesture detection.",
                "• Use Calibration page to adjust sensitivity if needed.",
            ]),
            ("Keyboard shortcuts (Windows Control)", C["green"], [
                "These work when the OpenCV preview was active (old mode).",
                "In the new GUI, all controls are on-screen.",
            ]),
        ]

        for title, color, lines in sections:
            tk.Frame(sf, bg=color, height=2).pack(fill="x", pady=(12,0))
            tk.Label(sf, text=title, font=hf, bg=C["bg"],
                     fg=color, anchor="w").pack(fill="x", pady=(2,4))
            for line in lines:
                tk.Label(sf, text=f"  {line}", font=bf, bg=C["bg"],
                         fg=C["text"] if line else C["bg"],
                         anchor="w", justify="left").pack(fill="x")
