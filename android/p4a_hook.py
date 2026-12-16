"""Inject required Wellness broadcast receivers before Gradle manifest merging."""
from pathlib import Path
import xml.etree.ElementTree as ET

ANDROID_NS = "http://schemas.android.com/apk/res/android"
RECEIVERS = (
    """<receiver xmlns:android="http://schemas.android.com/apk/res/android" android:name="org.astrotrinity.ultra.WellnessAlarmReceiver"
        android:enabled="true" android:exported="false" />""",
    """<receiver xmlns:android="http://schemas.android.com/apk/res/android" android:name="org.astrotrinity.ultra.WellnessBootReceiver"
        android:enabled="true" android:exported="false">
        <intent-filter>
            <action android:name="android.intent.action.BOOT_COMPLETED" />
            <action android:name="android.intent.action.TIME_SET" />
            <action android:name="android.intent.action.TIMEZONE_CHANGED" />
        </intent-filter>
    </receiver>""",
)


def after_apk_build(toolchain):
    """Insert receivers after p4a generates the manifest, before Gradle assembles it."""
    dist = getattr(toolchain, "_dist", None)
    if dist is None or not getattr(dist, "dist_dir", None):
        raise RuntimeError("python-for-android did not expose the generated distribution.")

    manifest = Path(dist.dist_dir) / "src" / "main" / "AndroidManifest.xml"
    if not manifest.is_file():
        raise FileNotFoundError("Generated AndroidManifest.xml not found: {}".format(manifest))

    original = manifest.read_text(encoding="utf-8")
    root = ET.fromstring(original)
    app = root.find("application")
    if app is None:
        raise RuntimeError("Generated Android manifest has no <application> element.")

    existing = {
        node.get("{" + ANDROID_NS + "}name")
        for node in app.findall("receiver")
    }
    missing = []
    for receiver_xml in RECEIVERS:
        name = ET.fromstring(receiver_xml).get("{" + ANDROID_NS + "}name")
        if name not in existing:
            missing.append(receiver_xml)

    if not missing:
        print("AstroUltra wellness receivers already present in Android manifest.")
        return

    closing = "</application>"
    if closing not in original:
        raise RuntimeError("Could not find </application> in generated Android manifest.")

    updated = original.replace(
        closing, "\n" + "\n".join(missing) + "\n" + closing, 1
    )
    validated = ET.fromstring(updated)
    validated_app = validated.find("application")
    if validated_app is None:
        raise RuntimeError("Android manifest validation failed after receiver insertion.")

    names = {
        node.get("{" + ANDROID_NS + "}name")
        for node in validated_app.findall("receiver")
    }
    required = {
        "org.astrotrinity.ultra.WellnessAlarmReceiver",
        "org.astrotrinity.ultra.WellnessBootReceiver",
    }
    if not required.issubset(names):
        raise RuntimeError("One or more required wellness receivers are missing.")

    manifest.write_text(updated, encoding="utf-8")
    print("AstroUltra wellness alarm and boot receivers added to Android manifest.")
