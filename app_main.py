"""
GestureTouch AI — Backend application launcher and integration wiring.
Owned by Kunal Gupta (kunal_backend).

Connects all three team modules:
  - anu_vision      (Anu Chaudhary: AI & hand tracking)
  - kunal_backend   (Kunal Gupta: SDK, mapping & action dispatch)
  - aditya_frontend (Aditya Gupta: dashboard, kiosk UI & settings)
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

CONFIG_PATH = BACKEND_DIR / "config.json"
CUSTOM_GESTURES_PATH = BACKEND_DIR / "custom_gestures.json"
ICON_PATH = ROOT_DIR / "aditya_frontend" / "assets" / "GestureTouch.ico"


def _resolve_runtime_paths():
    """Return (config_path, icon_path), handling frozen PyInstaller builds."""
    config = CONFIG_PATH
    icon = ICON_PATH
    if getattr(sys, "frozen", False):
        bundled_root = Path(getattr(sys, "_MEIPASS", ROOT_DIR))
        bundled_cfg = bundled_root / "config.json"
        if not bundled_cfg.exists():
            bundled_cfg = bundled_root / "kunal_backend" / "config.json"
        config = Path(os.environ["LOCALAPPDATA"]) / "GestureTouch AI" / "config.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        if not config.exists() and bundled_cfg.exists():
            shutil.copyfile(bundled_cfg, config)
        bundled_icon = bundled_root / "GestureTouch.ico"
        if bundled_icon.exists():
            icon = bundled_icon
    return config, icon


def run_check() -> int:
    """Verify all three team modules connect cleanly without starting the camera."""
    from anu_vision.gesture_engine import GestureEngine
    from kunal_backend.mode_dispatcher import ModeDispatcher
    import aditya_frontend.app_window  # noqa: F401
    import aditya_frontend.settings_ui  # noqa: F401

    if not CONFIG_PATH.is_file():
        print(f"[FAIL] Missing config: {CONFIG_PATH}")
        return 1

    engine = GestureEngine(CONFIG_PATH, camera_index=0)
    dispatcher = ModeDispatcher()
    engine.windows_control_active = lambda: dispatcher.mode == "windows"
    engine.atm_control_active = lambda: dispatcher.mode == "atm"
    engine.set_action_context_provider(lambda: dispatcher.epoch)

    print("[OK] anu_vision      -> GestureEngine initialized")
    print("[OK] kunal_backend   -> ModeDispatcher & config.json connected")
    print("[OK] aditya_frontend -> AppWindow & SettingsApp importable")
    print(f"[OK] Config          -> {CONFIG_PATH}")
    print(f"[OK] Custom gestures -> {CUSTOM_GESTURES_PATH}")
    print(f"[OK] Icon asset      -> {ICON_PATH} (exists={ICON_PATH.is_file()})")
    return 0


def run_tests() -> int:
    """Run unit tests across anu_vision and kunal_backend."""
    cmd = [
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        str(ROOT_DIR),
        "-t",
        str(ROOT_DIR),
        "-v",
    ]
    return subprocess.call(cmd, cwd=str(ROOT_DIR))


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    config, icon = _resolve_runtime_paths()

    if args[:1] == ["--check"]:
        sys.exit(run_check())

    if args[:1] == ["--test"]:
        sys.exit(run_tests())

    if args[:1] == ["--cli"] or args[:1] == ["--opencv"]:
        from kunal_backend import main as cli_main
        sys.argv = [sys.argv[0], *args[1:]]
        cli_main.main()
        return

    if args == ["--settings"]:
        from aditya_frontend.settings_ui import SettingsApp
        SettingsApp(config).run()
        return

    from aditya_frontend.app_window import AppWindow
    app = AppWindow(config_path=config, camera_index=0)
    if sys.platform == "win32" and icon.exists():
        app.root.iconbitmap(default=str(icon))
    app.run()


if __name__ == "__main__":
    main()
