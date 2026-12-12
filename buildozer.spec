[buildozer]
warn_on_root = 0

[app]

title = AstroTrinity Ultra
package.name = astroultra
package.domain = org.astrotrinity
source.dir = .
source.include_exts = py,kv,png,jpg,atlas,xml
source.exclude_dirs = .git,.buildozer,bin,backups,tests,docs,.github

version = 8.0.0
requirements = python3,kivy,plyer,pyjnius
orientation = portrait
fullscreen = 0

p4a.branch = v2024.01.21
android.api = 33
android.minapi = 23
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.permissions = INTERNET, POST_NOTIFICATIONS, RECEIVE_BOOT_COMPLETED, SCHEDULE_EXACT_ALARM
android.add_src = android/src/main/java
android.extra_manifest_application_xml = android/extra_manifest.xml
android.extra_manifest_application_arguments = android/extra_manifest_application_arguments.txt
android.allow_backup = False
