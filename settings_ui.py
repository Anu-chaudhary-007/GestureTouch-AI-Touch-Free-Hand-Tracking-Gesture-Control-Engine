"""
Settings UI for touchless gesture control.

Launched as a subprocess by main.py so that the tkinter main-loop runs
in its own process — completely isolated from OpenCV's win32 message pump.

Usage:
    python settings_ui.py [/path/to/config.json]
"""

import json
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk
from pathlib import Path
from typing import Dict, List, Set

# ---------------------------------------------------------------------------
# Gesture catalogue
# ---------------------------------------------------------------------------

GESTURE_LABELS: Dict[str, str] = {
    "point":               "Point  (index finger up)",
    "pinch":               "Pinch  (thumb + index close)",
    "open_palm":           "Open Palm  (all fingers out)",
    "grab":                "Grab / Fist  (all fingers closed)",
    "swipe_left":          "Swipe Left",
    "swipe_right":         "Swipe Right",
    "swipe_up":            "Swipe Up",
    "swipe_down":          "Swipe Down",
    "two_fingers_up":      "Two Fingers Up  (V-sign, hold = switch window)",
    "two_finger_slap_left":  "V-sign Slap Left  (switch window back)",
    "two_finger_slap_right": "V-sign Slap Right  (switch window forward)",
    "three_fingers_up":    "Three Fingers Up",
    "four_fingers_up":     "Four Fingers Up",
    "thumb_up":            "Thumb Up",
    "thumb_down":          "Thumb Down",
    "two_finger_pinch":    "Two-Finger Pinch  (thumb + middle)",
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
    "palm_slap_up":          "Palm Slap Up  (open palm, flick upward = scroll up)",
    "palm_slap_down":        "Palm Slap Down  (open palm, flick downward = scroll down)",
    "pinch_hold":            "Pinch Hold  (hold pinch 0.8s = right click)",
    "pinch_zoom_out":      "Pinch Zoom Out  (2 index fingers close)",
    "palm_to_fist":        "Palm to Fist  (open hand, quickly close = click)",
}

AVAILABLE_ACTIONS: List[str] = [
    "NONE",
    "POINTER",
    "LEFT_CLICK",
    "RIGHT_CLICK",
    "MIDDLE_CLICK",
    "DOUBLE_CLICK",
    "DRAG",
    "SCROLL_UP",
    "SCROLL_DOWN",
    "SCROLL_LEFT",
    "SCROLL_RIGHT",
    "NEXT_SLIDE",
    "PREVIOUS_SLIDE",
    "VOLUME_UP",
    "VOLUME_DOWN",
    "MUTE",
    "MEDIA_PLAY_PAUSE",
    "MEDIA_NEXT",
    "MEDIA_PREVIOUS",
    "ZOOM_IN",
    "ZOOM_OUT",
    "COPY",
    "PASTE",
    "CUT",
    "UNDO",
    "REDO",
    "SELECT_ALL",
    "CLOSE_WINDOW",
    "MINIMIZE_WINDOW",
    "MAXIMIZE_WINDOW",
    "SWITCH_WINDOW",
    "SWITCH_WINDOW_LEFT",
    "SWITCH_WINDOW_RIGHT",
    "SHOW_DESKTOP",
    "SCREENSHOT",
    "BROWSER_BACK",
    "BROWSER_FORWARD",
    "BROWSER_REFRESH",
    "OPEN_TASKVIEW",
    "VIRTUAL_DESKTOP_LEFT",
    "VIRTUAL_DESKTOP_RIGHT",
    "ARROW_UP",
    "ARROW_DOWN",
    "ARROW_LEFT",
    "ARROW_RIGHT",
    "DISPLAY_ONLY",
]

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

# ---------------------------------------------------------------------------
# Colour tokens
# ---------------------------------------------------------------------------
_BG      = "#1e1e2e"
_SIDEBAR = "#181825"
_CARD    = "#313244"
_ACCENT  = "#cba6f7"
_ACCENT2 = "#89b4fa"
_GREEN   = "#a6e3a1"
_YELLOW  = "#f9e2af"
_RED     = "#f38ba8"
_TEXT    = "#cdd6f4"
_MUTED   = "#6c7086"
_HOVER   = "#45475a"
_GAMING  = "#f38ba8"
_DISABLED_BG = "#2a1a1a"
_DISABLED_FG = "#6c7086"


# ---------------------------------------------------------------------------
# Main app
# ---------------------------------------------------------------------------

class SettingsApp:
    def __init__(self, config_path: Path) -> None:
        self._config_path = config_path
        self._config      = self._load_config()
        self._root        = tk.Tk()

        # Per-gesture: action StringVar + enabled BooleanVar
        self._action_vars:  Dict[str, tk.StringVar]  = {}
        self._enabled_vars: Dict[str, tk.BooleanVar] = {}

        self._cooldown_var = tk.IntVar(
            value=int(self._config.get("cooldownMs", 250))
        )
        self._gaming_var = tk.BooleanVar(
            value=bool(self._config.get("gamingMode", False))
        )
        self._build()

    def run(self) -> None:
        self._root.mainloop()

    # ------------------------------------------------------------------
    # Config I/O
    # ------------------------------------------------------------------

    def _load_config(self) -> dict:
        try:
            with open(self._config_path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return {"sdkVersion": "0.1.0", "cooldownMs": 250,
                    "gamingMode": False, "disabled": [], "mappings": {}}

    def _save(self) -> None:
        mappings: dict = {}
        disabled: List[str] = []

        for gkey, avar in self._action_vars.items():
            action = avar.get()
            if action and action != "NONE":
                mappings[gkey] = action
            # If toggle is OFF, add to disabled list
            if not self._enabled_vars[gkey].get():
                disabled.append(gkey)

        config = dict(self._config)
        config["mappings"]   = mappings
        config["cooldownMs"] = self._cooldown_var.get()
        config["gamingMode"] = bool(self._gaming_var.get())
        config["disabled"]   = disabled

        try:
            with open(self._config_path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2)
            messagebox.showinfo(
                "Saved",
                "Settings saved!\nThe camera window reloads them automatically.",
                parent=self._root,
            )
            self._root.destroy()
        except OSError as exc:
            messagebox.showerror("Save failed", str(exc), parent=self._root)

    def _reset_defaults(self) -> None:
        defaults = {
            "point": "POINTER", "pinch": "LEFT_CLICK",
            "open_palm": "RIGHT_CLICK", "grab": "DRAG",
            "swipe_left": "PREVIOUS_SLIDE", "swipe_right": "NEXT_SLIDE",
            "swipe_up": "SCROLL_UP", "swipe_down": "SCROLL_DOWN",
            "thumb_up": "VOLUME_UP", "thumb_down": "VOLUME_DOWN",
            "pinch_zoom_in": "ZOOM_IN", "pinch_zoom_out": "ZOOM_OUT",
        }
        for gkey in self._action_vars:
            self._action_vars[gkey].set(defaults.get(gkey, "NONE"))
            self._enabled_vars[gkey].set(True)
        self._cooldown_var.set(250)
        self._gaming_var.set(False)

    # ------------------------------------------------------------------
    # UI Build
    # ------------------------------------------------------------------

    def _build(self) -> None:
        root = self._root
        root.title("Gesture Settings")
        root.configure(bg=_BG)
        root.geometry("860x680")
        root.minsize(720, 540)
        root.resizable(True, True)

        tf  = tkfont.Font(family="Segoe UI", size=13, weight="bold")
        hf  = tkfont.Font(family="Segoe UI", size=10, weight="bold")
        bf  = tkfont.Font(family="Segoe UI", size=9)
        mf  = tkfont.Font(family="Consolas",  size=9)
        sf  = tkfont.Font(family="Segoe UI", size=8)

        # Header
        hdr = tk.Frame(root, bg=_SIDEBAR, height=54)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tk.Label(hdr, text="  Gesture Settings", font=tf,
                 bg=_SIDEBAR, fg=_ACCENT).pack(side="left", pady=10)
        tk.Label(hdr,
                 text="  Customise gestures, actions, enable/disable, gaming mode",
                 font=bf, bg=_SIDEBAR, fg=_MUTED).pack(side="left", pady=10)

        # Tab strip
        tab_bar = tk.Frame(root, bg=_SIDEBAR, height=34)
        tab_bar.pack(fill="x")
        tab_bar.pack_propagate(False)

        content = tk.Frame(root, bg=_BG)
        content.pack(fill="both", expand=True)

        tab_frames: dict = {}
        tab_btns:   dict = {}

        def _show(name: str) -> None:
            for f in tab_frames.values():
                f.pack_forget()
            tab_frames[name].pack(fill="both", expand=True)
            for n, b in tab_btns.items():
                b.configure(bg=_ACCENT if n==name else _SIDEBAR,
                            fg=_BG     if n==name else _MUTED)

        for tab_id, tab_lbl in [
            ("general", "  General Gestures  "),
            ("gaming",  "  Gaming Mode  "),
            ("about",   "  How To Use  "),
        ]:
            btn = tk.Label(tab_bar, text=tab_lbl, font=hf,
                           bg=_SIDEBAR, fg=_MUTED, padx=6, pady=5, cursor="hand2")
            btn.pack(side="left")
            tab_btns[tab_id] = btn
            btn.bind("<Button-1>", lambda e, n=tab_id: _show(n))

        tab_frames["general"] = self._build_general(content, hf, bf, mf, sf)
        tab_frames["gaming"]  = self._build_gaming(content, hf, bf, mf, sf)
        tab_frames["about"]   = self._build_about(content, hf, bf)

        # Toolbar
        bar = tk.Frame(root, bg=_SIDEBAR, height=48)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)

        tk.Button(bar, text="Reset defaults", font=bf,
                  bg=_CARD, fg=_MUTED, relief="flat", padx=10, pady=4,
                  cursor="hand2", activebackground=_HOVER, activeforeground=_TEXT,
                  command=self._reset_defaults).pack(side="left", padx=12, pady=8)

        tk.Button(bar, text="  Cancel  ", font=bf,
                  bg=_CARD, fg=_MUTED, relief="flat", padx=10, pady=4,
                  cursor="hand2", activebackground=_HOVER, activeforeground=_TEXT,
                  command=root.destroy).pack(side="right", padx=6, pady=8)

        tk.Button(bar, text="  Save & Apply  ", font=hf,
                  bg=_ACCENT, fg=_BG, relief="flat", padx=14, pady=5,
                  cursor="hand2", activebackground=_ACCENT2, activeforeground=_BG,
                  command=self._save).pack(side="right", padx=(0,8), pady=8)

        _show("general")

    # ------------------------------------------------------------------
    # General tab
    # ------------------------------------------------------------------

    def _build_general(self, parent, hf, bf, mf, sf) -> tk.Frame:
        outer = tk.Frame(parent, bg=_BG)

        # Sidebar
        sidebar = tk.Frame(outer, bg=_SIDEBAR, width=152)
        sidebar.pack(fill="y", side="left")
        sidebar.pack_propagate(False)

        tk.Label(sidebar, text="  Jump to", font=sf,
                 bg=_SIDEBAR, fg=_MUTED).pack(anchor="w", padx=4, pady=(8,2))

        content_area = tk.Frame(outer, bg=_BG)
        content_area.pack(fill="both", expand=True)

        # Scrollable canvas
        canvas = tk.Canvas(content_area, bg=_BG, highlightthickness=0)
        vsb    = ttk.Scrollbar(content_area, orient="vertical", command=canvas.yview)
        sf_frm = tk.Frame(canvas, bg=_BG)
        sf_frm.bind("<Configure>",
                    lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=sf_frm, anchor="nw")
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>",
                        lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        # Styles
        style = ttk.Style(outer)
        style.theme_use("clam")
        style.configure("TCombobox",
                        fieldbackground=_BG, background=_BG,
                        foreground=_ACCENT2, arrowcolor=_ACCENT,
                        selectforeground=_BG, selectbackground=_ACCENT)
        style.map("TCombobox",
                  fieldbackground=[("readonly", _BG)],
                  foreground=[("readonly", _ACCENT2)])
        style.configure("TScrollbar",
                        background=_CARD, troughcolor=_BG, arrowcolor=_MUTED)
        style.configure("TScale",
                        background=_CARD, troughcolor=_BG, sliderthickness=14)

        groups = {
            "Core Gestures": [
                "point", "pinch", "palm_to_fist", "open_palm", "grab",
                "palm_slap_up", "palm_slap_down",
                "swipe_left", "swipe_right", "swipe_up", "swipe_down",
                "two_fingers_up", "two_finger_slap_left", "two_finger_slap_right",
            ],
            "Hand Shapes": [
                "two_fingers_up", "three_fingers_up", "four_fingers_up",
                "thumb_up", "thumb_down", "two_finger_pinch",
                "finger_snap", "hand_wave",
            ],
            "Wrist / Move": [
                "rotate_wrist_left", "rotate_wrist_right",
                "move_left", "move_right", "move_up", "move_down",
                "move_closer", "move_farther",
            ],
            "Two-Hand Zoom": [
                "pinch_zoom_in", "pinch_zoom_out",
            ],
            "Both Hands": [
                "both_hands_pinch_in", "both_hands_pinch_out",
                "both_hands_open", "both_hands_grab",
            ],
        }

        current_mappings = self._config.get("mappings", {})
        current_disabled: Set[str] = set(self._config.get("disabled", []))

        for group_name, gesture_keys in groups.items():
            # Sidebar nav
            nav = tk.Label(sidebar, text=f"  {group_name}", font=sf,
                           bg=_SIDEBAR, fg=_MUTED, anchor="w",
                           padx=4, pady=6, cursor="hand2")
            nav.pack(fill="x")

            # Section header
            sec = tk.Frame(sf_frm, bg=_BG)
            sec.pack(fill="x", padx=10, pady=(8, 0))

            tk.Frame(sec, bg=_ACCENT, height=2).pack(fill="x")
            hdr_row = tk.Frame(sec, bg=_CARD)
            hdr_row.pack(fill="x")
            tk.Label(hdr_row, text=f"  {group_name}", font=hf,
                     bg=_CARD, fg=_ACCENT, anchor="w",
                     padx=8, pady=4).pack(side="left")

            # Column labels
            col_hdr = tk.Frame(sec, bg=_CARD)
            col_hdr.pack(fill="x")
            tk.Label(col_hdr, text="  Gesture", font=sf, bg=_CARD, fg=_MUTED,
                     anchor="w", width=32).pack(side="left", padx=(4,0))
            tk.Label(col_hdr, text="Action", font=sf, bg=_CARD, fg=_MUTED,
                     anchor="w", width=22).pack(side="left")
            tk.Label(col_hdr, text="ON/OFF", font=sf, bg=_CARD, fg=_MUTED,
                     anchor="w", width=8).pack(side="left", padx=(6,0))

            for gkey in gesture_keys:
                cur_action  = current_mappings.get(gkey, "NONE")
                is_enabled  = gkey not in current_disabled

                a_var = tk.StringVar(value=cur_action)
                e_var = tk.BooleanVar(value=is_enabled)
                if gkey not in self._action_vars:
                    self._action_vars[gkey]  = a_var
                    self._enabled_vars[gkey] = e_var

                # Use the already-registered vars (in case of re-build)
                a_var = self._action_vars[gkey]
                e_var = self._enabled_vars[gkey]

                row = tk.Frame(sec, bg=_CARD, padx=4, pady=2)
                row.pack(fill="x", pady=1)

                # ── Gesture label ─────────────────────────────────────────────
                lbl = tk.Label(row,
                               text=GESTURE_LABELS.get(gkey, gkey),
                               font=bf, bg=_CARD, fg=_TEXT,
                               anchor="w", width=32)
                lbl.pack(side="left", padx=(2, 6))

                # ── Action dropdown ───────────────────────────────────────────
                combo = ttk.Combobox(row, textvariable=a_var,
                                     values=AVAILABLE_ACTIONS,
                                     state="readonly", width=20, font=mf)
                combo.pack(side="left")
                combo.set(cur_action)

                # ── ON/OFF toggle ─────────────────────────────────────────────
                # We draw a coloured label that acts as a checkbox
                toggle_lbl = tk.Label(row, text="", font=bf, width=7,
                                      cursor="hand2", relief="flat",
                                      padx=4, pady=2)
                toggle_lbl.pack(side="left", padx=(8, 0))

                def _refresh_toggle(tl=toggle_lbl, ev=e_var, r=row, lb=lbl, cb=combo):
                    if ev.get():
                        tl.configure(text=" ON  ", bg=_GREEN,  fg="#1e1e2e")
                        r.configure(bg=_CARD)
                        lb.configure(bg=_CARD, fg=_TEXT)
                    else:
                        tl.configure(text=" OFF ", bg="#6c3333", fg="#f38ba8")
                        r.configure(bg=_DISABLED_BG)
                        lb.configure(bg=_DISABLED_BG, fg=_DISABLED_FG)

                def _click_toggle(event, ev=e_var, refresh=_refresh_toggle):
                    ev.set(not ev.get())
                    refresh()

                toggle_lbl.bind("<Button-1>", _click_toggle)
                e_var.trace_add("write", lambda *_, r=_refresh_toggle: r())
                _refresh_toggle()

                row.bind("<Enter>", lambda e, r=row, ev=e_var:
                         r.configure(bg=_HOVER if ev.get() else _DISABLED_BG))
                row.bind("<Leave>", lambda e, r=row, ev=e_var:
                         r.configure(bg=_CARD if ev.get() else _DISABLED_BG))

            # Sidebar nav → scroll to section
            def _scroll_to(s=sec):
                canvas.update_idletasks()
                canvas.yview_moveto(s.winfo_y() / max(sf_frm.winfo_height(), 1))
            nav.bind("<Button-1>", lambda e, fn=_scroll_to: fn())

        # Cooldown slider
        cd = tk.Frame(sf_frm, bg=_CARD, padx=12, pady=8)
        cd.pack(fill="x", padx=10, pady=(12, 0))
        tk.Label(cd, text="Action Cooldown", font=hf,
                 bg=_CARD, fg=_ACCENT, anchor="w").pack(fill="x")
        tk.Label(cd,
                 text="Minimum time (ms) between repeated triggers of the same gesture.",
                 font=bf, bg=_CARD, fg=_MUTED, anchor="w").pack(fill="x", pady=(2,6))
        cd_row = tk.Frame(cd, bg=_CARD)
        cd_row.pack(fill="x")
        tk.Label(cd_row, textvariable=self._cooldown_var, font=mf,
                 bg=_CARD, fg=_GREEN, width=5).pack(side="right")
        tk.Label(cd_row, text="ms", font=bf, bg=_CARD, fg=_MUTED).pack(side="right")
        ttk.Scale(cd_row, from_=50, to=1500, orient="horizontal",
                  variable=self._cooldown_var,
                  command=lambda v: self._cooldown_var.set(int(float(v)))
                  ).pack(side="left", fill="x", expand=True)

        return outer

    # ------------------------------------------------------------------
    # Gaming tab
    # ------------------------------------------------------------------

    def _build_gaming(self, parent, hf, bf, mf, sf) -> tk.Frame:
        outer = tk.Frame(parent, bg=_BG)

        # Toggle row
        trow = tk.Frame(outer, bg=_SIDEBAR, padx=16, pady=14)
        trow.pack(fill="x")
        tk.Label(trow, text="Gaming Mode",
                 font=tkfont.Font(family="Segoe UI", size=13, weight="bold"),
                 bg=_SIDEBAR, fg=_GAMING).pack(side="left")

        ind = tk.Label(trow, text="  OFF  ", font=hf,
                       bg=_MUTED, fg=_BG, padx=8, pady=3)
        ind.pack(side="left", padx=12)

        def _upd_ind(*_):
            if self._gaming_var.get():
                ind.configure(text="  ON  ", bg=_GREEN, fg=_BG)
            else:
                ind.configure(text="  OFF  ", bg=_MUTED, fg=_BG)

        self._gaming_var.trace_add("write", _upd_ind)
        _upd_ind()

        tk.Button(trow, text="Toggle Gaming Mode", font=hf,
                  bg=_GAMING, fg=_BG, relief="flat", padx=14, pady=5,
                  cursor="hand2", activebackground=_RED, activeforeground=_BG,
                  command=lambda: self._gaming_var.set(not self._gaming_var.get())
                  ).pack(side="right")

        # Description
        tk.Label(outer,
                 text=(
                     "\nWhen Gaming Mode is ON, the arrow-key bindings below override\n"
                     "your general gesture settings. Turn OFF to restore normal mode."
                 ),
                 font=bf, bg=_BG, fg=_MUTED, justify="left"
                 ).pack(anchor="w", padx=16)

        # Arrow mapping table
        tk.Label(outer, text="Gesture  →  Arrow Key",
                 font=hf, bg=_BG, fg=_ACCENT).pack(anchor="w", padx=16, pady=(10, 4))

        arrow_colors = {
            "ARROW_UP":    "#a6e3a1",
            "ARROW_DOWN":  "#f38ba8",
            "ARROW_LEFT":  "#89b4fa",
            "ARROW_RIGHT": "#f9e2af",
        }
        rows_def = [
            ("swipe_up",       "Swipe Up",         "ARROW_UP",    "↑"),
            ("swipe_down",     "Swipe Down",        "ARROW_DOWN",  "↓"),
            ("swipe_left",     "Swipe Left",        "ARROW_LEFT",  "←"),
            ("swipe_right",    "Swipe Right",       "ARROW_RIGHT", "→"),
            ("point",          "Point (index up)",  "ARROW_UP",    "↑"),
            ("two_fingers_up", "Two Fingers Up",    "ARROW_UP",    "↑"),
            ("grab",           "Grab / Fist",       "ARROW_DOWN",  "↓"),
            ("open_palm",      "Open Palm",         "ARROW_LEFT",  "←"),
            ("pinch",          "Pinch",             "ARROW_RIGHT", "→"),
        ]
        tbl = tk.Frame(outer, bg=_BG, padx=16)
        tbl.pack(fill="x")
        for gkey, glabel, arrow_key, arrow_sym in rows_def:
            r = tk.Frame(tbl, bg=_CARD, padx=10, pady=5)
            r.pack(fill="x", pady=2)
            tk.Label(r, text=glabel, font=bf, bg=_CARD, fg=_TEXT,
                     anchor="w", width=22).pack(side="left")
            tk.Label(r, text="→", font=bf, bg=_CARD, fg=_MUTED,
                     width=4).pack(side="left")
            col = arrow_colors.get(arrow_key, _TEXT)
            tk.Label(r, text=f"{arrow_key}  {arrow_sym}",
                     font=mf, bg=_CARD, fg=col, anchor="w").pack(side="left", padx=6)

        # Note
        tk.Label(outer,
                 text=(
                     "\nNote: Arrow-key bindings only activate while Gaming Mode is ON.\n"
                     "When OFF, your General Gesture settings take effect instead.\n"
                     "Click  Save & Apply  to write changes."
                 ),
                 font=sf, bg=_BG, fg=_YELLOW, justify="left"
                 ).pack(anchor="w", padx=16, pady=(8, 0))

        return outer

    # ------------------------------------------------------------------
    # How-to tab
    # ------------------------------------------------------------------

    def _build_about(self, parent, hf, bf) -> tk.Frame:
        outer = tk.Frame(parent, bg=_BG)
        canvas = tk.Canvas(outer, bg=_BG, highlightthickness=0)
        sb     = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        sf     = tk.Frame(canvas, bg=_BG, padx=24, pady=14)
        sf.bind("<Configure>",
                lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=sf, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>",
                        lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        sections = [
            ("How to do LEFT CLICK", _ACCENT2, [
                "Make a PINCH: bring your thumb tip close to your index fingertip.",
                "Hold it steady for about 0.3 seconds.",
                "You will see  'pinch -> Left click'  in the camera window.",
                "TIP: Exaggerate the pinch — small movements are sometimes missed.",
            ]),
            ("How to do RIGHT CLICK", _GREEN, [
                "Make an OPEN PALM: extend all 4 fingers wide.",
                "Hold it still for about 0.3 seconds.",
                "You will see  'open_palm -> Right click'  in the camera window.",
                "TIP: Make sure your whole hand is in frame and well-lit.",
            ]),
            ("How to MOVE THE CURSOR", _ACCENT, [
                "Extend ONLY your index finger (point gesture).",
                "Keep all other fingers curled in.",
                "Move your hand — the cursor follows your index fingertip.",
                "TIP: Keep your hand near the centre of the frame for full range.",
            ]),
            ("How to DRAG", "#f9e2af", [
                "Curl ALL fingers into a fist (grab gesture).",
                "Hold it steady for 0.3 s — drag starts automatically.",
                "Move your hand to drag content.",
                "Open your hand fully to release the drag.",
            ]),
            ("How to ZOOM IN / ZOOM OUT (new!)", "#89dceb", [
                "Hold up BOTH hands with only the INDEX finger extended on each.",
                "Move both index fingertips APART  →  Zoom In.",
                "Move both index fingertips TOGETHER  →  Zoom Out.",
                "The gesture needs a clear spread/close motion over ~0.5 seconds.",
                "TIP: Both hands must be visible to the camera at the same time.",
                "TIP: Only the Left and Right hands are used — duplicates ignored.",
            ]),
            ("How to control VOLUME continuously", "#cba6f7", [
                "Show THUMB UP  →  Volume goes up once, then again every 0.5 s",
                "  while you hold the thumb-up pose.",
                "Show THUMB DOWN  →  Volume goes down once, then again every 0.5 s.",
                "Release the pose to stop.",
                "TIP: Only the thumb should be up; all other fingers curled in.",
            ]),
            ("How to ENABLE / DISABLE a gesture", _YELLOW, [
                "Open Settings  →  General Gestures tab.",
                "Each gesture row has an  ON / OFF  button on the right.",
                "Click it to toggle the gesture OFF — it turns red and the row dims.",
                "A disabled gesture is still detected but its action is never fired.",
                "Click  Save & Apply  to write the change.",
            ]),
            ("How to use GAMING MODE", _GAMING, [
                "Open Settings  →  Gaming Mode tab.",
                "Click  Toggle Gaming Mode  until it shows  ON.",
                "Click  Save & Apply.",
                "Now in the camera window the gesture guide turns green.",
                "  Swipe Up / Point / Two Fingers Up  =  UP arrow",
                "  Swipe Down / Grab                  =  DOWN arrow",
                "  Swipe Left / Open Palm             =  LEFT arrow",
                "  Swipe Right / Pinch                =  RIGHT arrow",
                "Turn Gaming Mode OFF to restore normal actions.",
            ]),
            ("Keyboard shortcuts (camera window)", "#a6e3a1", [
                "S  — open Settings",
                "G  — show / collapse the gesture guide panel",
                "P  — pause / resume gesture detection",
                "F  — fullscreen",
                "Q or Esc  — quit",
            ]),
        ]

        for title, color, lines in sections:
            tk.Frame(sf, bg=color, height=2).pack(fill="x", pady=(12, 0))
            tk.Label(sf, text=title, font=hf, bg=_BG, fg=color,
                     anchor="w").pack(fill="x", pady=(2, 4))
            for line in lines:
                tk.Label(sf, text=f"  {line}", font=bf, bg=_BG, fg=_TEXT,
                         anchor="w", justify="left").pack(fill="x")

        return outer


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    cfg = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "kunal_backend" / "config.json"
    SettingsApp(cfg).run()


if __name__ == "__main__":
    main()
