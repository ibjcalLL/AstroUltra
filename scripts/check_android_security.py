"""Fail-closed checks for security-sensitive Android packaging settings."""
from configparser import ConfigParser
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
config = ConfigParser(interpolation=None)
if not config.read(ROOT / "buildozer.spec"):
    raise SystemExit("FAIL: buildozer.spec could not be read")

app = config["app"]
if app.get("version", "").strip() != "9.0.2":
    raise SystemExit("FAIL: Android package version must be 9.0.2")

if app.get("android.extra_manifest_application_xml", "").strip() != "android/extra_manifest.xml":
    raise SystemExit("FAIL: Wellness receivers must use the application XML manifest injection option")

if app.get("android.allow_backup", "").strip().lower() != "false":
    raise SystemExit("FAIL: Android application backup must be disabled")

try:
    target_api = int(app.get("android.api", "0").strip())
    min_api = int(app.get("android.minapi", "0").strip())
except ValueError:
    raise SystemExit("FAIL: Android API values must be numeric")

if target_api < 36:
    raise SystemExit("FAIL: Android target API must be 36 or higher")
if min_api != 31:
    raise SystemExit("FAIL: This release is configured for Android 12+ (minimum API 31)")

architectures = {
    item.strip()
    for item in app.get("android.archs", "").split(",")
    if item.strip()
}
required_architectures = {"arm64-v8a", "armeabi-v7a"}
if not required_architectures.issubset(architectures):
    raise SystemExit("FAIL: Universal ARM APK must include arm64-v8a and armeabi-v7a")

permissions = {item.strip() for item in app.get("android.permissions", "").split(",") if item.strip()}
if not {"INTERNET", "ACCESS_NETWORK_STATE"}.issubset(permissions):
    raise SystemExit("FAIL: Online-first Android mode requires INTERNET and ACCESS_NETWORK_STATE permissions")

# Validate receiver XML and ensure both declarations are non-exported.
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
print(f"PASS: target API {target_api}; minimum API {min_api} (Android 12+)")
print("PASS: ARM universal configuration includes 64-bit and 32-bit ABIs")
print("PASS: Wellness receiver XML is valid and both receivers are non-exported")
print("NOTE: Receiver declarations still require integration into the generated application manifest.")
