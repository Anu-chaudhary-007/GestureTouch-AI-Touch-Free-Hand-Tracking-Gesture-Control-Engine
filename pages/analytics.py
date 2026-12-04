"""Analytics page — FPS, latency, gesture counts, session history."""
import tkinter as tk
from tkinter import font as tkfont

from aditya_frontend.theme import COLORS as C


class AnalyticsPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._history = []
        self._build()

    def _build(self):
        hf = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        bf = tkfont.Font(family="Segoe UI", size=9)
        tf = tkfont.Font(family="Segoe UI", size=16, weight="bold")
        mf = tkfont.Font(family="Consolas",  size=9)

        tk.Label(self, text="▤  Analytics", font=tf,
                 bg=C["bg"], fg=C["accent"]).pack(anchor="w", padx=28, pady=(20,4))

        body = tk.Frame(self, bg=C["bg"], padx=28)
        body.pack(fill="both", expand=True)

        # Stat cards
        cards = tk.Frame(body, bg=C["bg"])
        cards.pack(fill="x", pady=(0,12))

        self._stat_fps     = self._stat_card(cards, "FPS",          "0",  C["accent"])
        self._stat_latency = self._stat_card(cards, "Latency (ms)", "0",  C["accent2"])
        self._stat_cmds    = self._stat_card(cards, "Commands",     "0",  C["accent3"])
        self._stat_gesture = self._stat_card(cards, "Last Gesture", "—",  C["green"])

        # History log
        log_card = tk.Frame(body, bg=C["card"], padx=14, pady=10)
        log_card.pack(fill="both", expand=True)
        tk.Label(log_card, text="Session Activity Log", font=hf,
                 bg=C["card"], fg=C["accent"]).pack(anchor="w")

        self._log_text = tk.Text(
            log_card, bg=C["card2"], fg=C["text"],
            font=mf, relief="flat", height=14,
            state="disabled", wrap="word",
        )
        self._log_text.pack(fill="both", expand=True, pady=(6,0))

        tk.Button(log_card, text="Clear Log", font=bf,
                  bg=C["card"], fg=C["muted"], relief="flat",
                  cursor="hand2", command=self._clear_log
                  ).pack(anchor="e", pady=(4,0))

    def _stat_card(self, parent, label, value, color):
        f = tk.Frame(parent, bg=C["card"], padx=16, pady=10)
        f.pack(side="left", fill="both", expand=True, padx=(0,8))
        tk.Label(f, text=label,
                 font=tkfont.Font(family="Segoe UI", size=7),
                 bg=C["card"], fg=C["muted"]).pack(anchor="w")
        lbl = tk.Label(f, text=value,
                       font=tkfont.Font(family="Segoe UI", size=20, weight="bold"),
                       bg=C["card"], fg=color)
        lbl.pack(anchor="w")
        return lbl

    def _clear_log(self):
        self._log_text.configure(state="normal")
        self._log_text.delete("1.0", "end")
        self._log_text.configure(state="disabled")
        self._history.clear()

    def on_engine_tick(self):
        s = self.app.engine.state
        with s.lock:
            fps     = s.fps
            latency = s.latency_ms
            cmds    = s.commands_total
            gesture = s.last_gesture
            action  = s.last_action

        self._stat_fps.configure(text=f"{fps:.0f}")
        self._stat_latency.configure(text=f"{latency:.0f}")
        self._stat_cmds.configure(text=str(cmds))
        self._stat_gesture.configure(text=gesture or "—")

        if action and (not self._history or self._history[-1] != action):
            self._history.append(action)
            self._log_text.configure(state="normal")
            self._log_text.insert("end", f"  {action}\n")
            self._log_text.see("end")
            self._log_text.configure(state="disabled")
