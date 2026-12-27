"""Headless GUI smoke test.

Boots the real Kivy app (SSHAuditApp) with a stubbed SSH layer, drives a full
start -> poll -> found -> export cycle, and asserts the UI reached the expected
states. Runs on a headless machine using Kivy's dummy/mock window.

    SDL_VIDEODRIVER=dummy KIVY_WINDOW=mock python tests/gui_smoketest.py

This proves the app builds its widget tree and the start/poll/export logic
works; it does NOT prove anything about a real device (that needs an APK).
"""
import os
import sys
import types
import time
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("KIVY_NO_ARGS", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
if os.environ.get("SDL_VIDEODRIVER", "dummy") == "dummy":
    os.environ.setdefault("KIVY_GL_BACKEND", "mock")

RESULT = "/tmp/gui_result.txt"


def _log(msg):
    with open(RESULT, "a") as fh:
        fh.write(msg + "\n")

# --- stub paramiko so the app has a working engine without any network -----
fake = types.ModuleType("paramiko")


class AuthenticationException(Exception):
    pass


class BadHostKeyException(Exception):
    pass


class SSHException(Exception):
    pass


class SSHClient:
    def set_missing_host_key_policy(self, *a):
        pass

    def connect(self, hostname, port, username, password, **kw):
        if password == "toor" and username == "root":
            return
        raise AuthenticationException("bad")

    def close(self):
        pass


fake.AuthenticationException = AuthenticationException
fake.BadHostKeyException = BadHostKeyException
fake.SSHException = SSHException
fake.SSHClient = SSHClient
fake.AutoAddPolicy = lambda: None
sys.modules["paramiko"] = fake

import main as appmod  # noqa: E402
import ssh_audit as sa  # noqa: E402

# Replace the real network protocol probe with a deterministic report so the
# smoke test never opens a socket and never aborts on an unreachable target.
_FAKE_REPORT = sa.ProtocolReport(
    target="127.0.0.1", port=22, banner="SSH-2.0-OpenSSH_9.6",
    protocol_version="2.0", software="OpenSSH_9.6",
    host_key_type="ssh-ed25519", host_key_fingerprint="SHA256:fake",
    kex=["curve25519-sha256"], host_keys=["ssh-ed25519"],
    ciphers_c2s=["aes128-ctr"], ciphers_s2c=["aes128-ctr"],
    macs_c2s=["hmac-sha2-256"], macs_s2c=["hmac-sha2-256"], risk="none",
)
sa.probe_protocol = lambda *a, **k: _FAKE_REPORT
appmod.probe_protocol = lambda *a, **k: _FAKE_REPORT

# Redirect app storage to a temp dir so the test does not litter.
tmp = tempfile.mkdtemp()
app = appmod.SSHAuditApp()
app._user_data_dir = tmp  # type: ignore[attr-defined]
appmod.SSHAuditApp.user_data_dir = property(lambda self: tmp)  # type: ignore


def drive(dt):
  try:
    sm = app.sm
    assert sm.current == "setup", sm.current
    setup = sm.get_screen("setup")
    setup.ids.target.text = "127.0.0.1"
    setup.ids.users.text = "root, admin"
    setup.ids.passwords.text = "toor, nope"
    setup.ids.threads.text = "2"
    setup.ids.delay.text = "0"
    setup.ids.max_rate.text = "50"
    setup.ids.authorized.active = True

    # gate must reject when unchecked
    setup.ids.authorized.active = False
    app.start_audit()
    assert "permission" in app.status_text.lower(), app.status_text
    setup.ids.authorized.active = True

    app.start_audit()
    assert app.is_running, "audit did not start"
    return False
  except Exception:
    import traceback
    _log("DRIVE FAILED:\n" + traceback.format_exc())
    app.stop()
    return False


_finish_attempts = {"n": 0}


def finish(dt):
  try:
    # wait for the worker + polling to settle (poll up to ~10s)
    if app.is_running:
        _finish_attempts["n"] += 1
        if _finish_attempts["n"] < 50:
            Clock.schedule_once(finish, 0.2)
            return False
        _log("FINISH FAILED: timeout waiting for audit to finish")
        app.stop()
        return False
    assert app.sm.current == "run"
    assert "root : toor" in app.found_text, app.found_text
    app.export_results()
    assert os.path.exists(app.auditor.cfg.export_json), "json not exported"
    assert os.path.exists(app.auditor.cfg.export_csv), "csv not exported"
    _log("GUI SMOKETEST PASSED; found: " + app.found_text.replace("\n", "; "))
    app.stop()
    return False
  except Exception:
    import traceback
    _log("FINISH FAILED:\n" + traceback.format_exc())
    app.stop()
    return False


from kivy.clock import Clock  # noqa: E402

app.build()
Clock.schedule_once(drive, 0.2)
Clock.schedule_once(finish, 1.5)
app.run()
_log("GUI SMOKETEST COMPLETE")

# Fail with a non-zero exit code when any assertion failed, so CI catches it.
try:
    _result = open(RESULT).read()
except OSError:
    _result = ""
if "GUI SMOKETEST PASSED" not in _result:
    sys.stderr.write("GUI SMOKETEST FAILED:\n" + _result + "\n")
    sys.exit(1)
