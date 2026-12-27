"""Self-test: exercises the engine with a stubbed paramiko (no external network).

Run from the project root:

    python tests/selftest.py

It verifies the engine's threading, rate limiting, progress accounting,
resume, export, the authorization gate, stop-on-success, the hashed state
format, and the SSH protocol probe (against a local fake SSH server).
"""
import sys
import os
import types
import socket
import threading
import json
import csv
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# --- stub paramiko before importing ssh_audit -----------------------------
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
        time.sleep(0.01)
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

import ssh_audit as sa  # noqa: E402

assert sa.paramiko is not None
assert sa.PARAMIKO_IMPORT_ERROR is None

tmp = tempfile.mkdtemp()
cfg = sa.AuditConfig(
    target="127.0.0.1",
    port=22,
    threads=4,
    delay=0.0,
    max_rate=50,
    protocol_scan=False,
    authorized=True,
    log_file=os.path.join(tmp, "a.log"),
    state_file=os.path.join(tmp, "a.state.json"),
    export_json=os.path.join(tmp, "a.json"),
    export_csv=os.path.join(tmp, "a.csv"),
)
aud = sa.SSHAuditor(cfg)
users = ["root", "admin", "ubuntu"]
passes = ["password", "toor", "123456"]
res = aud.run(users, passes)
p = aud.get_progress()

assert res == [("root", "toor")], res
assert p.completed == 9, p.completed
assert p.successes == 1, p.successes
assert p.failures == 8, p.failures
assert p.finished and not p.running
assert p.message == "Complete", p.message
assert os.path.exists(cfg.export_json) and os.path.exists(cfg.export_csv)
assert os.path.exists(cfg.state_file)

data = json.load(open(cfg.export_json))
assert data["found"] == [{"username": "root", "password": "toor"}]
assert len(data["attempts"]) == 9
assert data["protocol"] is None
rows = list(csv.DictReader(open(cfg.export_csv)))
assert len(rows) == 9

# state file must not contain plaintext passwords (hashed attempt keys only)
state_text = open(cfg.state_file).read()
assert "toor" not in state_text, "state file leaked a plaintext password"
assert "password" not in state_text, "state file leaked a plaintext password"
state = json.loads(state_text)
assert len(state["attempt_keys"]) == 9
assert "attempts" not in state

# resume: second run should skip all 9
aud2 = sa.SSHAuditor(sa.AuditConfig(target="127.0.0.1", authorized=True,
                                    protocol_scan=False,
                                    state_file=cfg.state_file, resume=True))
aud2.run(users, passes)
assert aud2.get_progress().skipped == 9, aud2.get_progress().skipped

# legacy v2.x state files (plaintext attempts) still resume
legacy_path = os.path.join(tmp, "legacy.state.json")
json.dump({"attempts": [{"username": "admin", "password": "password"}]},
          open(legacy_path, "w"))
aud_legacy = sa.SSHAuditor(sa.AuditConfig(target="127.0.0.1", authorized=True,
                                          protocol_scan=False,
                                          state_file=legacy_path, resume=True,
                                          threads=1, delay=0.0))
aud_legacy.run(["admin"], ["password", "other"])
lp = aud_legacy.get_progress()
assert lp.skipped == 1 and lp.completed == 2, (lp.skipped, lp.completed)

# a reused auditor resets its per-run results
aud_reuse = sa.SSHAuditor(sa.AuditConfig(target="127.0.0.1", authorized=True,
                                         protocol_scan=False, threads=1, delay=0.0))
aud_reuse.run(["root"], ["toor"])
assert aud_reuse.get_found() == [("root", "toor")]
aud_reuse.run(["admin"], ["nope"])
assert aud_reuse.get_found() == [], aud_reuse.get_found()
assert aud_reuse.get_progress().completed == 1

# authorization gate
try:
    sa.SSHAuditor(sa.AuditConfig(target="x", authorized=False,
                                 protocol_scan=False)).run(["a"], ["b"])
    raise SystemExit("gate failed")
except PermissionError:
    pass

# stop-on-success
aud3 = sa.SSHAuditor(sa.AuditConfig(target="127.0.0.1", authorized=True,
                                    stop_on_success=True, threads=1, delay=0,
                                    protocol_scan=False))
aud3.run(["root"], ["toor", "x", "y"])
assert aud3.get_progress().stopped

# graceful stop() message becomes "Stopped" (not "Stopping...")
aud_stop = sa.SSHAuditor(sa.AuditConfig(target="127.0.0.1", authorized=True,
                                        protocol_scan=False, threads=1, delay=0.0))
aud_stop.set_progress_callback(lambda _p: aud_stop.stop())
aud_stop.run(["root"], ["toor", "x"])
assert aud_stop.get_progress().message == "Stopped", aud_stop.get_progress().message

# inline list parsing (used by the GUI fields)
assert sa.parse_inline_list("a, b\nc") == ["a", "b", "c"]
assert sa.parse_inline_list("") == []

# wordlist loader ignores blanks and comments
wl = os.path.join(tmp, "w.txt")
open(wl, "w").write("# comment\nroot\n\n admin \n")
assert sa.load_wordlist(wl) == ["root", "admin"]

# get_found() returns a thread-safe copy
assert aud.get_found() == [("root", "toor")]

# config validation
for bad_port in (0, -1, 65536):
    try:
        sa.AuditConfig(target="127.0.0.1", port=bad_port, authorized=True)
        raise SystemExit(f"bad port {bad_port} accepted")
    except ValueError:
        pass
for bad_target in ("", "   ", "1.2.3.4 extra"):
    try:
        sa.AuditConfig(target=bad_target, authorized=True)
        raise SystemExit(f"bad target {bad_target!r} accepted")
    except ValueError:
        pass
assert sa.AuditConfig(target="127.0.0.1", threads=9999, authorized=True).threads == 128

# interruptible RateLimiter
rl = sa.RateLimiter(0.1)  # 10s interval
ev = sa.threading.Event()
assert rl.acquire(ev) is True
ev.set()
t0 = time.monotonic()
assert rl.acquire(ev) is False
assert time.monotonic() - t0 < 0.5, "RateLimiter did not wake on stop_event"

# ---------------------------------------------------------------------------
# Protocol probe against a local fake SSH server (localhost only, no auth)
# ---------------------------------------------------------------------------
srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", 0))
srv.listen(1)
srv_port = srv.getsockname()[1]


def _fake_ssh_server():
    conn, _ = srv.accept()
    with conn:
        conn.sendall(b"SSH-2.0-OpenSSH_7.4p1 Debian-10+deb9u7\r\n")
        # read client banner line
        line = b""
        while not line.endswith(b"\n"):
            chunk = conn.recv(1)
            if not chunk:
                return
            line += chunk
        sa._read_ssh_packet(conn)  # client KEXINIT
        server_kexinit = (
            b"\x14" + b"\x00" * 16
            + sa._ssh_namelist([
                "curve25519-sha256", "diffie-hellman-group14-sha256",
                "diffie-hellman-group1-sha1",
            ])
            + sa._ssh_namelist(["ssh-ed25519", "ssh-dss", "ssh-rsa"])
            + sa._ssh_namelist(["aes128-ctr", "3des-cbc"])
            + sa._ssh_namelist(["aes128-ctr", "3des-cbc"])
            + sa._ssh_namelist(["hmac-sha2-256", "hmac-md5"])
            + sa._ssh_namelist(["hmac-sha2-256", "hmac-md5"])
            + sa._ssh_namelist(["none"])
            + sa._ssh_namelist(["none"])
            + sa._ssh_namelist([])
            + sa._ssh_namelist([])
            + b"\x00" + b"\x00\x00\x00\x00"
        )
        conn.sendall(sa._pack_ssh_packet(server_kexinit))
        sa._read_ssh_packet(conn)  # client KEXDH_INIT
        blob = sa._ssh_string(b"ssh-dss") + sa._ssh_string(b"\x11" * 128)
        reply = (
            b"\x1f" + sa._ssh_string(blob)
            + sa._mpint(5) + sa._ssh_string(b"sig")
        )
        conn.sendall(sa._pack_ssh_packet(reply))
        time.sleep(0.05)


t = threading.Thread(target=_fake_ssh_server, daemon=True)
t.start()
report = sa.probe_protocol("127.0.0.1", srv_port, timeout=3.0)
srv.close()

assert report.error == "", report.error
assert report.banner == "SSH-2.0-OpenSSH_7.4p1 Debian-10+deb9u7", report.banner
assert report.protocol_version == "2.0", report.protocol_version
assert report.software.startswith("OpenSSH_7.4p1"), report.software
assert "diffie-hellman-group1-sha1" in report.kex
assert "3des-cbc" in report.ciphers_c2s
assert "hmac-md5" in report.macs_c2s
assert report.host_key_type == "ssh-dss", report.host_key_type
assert report.host_key_fingerprint.startswith("SHA256:"), report.host_key_fingerprint
cats = {(f["category"], f["item"], f["severity"]) for f in report.findings}
assert ("kex", "diffie-hellman-group1-sha1", "high") in cats, cats
assert ("cipher", "3des-cbc", "medium") in cats, cats
assert ("mac", "hmac-md5", "high") in cats, cats
assert ("host_key", "ssh-dss", "high") in cats, cats
assert ("host_key", "ssh-rsa", "medium") in cats, cats
assert report.risk == "high", report.risk
summary = sa.format_protocol_report(report)
assert "SSH banner:" in summary and "Risk: HIGH" in summary

# probe against a closed port reports a fatal connection error
closed = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
closed.bind(("127.0.0.1", 0))
closed_port = closed.getsockname()[1]
closed.close()
bad = sa.probe_protocol("127.0.0.1", closed_port, timeout=1.0)
assert bad.error, "expected a connection error"
assert bad.error_fatal is True, bad.error
assert bad.risk == "unknown", bad.risk

# protocol_scan integrated into run(): fatal probe error aborts before attempts
aud_probe = sa.SSHAuditor(sa.AuditConfig(
    target="127.0.0.1", port=closed_port, authorized=True,
    protocol_scan=True, threads=1, delay=0.0, timeout=0.5,
))
res_probe = aud_probe.run(["root"], ["toor"])
pp = aud_probe.get_progress()
assert res_probe == []
assert pp.finished and pp.completed == 0
assert "unreachable" in pp.message.lower(), pp.message
assert aud_probe.get_protocol_report() is not None

print("ALL SELFTESTS PASSED")
print("EXTENDED SELFTESTS PASSED")
