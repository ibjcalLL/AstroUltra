[app]

title = AstroUltra
package.name = astroultra
package.domain = com.astrotrinity
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json,ttf,otf
source.exclude_dirs = tests,.github
version = 8.1.0
requirements = python3,kivy
orientation = portrait
fullscreen = 0

p4a.branch = master
android.api = 33
android.minapi = 23
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
