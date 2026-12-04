"""Minimal, premium dashboard for GestureTouch AI."""

import tkinter as tk
from tkinter import font as tkfont

import cv2
from PIL import Image, ImageTk

from aditya_frontend.theme import COLORS as P


class HomePage(tk.Frame):
    PREVIEW_W = 440
    PREVIEW_H = 300

    def __init__(self, parent, app):
        super().__init__(parent, bg=P["bg"])
        self.app = app
        self._preview_photo = None
        self._preview_item = None
        self._build()

    def _build(self):
        app = self.app
        f_body = tkfont.Font(family="Segoe UI", size=9)
        f_small = tkfont.Font(family="Segoe UI", size=8)
        f_title = tkfont.Font(family="Segoe UI", size=23, weight="bold")
        f_section = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        f_mono = tkfont.Font(family="Consolas", size=9)

        header = tk.Frame(self, bg=P["bg"], padx=30, pady=22)
        header.pack(fill="x")
        title_block = tk.Frame(header, bg=P["bg"])
        title_block.pack(side="left")
        tk.Label(title_block, text="Dashboard", font=f_title,
                 bg=P["bg"], fg=P["text"]).pack(anchor="w")
        status = tk.Frame(header, bg=P["card"], highlightthickness=1,
                          highlightbackground=P["border"], padx=12, pady=8)
        status.pack(side="right", anchor="center")
        self._status_dot = tk.Label(status, text="●", font=f_small,
                                    bg=P["card"], fg=P["accent"])
        self._status_dot.pack(side="left", padx=(0, 7))
        self._status_label = tk.Label(status, text="STARTING CAMERA",
                                      font=f_small, bg=P["card"], fg=P["muted"])
        self._status_label.pack(side="left")

        body = tk.Frame(self, bg=P["bg"], padx=30)
        body.pack(fill="both", expand=True, pady=(0, 24))
        left = tk.Frame(body, bg=P["bg"])
        right = tk.Frame(body, bg=P["bg"])
        left.pack(side="left", fill="both", expand=True, padx=(0, 14))
        right.pack(side="right", fill="both", expand=True)

        # Primary destination cards
        tk.Label(left, text="WORKSPACES", font=f_small, bg=P["bg"],
                 fg=P["muted"]).pack(anchor="w", pady=(0, 8))
        self._workspace_card(
            left, "Windows Control",
            "Control your desktop with natural hand gestures.",
            "Launch control", P["accent"], app.launch_desktop_control,
            f_section, f_body, f_small,
        ).pack(fill="x", pady=(0, 9))
        self._workspace_card(
            left, "ATM Simulator",
            "Explore a touchless banking demo in a safe simulation.",
            "Open simulator", P["accent2"], lambda: app._show_page("atm"),
            f_section, f_body, f_small,
        ).pack(fill="x")

        # Compact, evenly spaced system metrics
        metrics = tk.Frame(left, bg=P["bg"])
        metrics.pack(fill="x", pady=(17, 17))
        self._metric(metrics, "FRAME RATE", "0", "FPS", P["accent2"], f_small, f_section)
        self._metric(metrics, "LATENCY", "0", "ms", P["accent"], f_small, f_section)
        self._metric(metrics, "ACTIONS", "0", "total", P["text"], f_small, f_section)

        # Small, legible gesture guide instead of a dense reference table
        guide = tk.Frame(left, bg=P["card"], highlightthickness=1,
                         highlightbackground=P["border"], padx=16, pady=14)
        guide.pack(fill="both", expand=True)
        guide_head = tk.Frame(guide, bg=P["card"])
        guide_head.pack(fill="x", pady=(0, 9))
        tk.Label(guide_head, text="Gesture guide", font=f_section,
                 bg=P["card"], fg=P["text"]).pack(side="left")
        tk.Label(guide_head, text="WINDOWS", font=f_small,
                 bg=P["card"], fg=P["muted"]).pack(side="right")
        guide_items = [
            ("Point", "Move cursor"), ("Pinch", "Click"),
            ("Thumb up / down", "Scroll"), ("Hold V-sign", "Choose window"),
        ]
        for index, (gesture, action) in enumerate(guide_items):
            row = tk.Frame(guide, bg=P["card"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=gesture, font=f_body, bg=P["card"],
                     fg=P["text"], anchor="w").pack(side="left")
            tk.Label(row, text=action, font=f_body, bg=P["card"],
                     fg=P["muted"], anchor="e").pack(side="right")
            if index < len(guide_items) - 1:
                tk.Frame(guide, bg=P["border"], height=1).pack(fill="x", pady=(3, 1))

        # Camera viewport has fixed geometry; changing source dimensions are
        # aspect-fitted and letterboxed inside the canvas to avoid visual jumps.
        camera_card = tk.Frame(right, bg=P["card"], highlightthickness=1,
                               highlightbackground=P["border"], padx=14, pady=13)
        camera_card.pack(fill="both", expand=True)
        camera_head = tk.Frame(camera_card, bg=P["card"])
        camera_head.pack(fill="x", pady=(0, 10))
        tk.Label(camera_head, text="Live camera", font=f_section,
                 bg=P["card"], fg=P["text"]).pack(side="left")
        tk.Label(camera_head, text="ON DEVICE", font=f_small,
                 bg=P["card"], fg=P["muted"]).pack(side="right")

        self._camera_canvas = tk.Canvas(
            camera_card, width=self.PREVIEW_W, height=self.PREVIEW_H,
            bg=P["camera"], highlightthickness=0, bd=0,
        )
        self._camera_canvas.pack(fill="both", expand=True)
        self._preview_item = self._camera_canvas.create_image(
            self.PREVIEW_W // 2, self.PREVIEW_H // 2, anchor="center")
        self._preview_placeholder = self._camera_canvas.create_text(
            self.PREVIEW_W // 2, self.PREVIEW_H // 2,
            text="Waiting for camera…", fill=P["muted"], font=("Segoe UI", 10),
        )

        separator = tk.Frame(camera_card, bg=P["border"], height=1)
        separator.pack(fill="x", pady=(12, 9))
        live_info = tk.Frame(camera_card, bg=P["card"])
        live_info.pack(fill="x")
        self._lbl_live_g = tk.Label(live_info, text="Gesture  —", font=f_mono,
                                    bg=P["card"], fg=P["accent2"])
        self._lbl_live_g.pack(side="left")
        self._lbl_live_a = tk.Label(live_info, text="Action  —", font=f_small,
                                    bg=P["card"], fg=P["muted"])
        self._lbl_live_a.pack(side="right")

        footer = tk.Frame(camera_card, bg=P["card"])
        footer.pack(fill="x", pady=(10, 0))
        self._redraw_btn = tk.Button(footer, text="Redraw control area", font=f_small, bg=P["card2"],
                  fg=P["text"], relief="flat", cursor="hand2",
                  command=app.engine.redraw_windows_zone.set)
        self._redraw_btn.pack(side="left")
        self._pause_btn = tk.Button(
            footer, text="Pause tracking", font=f_small, bg=P["card2"],
            fg=P["text"], activebackground=P["border"], activeforeground=P["text"],
            relief="flat", bd=0, padx=12, pady=5, cursor="hand2",
            command=app.engine.toggle_pause,
        )
        self._pause_btn.pack(side="right")

    def _workspace_card(self, parent, title, description, button_text,
                        accent, command, f_section, f_body, f_small):
        card = tk.Frame(parent, bg=P["card"], highlightthickness=1,
                        highlightbackground=P["border"], padx=15, pady=12)
        tk.Label(card, text=title, font=f_section, bg=P["card"],
                 fg=P["text"]).pack(anchor="w", pady=(4, 2))
        tk.Label(card, text=description, font=f_body, bg=P["card"],
                 fg=P["muted"], anchor="w").pack(anchor="w")
        tk.Button(card, text=button_text + "  →", font=f_small,
                  bg=accent, fg=P["bg"], activebackground=P["nav_sel"],
                  activeforeground=P["text"], relief="flat", bd=0,
                  padx=11, pady=6, cursor="hand2", command=command).pack(anchor="w", pady=(10, 0))
        return card

    def _metric(self, parent, label, value, unit, color, f_small, f_section):
        card = tk.Frame(parent, bg=P["card"], highlightthickness=1,
                        highlightbackground=P["border"], padx=12, pady=10)
        card.pack(side="left", fill="both", expand=True, padx=(0, 7))
        tk.Label(card, text=label, font=f_small, bg=P["card"],
                 fg=P["muted"]).pack(anchor="w")
        row = tk.Frame(card, bg=P["card"])
        row.pack(anchor="w", pady=(4, 0))
        lbl = tk.Label(row, text=value, font=f_section, bg=P["card"], fg=color)
        lbl.pack(side="left")
        tk.Label(row, text=f" {unit}", font=f_small, bg=P["card"],
                 fg=P["muted"]).pack(side="left", anchor="s", pady=(0, 2))
        if label == "FRAME RATE":
            self._lbl_fps = lbl
        elif label == "LATENCY":
            self._lbl_latency = lbl
        else:
            self._lbl_cmds = lbl

    def on_engine_tick(self):
        self._redraw_btn.configure(state="normal" if self.app.engine.drs_enabled else "disabled")
        state = self.app.engine.state
        with state.lock:
            fps = state.fps
            latency = state.latency_ms
            commands = state.commands_total
            gesture = state.last_gesture
            action = state.last_action
            frame = state.frame
            camera_ok = state.camera_ok
            paused = state.paused

        self._lbl_fps.configure(text=f"{fps:.0f}")
        self._lbl_latency.configure(text=f"{latency:.0f}")
        self._lbl_cmds.configure(text=str(commands))
        self._lbl_live_g.configure(text=f"Gesture  {gesture or '—'}")
        self._lbl_live_a.configure(text=f"Action  {action or '—'}")
        self._status_dot.configure(
            fg=P["accent"] if paused else P["green"] if camera_ok else P["muted"]
        )
        self._status_label.configure(
            text="GESTURES PAUSED" if paused else "CAMERA READY" if camera_ok else "STARTING CAMERA",
            fg=P["accent"] if paused else P["text"] if camera_ok else P["muted"],
        )
        self._pause_btn.configure(
            text="Resume tracking" if paused else "Pause tracking",
            bg=P["accent"] if paused else P["card2"],
            fg=P["bg"] if paused else P["text"],
        )

        if frame is None:
            return
        height, width = frame.shape[:2]
        cw, ch = self._camera_canvas.winfo_width(), self._camera_canvas.winfo_height()
        scale = min(cw / width, ch / height)
        size = (max(1, int(width * scale)), max(1, int(height * scale)))
        resized = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        image = ImageTk.PhotoImage(Image.fromarray(rgb))
        self._preview_photo = image
        self._camera_canvas.itemconfigure(self._preview_item, image=image)
        self._camera_canvas.itemconfigure(self._preview_placeholder, state="hidden")
        self._camera_canvas.coords(self._preview_item, cw // 2, ch // 2)
