"""Shared colors and native widget styling for the GestureTouch desktop app."""
from tkinter import ttk

COLORS = {
    "bg": "#0c1420", "sidebar": "#101d2c", "card": "#162536",
    "card2": "#203449", "border": "#30465c", "nav_sel": "#234251",
    "nav_hover": "#1a3043", "accent": "#70dfca", "accent2": "#a7c5fa",
    "accent3": "#c3b1f4", "green": "#84dfab", "red": "#af414e",
    "yellow": "#f4c77d", "text": "#f1f6fa", "muted": "#adc0d0",
    "camera": "#070e17",
}


def style_controls(root):
    c = COLORS
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=("Segoe UI", 9), background=c["card"], foreground=c["text"])
    style.configure("TButton", padding=(9, 4), background=c["card2"],
                    bordercolor=c["border"], lightcolor=c["card2"], darkcolor=c["card2"])
    style.map("TButton", background=[("pressed", c["nav_sel"]), ("active", c["nav_hover"])],
              foreground=[("disabled", "#8194a4")])
    for widget in ("TCombobox", "TEntry"):
        style.configure(widget, fieldbackground=c["bg"], foreground=c["text"],
                        insertcolor=c["text"], arrowcolor=c["accent"], padding=4)
        style.map(widget, fieldbackground=[("readonly", c["bg"])],
                  foreground=[("readonly", c["text"])])
    style.configure("TNotebook", background=c["bg"], borderwidth=0)
    style.configure("TNotebook.Tab", background=c["card2"], padding=(12, 5))
    style.map("TNotebook.Tab", background=[("selected", c["nav_sel"])],
              foreground=[("selected", c["accent"])])
    style.map("TCheckbutton", background=[("active", c["card2"])])
    root.option_add("*TCombobox*Listbox.background", c["card2"])
    root.option_add("*TCombobox*Listbox.foreground", c["text"])
    root.option_add("*Listbox.selectBackground", c["nav_sel"])
    root.option_add("*Listbox.selectForeground", c["text"])
