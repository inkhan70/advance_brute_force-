#!/usr/bin/env python3
"""
SSH Security Auditor (Educational / Authorized Testing Only)
=============================================================

Checks for weak SSH credentials AND weak protocol configuration on systems you
OWN or are EXPLICITLY AUTHORIZED to test, using a controlled, rate-limited
login attempt loop.

This module is both:
  * a command-line tool (``python ssh_audit.py ...``), and
  * the reusable engine imported by the Android/Kivy GUI (``main.py``).

Design goals
------------
* Authorized-testing-only: a hard permission gate that must be passed
  explicitly (CLI flag ``--authorized`` / GUI checkbox) before any
  network traffic is generated.
* Protocol audit first: before any login attempt, the engine performs a
  read-only SSH handshake probe (banner, KEXINIT algorithm lists, host key
  fingerprint) and flags weak crypto (SSHv1, SHA-1 KEX, ssh-dss/ssh-rsa,
  CBC/RC4 ciphers, MD5/SHA-1 MACs). This needs no credentials and no paramiko.
* Controlled concurrency: a bounded worker pool with a shared token-bucket
  rate limiter so the total attempt rate stays under a configurable cap.
* Memory-safe iteration: credential pairs are streamed lazily instead of
  materializing millions of tuples in RAM (critical on Android).
* Live progress: a thread-safe ``Progress`` snapshot object plus an optional
  callback, so a GUI can poll it without touching internal state.
* Robust error handling: authentication failures, timeouts, refused
  connections, unreachable networks, and DNS errors are classified separately;
  repeated *consecutive* connection-level failures abort the run early instead
  of hammering a dead host.
* Resumable: every completed (user, pass) pair is recorded in a state file as
  a salted-free SHA-256 key (never the plaintext password), so an interrupted
  run can continue where it stopped.
* Exportable: results, protocol report and full attempt log can be written to
  JSON and CSV.

LEGAL NOTICE
------------
Running credential-guessing against systems without written permission is
illegal in most jurisdictions (e.g. Computer Fraud and Abuse Act, UK Computer
Misuse Act). The authors accept no liability for misuse. Use only on lab
machines, CTF targets, or hosts you administer.
"""

from __future__ import annotations

import argparse
import base64
import csv
import errno
import hashlib
import json
import logging
import os
import secrets
import socket
import struct
import sys
import threading
import time
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------- #
# paramiko import - bullet-proof on Android
# --------------------------------------------------------------------------- #
# paramiko pulls in NATIVE dependencies (cryptography, bcrypt, pynacl). On a
# desktop a failed native import raises ImportError, but on Android the same
# failure can surface as OSError / ValueError / a CFFI error -- and if that
# escapes at import time it takes the whole app down before Kivy draws a
# single frame (the classic "crashes immediately on launch" symptom).
# So we catch *everything*, remember the reason, and report it from inside
# the UI instead of dying silently at startup.
PARAMIKO_IMPORT_ERROR: Optional[str] = None
try:
    import paramiko
    # Silence paramiko's internal transport logger so background socket
    # errors never attempt to write to a missing console stream on Android.
    _p_logger = logging.getLogger("paramiko")
    _p_logger.setLevel(logging.CRITICAL)
    if not _p_logger.handlers:
        _p_logger.addHandler(logging.NullHandler())
except Exception as _exc:  # noqa: BLE001 - never let a native import kill the app
    paramiko = None  # type: ignore
    PARAMIKO_IMPORT_ERROR = f"{type(_exc).__name__}: {_exc}"


# --------------------------------------------------------------------------- #
# Constants / classification
# --------------------------------------------------------------------------- #

VERSION = "3.0.0"

# Outcome codes for a single attempt.
OUT_SUCCESS = "success"
OUT_AUTH_FAIL = "auth_fail"
OUT_TIMEOUT = "timeout"
OUT_REFUSED = "refused"
OUT_DNS = "dns_error"
OUT_UNREACHABLE = "unreachable"
OUT_ERROR = "error"
OUT_SKIPPED = "skipped"

# Connection-level failures that suggest the host is unreachable / blocking us.
_FATAL_OUTCOMES = {OUT_REFUSED, OUT_DNS, OUT_UNREACHABLE}


# --------------------------------------------------------------------------- #
# Data structures
# --------------------------------------------------------------------------- #

@dataclass
class Attempt:
    """One (username, password) attempt and its outcome."""
    username: str
    password: str
    outcome: str
    detail: str = ""
    duration: float = 0.0
    timestamp: str = ""

    def to_row(self) -> Dict[str, str]:
        return {
            "timestamp": self.timestamp,
            "username": self.username,
            "password": self.password,
            "outcome": self.outcome,
            "detail": self.detail,
            "duration_s": f"{self.duration:.3f}",
        }


@dataclass
class Progress:
    """Thread-safe snapshot of run progress, safe to read from a GUI thread."""
    total: int = 0
    completed: int = 0
    successes: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0
    running: bool = False
    stopped: bool = False
    finished: bool = False
    started_at: float = 0.0
    elapsed: float = 0.0
    rate: float = 0.0          # attempts per second (rolling)
    eta: float = -1.0          # seconds remaining, -1 if unknown
    current: str = ""          # last attempted "user:pass" (password masked)
    message: str = ""

    @property
    def percent(self) -> float:
        if self.total <= 0:
            return 0.0
        return min(100.0, 100.0 * self.completed / self.total)


@dataclass
class ProtocolReport:
    """Result of the read-only SSH protocol probe."""
    target: str = ""
    port: int = 22
    banner: str = ""
    protocol_version: str = ""
    software: str = ""
    ssh1: bool = False
    host_key_type: str = ""
    host_key_fingerprint: str = ""
    kex: List[str] = field(default_factory=list)
    host_keys: List[str] = field(default_factory=list)
    ciphers_c2s: List[str] = field(default_factory=list)
    ciphers_s2c: List[str] = field(default_factory=list)
    macs_c2s: List[str] = field(default_factory=list)
    macs_s2c: List[str] = field(default_factory=list)
    compressions_c2s: List[str] = field(default_factory=list)
    compressions_s2c: List[str] = field(default_factory=list)
    findings: List[Dict[str, str]] = field(default_factory=list)
    risk: str = "unknown"      # high / medium / low / none / unknown
    error: str = ""
    error_fatal: bool = False  # True when the host cannot be reached at all
    duration: float = 0.0

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass
class AuditConfig:
    """All tunables for a run. Kept serialisable for state files."""
    target: str
    port: int = 22
    timeout: float = 5.0
    threads: int = 4
    delay: float = 0.5            # per-attempt delay inside each worker
    max_rate: float = 0.0         # global attempts/sec cap (0 = unlimited)
    max_errors: int = 25          # abort after this many consecutive connection errors
    stop_on_success: bool = False  # stop the whole run at first valid credential
    protocol_scan: bool = True    # run the read-only protocol probe before attempts
    authorized: bool = False
    log_file: Optional[str] = None
    state_file: Optional[str] = None
    resume: bool = False
    export_json: Optional[str] = None
    export_csv: Optional[str] = None

    def __post_init__(self) -> None:
        self.target = (self.target or "").strip()
        if not self.target:
            raise ValueError("Target host is required.")
        if any(ch.isspace() for ch in self.target):
            raise ValueError("Target host must not contain spaces.")
        if not (1 <= int(self.port) <= 65535):
            raise ValueError(f"Port must be between 1 and 65535 (got {self.port}).")
        self.port = int(self.port)
        self.threads = max(1, min(128, int(self.threads)))
        self.timeout = max(0.5, float(self.timeout))
        self.delay = max(0.0, float(self.delay))
        self.max_rate = max(0.0, float(self.max_rate))
        self.max_errors = max(1, int(self.max_errors))


# --------------------------------------------------------------------------- #
# Rate limiter
# --------------------------------------------------------------------------- #

class RateLimiter:
    """Simple thread-safe token bucket shared by all workers."""

    def __init__(self, rate_per_sec: float):
        self.rate = max(0.0, rate_per_sec)
        self._lock = threading.Lock()
        self._next_allowed = time.monotonic()

    def acquire(self, stop_event: Optional[threading.Event] = None) -> bool:
        """Reserve a slot and wait until allowed.

        Returns False if interrupted by ``stop_event``, True otherwise.
        """
        if self.rate <= 0:
            return not (stop_event is not None and stop_event.is_set())
        interval = 1.0 / self.rate
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next_allowed)
            self._next_allowed = slot + interval
        wait = slot - now
        if wait > 0:
            if stop_event is not None:
                if stop_event.wait(wait):
                    return False
            else:
                time.sleep(wait)
        return not (stop_event is not None and stop_event.is_set())


# --------------------------------------------------------------------------- #
# SSH protocol audit (banner + KEXINIT + host key, no paramiko required)
# --------------------------------------------------------------------------- #

# Client preferences used only for the probe handshake. A single modern KEX
# keeps the DH step simple (RFC 3526 group 14, SHA-256).
_PROBE_KEX = ["diffie-hellman-group14-sha256"]
_PROBE_HOSTKEYS = [
    "ssh-ed25519", "ecdsa-sha2-nistp256", "rsa-sha2-512",
    "rsa-sha2-256", "ssh-rsa",
]
_PROBE_CIPHERS = ["aes128-ctr"]
_PROBE_MACS = ["hmac-sha2-256"]
_PROBE_COMP = ["none"]

# RFC 3526 2048-bit MODP Group 14.
_GROUP14_P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD1"
    "29024E088A67CC74020BBEA63B139B22514A08798E3404DD"
    "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245"
    "E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE65381"
    "FFFFFFFFFFFFFFFF",
    16,
)

# Weak algorithm tables: name -> (severity, reason)
WEAK_KEX: Dict[str, Tuple[str, str]] = {
    "diffie-hellman-group1-sha1": ("high", "1024-bit DH key exchange with SHA-1"),
    "diffie-hellman-group14-sha1": ("high", "2048-bit DH key exchange with SHA-1"),
    "diffie-hellman-group-exchange-sha1": ("high", "DH group exchange with SHA-1"),
    "rsa1024-sha1": ("high", "1024-bit RSA key exchange with SHA-1"),
    "diffie-hellman-group15-sha1": ("medium", "SHA-1 key exchange"),
    "diffie-hellman-group16-sha1": ("medium", "SHA-1 key exchange"),
    "diffie-hellman-group17-sha1": ("medium", "SHA-1 key exchange"),
    "diffie-hellman-group18-sha1": ("medium", "SHA-1 key exchange"),
}

WEAK_HOST_KEYS: Dict[str, Tuple[str, str]] = {
    "ssh-dss": ("high", "DSA (ssh-dss) host key is weak and deprecated"),
    "ssh-dss-cert-v01@openssh.com": ("high", "DSA certificate host key is weak"),
    "ssh-rsa": ("medium", "SHA-1 RSA host key signature (ssh-rsa) is deprecated"),
    "ssh-rsa-cert-v01@openssh.com": ("medium", "SHA-1 RSA certificate host key"),
}

WEAK_CIPHERS: Dict[str, Tuple[str, str]] = {
    "3des-cbc": ("medium", "3DES-CBC is deprecated"),
    "des-cbc3-cbc": ("medium", "3DES-CBC is deprecated"),
    "des-cbc": ("high", "DES is broken"),
    "blowfish-cbc": ("medium", "Blowfish-CBC is weak/deprecated"),
    "cast128-cbc": ("medium", "CAST128-CBC is weak/deprecated"),
    "arcfour": ("high", "RC4 is broken"),
    "arcfour128": ("high", "RC4 is broken"),
    "arcfour256": ("high", "RC4 is broken"),
    "rijndael-cbc@lysator.liu.se": ("medium", "CBC mode is deprecated"),
    "aes128-cbc": ("medium", "CBC mode is deprecated (padding oracle risk)"),
    "aes192-cbc": ("medium", "CBC mode is deprecated (padding oracle risk)"),
    "aes256-cbc": ("medium", "CBC mode is deprecated (padding oracle risk)"),
    "none": ("high", "No encryption"),
}

WEAK_MACS: Dict[str, Tuple[str, str]] = {
    "hmac-md5": ("high", "HMAC-MD5 is broken"),
    "hmac-md5-96": ("high", "HMAC-MD5 is broken"),
    "hmac-md5-etm@openssh.com": ("high", "HMAC-MD5 is broken"),
    "hmac-md5-96-etm@openssh.com": ("high", "HMAC-MD5 is broken"),
    "hmac-sha1": ("medium", "HMAC-SHA1 is deprecated"),
    "hmac-sha1-96": ("medium", "HMAC-SHA1 is deprecated"),
    "hmac-sha1-etm@openssh.com": ("medium", "HMAC-SHA1 is deprecated"),
    "hmac-sha1-96-etm@openssh.com": ("medium", "HMAC-SHA1 is deprecated"),
    "umac-64@openssh.com": ("medium", "UMAC-64 offers only 64-bit tags"),
    "umac-64-etm@openssh.com": ("medium", "UMAC-64 offers only 64-bit tags"),
    "none": ("high", "No message authentication"),
}

_SEVERITY_ORDER = {"high": 3, "medium": 2, "low": 1}


def _ssh_string(data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + data


def _ssh_namelist(items: Sequence[str]) -> bytes:
    return _ssh_string(",".join(items).encode("ascii"))


def _mpint(n: int) -> bytes:
    if n == 0:
        return _ssh_string(b"")
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    if raw[0] & 0x80:
        raw = b"\x00" + raw
    return _ssh_string(raw)


def _pack_ssh_packet(payload: bytes) -> bytes:
    """Frame an SSH binary packet with an 8-byte block alignment."""
    pad_len = 8 - ((5 + len(payload)) % 8)
    if pad_len < 4:
        pad_len += 8
    padding = secrets.token_bytes(pad_len)
    pkt_len = 1 + len(payload) + pad_len
    return struct.pack(">IB", pkt_len, pad_len) + payload + padding


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    chunks: List[bytes] = []
    remaining = n
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            raise EOFError("connection closed by server")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _read_ssh_packet(sock: socket.socket, max_len: int = 35000) -> bytes:
    (pkt_len,) = struct.unpack(">I", _recv_exact(sock, 4))
    if pkt_len <= 0 or pkt_len > max_len:
        raise ValueError(f"invalid SSH packet length {pkt_len}")
    body = _recv_exact(sock, pkt_len)
    pad_len = body[0]
    if pad_len < 4 or pad_len > pkt_len - 1:
        raise ValueError("invalid SSH padding length")
    return body[1:pkt_len - pad_len]


def _read_ssh_ident(sock: socket.socket) -> str:
    """Read the server identification string (skipping pre-banner lines)."""
    total = 0
    for _ in range(20):
        line = bytearray()
        while True:
            ch = sock.recv(1)
            if not ch:
                raise EOFError("connection closed before SSH banner")
            total += 1
            if total > 8192:
                raise ValueError("SSH banner too long")
            if ch == b"\n":
                break
            line += ch
            if len(line) > 512:
                raise ValueError("SSH banner line too long")
        text = line.decode("ascii", "replace").strip("\r")
        if text.startswith("SSH-"):
            return text
    raise ValueError("no SSH identification string received")


def _parse_namelist(buf: bytes, off: int) -> Tuple[List[str], int]:
    if off + 4 > len(buf):
        raise ValueError("truncated name-list length")
    (n,) = struct.unpack_from(">I", buf, off)
    off += 4
    if n > len(buf) - off:
        raise ValueError("truncated name-list")
    raw = buf[off:off + n]
    names = [x for x in raw.decode("ascii", "replace").split(",") if x]
    return names, off + n


def _parse_kexinit(report: ProtocolReport, payload: bytes) -> None:
    if len(payload) < 17 or payload[0] != 20:
        raise ValueError("not an SSH_MSG_KEXINIT packet")
    off = 17  # msg type + 16-byte cookie
    lists: List[List[str]] = []
    for _ in range(10):
        names, off = _parse_namelist(payload, off)
        lists.append(names)
    report.kex = lists[0]
    report.host_keys = lists[1]
    report.ciphers_c2s = lists[2]
    report.ciphers_s2c = lists[3]
    report.macs_c2s = lists[4]
    report.macs_s2c = lists[5]
    report.compressions_c2s = lists[6]
    report.compressions_s2c = lists[7]


def _fetch_host_key(sock: socket.socket, report: ProtocolReport) -> None:
    """Complete a group14-sha256 DH exchange far enough to get the host key."""
    x = secrets.randbelow(_GROUP14_P - 3) + 2
    e = pow(2, x, _GROUP14_P)
    sock.sendall(_pack_ssh_packet(b"\x1e" + _mpint(e)))  # SSH_MSG_KEXDH_INIT
    reply: Optional[bytes] = None
    for _ in range(5):
        pkt = _read_ssh_packet(sock)
        if not pkt:
            continue
        if pkt[0] == 31:            # SSH_MSG_KEXDH_REPLY
            reply = pkt
            break
        if pkt[0] in (2, 4):        # IGNORE / DEBUG
            continue
        return
    if reply is None or len(reply) < 5:
        return
    (klen,) = struct.unpack_from(">I", reply, 1)
    if 5 + klen > len(reply):
        return
    blob = reply[5:5 + klen]
    if len(blob) < 4:
        return
    (tlen,) = struct.unpack_from(">I", blob, 0)
    if 4 + tlen > len(blob):
        return
    report.host_key_type = blob[4:4 + tlen].decode("ascii", "replace")
    digest = hashlib.sha256(blob).digest()
    report.host_key_fingerprint = (
        "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")
    )


def _classify_algorithms(report: ProtocolReport) -> None:
    findings: List[Dict[str, str]] = []

    def add(sev: str, cat: str, item: str, msg: str) -> None:
        findings.append({
            "severity": sev,
            "category": cat,
            "item": item,
            "message": msg,
        })

    if report.ssh1:
        add("high", "protocol", f"SSH-{report.protocol_version}",
            "Server accepts legacy SSH protocol 1")

    for item in report.kex:
        if item in WEAK_KEX:
            sev, msg = WEAK_KEX[item]
            add(sev, "kex", item, msg)
    for item in report.host_keys:
        if item in WEAK_HOST_KEYS:
            sev, msg = WEAK_HOST_KEYS[item]
            add(sev, "host_key", item, msg)
    for item in sorted(set(report.ciphers_c2s) | set(report.ciphers_s2c)):
        if item in WEAK_CIPHERS:
            sev, msg = WEAK_CIPHERS[item]
            add(sev, "cipher", item, msg)
    for item in sorted(set(report.macs_c2s) | set(report.macs_s2c)):
        if item in WEAK_MACS:
            sev, msg = WEAK_MACS[item]
            add(sev, "mac", item, msg)

    report.findings = findings
    if findings:
        report.risk = max(
            (f["severity"] for f in findings),
            key=lambda s: _SEVERITY_ORDER.get(s, 0),
        )
    elif report.banner:
        report.risk = "none"
    else:
        report.risk = "unknown"


def probe_protocol(target: str, port: int = 22, timeout: float = 5.0,
                   fetch_host_key: bool = True) -> ProtocolReport:
    """Read-only SSH protocol probe. Never authenticates.

    Connects, reads the banner, exchanges KEXINIT and (when possible) does a
    group14-sha256 DH step to capture the host key type and SHA256
    fingerprint. All failures are returned in ``report.error``.
    """
    report = ProtocolReport(target=target, port=int(port))
    started = time.monotonic()
    sock: Optional[socket.socket] = None
    try:
        sock = socket.create_connection((target, int(port)), timeout=timeout)
        sock.settimeout(timeout)
        sock.sendall(f"SSH-2.0-SSHAudit_{VERSION}\r\n".encode("ascii"))
        banner = _read_ssh_ident(sock)
        report.banner = banner
        parts = banner.split("-", 2)
        if len(parts) > 1:
            report.protocol_version = parts[1]
        if len(parts) > 2:
            report.software = parts[2]
        report.ssh1 = report.protocol_version in ("1.3", "1.5", "1.99")

        kexinit = (
            b"\x14" + secrets.token_bytes(16)
            + _ssh_namelist(_PROBE_KEX)
            + _ssh_namelist(_PROBE_HOSTKEYS)
            + _ssh_namelist(_PROBE_CIPHERS) + _ssh_namelist(_PROBE_CIPHERS)
            + _ssh_namelist(_PROBE_MACS) + _ssh_namelist(_PROBE_MACS)
            + _ssh_namelist(_PROBE_COMP) + _ssh_namelist(_PROBE_COMP)
            + _ssh_namelist([]) + _ssh_namelist([])
            + b"\x00" + struct.pack(">I", 0)
        )
        sock.sendall(_pack_ssh_packet(kexinit))

        server_kexinit: Optional[bytes] = None
        for _ in range(5):
            pkt = _read_ssh_packet(sock)
            if not pkt:
                continue
            if pkt[0] == 20:
                server_kexinit = pkt
                break
            if pkt[0] in (2, 4):        # IGNORE / DEBUG
                continue
            if pkt[0] == 1:             # DISCONNECT
                raise ValueError("server sent SSH_MSG_DISCONNECT")
            break

        if server_kexinit is not None:
            _parse_kexinit(report, server_kexinit)
            if (fetch_host_key
                    and "diffie-hellman-group14-sha256" in report.kex):
                try:
                    _fetch_host_key(sock, report)
                except Exception:  # noqa: BLE001 - fingerprint is best effort
                    pass
    except socket.gaierror as exc:
        report.error = f"dns error: {exc}"
        report.error_fatal = True
    except (socket.timeout, TimeoutError):
        report.error = "timeout"
        report.error_fatal = True
    except ConnectionRefusedError:
        report.error = "connection refused"
        report.error_fatal = True
    except OSError as exc:
        if exc.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN):
            report.error = f"network unreachable: {exc}"
            report.error_fatal = True
        elif exc.errno == errno.ECONNREFUSED:
            report.error = "connection refused"
            report.error_fatal = True
        elif exc.errno == errno.ETIMEDOUT:
            report.error = "timeout"
            report.error_fatal = True
        else:
            report.error = f"network error: {exc}"
    except (EOFError, ValueError, struct.error) as exc:
        report.error = f"protocol error: {exc}"
    except Exception as exc:  # noqa: BLE001 - last-resort classification
        report.error = f"unexpected: {exc}"
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:  # noqa: BLE001
                pass
    report.duration = time.monotonic() - started
    _classify_algorithms(report)
    return report


def format_protocol_report(report: ProtocolReport) -> str:
    """Human-readable, compact summary of a ProtocolReport."""
    lines: List[str] = []
    head = f"{report.target}:{report.port}"
    if report.banner:
        lines.append(f"SSH banner: {report.banner}")
    if report.software:
        lines.append(f"Software: {report.software}")
    if report.host_key_type:
        fp = report.host_key_fingerprint or "fingerprint unavailable"
        lines.append(f"Host key: {report.host_key_type} {fp}")
    if report.kex:
        lines.append("KEX: " + ", ".join(report.kex))
    if report.host_keys:
        lines.append("Host key algorithms: " + ", ".join(report.host_keys))
    if report.ciphers_c2s or report.ciphers_s2c:
        ciphers = sorted(set(report.ciphers_c2s) | set(report.ciphers_s2c))
        lines.append("Ciphers: " + ", ".join(ciphers))
    if report.macs_c2s or report.macs_s2c:
        macs = sorted(set(report.macs_c2s) | set(report.macs_s2c))
        lines.append("MACs: " + ", ".join(macs))
    if report.findings:
        lines.append(
            f"Risk: {report.risk.upper()} ({len(report.findings)} weak item(s))"
        )
        for f in report.findings:
            lines.append(
                f"  - [{f['severity'].upper()}] {f['category']}: "
                f"{f['item']} - {f['message']}"
            )
    elif report.banner:
        lines.append("Risk: none - no known weak algorithms offered")
    if report.error:
        lines.append(f"Error: {report.error}")
    if not lines:
        lines.append(f"{head}: no data")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Auditor
# --------------------------------------------------------------------------- #

class SSHAuditor:
    """Rate-limited, resumable SSH credential auditor.

    Typical use::

        cfg = AuditConfig(target="10.0.0.5", authorized=True)
        auditor = SSHAuditor(cfg)
        auditor.run(usernames, passwords)
        print(auditor.get_found())
    """

    def __init__(self, config: AuditConfig):
        if paramiko is None:
            detail = f" ({PARAMIKO_IMPORT_ERROR})" if PARAMIKO_IMPORT_ERROR else ""
            raise RuntimeError(
                "paramiko could not be imported" + detail + ". On Android this "
                "usually means the native cryptography/bcrypt/pynacl libraries "
                "were not built into the APK -- see BUILD_GUIDE.md."
            )
        self.cfg = config
        self.found: List[Tuple[str, str]] = []
        self.attempts: List[Attempt] = []
        self.protocol_report: Optional[ProtocolReport] = None

        self._lock = threading.Lock()
        self._iter_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._progress = Progress()
        self._limiter = RateLimiter(config.max_rate)
        self._logger, self._file_handler = self._build_logger(
            f"sshaudit.{id(self)}.{time.monotonic_ns()}", config.log_file
        )
        self._done_keys: set = set()          # SHA-256 hashes of completed pairs
        self._fatal_errors = 0
        self._abort_reason = ""
        self._on_progress: Optional[Callable[[Progress], None]] = None

    # -- logging ---------------------------------------------------------- #

    @staticmethod
    def _build_logger(
        name: str, log_file: Optional[str]
    ) -> Tuple[logging.Logger, Optional[logging.FileHandler]]:
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        if logger.handlers:
            return logger, None
        fmt = logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        # On Android there is no console: sys.stdout can be None, and a
        # StreamHandler(None) raises the moment anything is logged -> crash.
        # Only attach a stream handler when we actually have a stream.
        if sys.stdout is not None:
            try:
                sh = logging.StreamHandler(sys.stdout)
                sh.setFormatter(fmt)
                logger.addHandler(sh)
            except Exception:  # noqa: BLE001 - logging must never be fatal
                pass
        else:
            logger.addHandler(logging.NullHandler())

        fh: Optional[logging.FileHandler] = None
        if log_file:
            try:
                os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
                fh = logging.FileHandler(log_file, encoding="utf-8")
                fh.setFormatter(fmt)
                logger.addHandler(fh)
            except OSError as exc:  # pragma: no cover
                logger.warning("Could not open log file %s: %s", log_file, exc)
        return logger, fh

    def close(self) -> None:
        """Close any open file handlers associated with this auditor."""
        if self._file_handler is not None:
            try:
                self._logger.removeHandler(self._file_handler)
                self._file_handler.close()
            except Exception:  # noqa: BLE001
                pass
            self._file_handler = None

    # -- public API ------------------------------------------------------- #

    def set_progress_callback(self, cb: Optional[Callable[[Progress], None]]) -> None:
        self._on_progress = cb

    def get_found(self) -> List[Tuple[str, str]]:
        """Return a thread-safe copy of valid credentials found so far."""
        with self._lock:
            return list(self.found)

    def get_protocol_report(self) -> Optional[ProtocolReport]:
        """Return a copy of the protocol report, if a scan has run."""
        if self.protocol_report is None:
            return None
        return ProtocolReport(**asdict(self.protocol_report))

    def get_progress(self) -> Progress:
        """Return a copy of the current progress snapshot (thread-safe)."""
        with self._lock:
            p = Progress(**asdict(self._progress))
        if p.started_at:
            if p.finished and p.elapsed > 0:
                pass
            else:
                p.elapsed = time.monotonic() - p.started_at
            if p.elapsed > 0:
                p.rate = p.completed / p.elapsed
                remaining = p.total - p.completed
                p.eta = remaining / p.rate if p.rate > 0 else -1.0
        return p

    def stop(self) -> None:
        """Request a graceful stop; workers finish their current attempt."""
        self._stop_event.set()
        with self._lock:
            self._progress.stopped = True
            self._progress.message = "Stopping..."

    @property
    def stopped(self) -> bool:
        return self._stop_event.is_set()

    # -- single attempt --------------------------------------------------- #

    def try_login(self, username: str, password: str) -> Tuple[str, str]:
        """Attempt one SSH login. Returns (outcome, detail)."""
        client = None
        try:
            client = paramiko.SSHClient()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            client.connect(
                hostname=self.cfg.target,
                port=self.cfg.port,
                username=username,
                password=password,
                timeout=self.cfg.timeout,
                auth_timeout=self.cfg.timeout,
                banner_timeout=self.cfg.timeout,
                allow_agent=False,
                look_for_keys=False,
            )
            return OUT_SUCCESS, "authenticated"
        except paramiko.AuthenticationException:
            return OUT_AUTH_FAIL, "authentication failed"
        except paramiko.BadHostKeyException:
            return OUT_ERROR, "host key mismatch"
        except (socket.timeout, TimeoutError):
            return OUT_TIMEOUT, "socket timeout"
        except socket.gaierror as exc:
            return OUT_DNS, f"dns error: {exc}"
        except ConnectionRefusedError:
            return OUT_REFUSED, "connection refused"
        except (ConnectionResetError, BrokenPipeError) as exc:
            return OUT_ERROR, f"connection reset: {exc}"
        except paramiko.SSHException as exc:
            msg = str(exc).lower()
            if "timed out" in msg:
                return OUT_TIMEOUT, "ssh timeout"
            return OUT_ERROR, f"ssh error: {exc}"
        except OSError as exc:
            if exc.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN):
                return OUT_UNREACHABLE, f"network unreachable: {exc}"
            if exc.errno == errno.ECONNREFUSED:
                return OUT_REFUSED, "connection refused"
            if exc.errno == errno.ETIMEDOUT:
                return OUT_TIMEOUT, "os timeout"
            return OUT_ERROR, f"os error: {exc}"
        except Exception as exc:  # noqa: BLE001 - last-resort classification
            return OUT_ERROR, f"unexpected: {exc}"
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:  # noqa: BLE001
                    pass

    # -- worker ----------------------------------------------------------- #

    @staticmethod
    def _attempt_key(username: str, password: str) -> str:
        raw = f"{username}\x00{password}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _worker(self, pair_iter: Iterator[Tuple[str, str]]) -> None:
        while not self._stop_event.is_set():
            with self._iter_lock:
                try:
                    username, password = next(pair_iter)
                except StopIteration:
                    return

            key = self._attempt_key(username, password)
            with self._lock:
                already = key in self._done_keys
                if already:
                    self._progress.skipped += 1
                    self._progress.completed += 1
            if already:
                continue

            # Global rate cap, then per-worker interruptible delay.
            if not self._limiter.acquire(self._stop_event):
                return
            if self.cfg.delay > 0 and self._stop_event.wait(self.cfg.delay):
                return

            if self._stop_event.is_set():
                return

            started = time.monotonic()
            outcome, detail = self.try_login(username, password)
            duration = time.monotonic() - started

            attempt = Attempt(
                username=username,
                password=password,
                outcome=outcome,
                detail=detail,
                duration=duration,
                timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )

            with self._lock:
                self.attempts.append(attempt)
                self._done_keys.add(key)
                self._progress.completed += 1
                self._progress.current = f"{username}:{'*' * min(len(password), 8)}"

                if outcome == OUT_SUCCESS:
                    self.found.append((username, password))
                    self._progress.successes += 1
                    self._fatal_errors = 0
                    self._logger.info("SUCCESS username=%s", username)
                elif outcome == OUT_AUTH_FAIL:
                    self._progress.failures += 1
                    self._fatal_errors = 0
                    self._logger.debug("auth fail %s", username)
                elif outcome == OUT_SKIPPED:
                    self._progress.skipped += 1
                    self._fatal_errors = 0
                else:
                    self._progress.errors += 1
                    self._logger.warning(
                        "error %s:%s -> %s (%s)",
                        username, "*" * len(password), outcome, detail,
                    )
                    if outcome in _FATAL_OUTCOMES:
                        self._fatal_errors += 1
                    else:
                        # "consecutive" means consecutive: any non-fatal result
                        # (timeout, reset, SSH error) breaks the fatal streak.
                        self._fatal_errors = 0

                abort = False
                if outcome == OUT_SUCCESS and self.cfg.stop_on_success:
                    self._abort_reason = "stop_on_success"
                    abort = True
                elif self._fatal_errors >= self.cfg.max_errors:
                    self._abort_reason = (
                        f"aborted after {self._fatal_errors} consecutive "
                        "connection errors"
                    )
                    abort = True

            if abort:
                self._stop_event.set()
                with self._lock:
                    self._progress.stopped = True
                    self._progress.message = self._abort_reason
                self._logger.warning("Run stopping: %s", self._abort_reason)

            if self._on_progress is not None:
                try:
                    self._on_progress(self.get_progress())
                except Exception:  # noqa: BLE001 - never let a callback kill a worker
                    pass

    # -- state / resume --------------------------------------------------- #

    def _load_state(self) -> None:
        if not (self.cfg.resume and self.cfg.state_file):
            return
        if not os.path.exists(self.cfg.state_file):
            return
        try:
            with open(self.cfg.state_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            # Current format: hashed attempt keys only (no plaintext secrets).
            for key in data.get("attempt_keys", []):
                if isinstance(key, str) and key:
                    self._done_keys.add(key)
            # Legacy format (v2.x) stored plaintext attempts; accept it once
            # and convert to hashes in memory so old state files still resume.
            for row in data.get("attempts", []):
                username = row.get("username")
                password = row.get("password")
                if isinstance(username, str) and isinstance(password, str):
                    self._done_keys.add(self._attempt_key(username, password))
            self._logger.info("Resumed: %d prior attempts loaded", len(self._done_keys))
        except (OSError, ValueError, KeyError) as exc:
            self._logger.warning("Could not load state file: %s", exc)

    def _save_state(self) -> None:
        if not self.cfg.state_file:
            return
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.cfg.state_file)), exist_ok=True)
            with self._lock:
                keys_copy = sorted(self._done_keys)
            payload = {
                "version": VERSION,
                "config": asdict(self.cfg),
                "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "attempt_keys": keys_copy,
            }
            tmp = self.cfg.state_file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            os.replace(tmp, self.cfg.state_file)
        except OSError as exc:  # pragma: no cover
            self._logger.warning("Could not save state: %s", exc)

    # -- export ----------------------------------------------------------- #

    def export(self, json_path: Optional[str] = None,
               csv_path: Optional[str] = None) -> None:
        """Write results + attempt log to JSON and/or CSV (thread-safe)."""
        json_path = json_path or self.cfg.export_json
        csv_path = csv_path or self.cfg.export_csv

        with self._lock:
            progress_copy = Progress(**asdict(self._progress))
            found_copy = list(self.found)
            attempts_copy = list(self.attempts)
        protocol_copy = self.get_protocol_report()

        if json_path:
            os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
            payload = {
                "version": VERSION,
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "target": self.cfg.target,
                "port": self.cfg.port,
                "summary": {
                    "total": progress_copy.total,
                    "completed": progress_copy.completed,
                    "successes": progress_copy.successes,
                    "failures": progress_copy.failures,
                    "errors": progress_copy.errors,
                    "skipped": progress_copy.skipped,
                },
                "protocol": protocol_copy.to_dict() if protocol_copy else None,
                "found": [{"username": u, "password": p} for u, p in found_copy],
                "attempts": [a.to_row() for a in attempts_copy],
            }
            with open(json_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
            self._logger.info("Exported JSON -> %s", json_path)

        if csv_path:
            os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
            with open(csv_path, "w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(
                    fh,
                    fieldnames=["timestamp", "username", "password",
                                "outcome", "detail", "duration_s"],
                )
                writer.writeheader()
                for a in attempts_copy:
                    writer.writerow(a.to_row())
            self._logger.info("Exported CSV -> %s", csv_path)

    # -- run helpers ------------------------------------------------------ #

    def _finalize(self, started_at: float) -> List[Tuple[str, str]]:
        with self._lock:
            self._progress.running = False
            self._progress.finished = True
            self._progress.elapsed = max(0.0, time.monotonic() - started_at)
            if self._progress.stopped:
                self._progress.message = self._abort_reason or "Stopped"
            elif self._progress.message in (
                "", "Running", "Scanning SSH protocol..."
            ):
                self._progress.message = "Complete"
        self._save_state()
        if self.cfg.export_json or self.cfg.export_csv:
            try:
                self.export()
            except OSError as exc:
                self._logger.warning("Export failed: %s", exc)
        self._logger.info("Audit finished. %d valid credential(s) found.",
                          len(self.found))
        self.close()
        return self.get_found()

    # -- main run --------------------------------------------------------- #

    def run(self, usernames: Sequence[str], passwords: Sequence[str]) -> List[Tuple[str, str]]:
        """Run the audit. Returns the list of valid (username, password) pairs."""
        if not self.cfg.authorized:
            raise PermissionError(
                "Authorized-testing gate not passed. Set config.authorized=True "
                "only if you have explicit permission to test this host."
            )

        usernames = [u for u in usernames if u]
        passwords = [p for p in passwords if p]
        if not usernames or not passwords:
            raise ValueError("Both a username list and a password list are required.")

        self._stop_event.clear()
        self._fatal_errors = 0
        self._abort_reason = ""
        with self._lock:
            self.found = []
            self.attempts = []
        if not self.cfg.resume:
            self._done_keys.clear()
        self._load_state()
        self.protocol_report = None

        total = len(usernames) * len(passwords)
        pair_iter = ((u, p) for u in usernames for p in passwords)
        started_at = time.monotonic()

        with self._lock:
            self._progress = Progress(
                total=total,
                running=True,
                started_at=started_at,
                message="Scanning SSH protocol..."
                if self.cfg.protocol_scan else "Running",
            )

        self._logger.info("=" * 60)
        self._logger.info("SSH Security Auditor v%s", VERSION)
        self._logger.info("Target      : %s:%s", self.cfg.target, self.cfg.port)
        self._logger.info("Combinations: %s", f"{total:,}")
        self._logger.info("Threads     : %s | Delay: %ss | Max rate: %s/s",
                          self.cfg.threads, self.cfg.delay,
                          self.cfg.max_rate or "unlimited")
        self._logger.info("=" * 60)

        # Read-only protocol audit first: no credentials are sent.
        if self.cfg.protocol_scan:
            report = probe_protocol(
                self.cfg.target, self.cfg.port, timeout=self.cfg.timeout
            )
            self.protocol_report = report
            for line in format_protocol_report(report).splitlines():
                self._logger.info("PROTOCOL | %s", line)
            if report.error_fatal:
                self._abort_reason = f"Target unreachable: {report.error}"
                with self._lock:
                    self._progress.message = self._abort_reason
                    self._progress.running = False
                self._logger.warning("%s", self._abort_reason)
                return self._finalize(started_at)
            with self._lock:
                self._progress.message = "Running"

        n_threads = max(1, min(self.cfg.threads, total))
        threads = [
            threading.Thread(target=self._worker, args=(pair_iter,), daemon=True)
            for _ in range(n_threads)
        ]
        for t in threads:
            t.start()

        try:
            for t in threads:
                while t.is_alive():
                    t.join(timeout=0.25)
        except KeyboardInterrupt:
            self._logger.warning("Interrupted by user; stopping workers...")
            self.stop()
            for t in threads:
                t.join(timeout=2.0)

        return self._finalize(started_at)


# --------------------------------------------------------------------------- #
# Wordlist helpers
# --------------------------------------------------------------------------- #

def load_wordlist(path: str) -> List[str]:
    """Load a newline-delimited wordlist, ignoring blanks and # comments."""
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return [
                line.strip()
                for line in fh
                if line.strip() and not line.lstrip().startswith("#")
            ]
    except FileNotFoundError:
        raise FileNotFoundError(f"Wordlist not found: {path}")


def parse_inline_list(value: Optional[str]) -> List[str]:
    """Parse a comma-separated inline list (used by the GUI text fields)."""
    if not value:
        return []
    return [item.strip() for item in value.replace("\n", ",").split(",") if item.strip()]


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ssh_audit.py",
        description="SSH Security Auditor (Authorized Testing Only)",
        epilog="Use only against systems you own or have written permission to test.",
    )
    p.add_argument("target", help="Target IP or hostname")
    p.add_argument("--port", type=int, default=22, help="SSH port (default: 22)")
    p.add_argument("-u", "--user", help="Single username to test")
    p.add_argument("-U", "--userlist", help="File with usernames (one per line)")
    p.add_argument("-p", "--password", help="Single password to test")
    p.add_argument("-P", "--passlist", help="File with passwords (one per line)")
    p.add_argument("-t", "--threads", type=int, default=4, help="Worker threads (default: 4)")
    p.add_argument("--delay", type=float, default=0.5,
                   help="Per-attempt delay in seconds (default: 0.5)")
    p.add_argument("--max-rate", type=float, default=0.0,
                   help="Global attempts/sec cap, 0 = unlimited (default: 0)")
    p.add_argument("--timeout", type=float, default=5.0, help="Connection timeout (default: 5)")
    p.add_argument("--max-errors", type=int, default=25,
                   help="Abort after N consecutive connection-level errors (default: 25)")
    p.add_argument("--stop-on-success", action="store_true",
                   help="Stop the whole run at the first valid credential")
    p.add_argument("--skip-protocol", action="store_true",
                   help="Skip the read-only SSH protocol probe before the run")
    p.add_argument("--protocol-only", action="store_true",
                   help="Run only the read-only SSH protocol probe and exit")
    p.add_argument("--log-file", help="Write a timestamped log to this file")
    p.add_argument("--state-file", help="State file for resumable runs")
    p.add_argument("--resume", action="store_true",
                   help="Resume from --state-file, skipping completed pairs")
    p.add_argument("--export-json", help="Export results + attempts to JSON")
    p.add_argument("--export-csv", help="Export attempt log to CSV")
    p.add_argument("--authorized", action="store_true",
                   help="Confirm you have permission to test this system (required)")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if not args.authorized:
        print("[-] You must pass --authorized to confirm you have permission. Exiting.")
        return 2

    if args.protocol_only:
        report = probe_protocol(args.target, args.port, timeout=args.timeout)
        print(format_protocol_report(report))
        return 0 if not report.error else 1

    usernames: List[str] = []
    if args.user:
        usernames.append(args.user)
    if args.userlist:
        try:
            usernames.extend(load_wordlist(args.userlist))
        except FileNotFoundError as exc:
            print(f"[-] {exc}")
            return 1

    passwords: List[str] = []
    if args.password:
        passwords.append(args.password)
    if args.passlist:
        try:
            passwords.extend(load_wordlist(args.passlist))
        except FileNotFoundError as exc:
            print(f"[-] {exc}")
            return 1

    if not usernames:
        print("[-] No usernames provided.")
        return 1
    if not passwords:
        print("[-] No passwords provided.")
        return 1

    try:
        cfg = AuditConfig(
            target=args.target,
            port=args.port,
            timeout=args.timeout,
            threads=args.threads,
            delay=args.delay,
            max_rate=args.max_rate,
            max_errors=args.max_errors,
            stop_on_success=args.stop_on_success,
            protocol_scan=not args.skip_protocol,
            authorized=True,
            log_file=args.log_file,
            state_file=args.state_file,
            resume=args.resume,
            export_json=args.export_json,
            export_csv=args.export_csv,
        )
        auditor = SSHAuditor(cfg)
        results = auditor.run(usernames, passwords)
    except (PermissionError, ValueError, RuntimeError) as exc:
        print(f"[-] {exc}")
        return 1

    print("\n[*] Audit complete.")
    report = auditor.protocol_report
    if report is not None:
        print("[*] Protocol: " + (report.risk or "unknown").upper()
              + (f" ({len(report.findings)} weak item(s))" if report.findings else ""))
        if report.error:
            print(f"    Protocol scan: {report.error}")
    if results:
        print(f"[+] Found {len(results)} valid credential(s):")
        for u, p in results:
            print(f"    {u}:{p}")
    else:
        print("[*] No weak credentials found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
