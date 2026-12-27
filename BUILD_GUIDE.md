# SSH Security Auditor — Build & Usage Guide (v3.0.0)

> **Authorized testing only.** Use this tool exclusively against systems you
> own or have explicit written permission to test. Unauthorized access to
> computer systems is illegal in most jurisdictions.

---

## 1. What's in this project

| File | Purpose |
|------|---------|
| `ssh_audit.py` | Core engine + CLI: SSH protocol audit (banner, KEXINIT algorithms, host key fingerprint, weak-crypto findings) and rate-limited credential audit. |
| `main.py` | Kivy Android/desktop GUI (Setup + Running screens, protocol scan, max-rate field). |
| `buildozer.spec` | Buildozer config for a production APK (API 36, NDK 28c, Android 7.0+). |
| `requirements.txt` | Desktop/dev dependencies. |
| `wordlists/usernames.txt` | Sample username list. |
| `wordlists/passwords.txt` | Sample password list. |
| `tests/selftest.py` | Engine + protocol-probe self-test (stubbed SSH, localhost only). |
| `tests/gui_smoketest.py` | Headless GUI start + full flow test (with stubbed probe). |
| `.github/workflows/build-apk.yml` | CI: tests, then signed release APK build (falls back to debug only when signing secrets are absent). |
| `BUILD_GUIDE.md` | This file. |

---

## 2. What changed in v3.0.0

### Bug fixes (source review)

| Issue | Fix |
|-------|-----|
| **`CheckBox` and `ProgressBar` were not imported in `main.py`.** Kivy registers widget classes in the KV Factory on import; without these imports the Setup/Run screens fail to build on launch. | Added `from kivy.uix.checkbox import CheckBox` and `from kivy.uix.progressbar import ProgressBar`. |
| **`_fatal_errors` never reset on timeouts / SSH errors.** The "consecutive connection errors" breaker counted non-consecutive failures. | Only fatal outcomes (`refused`, `dns`, `unreachable`) increase the counter; every other result resets it. |
| **Reusing an auditor kept old `found` / `attempts`.** | `run()` now resets both; `_done_keys` is only kept when `resume=True`. |
| **Final status stayed `"Stopping..."` after a manual stop.** | `_finalize()` sets `"Stopped"` or the abort reason. |
| **State file stored plaintext passwords.** | State now stores SHA-256 hashes of completed pairs only (`attempt_keys`). Legacy v2.x state files still load and are converted in memory. |
| **SUCCESS log line printed the plaintext password.** | Logs now record the username only; credentials are only written to explicit JSON/CSV exports. |
| **Unlocked read of the resume set in workers.** | Membership check and counters are updated under the lock. |
| **Target / thread validation was weak** (`"host extra"` accepted, threads unbounded). | Target is validated (non-empty, no spaces); threads clamp to 1–128. |
| **Wordlist load errors in the GUI** only caught `FileNotFoundError`. | `OSError` is caught with a readable message. |
| **CI GUI smoke test always exited 0** even when assertions failed. | It now exits non-zero unless `GUI SMOKETEST PASSED` is recorded. |

### Protocol audit (new)

Before any login attempt (CLI default; GUI automatic and on demand), the
engine runs a **read-only** SSH probe using only the standard library:

1. Connects and reads the SSH banner (detects SSHv1 / version and software).
2. Exchanges `SSH_MSG_KEXINIT` and parses the server's offered algorithms:
   KEX, host key types, ciphers, MACs, compression.
3. Completes a `diffie-hellman-group14-sha256` DH step far enough to capture
   the **host key type and SHA256 fingerprint** (no authentication).
4. Flags weak settings with severity:
   - High: SSHv1, `diffie-hellman-group1-sha1`, SHA-1 group exchange, `ssh-dss`,
     RC4/DES/`none` ciphers, MD5 MACs.
   - Medium: `ssh-rsa` (SHA-1 signature), CBC ciphers, 3DES, Blowfish/CAST,
     HMAC-SHA1, UMAC-64.
5. Aborts the run early with a clear message if the target is unreachable
   (DNS, refused, timeout, network unreachable).

The report is logged, shown in the GUI, and included in the JSON export under
`"protocol"`. Use `python3 ssh_audit.py TARGET --authorized --protocol-only`
to run only the protocol audit (works even without paramiko).

### Workflow enhancements (GUI + CLI)

- GUI: **Scan Protocol** button, protocol summary on both screens, **Max
  attempts/second** field, fixed widget imports, safer wordlist loading,
  share summary includes protocol risk.
- CLI: `--protocol-only`, `--skip-protocol`; JSON export includes protocol
  report; hashed resume state.
- CI: runs compile check + engine tests + GUI smoke test, then builds a
  **signed release APK** (zipalign + apksigner + verify) when the four signing
  secrets exist. On tag pushes (`v*`) signing is mandatory; on branches/PRs
  without secrets it falls back to a debug APK. Config guard checks
  `minapi 24 / api 36 / ndk 28c / ndk_api 24`.

---

## 3. Run the CLI (desktop)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Protocol audit only (no paramiko needed, no credentials):
python3 ssh_audit.py 192.168.1.10 --authorized --protocol-only

# Single user/pass against a lab host you own:
python3 ssh_audit.py 192.168.1.10 --authorized -u root -p toor

# Wordlists, 8 threads, 0.3s delay, 5 attempts/sec cap, export + resume:
python3 ssh_audit.py 10.0.0.5 --authorized \
    -U wordlists/usernames.txt -P wordlists/passwords.txt \
    -t 8 --delay 0.3 --max-rate 5 --timeout 5 \
    --log-file logs/audit.log \
    --state-file logs/audit.state.json --resume \
    --export-json logs/results.json --export-csv logs/attempts.csv
```

Run `python3 ssh_audit.py -h` for all options.

---

## 4. Run the GUI on desktop (fastest way to test the UI)

```bash
pip install -r requirements.txt
python3 main.py
```

Two screens:

1. **Setup** — target/port, protocol check (on demand), username & password
   lists, threads/delay/timeout/max-rate, stop-on-first-match, the
   authorization checkbox, and **Start Audit**.
2. **Running** — protocol summary, live progress bar, counters (ok/fail/err),
   elapsed/ETA, current attempt, found credentials, **Stop**, **Export**, and
   **Back to Setup**.

Results, logs, state files and exports are written to the app's private data
directory (`~/.local/share/sshaudit/` on Linux, the app sandbox on Android).

### Verify the build yourself (no device needed)

```bash
python3 -m py_compile ssh_audit.py main.py
python3 tests/selftest.py          # engine + protocol probe (localhost only)

# GUI smoke test needs a display/GL stack:
sudo apt install xvfb libgl1 libgl1-mesa-dri libglx-mesa0 libegl1 libgles2 libmtdev1
xvfb-run -a env SDL_VIDEODRIVER=x11 KIVY_NO_ARGS=1 python3 tests/gui_smoketest.py
```

---

## 5. Build the APK with Buildozer

Buildozer builds Android packages on **Linux**. It downloads the Android
SDK/NDK on first run (several GB, ~20–40 min).

### 5.0 Supported Android versions

The APK installs and runs on **Android 7.0 (API 24) through Android 16+
(API 36)**. Values in `buildozer.spec` (checked by CI):

| Setting | Value | Meaning |
|---------|-------|---------|
| `android.minapi` | **24** | Minimum OS — Android 7.0 Nougat. |
| `android.api` | **36** | Compile/target SDK — Android 16. Required by Google Play for new apps/updates since 31 Aug 2026. |
| `android.ndk` | **28c** | Current python-for-android recommended NDK; aligns native libraries to 16 KB pages by default (Play requirement from Feb 2027). |
| `android.ndk_api` | **24** | Native code compiled against the minimum API so the same `.so` files load on Android 7.0+. |

`android.extra_ldflags = -Wl,-z,max-page-size=16384` keeps 16 KB alignment
explicit for any recipe that does not inherit the NDK default.

### 5.1 Install Buildozer

```bash
sudo apt update
sudo apt install -y python3-pip python3-venv git zip unzip openjdk-17-jdk \
    autoconf automake libtool pkg-config zlib1g-dev libncurses5-dev \
    libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev \
    build-essential ccache

python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install "buildozer>=1.6.0" "cython<3.0"
```

### 5.2 Build debug (for device testing)

```bash
buildozer -v android debug
```

The APK appears in `bin/sshaudit-3.0.0-*-debug.apk`.

### 5.3 Build and sign a production release APK

1. Create a keystore once (keep it safe and never commit it):

```bash
keytool -genkeypair -v -keystore release.keystore -alias sshaudit \
    -keyalg RSA -keysize 4096 -validity 10000
```

2. Build the unsigned release APK and sign it:

```bash
buildozer -v android release
UNSIGNED=$(ls bin/*release*.apk | grep -v signed | head -n1)

BT=$(dirname "$(find ~/.buildozer/android/platform/android-sdk/build-tools \
     -name apksigner | sort -V | tail -n1)")
"$BT/zipalign" -p -f 4 "$UNSIGNED" aligned.apk
"$BT/apksigner" sign --ks release.keystore --ks-key-alias sshaudit \
    --ks-pass pass:YOUR_PASSWORD --key-pass pass:YOUR_KEY_PASSWORD \
    --out bin/sshaudit-3.0.0-release-signed.apk aligned.apk
"$BT/apksigner" verify --verbose --print-certs bin/sshaudit-3.0.0-release-signed.apk
```

### 5.4 Install on a device

```bash
# With USB debugging enabled:
buildozer android deploy run logcat

# Or manually:
adb install -r bin/sshaudit-3.0.0-release-signed.apk
```

> **First build is slow** because `cryptography`, `bcrypt` and `pynacl` compile
> native code. If a native recipe fails, run `buildozer android clean` and
> rebuild — a stale partial build is the usual cause.

---

## 6. Build automatically with GitHub Actions (CI)

The workflow at `.github/workflows/build-apk.yml` runs:

1. **test** job — compile check, `tests/selftest.py`, headless GUI smoke test.
2. **build-apk** job — Buildozer build, signed release when secrets exist,
   debug fallback otherwise (tag pushes require secrets).

### 6.1 Add signing secrets (for a production APK)

Create a keystore (section 5.3) and add these repository secrets
(**Settings → Secrets and variables → Actions**):

| Secret | Value |
|--------|-------|
| `ANDROID_KEYSTORE_BASE64` | `base64 -w0 release.keystore` |
| `ANDROID_KEYSTORE_PASSWORD` | keystore password |
| `ANDROID_KEY_ALIAS` | key alias (e.g. `sshaudit`) |
| `ANDROID_KEY_PASSWORD` | key password |

### 6.2 Trigger a build

| Trigger | Result |
|---------|--------|
| Push to `main`/`master` | Tests + APK build (signed release if secrets exist, else debug). |
| Pull request | Validates tests and APK build. |
| Manual (Actions → Build Android APK → Run workflow) | Same as a branch push. |
| Tag `v*` | Tests + **signed release APK** attached to a GitHub Release. Fails if signing secrets are missing. |

### 6.3 Where to download the APK

1. Repo → **Actions** → latest **Build Android APK** run.
2. **Artifacts**: `ssh-audit-apk-release-signed` (or `ssh-audit-apk-debug`)
   and `buildozer-log` (also uploaded on failure).

---

## 7. Wordlists on Android

The app reads lists pasted into the text areas. To use files, push them into
the app's external files dir (no runtime permission needed):

```bash
adb push words.txt /sdcard/Android/data/org.sshaudit.sshaudit/files/words.txt
```

Then tap **Load wordlist file** — the app scans its own storage (and
`/sdcard/wordlists`) for `.txt` files.

---

## 8. If it crashes — capture logcat

```bash
adb logcat -c
adb logcat | grep -iE "python|sshaudit|kivy|AndroidRuntime|FATAL"
```

| Log line | Meaning | Fix |
|----------|---------|-----|
| `ModuleNotFoundError: No module named 'paramiko'` (or crypto libs) | Native recipe not in APK | `buildozer android clean`, rebuild; check `requirements`. |
| `ModuleNotFoundError: No module named 'csv'` | stdlib module blacklisted | Keep `csv` in `source.include_exts`. |
| `Unknown class <CheckBox>` / `<ProgressBar>` | Widget module not imported | Keep the imports at the top of `main.py`. |
| `libcrypto.so ... cannot locate symbol` | ABI mismatch | Build `arm64-v8a` only first. |
| `Permission denied (network)` | Missing INTERNET permission | Confirm `android.permissions = INTERNET,...`. |
| `Engine unavailable` banner | paramiko failed to import (by design, no crash) | Rebuild with crypto recipes. |

---

## 9. Safety & legal

- The tool refuses to run without the authorization gate (CLI `--authorized`
  / GUI checkbox).
- Keep `--max-rate` and `--delay` conservative; aggressive guessing can
  trigger fail2ban/IDS and is abusive even on hosts you own.
- Never point this at third-party infrastructure. You are responsible for
  complying with all applicable laws and the target's acceptable-use policy.
