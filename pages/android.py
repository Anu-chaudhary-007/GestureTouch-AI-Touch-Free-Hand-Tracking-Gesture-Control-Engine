"""Android Control — Coming Soon page."""
import tkinter as tk
from tkinter import font as tkfont

from aditya_frontend.theme import COLORS as C

class AndroidPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        tk.Label(self, text="\n\n\n📱", font=tkfont.Font(family="Segoe UI", size=52),
                 bg=C["bg"], fg=C["muted"]).pack()
        tk.Label(self, text="Android Control",
                 font=tkfont.Font(family="Segoe UI", size=22, weight="bold"),
                 bg=C["bg"], fg=C["text"]).pack(pady=(4,2))
        tk.Label(self, text="COMING SOON",
                 font=tkfont.Font(family="Segoe UI", size=14, weight="bold"),
                 bg=C["bg"], fg=C["accent"]).pack()
        tk.Label(self,
                 text="\nAndroid gesture control is planned for a future release.\n"
                      "GestureTouch AI will allow you to control Android devices\n"
                      "using the same hand-gesture recognition engine.",
                 font=tkfont.Font(family="Segoe UI", size=10),
                 bg=C["bg"], fg=C["muted"], justify="center").pack(pady=10)
