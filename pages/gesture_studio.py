"""Gesture Studio: record and manage normalized custom hand gestures."""

import time
from types import SimpleNamespace
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import cv2
from PIL import Image, ImageTk

from anu_vision.custom_gestures import (CUSTOM_ACTIONS, SAMPLE_INTERVAL, CustomGestureRecognizer,
                                    GestureLibrary, extract_features, train_model)

from aditya_frontend.theme import COLORS as C


class GestureStudioPage(tk.Frame):
    TARGETS = {"static": 30, "dynamic": 48}

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.library = GestureLibrary(app.config_path.with_name("custom_gestures.json"))
        self._examples = []
        self._negative = []
        self._capture = None
        self._model = self._tester = None
        self._preview = None
        self._last_sample = 0
        self._last_frame = None
        self._build()
        self._refresh_library()

    def _build(self):
        bar = tk.Frame(self, bg=C["bg"], padx=18, pady=12)
        bar.pack(fill="x")
        tk.Label(bar, text="Gesture Studio", font=("Segoe UI", 18, "bold"),
                 bg=C["bg"], fg=C["text"]).pack(side="left")
        ttk.Button(bar, text="Create Custom Gesture", command=self._create).pack(side="right")
        self._book = ttk.Notebook(self)
        self._book.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        self._list = tk.Frame(self._book, bg=C["card"])
        self._editor = tk.Frame(self._book, bg=C["card"], padx=10, pady=8)
        self._book.add(self._list, text="Saved gestures")
        self._book.add(self._editor, text="Gesture editor", state="disabled")
        self._book.bind("<<NotebookTabChanged>>", self._tab_changed)
        form = tk.Frame(self._editor, bg=C["card"])
        form.pack(side="left", fill="y", padx=(0, 12))
        self._gesture_name = tk.StringVar()
        self._description = tk.StringVar()
        self._kind = tk.StringVar(value="static")
        self._action = tk.StringVar(value="DISPLAY_ONLY")
        for label, var in (("Gesture name", self._gesture_name), ("Description (optional)", self._description)):
            self._label(form, label)
            ttk.Entry(form, textvariable=var, width=28).pack(fill="x")
        self._label(form, "Gesture type")
        self._kind_box = ttk.Combobox(form, textvariable=self._kind, state="readonly",
                                      values=("static", "dynamic"), width=18)
        self._kind_box.pack(fill="x")
        self._record_btn = ttk.Button(form, text="Start Recording", command=self._record)
        self._record_btn.pack(fill="x", pady=(8, 0))
        self._unknown = tk.BooleanVar(value=False)
        ttk.Checkbutton(form, text="Record Unknown / transition", variable=self._unknown).pack(anchor="w")
        self._label(form, "Recorded examples")
        self._samples = tk.Listbox(form, height=4, exportselection=False,
                                bg=C["bg"], fg=C["text"], relief="flat",
                                highlightbackground=C["border"], highlightthickness=1)
        self._samples.pack(fill="x")
        row = tk.Frame(form, bg=C["card"])
        row.pack(fill="x")
        ttk.Button(row, text="Preview", command=self._play).pack(side="left")
        ttk.Button(row, text="Delete sample", command=self._remove).pack(side="left")
        ttk.Button(form, text="Train Gesture", command=self._train).pack(fill="x", pady=(8, 0))
        self._label(form, "Action")
        self._actions = ttk.Combobox(form, textvariable=self._action, state="readonly",
                                     values=sorted(CUSTOM_ACTIONS))
        self._actions.pack(fill="x")
        self._save_btn = ttk.Button(form, text="Save and Activate", command=self._save,
                                    state="disabled")
        self._save_btn.pack(fill="x", pady=5)
        right = tk.Frame(self._editor, bg=C["card"])
        right.pack(side="left", expand=True, fill="both")
        self._camera = tk.Canvas(right, bg="#101410", highlightthickness=0,
                                 width=280, height=180)
        self._camera.pack(fill="both", expand=True)
        self._status = self._label(right, "")
        self._status.configure(wraplength=260, justify="left")
        self._result = self._label(right, "")

    @staticmethod
    def _label(parent, text):
        label = tk.Label(parent, text=text, bg=C["card"], fg=C["text"], anchor="w")
        label.pack(fill="x", pady=(5, 1))
        return label

    def _create(self):
        self._book.tab(self._editor, state="normal")
        self._book.select(self._editor)
        if not self._examples:
            self._status.configure(text="For a static gesture, record two or more examples each of the gesture and Unknown. Use near misses and transitions for Unknown.")

    def _tab_changed(self, event):
        if self._book.select() != str(self._editor):
            self.on_hide()

    def on_hide(self):
        if self._capture is not None:
            self._finish()
        self._preview = None
        self._last_frame = None

    def _invalidate(self):
        self._model = self._tester = None
        self._save_btn.configure(state="disabled")
        self._result.configure(text="")

    def _record(self):
        if self._capture is not None:
            self._finish()
            return
        if not self._gesture_name.get().strip():
            self._status.configure(text="Enter a gesture name first.")
            return
        self._invalidate()
        self._negative_capture = self._unknown.get()
        if self._negative_capture and self._kind.get() == "dynamic":
            self._status.configure(text="Unknown training is available for static gestures.")
            return
        self._capture = []
        self._last_sample = 0
        self._preview = self._hand = None
        self._kind_box.configure(state="disabled")
        self._record_btn.configure(text="Finish example")
        self._status.configure(text="Recording. Show one hand and perform your gesture.")

    def _finish(self):
        frames, self._capture = self._capture, None
        self._record_btn.configure(text="Start Recording")
        self._result.configure(text="")
        if len(frames) >= 8:
            self._examples.append(frames)
            self._negative.append(self._negative_capture)
            label = "Unknown" if self._negative_capture else "Gesture"
            self._samples.insert("end", f"{label} {self._samples.size()+1}   ({len(frames)} frames)")
            self._samples.selection_clear(0, "end")
            self._samples.selection_set("end")
            self._status.configure(text=self._training_hint())
        else:
            self._status.configure(text="Example discarded. Capture at least eight frames.")
        if not self._examples:
            self._kind_box.configure(state="readonly")

    def _training_hint(self):
        positive = self._negative.count(False)
        unknown = self._negative.count(True)
        if positive < 2:
            return f"Record {2-positive} more gesture example(s) with Unknown unchecked."
        if self._kind.get() == "static" and unknown < 2:
            return (f"{positive} gesture examples recorded. Check Record Unknown / transition "
                    f"and record {2-unknown} more example(s) of other poses.")
        return "Examples ready. Click Train Gesture."

    def _play(self):
        selected = self._samples.curselection()
        if selected and self._capture is None:
            self._preview = (self._examples[selected[0]], time.monotonic())
            self._result.configure(text="Sample playback")

    def _remove(self):
        selected = self._samples.curselection()
        if selected and self._capture is None:
            del self._examples[selected[0]]
            del self._negative[selected[0]]
            self._samples.delete(selected[0])
            self._preview = None
            self._invalidate()
            if not self._examples:
                self._kind_box.configure(state="readonly")
            self._status.configure(text=self._training_hint())

    def _train(self):
        if self._capture is not None:
            return
        kind = self._kind.get()
        if self._negative.count(False) < 2 or (kind == "static" and self._negative.count(True) < 2):
            self._status.configure(text=self._training_hint())
            return
        features = []
        for example, negative in zip(self._examples, self._negative):
            if negative:
                continue
            sequence = []
            previous = example[0][0]
            for points in example:
                motion = tuple(a-b for a, b in zip(points[0], previous))
                sequence.append(extract_features(points, motion if kind == "dynamic" else None))
                previous = points[0]
            features.append(sequence)
        try:
            self._model = train_model(kind, features)
            report = ""
            if kind == "static":
                from anu_vision.landmark_ml import train
                threshold = self.app.engine._confidence
                classifier = train(self._examples, self._negative, threshold)
                self._model["classifier"] = classifier
                self._model["unknown_poses"] = [
                    extract_features(frame) for seq, neg in zip(self._examples, self._negative)
                    if neg for frame in seq[::4]
                ]
                report = "Held-out balanced accuracy: " + ", ".join(
                    f"{name} {value:.0%}" for name,value in classifier["scores"].items())
                report += f". Selected {classifier['name']}. "
        except ValueError as exc:
            self._status.configure(text=str(exc))
            return
        item = dict(self._model, kind=kind, id="draft")
        self._tester = CustomGestureRecognizer(SimpleNamespace(gestures=[item]))
        self._tester.confidence = self.app.engine._confidence
        self._preview = None
        self._save_btn.configure(state="normal")
        self._status.configure(text=report + "Live test is running. Try the gesture, choose its action, then save.")

    def _save(self):
        try:
            item = self.library.save(self._gesture_name.get(), self._description.get(), self._kind.get(),
                                     self._action.get(), self._model["samples"], model=self._model)
        except (ValueError, OSError) as exc:
            self._status.configure(text=str(exc))
            return
        self._examples.clear()
        self._negative.clear()
        self._samples.delete(0, "end")
        self._invalidate()
        self._gesture_name.set("")
        self._description.set("")
        self._action.set("DISPLAY_ONLY")
        self._kind_box.configure(state="readonly")
        self._refresh_library()
        self._book.select(self._list)
        self._book.tab(self._editor, state="disabled")

    def _refresh_library(self):
        for child in self._list.winfo_children():
            child.destroy()
        items = self.library.load()
        if not items:
            self._label(self._list, "No saved gestures. Choose Create Custom Gesture to record one.")
            return
        panel = tk.Frame(self._list, bg=C["card"], padx=16, pady=12)
        panel.pack(fill="both", expand=True)
        self._label(panel, "Gesture action mapping")
        self._gesture_picker = ttk.Combobox(panel, state="readonly",
                                            values=[item["name"] for item in items])
        self._gesture_picker.pack(fill="x")
        self._gesture_picker.bind("<<ComboboxSelected>>", lambda _: self._load_mapping())
        toolbar = tk.Frame(panel, bg=C["card"])
        toolbar.pack(fill="x", pady=8)
        self._mapping_info = self._label(panel, "")
        self._toggle_btn = ttk.Button(toolbar, command=self._toggle_enabled)
        self._toggle_btn.pack(side="left")
        ttk.Button(toolbar, text="Delete gesture", command=lambda:
                   self._delete(self._mapped_id)).pack(side="right")
        self._label(panel, "Actions run from top to bottom in Windows mode.")
        self._steps = tk.Listbox(panel, height=5, exportselection=False,
                                bg=C["bg"], fg=C["text"], relief="flat",
                                highlightbackground=C["border"], highlightthickness=1)
        self._steps.pack(fill="x")
        choices = sorted(CUSTOM_ACTIONS)
        self._step_picker = ttk.Combobox(panel, state="readonly", values=choices)
        self._step_picker.pack(fill="x", pady=4)
        self._step_picker.set("SCREENSHOT")
        row = tk.Frame(panel, bg=C["card"])
        row.pack(fill="x")
        ttk.Button(row, text="Add action", command=self._add_step).pack(side="left")
        ttk.Button(row, text="Replace selected", command=self._replace_step).pack(side="left")
        ttk.Button(row, text="Remove selected", command=self._remove_step).pack(side="left")
        ttk.Button(row, text="Apply mapping", command=self._apply_mapping).pack(side="right")
        ttk.Button(panel, text="Apply and use across Windows",
                   command=self._apply_and_launch).pack(anchor="e", pady=6)
        self._mapping_status = self._label(panel, "")
        self._mapping_items = items
        self._gesture_picker.current(0)
        self._load_mapping()

    def _load_mapping(self):
        item = self._mapping_items[self._gesture_picker.current()]
        self._mapped_id = item["id"]
        self._set_enabled_status(item)
        self._steps.delete(0, "end")
        for action in item.get("actions", [item.get("action", "DISPLAY_ONLY")]):
            self._steps.insert("end", action)
        self._steps.selection_set(0)
        self._mapping_status.configure(text="")

    def _set_enabled_status(self, item):
        self._enabled = item.get("enabled", True)
        status = "Enabled" if self._enabled else "Disabled"
        self._mapping_info.configure(text=f"{item['kind'].title()}   |   {status}")
        self._toggle_btn.configure(text="Disable gesture" if self._enabled else "Enable gesture")

    def _toggle_enabled(self):
        try:
            item = self.library.update_mapping(self._mapped_id, enabled=not self._enabled)
        except (ValueError, OSError) as exc:
            self._mapping_status.configure(text=str(exc))
            return
        self._mapping_items[self._gesture_picker.current()] = item
        self._set_enabled_status(item)

    def _add_step(self):
        if self._steps.get(0, "end") == ("DISPLAY_ONLY",):
            self._steps.delete(0)
        self._steps.insert("end", self._step_picker.get())
        self._mapping_status.configure(text="Click Apply mapping to save your changes.")

    def _replace_step(self):
        indices = self._steps.curselection()
        if indices:
            index = indices[0]
            self._steps.delete(index)
            self._steps.insert(index, self._step_picker.get())
            self._steps.selection_set(index)
            self._mapping_status.configure(text="Click Apply mapping to save your changes.")

    def _remove_step(self):
        indices = self._steps.curselection()
        if indices:
            self._steps.delete(indices[0])
            self._mapping_status.configure(text="Click Apply mapping to save your changes.")

    def _apply_mapping(self):
        try:
            item = self.library.update_mapping(self._mapped_id, actions=self._steps.get(0, "end"))
        except (ValueError, OSError) as exc:
            self._mapping_status.configure(text=str(exc))
            return
        self._mapping_items[self._gesture_picker.current()] = item
        self._mapping_status.configure(text="Mapping saved.")
        return True

    def _apply_and_launch(self):
        if not self._enabled:
            self._mapping_status.configure(text="Enable this gesture first.")
            return
        if self._apply_mapping():
            self.app.launch_desktop_control()

    def _delete(self, gesture_id):
        self.library.delete(gesture_id)
        self._refresh_library()

    def on_engine_tick(self):
        if self._book.select() != str(self._editor):
            return
        now = time.monotonic()
        canvas = self._camera
        w, h = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
        if self._preview:
            frames, start = self._preview
            index = int((now-start)/SAMPLE_INTERVAL)
            if index < len(frames):
                canvas.delete("all")
                points = [(x*w, y*h) for x,y,z in frames[index]]
                for chain in ((0,1,2,3,4),(0,5,6,7,8),(5,9,10,11,12),
                              (9,13,14,15,16),(13,17,18,19,20),(17,0)):
                    canvas.create_line(*[v for i in chain for v in points[i]], fill=C["accent"], width=3)
                for x,y in points:
                    canvas.create_oval(x-3,y-3,x+3,y+3,fill=C["green"])
                return
            self._preview = None
            self._result.configure(text="")
            self._last_frame = None
        state = self.app.engine.state
        with state.lock:
            frame, hands = state.frame, dict(state.landmarks)
        if frame is None or frame is self._last_frame:
            return
        self._last_frame = frame
        fh, fw = frame.shape[:2]
        scale = min(w/fw, h/fh)
        rgb = cv2.cvtColor(cv2.resize(frame, (max(1,int(fw*scale)), max(1,int(fh*scale)))), cv2.COLOR_BGR2RGB)
        self._camera_image = ImageTk.PhotoImage(Image.fromarray(rgb))
        canvas.delete("all")
        canvas.create_image(w/2, h/2, image=self._camera_image)
        if len(hands) != 1:
            if self._capture:
                self._capture.clear()
                self._hand = None
            self._result.configure(text="Show one hand to the camera.")
            return
        hand, points = next(iter(hands.items()))
        if self._tester:
            match = self._tester.classify(hand, points)
            self._result.configure(text="Matched: " + self._gesture_name.get() if match and match[0] != "unknown" else "Unknown / listening")
        if self._capture is None or now-self._last_sample < SAMPLE_INTERVAL:
            return
        if self._hand != hand or now-self._last_sample > 0.4:
            self._capture.clear()
        try:
            extract_features(points)
        except ValueError:
            return
        self._hand, self._last_sample = hand, now
        self._capture.append([tuple(p) for p in points])
        target = self.TARGETS[self._kind.get()]
        self._result.configure(text=f"Recording {len(self._capture)} / {target} frames")
        if len(self._capture) >= target:
            self._finish()
