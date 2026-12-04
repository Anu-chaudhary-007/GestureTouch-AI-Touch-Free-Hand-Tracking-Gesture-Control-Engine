"""Calibration page — cursor sensitivity and tracking zone."""
import json, tkinter as tk
import cv2
from PIL import Image, ImageTk
from tkinter import font as tkfont, ttk

from aditya_frontend.theme import COLORS as C


class CalibrationPage(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self._build()

    def _build(self):
        hf = tkfont.Font(family="Segoe UI", size=11, weight="bold")
        bf = tkfont.Font(family="Segoe UI", size=9)
        tf = tkfont.Font(family="Segoe UI", size=16, weight="bold")
        mf = tkfont.Font(family="Consolas",  size=9)

        tk.Label(self, text="◎  Calibration", font=tf,
                 bg=C["bg"], fg=C["accent"]).pack(anchor="w", padx=28, pady=(20,4))
        tk.Label(self, text="Adjust cursor sensitivity, tracking zone, and smoothing.",
                 font=bf, bg=C["bg"], fg=C["muted"]).pack(anchor="w", padx=28)

        body = tk.Frame(self, bg=C["bg"], padx=28, pady=12)
        body.pack(fill="both", expand=True)

        # Load current config
        try:
            with open(self.app.config_path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}

        calib = data.get("calibration", {})

        self._margin_var    = tk.IntVar(value=int(calib.get("pointerMarginPct", 20)))
        self._smooth_var    = tk.IntVar(value=int(calib.get("smoothingPct", 35)))
        self._cooldown_var  = tk.IntVar(value=int(data.get("cooldownMs", 350)))
        self._stable_var    = tk.IntVar(value=int(calib.get("stableFrames", 4)))

        self._confidence = tk.IntVar(value=int(calib.get("confidencePct", 80)))
        zone = calib.get("interactionZone", {})
        self._enabled = tk.BooleanVar(value=zone.get("enabled", False))
        self._rect = tuple(zone.get("rect", (.15,.15,.85,.85)))
        self._drag = None
        self._viewport = None
        left = tk.Frame(body,bg=C["bg"])
        left.pack(side="left", fill="both", expand=True)
        controls = tk.Frame(body,bg=C["bg"])
        controls.pack(side="right", fill="y")
        ttk.Checkbutton(left,text="Enable Gesture Interaction Zone",variable=self._enabled).pack(anchor="w")
        tk.Label(left,text="Shift-drag to draw. Drag inside to move or drag a corner to resize.",
                 wraplength=280,bg=C["bg"],fg=C["text"]).pack(anchor="w")
        self._canvas = tk.Canvas(left,width=260,height=200,bg="black",highlightthickness=0)
        self._canvas.pack(fill="both",expand=True)
        self._canvas.bind("<Button-1>",self._start_rect)
        self._canvas.bind("<B1-Motion>",self._change_rect)
        self._canvas.bind("<ButtonRelease-1>",lambda _: setattr(self,"_drag",None))
        ttk.Button(left,text="Reset rectangle",command=self._reset_rect).pack(anchor="w")
        self._zone_label = tk.Label(left,text="",bg=C["bg"],fg=C["text"])
        self._zone_label.pack(anchor="w")
        body = controls
        sliders = [
            ("ML confidence (%)","Minimum score for trained static gestures",
             self._confidence, 50, 99),
            ("Pointer Zone Margin (%)",
             "Smaller = more sensitive (less hand travel needed)",
             self._margin_var, 5, 40),
            ("Pointer Smoothing (%)",
             "Higher = smoother but more lag",
             self._smooth_var, 10, 80),
            ("Action Cooldown (ms)",
             "Minimum gap between gesture triggers",
             self._cooldown_var, 100, 1000),
            ("Stable Frames",
             "How many frames a gesture must hold before firing",
             self._stable_var, 2, 8),
        ]

        for label, hint, var, lo, hi in sliders:
            card = tk.Frame(body, bg=C["card"], padx=16, pady=3)
            card.pack(fill="x", pady=(0, 8))
            tk.Label(card, text=label, font=hf,
                     bg=C["card"], fg=C["accent"]).pack(anchor="w")
            tk.Label(card, text=hint, font=bf,
                     bg=C["card"], fg=C["muted"]).pack(anchor="w", pady=(0,6))
            row = tk.Frame(card, bg=C["card"])
            row.pack(fill="x")
            ttk.Scale(row, from_=lo, to=hi, orient="horizontal",
                      variable=var,
                      command=lambda v, x=var: x.set(int(float(v)))
                      ).pack(side="left", fill="x", expand=True)
            tk.Label(row, textvariable=var, font=mf,
                     bg=C["card"], fg=C["green"], width=5).pack(side="right")

        tk.Button(body, text="  Save Calibration  ",
                  font=hf, bg=C["accent"], fg=C["bg"],
                  relief="flat", padx=16, pady=6, cursor="hand2",
                  command=self._save).pack(pady=8)

        self._lbl_saved = tk.Label(body, text="", font=bf,
                                   bg=C["bg"], fg=C["green"])
        self._lbl_saved.pack()

    def _save(self):
        try:
            with open(self.app.config_path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
        if min(self._rect[2]-self._rect[0], self._rect[3]-self._rect[1]) < .04:
            self._lbl_saved.configure(text="Draw a larger zone first.")
            return
        data.setdefault("calibration", {}).update(interactionZone=dict(enabled=self._enabled.get(),rect=self._rect), confidencePct=self._confidence.get())
        data["cooldownMs"] = self._cooldown_var.get()
        data.setdefault("calibration", {})
        data["calibration"]["pointerMarginPct"] = self._margin_var.get()
        data["calibration"]["smoothingPct"]     = self._smooth_var.get()
        data["calibration"]["stableFrames"]     = self._stable_var.get()
        with open(self.app.config_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        self.app.engine.reload_config()
        self._lbl_saved.configure(text="✓  Saved and applied.")

    def _reset_rect(self):
        self._rect = (.15,.15,.85,.85)

    def _point(self,event):
        ox,oy,w,h = self._viewport
        return max(0,min(1,(event.x-ox)/w)), max(0,min(1,(event.y-oy)/h))

    def _start_rect(self,event):
        if not self._viewport:
            return
        x,y = self._point(event)
        if event.state & 1:
            self._drag = ("draw",x,y)
            return
        l,t,r,b = self._rect
        for cx,cy in ((l,t),(l,b),(r,t),(r,b)):
            if abs(cx-x)*self._viewport[2]<12 and abs(cy-y)*self._viewport[3]<12:
                self._drag = ("draw",r if cx==l else l,b if cy==t else t)
                return
        self._drag = ("move",x,y,self._rect) if l<x<r and t<y<b else ("draw",x,y)

    def _change_rect(self,event):
        if not self._drag:
            return
        x,y = self._point(event)
        mode,a,b,*extra = self._drag
        if mode=="move":
            l,t,r,bot = extra[0]
            dx,dy = max(-l,min(1-r,x-a)),max(-t,min(1-bot,y-b))
            self._rect = (l+dx,t+dy,r+dx,bot+dy)
        else:
            self._rect = (min(x,a),min(y,b),max(x,a),max(y,b))

    def on_engine_tick(self):
        state = self.app.engine.state
        with state.lock:
            frame,hands = state.frame,dict(state.landmarks)
        if frame is None:
            return
        c = self._canvas
        cw,ch = max(1,c.winfo_width()),max(1,c.winfo_height())
        fh,fw = frame.shape[:2]
        scale = min(cw/fw,ch/fh)
        w,h = max(1,int(fw*scale)),max(1,int(fh*scale))
        ox,oy = (cw-w)/2,(ch-h)/2
        self._viewport = (ox,oy,w,h)
        rgb = cv2.cvtColor(cv2.resize(frame,(w,h)),cv2.COLOR_BGR2RGB)
        self._image = ImageTk.PhotoImage(Image.fromarray(rgb))
        c.delete("all")
        c.create_image(ox,oy,image=self._image,anchor="nw")
        l,t,r,b = self._rect
        inside = hands and all(l<=x<=r and t<=y<=b for pts in hands.values() for x,y,_ in pts)
        color = "#7fff80" if inside else "#ffac44"
        x1,y1,x2,y2 = ox+l*w,oy+t*h,ox+r*w,oy+b*h
        c.create_rectangle(x1,y1,x2,y2,outline=color,width=3)
        for x in (x1,x2):
            for y in (y1,y2):
                c.create_rectangle(x-4,y-4,x+4,y+4,fill=color)
        self._zone_label.configure(text="Inside zone" if inside else "Outside zone" if hands else "Show one hand")
