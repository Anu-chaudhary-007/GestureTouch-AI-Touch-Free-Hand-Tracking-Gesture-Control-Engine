"""
GestureTouch AI — Main application window.
Dark navy theme, sidebar navigation, top status bar.
"""

import sys
import json
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from typing import Dict, Optional

import cv2
from PIL import Image, ImageTk

sys.path.insert(0, str(Path(__file__).parent.parent))

from anu_vision.gesture_engine import GestureEngine
from kunal_backend.mode_dispatcher import ModeDispatcher

# ── Colour palette ────────────────────────────────────────────────────────────
from aditya_frontend.theme import COLORS as C, style_controls

NAV_ITEMS = [
    ("studio",   "GS",  "Gesture Studio"),
    ("home",     "⌂",  "Home"),
    ("windows",  "⊞",  "Windows Control"),
    ("atm",      "🏧", "ATM Simulator"),
    ("android",  "📱", "Android Control"),
    ("settings", "⚙",  "Gesture Settings"),
    ("calib",    "◎",  "Calibration"),
    ("analytics","▤",  "Analytics"),
    ("help",     "?",  "Help & About"),
]


class AppWindow:
    """Root application window."""

    def __init__(self, config_path: Path, camera_index: int = 0) -> None:
        self.config_path  = config_path
        self.camera_index = camera_index

        # Shared engine + dispatcher
        self.engine     = GestureEngine(config_path, camera_index)
        self.dispatcher = ModeDispatcher(self._camera_action, self._choose_window)
        self.engine.windows_control_active = lambda: self.dispatcher.mode == "windows"
        self.engine.atm_control_active = lambda: self.dispatcher.mode == "atm"
        self.engine.set_action_callback(self._on_gesture_event)
        self.engine.set_action_context_provider(lambda: self.dispatcher.epoch)

        self._current_page: str = "home"
        self._page_frames:  Dict[str, tk.Frame] = {}
        self._chooser = None
        self._desktop_preview = None
        self._desktop_preview_image = None
        self._last_preview_frame = None
        self._gesture_events = queue.SimpleQueue()
        self._last_pointer = None

        self._build_root()
        self._build_topbar()
        self._build_sidebar()
        self._build_content()
        self._load_pages()
        self._show_page("home")

        # Start engine + UI refresh loop
        self.engine.start()
        self._refresh_topbar()

    # ------------------------------------------------------------------
    # Window scaffold
    # ------------------------------------------------------------------

    def _build_root(self) -> None:
        self.root = tk.Tk()
        style_controls(self.root)
        self.root.title("GestureTouch AI")
        self.root.configure(bg=C["bg"])
        self.root.geometry("1280x780")
        self.root.minsize(1024, 680)
        try:
            self.root.state("zoomed")
        except tk.TclError:
            pass
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Fonts
        self.f_title  = tkfont.Font(family="Segoe UI", size=18, weight="bold")
        self.f_head   = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        self.f_body   = tkfont.Font(family="Segoe UI", size=9)
        self.f_small  = tkfont.Font(family="Segoe UI", size=8)
        self.f_mono   = tkfont.Font(family="Consolas",  size=9)
        self.f_icon   = tkfont.Font(family="Segoe UI",  size=14)
        self.f_nav    = tkfont.Font(family="Segoe UI",  size=10, weight="bold")

    def _build_topbar(self) -> None:
        self.topbar = tk.Frame(self.root, bg=C["sidebar"],
                               height=52, bd=0)
        self.topbar.pack(fill="x", side="top")
        self.topbar.pack_propagate(False)

        # Logo
        mark = tk.Canvas(self.topbar, width=34, height=34, bg=C["sidebar"],
                         highlightthickness=0)
        mark.pack(side="left", padx=(18, 8))
        for x, top, bottom in ((5,14,22),(11,8,26),(17,4,29),(23,9,25),(29,14,21)):
            mark.create_line(x,top,x,bottom,fill=C["accent"],width=3,capstyle="round")
        tk.Label(self.topbar, text="GestureTouch AI", font=self.f_title,
                 bg=C["sidebar"], fg=C["text"]).pack(side="left")

        # Right-side status pills
        self._tb_right = tk.Frame(self.topbar, bg=C["sidebar"])
        self._tb_right.pack(side="right", padx=12)

        self._lbl_cam    = self._pill(self._tb_right, "CAM", "●", C["muted"])
        self._lbl_ai     = self._pill(self._tb_right, "AI", "●", C["muted"])
        self._lbl_mode   = self._pill(self._tb_right, "MODE", "IDLE", C["muted"])
        self._lbl_fps    = self._pill(self._tb_right, "FPS", "0", C["muted"])

        self._drs_text = tk.StringVar(value="DRS on" if self.engine.drs_enabled else "DRS off")
        tk.Button(self._tb_right, textvariable=self._drs_text, command=self._toggle_drs,
                  bg=C["card2"], fg=C["text"], relief="flat", padx=10,
                  cursor="hand2").pack(side="right", padx=4)

        # Emergency stop
        tk.Button(
            self._tb_right,
            text="  ⏹  STOP  ",
            font=self.f_head,
            bg=C["red"], fg="white",
            relief="flat", bd=0, padx=10, pady=4,
            cursor="hand2",
            command=self._emergency_stop,
        ).pack(side="right", padx=(10, 4), pady=8)

    def _toggle_drs(self):
        from tkinter import messagebox
        try:
            config = json.loads(self.config_path.read_text(encoding="utf-8"))
            enabled = not config.get("drsEnabled", True)
            config["drsEnabled"] = enabled
            temp = self.config_path.with_suffix(".drs.tmp")
            temp.write_text(json.dumps(config, indent=2), encoding="utf-8")
            temp.replace(self.config_path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("DRS setting", str(exc), parent=self.root)
            return
        self.engine.reload_config()
        self._drs_text.set("DRS on" if enabled else "DRS off")

    def _pill(self, parent, label: str, value: str, color: str):
        frame = tk.Frame(parent, bg=C["card"], padx=8, pady=3)
        frame.pack(side="right", padx=4, pady=10)
        tk.Label(frame, text=f"{label}:", font=self.f_small,
                 bg=C["card"], fg=C["muted"]).pack(side="left")
        lbl = tk.Label(frame, text=value, font=self.f_small,
                       bg=C["card"], fg=color)
        lbl.pack(side="left", padx=(2, 0))
        return lbl

    def _build_sidebar(self) -> None:
        self.sidebar = tk.Frame(self.root, bg=C["sidebar"], width=210)
        self.sidebar.pack(fill="y", side="left")
        self.sidebar.pack_propagate(False)

        tk.Frame(self.sidebar, bg=C["border"], height=1).pack(fill="x")

        self._nav_btns: Dict[str, tk.Frame] = {}
        for page_id, icon, label in NAV_ITEMS:
            if page_id in ("studio", "settings"):
                heading = "Workspaces" if page_id == "studio" else "Configuration"
                tk.Label(self.sidebar, text=heading, font=self.f_small, anchor="w",
                         bg=C["sidebar"], fg=C["muted"]).pack(fill="x", padx=18, pady=(12, 3))
            self._nav_btns[page_id] = self._nav_item(page_id, icon, label)

        # Version tag at bottom
        tk.Label(self.sidebar, text="v1.0.0  |  GestureTouch AI",
                 font=self.f_small, bg=C["sidebar"],
                 fg=C["muted"]).pack(side="bottom", pady=8)

    def _nav_item(self, page_id: str, icon: str, label: str) -> tk.Frame:
        frame = tk.Frame(self.sidebar, bg=C["sidebar"], cursor="hand2",
                         padx=0, pady=0)
        frame.pack(fill="x", padx=7, pady=1)

        inner = tk.Frame(frame, bg=C["sidebar"], padx=14, pady=10)
        inner.pack(fill="x")

        tk.Label(inner, text=icon, font=self.f_icon,
                 bg=C["sidebar"], fg=C["muted"],
                 width=2, anchor="w").pack(side="left")

        txt_color = C["muted"]
        if page_id == "android":
            label += "  🔒"
            txt_color = C["muted"]

        lbl = tk.Label(inner, text=label, font=self.f_nav,
                       bg=C["sidebar"], fg=txt_color, anchor="w")
        lbl.pack(side="left", padx=8)

        def _enter(e, f=inner):
            if self._current_page != page_id:
                try:
                    f.configure(bg=C["nav_hover"])
                except tk.TclError:
                    pass
                for w in f.winfo_children():
                    try:
                        w.configure(bg=C["nav_hover"])
                    except tk.TclError:
                        pass

        def _leave(e, f=inner):
            if self._current_page != page_id:
                try:
                    f.configure(bg=C["sidebar"])
                except tk.TclError:
                    pass
                for w in f.winfo_children():
                    try:
                        w.configure(bg=C["sidebar"])
                    except tk.TclError:
                        pass

        def _click(e, pid=page_id):
            self._show_page(pid)

        for w in (frame, inner, lbl):
            w.bind("<Enter>", _enter)
            w.bind("<Leave>", _leave)
            w.bind("<Button-1>", _click)

        return inner

    def _build_content(self) -> None:
        self.content = tk.Frame(self.root, bg=C["bg"])
        self.content.pack(fill="both", expand=True)

    # ------------------------------------------------------------------
    # Page management
    # ------------------------------------------------------------------

    def _load_pages(self) -> None:
        from aditya_frontend.pages.home        import HomePage
        from aditya_frontend.pages.windows_ctrl import WindowsControlPage
        from aditya_frontend.pages.atm         import ATMPage
        from aditya_frontend.pages.android     import AndroidPage
        from aditya_frontend.pages.settings    import SettingsPage
        from aditya_frontend.pages.gesture_studio import GestureStudioPage
        from aditya_frontend.pages.calibration import CalibrationPage
        from aditya_frontend.pages.analytics   import AnalyticsPage
        from aditya_frontend.pages.help_about  import HelpPage

        pages = {
            "home":      HomePage,
            "windows":   WindowsControlPage,
            "atm":       ATMPage,
            "android":   AndroidPage,
            "settings":  SettingsPage,
            "studio":    GestureStudioPage,
            "calib":     CalibrationPage,
            "analytics": AnalyticsPage,
            "help":      HelpPage,
        }
        for pid, cls in pages.items():
            frame = cls(self.content, self)
            frame.place(x=0, y=0, relwidth=1, relheight=1)
            self._page_frames[pid] = frame

    def _show_page(self, page_id: str) -> None:
        if page_id == "android":
            # Just show it, it handles coming-soon display
            pass
        previous = self._page_frames.get(self._current_page)
        if previous is not None and page_id != self._current_page and hasattr(previous, "on_hide"):
            previous.on_hide()
        self._current_page = page_id

        # Update sidebar selection
        for pid, inner in self._nav_btns.items():
            is_sel = pid == page_id
            bg = C["nav_sel"] if is_sel else C["sidebar"]
            try:
                inner.configure(bg=bg)
            except tk.TclError:
                pass
            for w in inner.winfo_children():
                try:
                    w.configure(bg=bg)
                    if isinstance(w, tk.Label):
                        w.configure(fg=C["accent"] if is_sel else C["muted"])
                except tk.TclError:
                    pass

        # Switch mode dispatcher
        if page_id in ("home", "windows"):
            self.dispatcher.set_mode("windows")
        elif page_id == "atm":
            self.dispatcher.set_mode("atm")
        else:
            self.dispatcher.set_mode("none")

        # Raise page
        if page_id in self._page_frames:
            self._page_frames[page_id].lift()
            if hasattr(self._page_frames[page_id], "on_show"):
                self._page_frames[page_id].on_show()

        # Update mode pill
        mode_names = {
            "home": "WINDOWS", "windows": "WINDOWS", "atm": "ATM",
            "android": "ANDROID", "none": "IDLE",
        }
        mode = mode_names.get(page_id, "IDLE")
        color = {
            "WINDOWS": C["accent"],
            "ATM":     C["accent3"],
            "IDLE":    C["muted"],
        }.get(mode, C["muted"])
        self._lbl_mode.configure(text=mode, fg=color)

    def launch_desktop_control(self) -> None:
        """Enable Windows actions and leave a compact camera preview visible."""
        self._show_page("windows")
        self._open_desktop_preview()
        self.root.after(150, self.root.iconify)

    def _choose_window(self):
        from aditya_frontend.window_chooser import activate, open_windows
        if self._chooser is not None and self._chooser.winfo_exists():
            self._chooser.lift()
            return "Window chooser open"
        windows = open_windows()
        popup = self._chooser = tk.Toplevel(self.root)
        popup.title("Choose a window")
        popup.attributes("-topmost", True)
        popup.configure(bg=C["card"], padx=16, pady=12)
        x = max(0, (popup.winfo_screenwidth()-500)//2)
        y = max(0, (popup.winfo_screenheight()-330)//2)
        popup.geometry(f"500x330+{x}+{y}")
        status = tk.Label(popup, text="Point at a window and pinch to switch",
                          font=self.f_head, bg=C["card"], fg=C["text"])
        status.pack(anchor="w", pady=(0,8))
        body = tk.Frame(popup)
        body.pack(fill="both", expand=True)
        listing = tk.Listbox(body, font=self.f_body, bg=C["bg"], fg=C["text"],
                             selectbackground=C["nav_sel"], activestyle="none")
        scroll = tk.Scrollbar(body, command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        listing.pack(fill="both", expand=True)
        for _, title in windows:
            listing.insert("end", title)
        def select(event):
            if not windows:
                return
            index = listing.nearest(event.y)
            bounds = listing.bbox(index)
            if not bounds or not bounds[1] <= event.y < bounds[1]+bounds[3]:
                return
            if activate(windows[index][0]):
                popup.destroy()
            else:
                status.configure(text="Windows could not activate that window.")
        listing.bind("<ButtonRelease-1>", select)
        tk.Button(popup,text="Cancel",command=popup.destroy).pack(anchor="e",pady=(6,0))
        popup.bind("<Escape>", lambda _: popup.destroy())
        popup.lift()
        return "Window chooser open"

    def _camera_action(self, action):
        if action == "OPEN_CAMERA":
            self._open_desktop_preview()
            return "Camera preview opened"
        with self.engine.state.lock:
            frame = self.engine.state.photo_frame if self.engine.state.camera_ok else None
        if frame is None:
            return "Photo unavailable: waiting for camera"
        folder = Path.home() / "Pictures" / "GestureTouch"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"Photo-{time.time_ns()}.jpg"
            ok, jpeg = cv2.imencode(".jpg", frame)
            if not ok:
                return "Photo encoding failed"
            path.write_bytes(jpeg.tobytes())
            return f"Photo saved: {path.name}"
        except (OSError, cv2.error) as exc:
            return f"Photo failed: {exc}"

    def _open_desktop_preview(self) -> None:
        if self._desktop_preview is not None and self._desktop_preview.winfo_exists():
            self._desktop_preview.deiconify()
            self._desktop_preview.lift()
            return

        preview = tk.Toplevel(self.root)
        preview.title("GestureTouch Camera")
        preview.configure(bg=C["bg"])
        preview.geometry("500x410")
        preview.resizable(False, False)
        preview.protocol("WM_DELETE_WINDOW", self._restore_dashboard)
        self._desktop_preview = preview

        tk.Label(preview, text="Live Hand Tracking", font=self.f_head,
                 bg=C["bg"], fg=C["accent"]).pack(anchor="w", padx=10, pady=(8, 4))
        self._preview_label = tk.Label(preview, bg="#000000", fg=C["muted"],
                                       text="Waiting for camera…", width=60, height=20)
        self._preview_label.pack(fill="both", expand=True, padx=10)
        self._preview_status = tk.Label(preview, text="Windows control active",
                                        font=self.f_small, bg=C["bg"], fg=C["green"])
        self._preview_status.pack(anchor="w", padx=10, pady=4)
        tk.Button(preview, text="Return to dashboard", font=self.f_body,
                  bg=C["card2"], fg=C["text"], relief="flat",
                  command=self._restore_dashboard).pack(anchor="e", padx=10, pady=(0, 8))

    def _restore_dashboard(self) -> None:
        if self._desktop_preview is not None:
            try:
                self._desktop_preview.destroy()
            except tk.TclError:
                pass
            self._desktop_preview = None
        self.root.deiconify()
        self.root.state("zoomed")
        self.root.lift()

    def _refresh_desktop_preview(self) -> None:
        preview = self._desktop_preview
        if preview is None:
            return
        try:
            if not preview.winfo_exists():
                self._desktop_preview = None
                return
            with self.engine.state.lock:
                frame = self.engine.state.frame
                gesture = self.engine.state.last_gesture
                action = self.engine.state.last_action
            if frame is not None:
                h, w = frame.shape[:2]
                scale = min(480 / w, 290 / h)
                resized = cv2.resize(frame, (int(w * scale), int(h * scale)))
                rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
                self._desktop_preview_image = ImageTk.PhotoImage(Image.fromarray(rgb))
                self._preview_label.configure(image=self._desktop_preview_image, text="")
            self._preview_status.configure(text=f"{gesture or 'Waiting for gesture'}  |  {action or ''}")
        except tk.TclError:
            self._desktop_preview = None

    # ------------------------------------------------------------------
    # Topbar refresh
    # ------------------------------------------------------------------

    def _refresh_topbar(self) -> None:
        s = self.engine.state
        with s.lock:
            cam_ok = s.camera_ok
            fps    = s.fps
            paused = s.paused
            pointer = s.pointer if s.zone_allowed else None
            pointer_epoch = s.pointer_epoch

        # Camera
        self._lbl_cam.configure(
            text="● ON" if cam_ok else "● OFF",
            fg=C["green"] if cam_ok else C["red"],
        )
        # AI engine
        self._lbl_ai.configure(
            text="● RUNNING" if cam_ok and not paused else "● PAUSED",
            fg=C["green"] if cam_ok and not paused else C["yellow"],
        )
        # FPS
        self._lbl_fps.configure(text=f"{fps:.0f}", fg=C["accent"])

        # Notify active page
        pid = self._current_page
        if pid in self._page_frames:
            pg = self._page_frames[pid]
            if hasattr(pg, "on_engine_tick"):
                pg.on_engine_tick()
        self._drain_gesture_events()
        if (pointer is not None and not paused
                and self.dispatcher.mode == "windows"
                and pointer_epoch == self.dispatcher.epoch):
            if pointer != self._last_pointer:
                try:
                    self.dispatcher.dispatch_pointer(*pointer)
                    self._last_pointer = pointer
                except OSError:
                    pass
        else:
            self._last_pointer = None
        self._refresh_desktop_preview()

        self.root.after(66, self._refresh_topbar)   # ~15 Hz UI refresh

    # ------------------------------------------------------------------
    # Gesture events
    # ------------------------------------------------------------------

    def _on_gesture_event(self, hand_id: str, gesture: str, action: str,
                          expected_epoch: Optional[int] = None) -> None:
        # The engine calls this from its capture thread. Queue it so both the
        # ATM widgets and Windows input adapter are handled by Tk's UI thread.
        epoch = self.dispatcher.epoch if expected_epoch is None else expected_epoch
        with self.engine.state.lock:
            generation = self.engine.state.zone_generation
        self._gesture_events.put((hand_id, gesture, action, epoch, generation))

    def _drain_gesture_events(self) -> None:
        while True:
            try:
                hand_id, gesture, action, epoch, generation = self._gesture_events.get_nowait()
            except queue.Empty:
                return
            with self.engine.state.lock:
                eligible = self.engine.state.zone_allowed and generation == self.engine.state.zone_generation
            if not eligible and action != "LEFT_BUTTON_UP":
                continue
            if (gesture in ("two_finger_slap_left", "two_finger_slap_right")
                    and self.dispatcher.mode == "windows" and epoch == self.dispatcher.epoch
                    and self._chooser is not None and self._chooser.winfo_exists()):
                self._chooser.destroy()
            result = self.dispatcher.dispatch(hand_id, gesture, action, expected_epoch=epoch)
            if result != "inactive" and self.dispatcher.mode == "windows":
                with self.engine.state.lock:
                    self.engine.state.last_action = result

    # ------------------------------------------------------------------
    # Controls
    # ------------------------------------------------------------------

    def _emergency_stop(self) -> None:
        with self.engine.state.lock:
            self.engine.state.paused = True
        self._show_page("home")
        self.dispatcher.set_mode("none")
        self._lbl_mode.configure(text="IDLE", fg=C["muted"])

    def _on_close(self) -> None:
        self.dispatcher.set_mode("none")
        self.engine.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
