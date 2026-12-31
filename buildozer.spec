[app]

# (str) Title of your application
title = SSH Security Auditor

# (str) Package name
package.name = sshaudit

# (str) Package domain (needed for android/ios packaging)
package.domain = org.sshaudit

# (str) Source code where the main.py lives
source.dir = .

# (list) Source files to include (leave empty to include all)
# NOTE: `csv` is added on purpose: python-for-android BLACKLISTS it by default
# (it is a large stdlib module), but this project uses it for export, so it
# must be built into the APK. Docs/markdown are not needed at runtime.
source.include_exts = py,png,jpg,jpeg,kv,atlas,json,txt,csv

# (list) Source files to exclude (keep wordlists included for sample lists)
source.exclude_dirs = bin,.buildozer,__pycache__,tests,recipes,tools,.git,.github,.venv,docs,build

# (str) Application versioning
version = 3.0.0

# (list) Application requirements
#
# WHY THIS EXACT LINE (fixes "crashes on launch"):
#   * kivy          -> matched to the p4a toolchain automatically (do NOT pin a
#                      Kivy version here unless you also pin the p4a branch).
#   * pillow        -> Kivy's Android bootstrap needs Pillow at runtime; without
#                      it many Kivy apps die right after the splash screen.
#   * paramiko      -> the SSH client library.
#   * cryptography  -> paramiko's native crypto backend (p4a has a recipe).
#   * bcrypt/pynacl -> paramiko 3.x import-time dependencies (recipes exist).
#   * cffi/pycparser-> runtime FFI dependencies for cryptography/bcrypt/pynacl.
#   * pyjnius       -> for the Android share sheet / file paths.
#   * android       -> the p4a `android` Python module (paths, permissions).
requirements = python3,kivy,pillow,paramiko,cryptography,bcrypt,pynacl,cffi,pycparser,pyjnius,android

# (str) Custom source folders for requirements
# Recipes in ./recipes override python-for-android's recipes:
#   * recipes/bcrypt       -> pins the host build prerequisites (cffi 2.0.x +
#                             pycparser) so the build does not download the
#                             broken cffi 2.1.x egg.
#   * recipes/cryptography -> patches build.rs to use the target Python include
#                             dir, so the 32-bit armeabi-v7a Rust build does not
#                             use the 64-bit host headers (LONG_BIT error).
p4a.local_recipes = ./recipes
# p4a.branch = master

# (str) Bootstrap used by python-for-android
p4a.bootstrap = sdl2

# (list) Permissions
#   INTERNET             -> required for any SSH connection.
#   ACCESS_NETWORK_STATE -> lets the app detect connectivity.
android.permissions = INTERNET,ACCESS_NETWORK_STATE

# ---------------------------------------------------------------------------
# ANDROID VERSION SUPPORT
#   minapi = 24  -> installs and runs on Android 7.0 (Nougat) and EVERY newer
#                   release up to the latest (Android 16 / API 36 and beyond).
#   api    = 36  -> compile/target SDK = Android 16. Google Play requires
#                   API 36 for new apps and updates since 31 Aug 2026.
#   ndk    = 28c -> current python-for-android recommended NDK; aligns native
#                   libraries to 16 KB pages by default (Play requirement from
#                   Feb 2027).
#   ndk_api= 24  -> native code is compiled against the MINIMUM API so the
#                   same .so files load on Android 7.0 through the latest.
# These four values MUST stay in sync with .github/workflows/build-apk.yml.
# ---------------------------------------------------------------------------

# (int) Target/compile Android API (Android 16)
android.api = 36

# (int) Minimum API your APK will support (Android 7.0)
android.minapi = 24

# (int) Android NDK version to use (recommended by python-for-android)
android.ndk = 28c

# (int) Android NDK API to use (compile native code against the minimum API)
android.ndk_api = 24

# 16 KB page-size support (NDK r28+ aligns by default; keep the flag explicit
# for any recipe that still links without it). Harmless on older Android.
android.extra_ldflags = -Wl,-z,max-page-size=16384

# (bool) Use --private data storage (True = app-private, no extra permissions)
android.private_storage = True

# (str) Android entry point (correct for a Kivy/SDL2 app)
android.entrypoint = org.kivy.android.PythonActivity

# (str) Android app theme
# NOTE: no surrounding quotes -- buildozer writes this straight into the
# manifest and quotes break the theme reference.
android.apptheme = @android:style/Theme.NoTitleBar

# (str) Supported orientation
orientation = portrait

# (str) The Android archs to build for
android.archs = arm64-v8a, armeabi-v7a

# (str) Android logcat filters (python logs are what you want when debugging)
android.logcat_filters = *:S python:D

# (bool) Copy library instead of making a libpymodules.so
android.copy_libs = 1

# (str) Auto-accept the Android SDK licence
android.accept_sdk_license = True

# (list) Android application meta-data
android.meta_data =

# (list) List of services to declare
services =

[buildozer]

# (int) Log level (0 = error only, 1 = info, 2 = debug)
log_level = 2

# (int) Number of warnings to display
warn_on_root = 1
