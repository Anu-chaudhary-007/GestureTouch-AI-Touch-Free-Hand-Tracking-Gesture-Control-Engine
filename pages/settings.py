"""Gesture Settings page — launches settings_ui subprocess."""
import subprocess, sys, tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

from aditya_frontend.theme import COLORS as C

class SettingsPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._proc = None
        self._build()

    def _build(self):
        hf = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        bf = tkfont.Font(family="Segoe UI", size=9)
        tf = tkfont.Font(family="Segoe UI", size=16, weight="bold")

        tk.Label(self, text="⚙  Gesture Settings", font=tf,
                 bg=C["bg"], fg=C["accent"]).pack(pady=(30,8))
        tk.Label(self,
                 text="Configure gesture-to-action mappings, enable/disable gestures,\n"
                      "adjust cooldown, and manage gaming mode.",
                 font=bf, bg=C["bg"], fg=C["muted"], justify="center").pack()

        tk.Button(self,
                  text="  Open Settings Panel  ",
                  font=tkfont.Font(family="Segoe UI", size=12, weight="bold"),
                  bg=C["accent"], fg=C["bg"], relief="flat",
                  padx=20, pady=10, cursor="hand2",
                  command=self._open).pack(pady=24)

        self._lbl = tk.Label(self, text="", font=bf, bg=C["bg"], fg=C["muted"])
        self._lbl.pack()

        # Quick summary of current mappings
        self._summary = tk.Frame(self, bg=C["card"], padx=20, pady=14)
        self._summary.pack(padx=60, fill="x")
        tk.Label(self._summary, text="Current key mappings:",
                 font=hf, bg=C["card"], fg=C["accent"]).pack(anchor="w")
        self._mapping_lbl = tk.Label(self._summary, text="Loading...",
                                     font=tkfont.Font(family="Consolas", size=8),
                                     bg=C["card"], fg=C["muted"],
                                     justify="left", anchor="w")
        self._mapping_lbl.pack(anchor="w")

    def _open(self):
        if self._proc and self._proc.poll() is None:
            self._lbl.configure(text="Settings panel is already open.")
            return
        script = Path(__file__).resolve().parent.parent / "settings_ui.py"
        cfg    = self.app.config_path
        flags  = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                  if sys.platform == "win32" else 0)
        self._proc = subprocess.Popen(
            ([sys.executable, "--settings"] if getattr(sys, "frozen", False)
             else [sys.executable, str(script), str(cfg)]),
            creationflags=flags,
        )
        self._lbl.configure(text="Settings panel opened.")
        # Schedule config reload after a delay
        self.after(3000, self._reload)

    def _reload(self):
        self.app.engine.reload_config()
        self._refresh_summary()

    def _refresh_summary(self):
        import json
        try:
            with open(self.app.config_path, encoding="utf-8") as f:
                data = json.load(f)
            lines = [f"  {g:22} →  {a}" for g, a in
                     list(data.get("mappings", {}).items())[:12]]
            self._mapping_lbl.configure(text="\n".join(lines))
        except Exception:
            pass

    def on_show(self):
        self._refresh_summary()
