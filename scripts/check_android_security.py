"""Fail-closed checks for security-sensitive Android packaging settings."""
from configparser import ConfigParser
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
config = ConfigParser(interpolation=None)
if not config.read(ROOT / "buildozer.spec"):
    raise SystemExit("FAIL: buildozer.spec could not be read")

app = config["app"]
if app.get("android.allow_backup", "").strip().lower() != "false":
    raise SystemExit("FAIL: Android application backup must be disabled")

arguments_path = ROOT / app.get("android.extra_manifest_application_arguments", "")
if not arguments_path.is_file():
    raise SystemExit("FAIL: Android application manifest arguments file is missing")
arguments = arguments_path.read_text(encoding="utf-8")
if not re.search(r'android:usesCleartextTraffic\\s*=\\s*"false"', arguments):
    raise SystemExit("FAIL: Android cleartext network traffic must be disabled")

receivers_path = ROOT / app.get("android.extra_manifest_application_xml", "")
if not receivers_path.is_file():
    raise SystemExit("FAIL: Android application XML file is missing")
receivers = receivers_path.read_text(encoding="utf-8")
for receiver in ("WellnessAlarmReceiver", "WellnessBootReceiver"):
    match = re.search(r'<receiver\\b[^>]*android:name="[^"]*' + receiver + r'"[^>]*>', receivers)
    if not match or 'android:exported="false"' not in match.group(0):
        raise SystemExit(f"FAIL: {receiver} must be explicitly non-exported")

print("PASS: Android backup disabled")
print("PASS: Android cleartext traffic disabled")
print("PASS: Wellness broadcast receivers are non-exported")
