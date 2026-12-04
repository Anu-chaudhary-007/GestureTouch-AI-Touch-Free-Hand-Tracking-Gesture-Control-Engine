# GestureTouch AI — Touchless Hand Gesture Control System

**GestureTouch AI** is an on-device computer-vision platform that lets users control desktop applications and touchless kiosk interfaces using standard webcam hand gestures—without touching the screen.

Built with **Python**, **MediaPipe Hand Landmarker** (21 3D landmarks per hand, up to two hands), **OpenCV**, and **Tkinter**, all video processing runs locally on your device. Configured actions are dispatched to Windows via local mouse/keyboard input or routed to the built-in **ATM Simulator** kiosk mode.

---

## Table of Contents

- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Team & Folder Ownership](#team--folder-ownership)
- [Project Structure](#project-structure)
- [Prerequisites & Installation](#prerequisites--installation)
- [Quick Start](#quick-start)
- [Application Pages](#application-pages)
- [Default Gesture Controls](#default-gesture-controls)
- [Testing & Verification](#testing--verification)
- [Current Status & Known Limitations](#current-status--known-limitations)

---

## Key Features

- **Real-Time Two-Hand Tracking**: Detects up to two hands with 21 landmarks per hand using MediaPipe's Tasks API (`hand_landmarker.task`), with live FPS and frame-processing latency tracking.
- **Static & Dynamic Gesture Recognition**:
  - Static poses: `point`, `pinch`, `open_palm`, `grab`, `thumb_up`, `thumb_down`, `two_fingers_up`, `three_fingers_up`, `four_fingers_up`.
  - Dynamic & two-hand gestures: 4-direction swipes, `palm_to_fist`, `pinch_hold`, `palm_slap_up/down`, `two_finger_slap_left/right`, clockwise/counterclockwise finger circles (volume), and two-hand `pinch_zoom_in/out`.
- **Stability, Debounce & Safety Controls**: Per-hand gesture stability frame checks, configurable cooldown (`cooldownMs`), `ActionGate` pause/resume safety (releases held drag state when paused or switching modes), and `PointerSmoother`.
- **Custom Gesture Studio**: Record your own static or dynamic gestures, collect negative ("Unknown") examples, train binary classifiers (`cv2.ml.RTrees` Random Forest or `cv2.ml.ANN_MLP` neural network via `anu_vision/landmark_ml.py`), and save templates to `kunal_backend/custom_gestures.json`.
- **Touchless ATM Kiosk Simulator**: A dedicated touchless ATM UI mode where gestures control only the simulator (PIN entry, menu selection, confirm/cancel) without triggering Windows desktop actions.
- **Interaction Zone & Calibration**: Configure pointer margin, smoothing, stability frames, confidence threshold, and an optional active interaction zone / DRS (`AirRectangle` / `InteractionZone`) so stray hands outside the zone do not trigger actions.
- **Standalone OpenCV Prototype**: Lightweight webcam preview window (`python app.py --cli`) with an expandable on-screen gesture guide (`G`), pause (`P`), fullscreen (`F`), and live settings (`S`).

---

## System Architecture

All three team modules connect cleanly through a shared engine and mode-aware dispatcher:

```text
app.py (shared root launcher)
 └── kunal_backend/app_main.py (backend entry & CLI flags)
      └── aditya_frontend/app_window.py (AppWindow: Tkinter dashboard & UI loop)
           ├── anu_vision/gesture_engine.py (GestureEngine: webcam + MediaPipe thread)
           │    ├── anu_vision/gesture_core.py (pose & motion recognizers)
           │    ├── anu_vision/custom_gestures.py + landmark_ml.py (custom models)
           │    └── kunal_backend/interaction_zone.py (InteractionZone / AirRectangle)
           └── kunal_backend/mode_dispatcher.py (ModeDispatcher: epoch-safe routing)
                ├── "windows" ──▶ kunal_backend/desktop_actions.py (Win32 mouse/keys)
                ├── "atm"     ──▶ aditya_frontend/pages/atm.py (ATM kiosk callback)
                └── "none"    ──▶ events dropped safely
```

---

## Team & Folder Ownership

The codebase is organized into **three dedicated member folders** so each contributor can develop on a separate Git branch and merge into GitHub without merge conflicts (see [TEAM_WORKFLOW.md](TEAM_WORKFLOW.md) for branch and PR steps):

| Member | Role | Owned Folder | Git Branch | Core Responsibilities |
| :--- | :--- | :--- | :--- | :--- |
| **Anu Chaudhary** | Team Leader · AI & Computer Vision | [`anu_vision/`](anu_vision/) | `feature/anu-vision` | Hand tracking, gesture classification, landmark feature engineering, custom ML models, dataset preprocessing, and vision tests |
| **Kunal Gupta** | Backend · SDK & System Integration | [`kunal_backend/`](kunal_backend/) | `feature/kunal-backend` | SDK wiring, gesture-to-input mapping (`config.json`), mode dispatching, Windows OS input adapter, interaction zones, and integration tests |
| **Aditya Gupta** | Frontend · Application Integration | [`aditya_frontend/`](aditya_frontend/) | `feature/aditya-frontend` | Dashboard shell, ATM kiosk interface, Gesture Studio, calibration, settings UI, assets, cross-platform testing, and documentation |

---

## Project Structure

```text
Gesture touch/
├── app.py                              # Unified root launcher (--cli, --settings, --check, --test)
├── run_app.bat                         # One-click Windows launcher for the desktop app
├── run_cli.bat                         # One-click Windows launcher for the OpenCV prototype
├── run_tests.bat                       # One-click module check & unit test runner
├── requirements.txt                    # Python dependencies (opencv-python, mediapipe, Pillow)
├── README.md                           # Project documentation (this file)
├── TEAM_WORKFLOW.md                    # Branching, folder ownership & PR merge guide
├── GestureTouchAI.spec                 # PyInstaller build specification
├── GestureTouchSetup.iss               # Inno Setup Windows installer script
│
├── anu_vision/                         # Anu Chaudhary — AI & Computer Vision
│   ├── gesture_engine.py               # Threaded camera capture & MediaPipe hand-tracking loop
│   ├── gesture_core.py                 # Geometric recognizers, swipe/hold/drag controllers & config loader
│   ├── custom_gestures.py              # Custom static/dynamic template & model recognizer
│   ├── landmark_ml.py                  # Engineered landmark features + OpenCV Forest/MLP training
│   ├── dataset/                        # Dataset preprocessing scripts & evaluation workspace
│   ├── test_gesture_core.py            # Core recognition & controller unit tests
│   └── test_tracking_validation.py     # Zone re-entry & custom model validation tests
│
├── kunal_backend/                      # Kunal Gupta — Backend, SDK & System Integration
│   ├── app_main.py                     # Root integration wiring & CLI mode router
│   ├── main.py                         # Standalone OpenCV prototype (`--camera`, `--config`)
│   ├── mode_dispatcher.py              # Thread-safe mode router ("windows" / "atm" / "none")
│   ├── desktop_actions.py              # Allowlisted Win32 mouse, keyboard & window actions
│   ├── interaction_zone.py             # Interaction zone & AirRectangle (DRS) boundary logic
│   ├── config.json                     # Gesture-to-action mappings, cooldown & calibration settings
│   ├── custom_gestures.json            # Saved custom gesture templates & trained ML models
│   └── test_desktop_actions.py         # Backend action-routing unit tests
│
└── aditya_frontend/                    # Aditya Gupta — Frontend, Kiosk UI & Docs
    ├── app_window.py                   # Main Tkinter window, sidebar, top status bar & event queue
    ├── theme.py                        # Shared dark-navy theme & widget styles
    ├── window_chooser.py               # Win32 open-window enumeration & switcher
    ├── settings_ui.py                  # Standalone gesture mapping & cooldown configuration UI
    ├── pages/                          # Dashboard pages (Home, Windows Control, ATM, Studio, etc.)
    ├── widgets/                        # Shared UI widget package
    ├── assets/                         # Application icon & artwork (GestureTouch.ico, GestureTouch.png)
    └── docs/                           # Acceptance checklist (Gesture test checklist.html) & plan PDF
```

---

## Prerequisites & Installation

- **OS**: Windows 10/11 recommended (required for Win32 desktop input dispatch via `ctypes.windll.user32`).
- **Python**: Python 3.10+ (tested on Python 3.13) with Tkinter enabled.
- **Hardware**: Standard webcam (default index `0`).
- **Network (first run only)**: MediaPipe downloads `hand_landmarker.task` automatically to `%LOCALAPPDATA%\TouchlessGesture\hand_landmarker.task` on first launch if not already cached locally.

Install Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

(`requirements.txt` installs `opencv-python>=4.8,<6`, `mediapipe>=0.10.30,<2`, and `Pillow>=9.0`.)

---

## Quick Start

### Option 1: One-Click Launchers (Windows)
Double-click any of the `.bat` files in the root folder (they automatically detect `venv\` or `.demo-venv\` if present):
- **`run_app.bat`** — Starts the full **GestureTouch AI** desktop & kiosk application.
- **`run_cli.bat`** — Starts the compact OpenCV webcam prototype.
- **`run_tests.bat`** — Verifies all 3 modules connect cleanly and runs the unit test suite.

### Option 2: Command Line

```powershell
# Launch the full desktop & kiosk application
python app.py

# Launch the standalone OpenCV prototype (optional --camera 1 / --config path)
python app.py --cli

# Open the Gesture Settings editor directly
python app.py --settings

# Verify all three folders (anu_vision, kunal_backend, aditya_frontend) connect cleanly
python app.py --check

# Run all module unit tests
python app.py --test
```

---

## Application Pages

The main desktop shell (`aditya_frontend/app_window.py`) provides nine navigation views:

| Page | Module | Description |
| :--- | :--- | :--- |
| **Gesture Studio** | `pages/gesture_studio.py` | Record custom static/dynamic hand gestures, train Forest/MLP classifiers, and test recognition live |
| **Home** | `pages/home.py` | Live camera status, quick gesture reference, DRS zone redraw trigger, and pause/resume toggle |
| **Windows Control** | `pages/windows_ctrl.py` | Enables `"windows"` dispatch mode for desktop mouse, scroll, volume, and window control |
| **ATM Simulator** | `pages/atm.py` | Enables `"atm"` dispatch mode for touchless kiosk banking simulation (no real banking data) |
| **Android Control** | `pages/android.py` | Placeholder page reserved for future Android device control integration |
| **Gesture Settings** | `pages/settings.py` | Displays current mappings and opens `settings_ui.py` to edit `kunal_backend/config.json` |
| **Calibration** | `pages/calibration.py` | Tune pointer margin, smoothing, cooldown, stability frames, confidence threshold, and interaction zone |
| **Analytics** | `pages/analytics.py` | Live FPS, frame-processing latency (ms), command counter, last gesture, and session activity log |
| **Help & About** | `pages/help_about.py` | Built-in gesture reference guide and usage tips |

---

## Default Gesture Controls

Default mappings are stored in [`kunal_backend/config.json`](kunal_backend/config.json) (default cooldown: `350 ms`).

### Windows Control Mode
| Gesture | Default Action | Effect |
| :--- | :--- | :--- |
| **Point** (`point`) | `POINTER` | Move smoothed desktop cursor |
| **Palm → Fist** (`palm_to_fist`) | `LEFT_CLICK` | Left mouse click |
| **Pinch Hold** (`pinch_hold`) | `RIGHT_CLICK` | Right mouse click |
| **Grab / Fist** (`grab`) | `DRAG` | Hold left button and drag; releases when opened or paused |
| **Thumb Up / Down** (`thumb_up` / `thumb_down`) | `SCROLL_UP` / `SCROLL_DOWN` | Scroll up or down (repeats while held) |
| **Swipe Left / Right** (`swipe_left` / `swipe_right`) | `PREVIOUS_SLIDE` / `NEXT_SLIDE` | Left / Right arrow keys |
| **Two-Finger Slap Left / Right** | `SWITCH_WINDOW_LEFT` / `SWITCH_WINDOW_RIGHT` | Cycle open windows (`Alt+Shift+Tab` / `Alt+Tab`) |
| **Two Fingers Up** (`two_fingers_up`) | `OPEN_TASKVIEW` | Open window chooser / Task View |
| **Three Fingers Up** (`three_fingers_up`) | `MINIMIZE_WINDOW` | Minimize active window (`Win+Down`) |
| **Joined Fingers Circle** (`circle_clockwise` / `counterclockwise`) | `VOLUME_UP` / `VOLUME_DOWN` | Adjust system volume |
| **Two-Hand Pinch Zoom** (`pinch_zoom_in` / `out`) | `ZOOM_IN` / `ZOOM_OUT` | Zoom in / out (`Ctrl +` / `Ctrl -`) |
| **Both Hands Open** (`both_hands_open`) | `SCREENSHOT` | Trigger Windows screenshot snip (`Win+Shift+S`) |

### Standalone OpenCV CLI Shortcuts (`python app.py --cli`)
- **`P`** — Pause / resume action dispatch (always pause before leaving unattended)
- **`G`** — Show / collapse the on-screen gesture guide panel
- **`S`** — Open Gesture Settings window
- **`F`** — Toggle fullscreen preview
- **`Q` / `Esc`** — Exit

---

## Testing & Verification

Run the module connection check and unit tests from the project root:

```powershell
python app.py --check
python -m unittest anu_vision/test_gesture_core.py anu_vision/test_tracking_validation.py -v
python -m unittest kunal_backend/test_desktop_actions.py -v
```

| Test Suite | Owner | Scope |
| :--- | :--- | :--- |
| `anu_vision/test_gesture_core.py` | Anu Chaudhary | 14 unit tests covering static poses, swipes, two-hand independence, `ActionGate`, `GrabDragController`, `PointerSmoother`, and config validation |
| `anu_vision/test_tracking_validation.py` | Anu Chaudhary | 3 regression tests covering `InteractionZone`, `AirRectangle` (DRS), and `CustomGestureRecognizer` / `landmark_ml` model round-trips |
| `kunal_backend/test_desktop_actions.py` | Kunal Gupta | 9 mocked Win32 action-routing tests for `desktop_actions.py` and default config mappings |

For manual acceptance and cross-platform testing scenarios, open [`aditya_frontend/docs/Gesture test checklist.html`](aditya_frontend/docs/Gesture%20test%20checklist.html).

---

## Current Status & Known Limitations

- **Platform Support**: Real OS mouse and keyboard dispatch (`kunal_backend/desktop_actions.py`) is implemented for Windows (`win32`) only; non-Windows platforms return an informational status message.
- **Android Control**: The **Android Control** page (`aditya_frontend/pages/android.py`) is currently a UI placeholder.
- **Backend Test Sync**: In `kunal_backend/test_desktop_actions.py`, 4 assertions expect older return strings/mappings (`"POINTER (display only)"`, `"OPEN_NOTEPAD (display only)"`, `"Pressed right arrow"`, and `open_palm -> RIGHT_CLICK`) that have since changed in `desktop_actions.py` and `config.json`.
- **Evaluation**: Systematic multi-user accuracy benchmarks, p95 end-to-end latency profiling, and multi-OS input parity are tracked as ongoing team milestones in [`aditya_frontend/docs/Team_Work_Division.pdf`](aditya_frontend/docs/Team_Work_Division.pdf).
