p4a.branch = master

android.api = 33
android.minapi = 23
android.ndk = 25b

android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

requirements = python3,kivy,plyer,pyjnius

android.permissions = INTERNET, POST_NOTIFICATIONS, RECEIVE_BOOT_COMPLETED, SCHEDULE_EXACT_ALARM

android.add_src = android/src/main/java
android.extra_manifest_application_arguments = android/extra_manifest.xml
