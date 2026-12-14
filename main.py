"""AstroUltra v9 Android entry point with private startup diagnostics."""
import logging
import os
from pathlib import Path
import sys
import traceback

_LOG = logging.getLogger("astroultra.startup")


def _record_startup_failure():
    details = traceback.format_exc()
    _LOG.critical("AstroUltra startup failed:\n%s", details)
    sys.stderr.write("ASTROULTRA_STARTUP_FAILURE\n" + details + "\n")
    # Keep diagnostics inside app-private storage; never expose tokens or app data.
    try:
        private_dir = Path(os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_APP_PATH") or Path.home())
        private_dir.mkdir(parents=True, exist_ok=True)
        log_path = private_dir / "astroultra-startup-error.txt"
        log_path.write_text("AstroUltra v9.0.0 startup diagnostic\n" + details[-20000:], encoding="utf-8")
    except Exception:
        _LOG.exception("Could not save private startup diagnostic.")

    # A short toast helps distinguish a Python startup exception from a native crash.
    try:
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Toast = autoclass("android.widget.Toast")
        message = "AstroUltra startup error. Please send the diagnostic log."
        Toast.makeText(PythonActivity.mActivity, message, Toast.LENGTH_LONG).show()
    except Exception:
        _LOG.exception("Could not display startup diagnostic toast.")


if __name__ == "__main__":
    try:
        from astrotrinity import run_host_app
        run_host_app()
    except BaseException:
        _record_startup_failure()
        raise
