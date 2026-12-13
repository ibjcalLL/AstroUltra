"""Fail-closed checks for security-sensitive Android packaging settings."""
from configparser import ConfigParser
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
config = ConfigParser(interpolation=None)
if not config.read(ROOT / "buildozer.spec"):
    raise SystemExit("FAIL: buildozer.spec could not be read")

app = config["app"]
if app.get("android.allow_backup", "").strip().lower() != "false":
    raise SystemExit("FAIL: Android application backup must be disabled")

# Android 9/API 28 and later disable cleartext traffic by default unless
# explicitly opted in. Keep the target at API 28+; do not inject malformed
# application-manifest attributes through Buildozer's extra-XML mechanism.
try:
    target_api = int(app.get("android.api", "0").strip())
except ValueError:
    raise SystemExit("FAIL: Android target API must be a numeric value")
if target_api < 28:
    raise SystemExit("FAIL: Android target API must be 28+ for default cleartext blocking")

# Validate the receiver snippet as XML and ensure both declarations are
# explicitly non-exported. Integration into the generated application
# manifest is a separate packaging step and is not claimed by this check.
receivers_path = ROOT / "android" / "extra_manifest.xml"
if not receivers_path.is_file():
    raise SystemExit("FAIL: Wellness receiver declarations are missing")
android_ns = "http://schemas.android.com/apk/res/android"
try:
    receiver_root = ET.fromstring(
        f'<application xmlns:android="{android_ns}">{receivers_path.read_text(encoding="utf-8")}</application>'
    )
except ET.ParseError as exc:
    raise SystemExit(f"FAIL: Wellness receiver XML is invalid: {exc}")

declared = {
    node.attrib.get(f"{{{android_ns}}}name", ""): node
    for node in receiver_root.findall("receiver")
}
for receiver in (
    "org.astrotrinity.ultra.WellnessAlarmReceiver",
    "org.astrotrinity.ultra.WellnessBootReceiver",
):
    node = declared.get(receiver)
    if node is None or node.attrib.get(f"{{{android_ns}}}exported", "").lower() != "false":
        raise SystemExit(f"FAIL: {receiver} must be explicitly non-exported")

print("PASS: Android backup disabled")
print(f"PASS: Android target API {target_api} uses platform cleartext-blocking default")
print("PASS: Wellness receiver XML is valid and both receivers are non-exported")
print("NOTE: Receiver declarations still require integration into the generated application manifest.")
