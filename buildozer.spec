# Buildozer configuration -- Android packaging for Darrell's Ballistic Calculator.
#
#   pip install buildozer cython
#   buildozer -v android debug        # -> bin/*.apk, sideload straight onto a phone
#   buildozer android release         # signed build, for the Play Store
#
# The first run downloads the Android SDK/NDK and takes a long time. Later
# builds are minutes. Build on Linux or macOS; on Windows use WSL2.

[app]
title = Darrell's Ballistic Calculator
package.name = ballisticcalculator
package.domain = com.darrellrogers

source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
source.include_patterns = ballistic_calculator/*.py
source.exclude_dirs = tests,bin,.buildozer,__pycache__,.git

version = 1.0

# Kivy pulls in everything else it needs. Deliberately nothing else: the
# ballistics engine is pure standard-library Python so there is no numpy or
# scipy to cross-compile, which is what makes this build painless.
requirements = python3,kivy==2.3.1

orientation = portrait
fullscreen = 0

# No INTERNET permission on purpose. The app never talks to the network, and
# not asking for the permission is the clearest way to say so.
android.permissions =

android.api = 34
android.minapi = 24
android.ndk_api = 24
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True

# Keep the screen awake while you are working through a string of shots.
android.wakelock = 0

# presplash.filename = %(source.dir)s/assets/presplash.png
# icon.filename = %(source.dir)s/assets/icon.png

[buildozer]
log_level = 2
warn_on_root = 1
