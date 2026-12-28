[buildozer]
warn_on_root = 0

[app]

title = AstroTrinity Ultra
package.name = astroultra
package.domain = org.astrotrinity
source.dir = .
source.include_exts = py,kv,png,jpg,atlas,xml
source.exclude_dirs = .git,.buildozer,bin,backups,tests,docs,.github

version = 9.0.2
requirements = python3,kivy,plyer,pyjnius
orientation = portrait
fullscreen = 0

# One APK for Android 12 through Android 17; Android 12 is API 31.
# API 36 target uses the current stable Android SDK while remaining
# runtime-compatible with Android 17 (API 37).
p4a.branch = develop
# The Android workflow pre-populates and verifies the exact pinned checkout.
# HEAD prevents Buildozer from resetting that checkout and discarding its recipe patch.
p4a.commit = HEAD
android.api = 36
android.minapi = 31
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.permissions = INTERNET, ACCESS_NETWORK_STATE, POST_NOTIFICATIONS, RECEIVE_BOOT_COMPLETED, SCHEDULE_EXACT_ALARM
android.add_src = android/src/main/java
android.allow_backup = False
android.extra_manifest_application_xml = android/extra_manifest.xml

# Keep manifest attributes out of extra XML injection; cleartext traffic
# remains disabled by Android's platform default.
