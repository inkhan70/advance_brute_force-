#!/usr/bin/env python3
"""
SSH Security Auditor - Android GUI (Kivy)
=========================================

A touch-friendly front-end for ``ssh_audit.SSHAuditor``.

Screens
-------
1. Setup   - target/port, username & password lists, threads/delay/timeout,
             stop-on-first-match toggle, the mandatory authorization checkbox,
             inline status feedback, and Start.
2. Running - live progress bar, counters, elapsed/ETA, current attempt, found
             credentials, Stop, and Export.

The audit runs in a background thread; the UI polls a thread-safe progress
snapshot via Kivy's Clock, so the interface never blocks.

Build for Android with Buildozer (see BUILD_GUIDE.md).
"""

from __future__ import annotations

import os
import threading
import traceback
from datetime import datetime

# --------------------------------------------------------------------------- #
# Import safety
# --------------------------------------------------------------------------- #
# Wrap imports and app startup so that any unexpected import or startup error
# is logged and, when possible, displayed in a readable fallback screen instead
# of silently killing the Android process on the splash screen.
STARTUP_ERROR: str = ""

try:
    from ssh_audit import (
        AuditConfig,
        SSHAuditor,
        load_wordlist,
        parse_inline_list,
        probe_protocol,
        format_protocol_report,
        ProtocolReport,
        VERSION,
        PARAMIKO_IMPORT_ERROR,
    )
except Exception:  # noqa: BLE001
    STARTUP_ERROR = traceback.format_exc()
    VERSION = "3.0.0"
    PARAMIKO_IMPORT_ERROR = STARTUP_ERROR

    def probe_protocol(*_a, **_k):
        raise RuntimeError("Engine unavailable")

    def format_protocol_report(report):
        return str(report)

    class ProtocolReport:  # type: ignore
        pass

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
# CheckBox and ProgressBar are used in the KV below; Kivy only registers a
# widget class in the KV Factory once its module is imported. Without these
# imports the Setup/Run screens fail to build ("Unknown class <CheckBox>").
from kivy.uix.checkbox import CheckBox
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen, SlideTransition
from kivy.uix.scrollview import ScrollView
from kivy.utils import platform

# --------------------------------------------------------------------------- #
# Theme
# --------------------------------------------------------------------------- #

BG = (0.07, 0.09, 0.13, 1)
CARD = (0.12, 0.15, 0.21, 1)
ACCENT = (0.20, 0.78, 0.65, 1)
DANGER = (0.90, 0.32, 0.36, 1)
TEXT = (0.92, 0.94, 0.97, 1)
MUTED = (0.60, 0.66, 0.75, 1)

KV = """
#:import dp kivy.metrics.dp

<Label>:
    color: 0.92, 0.94, 0.97, 1

<Card@BoxLayout>:
    orientation: "vertical"
    padding: dp(14)
    spacing: dp(8)
    size_hint_y: None
    height: self.minimum_height
    canvas.before:
        Color:
            rgba: 0.12, 0.15, 0.21, 1
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]

<FieldLabel@Label>:
    size_hint_y: None
    height: dp(20)
    font_size: dp(13)
    color: 0.60, 0.66, 0.75, 1
    halign: "left"
    text_size: self.size

<Input@TextInput>:
    size_hint_y: None
    height: dp(44)
    multiline: False
    font_size: dp(15)
    padding: [dp(10), dp(12)]
    background_color: 0.08, 0.10, 0.15, 1
    foreground_color: 0.92, 0.94, 0.97, 1
    cursor_color: 0.20, 0.78, 0.65, 1
    hint_text_color: 0.45, 0.50, 0.58, 1

<Area@TextInput>:
    size_hint_y: None
    height: dp(96)
    multiline: True
    font_size: dp(14)
    padding: [dp(10), dp(10)]
    background_color: 0.08, 0.10, 0.15, 1
    foreground_color: 0.92, 0.94, 0.97, 1
    cursor_color: 0.20, 0.78, 0.65, 1
    hint_text_color: 0.45, 0.50, 0.58, 1

<PrimaryButton@Button>:
    size_hint_y: None
    height: dp(50)
    font_size: dp(16)
    bold: True
    background_normal: ""
    background_color: 0.20, 0.78, 0.65, 1
    color: 0.05, 0.07, 0.10, 1

<DangerButton@Button>:
    size_hint_y: None
    height: dp(50)
    font_size: dp(16)
    bold: True
    background_normal: ""
    background_color: 0.90, 0.32, 0.36, 1
    color: 1, 1, 1, 1

<GhostButton@Button>:
    size_hint_y: None
    height: dp(46)
    font_size: dp(14)
    background_normal: ""
    background_color: 0.18, 0.22, 0.30, 1
    color: 0.92, 0.94, 0.97, 1

<SetupScreen>:
    name: "setup"
    BoxLayout:
        orientation: "vertical"
        canvas.before:
            Color:
                rgba: 0.07, 0.09, 0.13, 1
            Rectangle:
                pos: self.pos
                size: self.size

        # Header
        BoxLayout:
            size_hint_y: None
            height: dp(60)
            padding: [dp(16), dp(10)]
            Label:
                text: "SSH Security Auditor"
                font_size: dp(20)
                bold: True
                halign: "left"
                text_size: self.size
                valign: "middle"
            Label:
                text: "v" + app.version
                font_size: dp(12)
                color: 0.60, 0.66, 0.75, 1
                size_hint_x: None
                width: dp(60)
                halign: "right"
                text_size: self.size
                valign: "middle"

        ScrollView:
            do_scroll_x: False
            BoxLayout:
                orientation: "vertical"
                padding: [dp(14), dp(4), dp(14), dp(14)]
                spacing: dp(12)
                size_hint_y: None
                height: self.minimum_height

                # Warning banner
                Card:
                    padding: dp(12)
                    canvas.before:
                        Color:
                            rgba: 0.30, 0.12, 0.14, 1
                        RoundedRectangle:
                            pos: self.pos
                            size: self.size
                            radius: [dp(14)]
                    Label:
                        text: "AUTHORIZED TESTING ONLY\\nUse only on systems you own or have written permission to test."
                        font_size: dp(12)
                        color: 0.95, 0.70, 0.72, 1
                        halign: "left"
                        valign: "middle"
                        text_size: self.width, None
                        size_hint_y: None
                        height: max(self.texture_size[1], dp(40))

                # Engine health banner (hidden unless paramiko/startup failed)
                Card:
                    padding: [dp(12), dp(10)] if app.engine_error else [0, 0]
                    height: self.minimum_height if app.engine_error else 0
                    opacity: 1 if app.engine_error else 0
                    disabled: not bool(app.engine_error)
                    canvas.before:
                        Color:
                            rgba: 0.34, 0.20, 0.10, 1
                        RoundedRectangle:
                            pos: self.pos
                            size: self.size
                            radius: [dp(14)]
                    Label:
                        text: app.engine_error
                        font_size: dp(12)
                        color: 1, 0.82, 0.55, 1
                        halign: "left"
                        valign: "middle"
                        text_size: self.width, None
                        size_hint_y: None
                        height: self.texture_size[1] if app.engine_error else 0

                # Target
                Card:
                    FieldLabel:
                        text: "TARGET HOST"
                    Input:
                        id: target
                        hint_text: "192.168.1.10 or host.example.com"
                    FieldLabel:
                        text: "PORT"
                    Input:
                        id: port
                        text: "22"
                        input_filter: "int"
                        hint_text: "22"

                # Protocol audit (read-only, no credentials sent)
                Card:
                    FieldLabel:
                        text: "SSH PROTOCOL CHECK"
                    Label:
                        text: app.protocol_text if app.protocol_text else "Scan the banner, supported algorithms and weak crypto before the credential run."
                        font_size: dp(12)
                        color: 0.78, 0.84, 0.90, 1
                        halign: "left"
                        valign: "top"
                        text_size: self.width, None
                        size_hint_y: None
                        height: max(self.texture_size[1], dp(34))
                    GhostButton:
                        text: "Scan Protocol" if not app.protocol_busy else "Scanning..."
                        disabled: app.protocol_busy
                        on_release: app.scan_protocol()

                # Credentials
                Card:
                    FieldLabel:
                        text: "USERNAMES  (comma or newline separated)"
                    Area:
                        id: users
                        hint_text: "root, admin, ubuntu"
                    FieldLabel:
                        text: "PASSWORDS  (comma or newline separated)"
                    Area:
                        id: passwords
                        hint_text: "password, 123456, admin"
                    BoxLayout:
                        size_hint_y: None
                        height: dp(46)
                        spacing: dp(8)
                        GhostButton:
                            text: "Load wordlist file"
                            on_release: app.pick_wordlists()
                        GhostButton:
                            text: "Load sample lists"
                            on_release: app.load_sample_wordlists()

                # Settings
                Card:
                    FieldLabel:
                        text: "THREADS (1 - 64)"
                    Input:
                        id: threads
                        text: "4"
                        input_filter: "int"
                    FieldLabel:
                        text: "DELAY PER ATTEMPT (seconds)"
                    Input:
                        id: delay
                        text: "0.5"
                        input_filter: "float"
                    FieldLabel:
                        text: "CONNECTION TIMEOUT (seconds)"
                    Input:
                        id: timeout
                        text: "5"
                        input_filter: "float"
                    FieldLabel:
                        text: "MAX ATTEMPTS / SECOND (0 = unlimited)"
                    Input:
                        id: max_rate
                        text: "0"
                        input_filter: "float"
                    BoxLayout:
                        size_hint_y: None
                        height: dp(40)
                        spacing: dp(8)
                        CheckBox:
                            id: stop_on_success
                            size_hint_x: None
                            width: dp(40)
                            color: 0.20, 0.78, 0.65, 1
                        Label:
                            text: "Stop after first valid credential"
                            font_size: dp(13)
                            color: 0.80, 0.84, 0.90, 1
                            halign: "left"
                            valign: "middle"
                            text_size: self.size

                # Authorization gate
                BoxLayout:
                    size_hint_y: None
                    height: dp(56)
                    spacing: dp(8)
                    CheckBox:
                        id: authorized
                        size_hint_x: None
                        width: dp(44)
                        color: 0.20, 0.78, 0.65, 1
                    Label:
                        text: "I confirm I have explicit permission to test this host."
                        font_size: dp(13)
                        halign: "left"
                        valign: "middle"
                        text_size: self.size

                # Setup status / validation feedback
                Label:
                    text: app.status_text if app.status_text != "Ready" else ""
                    font_size: dp(13)
                    color: 0.95, 0.78, 0.45, 1
                    halign: "left"
                    valign: "middle"
                    text_size: self.width, None
                    size_hint_y: None
                    height: self.texture_size[1] if (app.status_text and app.status_text != "Ready") else 0

                PrimaryButton:
                    id: start_btn
                    text: "Start Audit"
                    disabled: (not authorized.active) or bool(app.engine_error)
                    on_release: app.start_audit()

                Widget:
                    size_hint_y: None
                    height: dp(10)

<RunScreen>:
    name: "run"
    BoxLayout:
        orientation: "vertical"
        canvas.before:
            Color:
                rgba: 0.07, 0.09, 0.13, 1
            Rectangle:
                pos: self.pos
                size: self.size

        BoxLayout:
            size_hint_y: None
            height: dp(56)
            padding: [dp(16), dp(8)]
            Label:
                text: app.run_title
                font_size: dp(17)
                bold: True
                halign: "left"
                text_size: self.size
                valign: "middle"

        # Progress card
        Card:
            padding: dp(16)
            spacing: dp(10)
            Label:
                text: app.status_text
                font_size: dp(14)
                color: 0.20, 0.78, 0.65, 1
                halign: "left"
                text_size: self.width, None
                size_hint_y: None
                height: max(self.texture_size[1], dp(22))
            ProgressBar:
                id: bar
                max: 100
                value: app.progress_pct
                size_hint_y: None
                height: dp(14)
            Label:
                text: app.counters_text
                font_size: dp(13)
                color: 0.60, 0.66, 0.75, 1
                halign: "left"
                text_size: self.width, None
                size_hint_y: None
                height: max(self.texture_size[1], dp(36))
            Label:
                text: app.current_text
                font_size: dp(12)
                color: 0.60, 0.66, 0.75, 1
                halign: "left"
                text_size: self.width, None
                size_hint_y: None
                height: max(self.texture_size[1], dp(20))
            Label:
                text: app.protocol_text
                font_size: dp(11)
                color: 0.60, 0.66, 0.75, 1
                halign: "left"
                valign: "top"
                text_size: self.width, None
                size_hint_y: None
                height: max(self.texture_size[1], dp(16)) if app.protocol_text else 0

        # Found credentials
        Card:
            size_hint_y: 1
            padding: dp(12)
            FieldLabel:
                text: "FOUND CREDENTIALS"
            ScrollView:
                do_scroll_x: False
                Label:
                    id: found_label
                    text: app.found_text
                    font_size: dp(14)
                    color: 0.20, 0.78, 0.65, 1
                    halign: "left"
                    valign: "top"
                    text_size: self.width, None
                    size_hint_y: None
                    height: max(self.texture_size[1], dp(40))

        # Actions
        BoxLayout:
            size_hint_y: None
            height: self.minimum_height
            orientation: "vertical"
            padding: [dp(14), dp(8)]
            spacing: dp(8)
            DangerButton:
                id: stop_btn
                text: "Stop"
                disabled: not app.is_running
                on_release: app.stop_audit()
            GhostButton:
                text: "Export Results (JSON + CSV)"
                on_release: app.export_results()
            GhostButton:
                text: "Back to Setup"
                on_release: app.go_setup()
"""


# --------------------------------------------------------------------------- #
# Screens
# --------------------------------------------------------------------------- #

class SetupScreen(Screen):
    pass


class RunScreen(Screen):
    pass


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #

class SSHAuditApp(App):
    version = StringProperty(VERSION)

    progress_pct = NumericProperty(0.0)
    status_text = StringProperty("Ready")
    counters_text = StringProperty("")
    current_text = StringProperty("")
    found_text = StringProperty("No credentials found yet.")
    run_title = StringProperty("Audit")
    is_running = BooleanProperty(False)
    engine_error = StringProperty("")
    protocol_text = StringProperty("")
    protocol_busy = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.auditor = None
        self._worker = None
        self._poll_event = None
        self._found = []
        self._last_export = None
        self._wordlist_users = []
        self._wordlist_passwords = []
        self._shown_protocol = ""

    # -- lifecycle -------------------------------------------------------- #

    def build(self):
        self.title = "SSH Security Auditor"
        try:
            Window.clearcolor = BG
        except Exception:  # noqa: BLE001
            pass

        if STARTUP_ERROR:
            self.engine_error = f"Startup error: {STARTUP_ERROR.splitlines()[-1]}"
        elif PARAMIKO_IMPORT_ERROR:
            self.engine_error = (
                "Engine unavailable: paramiko failed to load "
                f"({PARAMIKO_IMPORT_ERROR}). The APK was probably built "
                "without the cryptography/bcrypt/pynacl recipes - see "
                "BUILD_GUIDE.md."
            )

        Builder.load_string(KV)
        self.sm = ScreenManager(transition=SlideTransition())
        self.sm.add_widget(SetupScreen())
        self.sm.add_widget(RunScreen())
        return self.sm

    def on_stop(self):
        if self._poll_event is not None:
            self._poll_event.cancel()
            self._poll_event = None
        if self.auditor is not None and self.is_running:
            self.auditor.stop()

    # -- paths ------------------------------------------------------------ #

    def data_dir(self) -> str:
        base = self.user_data_dir
        os.makedirs(base, exist_ok=True)
        return base

    def bundled_wordlists_dir(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "wordlists")

    def storage_dirs(self):
        """Directories scanned for wordlists (app storage & bundled samples)."""
        dirs = [self.user_data_dir, self.bundled_wordlists_dir()]
        if platform == "android":
            try:
                from jnius import autoclass  # type: ignore

                PythonActivity = autoclass("org.kivy.android.PythonActivity")
                activity = PythonActivity.mActivity
                ext = activity.getExternalFilesDir(None)
                if ext is not None:
                    dirs.append(ext.getAbsolutePath())
            except Exception:  # noqa: BLE001 - optional convenience only
                pass
            dirs.append("/sdcard/wordlists")
        # Preserve order while deduplicating
        seen = set()
        unique = []
        for d in dirs:
            if d and d not in seen:
                seen.add(d)
                unique.append(d)
        return unique

    # -- wordlist picker -------------------------------------------------- #

    def load_sample_wordlists(self):
        """Load the bundled sample usernames.txt and passwords.txt if present."""
        wdir = self.bundled_wordlists_dir()
        u_path = os.path.join(wdir, "usernames.txt")
        p_path = os.path.join(wdir, "passwords.txt")
        loaded = []
        setup = self.sm.get_screen("setup")
        if os.path.exists(u_path):
            words = load_wordlist(u_path)
            setup.ids.users.text = "\n".join(words)
            self._wordlist_users = words
            loaded.append(f"{len(words)} users")
        if os.path.exists(p_path):
            words = load_wordlist(p_path)
            setup.ids.passwords.text = "\n".join(words)
            self._wordlist_passwords = words
            loaded.append(f"{len(words)} passwords")
        if loaded:
            self.status_text = "Loaded sample lists: " + ", ".join(loaded)
        else:
            self.status_text = "Sample wordlists not found in app package."

    # -- protocol scan ---------------------------------------------------- #

    def scan_protocol(self):
        """Run the read-only protocol probe in a background thread."""
        if self.protocol_busy:
            return
        setup = self.sm.get_screen("setup")
        ids = setup.ids
        target = ids.target.text.strip()
        if not target:
            self.status_text = "Enter a target host or IP first."
            return
        try:
            port = int(ids.port.text or "22")
        except ValueError:
            self.status_text = "Port must be a number."
            return
        if not (1 <= port <= 65535):
            self.status_text = "Port must be between 1 and 65535."
            return
        try:
            timeout = max(0.5, float(ids.timeout.text or "5"))
        except ValueError:
            timeout = 5.0

        self.protocol_busy = True
        self.protocol_text = "Scanning SSH protocol..."
        self.status_text = "Scanning SSH protocol..."

        def worker():
            try:
                report = probe_protocol(target, port, timeout=timeout)
            except Exception as exc:  # noqa: BLE001
                report = ProtocolReport(
                    target=target, port=port, error=str(exc)
                )
            Clock.schedule_once(lambda dt: self._on_protocol_result(report), 0)

        threading.Thread(target=worker, daemon=True).start()

    def _on_protocol_result(self, report):
        self.protocol_busy = False
        text = format_protocol_report(report)
        self._shown_protocol = text
        self.protocol_text = text
        if getattr(report, "error", ""):
            self.status_text = f"Protocol scan: {report.error}"
        else:
            self.status_text = "Protocol scan complete"

    def pick_wordlists(self):
        """Load a wordlist.

        Desktop: native file dialog.
        Android: scan app storage, bundled wordlists, and /sdcard/wordlists
        for .txt files and let the user choose which file and target field.
        """
        if platform == "android":
            self._pick_wordlists_android()
            return
        try:
            from tkinter import Tk, filedialog
        except Exception:
            self._pick_wordlists_android()
            return
        root = Tk()
        root.withdraw()
        path = filedialog.askopenfilename(
            title="Select a wordlist (usernames or passwords)"
        )
        root.destroy()
        if not path:
            return
        self._apply_wordlist(path)

    def _pick_wordlists_android(self):
        candidates = []
        for d in self.storage_dirs():
            try:
                for name in sorted(os.listdir(d)):
                    if name.lower().endswith(".txt"):
                        candidates.append(os.path.join(d, name))
            except OSError:
                continue
        if not candidates:
            self.status_text = (
                "No .txt wordlists found. Push one with: "
                "adb push words.txt /sdcard/Android/data/org.sshaudit.sshaudit/files/"
            )
            return
        if len(candidates) == 1:
            self._apply_wordlist(candidates[0])
            return
        self._show_wordlist_popup(candidates)

    def _show_wordlist_popup(self, candidates):
        """Show a touch-friendly popup to pick a wordlist file and target field."""
        root = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
        target_field = {"mode": "auto"}

        mode_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        btn_u = Button(text="Into Usernames", background_normal="", background_color=(0.18, 0.22, 0.30, 1))
        btn_p = Button(text="Into Passwords", background_normal="", background_color=(0.18, 0.22, 0.30, 1))

        def set_mode(mode):
            target_field["mode"] = mode
            btn_u.background_color = ACCENT if mode == "users" else (0.18, 0.22, 0.30, 1)
            btn_p.background_color = ACCENT if mode == "passwords" else (0.18, 0.22, 0.30, 1)

        btn_u.bind(on_release=lambda *_: set_mode("users"))
        btn_p.bind(on_release=lambda *_: set_mode("passwords"))
        mode_row.add_widget(btn_u)
        mode_row.add_widget(btn_p)
        root.add_widget(mode_row)

        scroll = ScrollView(do_scroll_x=False)
        items = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        items.bind(minimum_height=items.setter("height"))

        popup = Popup(
            title="Select Wordlist (.txt)",
            content=root,
            size_hint=(0.92, 0.72),
        )

        for path in candidates:
            label = f"{os.path.basename(path)}  ({os.path.basename(os.path.dirname(path))})"
            b = Button(
                text=label,
                size_hint_y=None,
                height=dp(44),
                background_normal="",
                background_color=(0.14, 0.18, 0.25, 1),
            )

            def _select(_btn, p=path):
                popup.dismiss()
                mode = target_field["mode"]
                self._apply_wordlist(p, target=None if mode == "auto" else mode)

            b.bind(on_release=_select)
            items.add_widget(b)

        scroll.add_widget(items)
        root.add_widget(scroll)

        cancel = Button(
            text="Cancel",
            size_hint_y=None,
            height=dp(44),
            background_normal="",
            background_color=(0.30, 0.15, 0.18, 1),
        )
        cancel.bind(on_release=popup.dismiss)
        root.add_widget(cancel)
        popup.open()

    def _apply_wordlist(self, path, target=None):
        try:
            words = load_wordlist(path)
        except FileNotFoundError:
            self.status_text = f"File not found: {path}"
            return
        except OSError as exc:
            self.status_text = f"Cannot read {os.path.basename(path)}: {exc}"
            return
        setup = self.sm.get_screen("setup")
        users_area = setup.ids.users
        pass_area = setup.ids.passwords

        if target == "users" or (target is None and not users_area.text.strip()):
            users_area.text = "\n".join(words)
            self._wordlist_users = words
            dest = "usernames"
        else:
            pass_area.text = "\n".join(words)
            self._wordlist_passwords = words
            dest = "passwords"
        self.status_text = f"Loaded {len(words)} {dest} from {os.path.basename(path)}"

    # -- start / stop ----------------------------------------------------- #

    def _collect(self):
        setup = self.sm.get_screen("setup")
        ids = setup.ids

        target = ids.target.text.strip()
        if not target:
            raise ValueError("Enter a target host or IP.")

        try:
            port = int(ids.port.text or "22")
        except ValueError:
            raise ValueError("Port must be a number.")
        if not (1 <= port <= 65535):
            raise ValueError("Port must be between 1 and 65535.")

        users = parse_inline_list(ids.users.text) or list(self._wordlist_users)
        passwords = parse_inline_list(ids.passwords.text) or list(self._wordlist_passwords)
        if not users:
            raise ValueError("Provide at least one username.")
        if not passwords:
            raise ValueError("Provide at least one password.")

        try:
            threads = max(1, min(64, int(ids.threads.text or "4")))
        except ValueError:
            threads = 4
        try:
            delay = max(0.0, float(ids.delay.text or "0.5"))
        except ValueError:
            delay = 0.5
        try:
            timeout = max(0.5, float(ids.timeout.text or "5"))
        except ValueError:
            timeout = 5.0
        try:
            max_rate = max(0.0, float(ids.max_rate.text or "0"))
        except ValueError:
            max_rate = 0.0

        if not ids.authorized.active:
            raise PermissionError(
                "You must confirm you have permission to test this host."
            )

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = self.data_dir()
        cfg = AuditConfig(
            target=target,
            port=port,
            timeout=timeout,
            threads=threads,
            delay=delay,
            max_rate=max_rate,
            stop_on_success=bool(ids.stop_on_success.active),
            protocol_scan=True,
            authorized=True,
            log_file=os.path.join(base, f"audit_{stamp}.log"),
            state_file=os.path.join(base, f"audit_{stamp}.state.json"),
            export_json=os.path.join(base, f"audit_{stamp}.json"),
            export_csv=os.path.join(base, f"audit_{stamp}.csv"),
        )
        return cfg, users, passwords

    def start_audit(self):
        if self.is_running:
            return
        if self.engine_error:
            self.status_text = self.engine_error
            return
        try:
            cfg, users, passwords = self._collect()
        except (ValueError, PermissionError) as exc:
            self.status_text = str(exc)
            return

        self._found = []
        self.found_text = "No credentials found yet."
        self.progress_pct = 0.0
        self.counters_text = ""
        self.current_text = ""
        self.run_title = f"{cfg.target}:{cfg.port}"
        self.status_text = "Starting..."
        self._shown_protocol = ""
        self.protocol_text = ""
        self.is_running = True

        try:
            self.auditor = SSHAuditor(cfg)
        except RuntimeError as exc:
            self.status_text = str(exc)
            self.is_running = False
            return

        self.sm.transition.direction = "left"
        self.sm.current = "run"

        self._worker = threading.Thread(
            target=self._run_worker, args=(users, passwords), daemon=True
        )
        self._worker.start()
        self._poll_event = Clock.schedule_interval(self._poll, 0.25)

    def _run_worker(self, users, passwords):
        try:
            self.auditor.run(users, passwords)
        except Exception:  # noqa: BLE001
            err = traceback.format_exc()
            Clock.schedule_once(lambda dt: self._on_error(err), 0)

    def _on_error(self, err):
        self.status_text = "Error - see log"
        self.current_text = err.splitlines()[-1][:120]
        self.is_running = False
        if self._poll_event:
            self._poll_event.cancel()
            self._poll_event = None

    def _poll(self, dt):
        if self.auditor is None:
            return False
        p = self.auditor.get_progress()
        self.progress_pct = p.percent
        self.status_text = p.message or ("Running" if p.running else "Complete")
        self.counters_text = (
            f"{p.completed:,} / {p.total:,} attempts   "
            f"|  ok {p.successes}  fail {p.failures}  err {p.errors}"
        )
        if p.elapsed > 0:
            line = f"\nElapsed {int(p.elapsed)}s"
            if p.rate > 0:
                line += f"  |  {p.rate:.1f}/s"
                if p.eta >= 0 and not p.finished:
                    line += f"  |  ETA {int(p.eta)}s"
            self.counters_text += line
        self.current_text = f"Last: {p.current}" if p.current else ""

        report = self.auditor.get_protocol_report()
        if report is not None:
            text = format_protocol_report(report)
            if text != self._shown_protocol:
                self._shown_protocol = text
                self.protocol_text = text

        found = self.auditor.get_found()
        if found:
            self._found = found
            self.found_text = "\n".join(f"{u} : {pwd}" for u, pwd in self._found)

        if p.finished:
            self.is_running = False
            if self._poll_event:
                self._poll_event.cancel()
                self._poll_event = None
            self.status_text = p.message or "Complete"
            if not self._found:
                self.found_text = "No weak credentials found."
            return False
        return True

    def stop_audit(self):
        if self.auditor is not None and self.is_running:
            self.auditor.stop()
            self.status_text = "Stopping..."

    # -- export ----------------------------------------------------------- #

    def export_results(self):
        if self.auditor is None:
            self.status_text = "Nothing to export yet."
            return
        try:
            self.auditor.export()
            self._last_export = self.auditor.cfg.export_json
            self.status_text = "Exported to app storage"
            self.current_text = os.path.basename(self.auditor.cfg.export_json or "")
            self._share_summary()
        except Exception as exc:  # noqa: BLE001
            self.status_text = f"Export failed: {exc}"

    def _share_summary(self):
        """Share a plain-text summary via the Android share sheet.

        We deliberately share TEXT (not a file URI): file sharing needs a
        configured FileProvider and a content:// URI, which is a common source
        of FileUriExposedException crashes. Sharing text always works and the
        JSON/CSV files are already saved to app storage for collection.
        """
        if platform != "android":
            return
        try:
            from jnius import autoclass  # type: ignore

            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")
            String = autoclass("java.lang.String")

            cfg = self.auditor.cfg
            found = self.auditor.get_found()
            lines = [
                f"SSH Security Auditor results for {cfg.target}:{cfg.port}",
                f"Valid credentials found: {len(found)}",
            ]
            report = self.auditor.get_protocol_report()
            if report is not None:
                lines.append(
                    f"Protocol risk: {report.risk.upper()} "
                    f"({len(report.findings)} weak item(s))"
                )
            lines += [f"  {u}:{p}" for u, p in found]
            lines.append(f"(JSON/CSV saved to: {cfg.export_json})")
            text = "\n".join(lines)

            activity = PythonActivity.mActivity
            intent = Intent(Intent.ACTION_SEND)
            intent.setType("text/plain")
            intent.putExtra(Intent.EXTRA_SUBJECT, String("SSH audit results"))
            intent.putExtra(Intent.EXTRA_TEXT, String(text))
            activity.startActivity(
                Intent.createChooser(intent, String("Share results"))
            )
        except Exception:  # noqa: BLE001 - sharing is optional
            pass

    def go_setup(self):
        if self.is_running:
            self.status_text = "Stop the audit before leaving."
            return
        self.status_text = "Ready"
        self.sm.transition.direction = "right"
        self.sm.current = "setup"


def _write_crash_log(trace: str) -> None:
    """Persist startup tracebacks to app/temp storage for diagnostics."""
    for base in (os.path.dirname(os.path.abspath(__file__)), "/tmp"):
        try:
            path = os.path.join(base, "crash_log.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(trace)
            return
        except OSError:
            continue


if __name__ == "__main__":
    try:
        SSHAuditApp().run()
    except Exception:  # noqa: BLE001
        _err_trace = traceback.format_exc()
        _write_crash_log(_err_trace)
        # Last-resort fallback UI so Android displays the error instead of
        # silently exiting on the splash screen.
        try:
            class _CrashFallbackApp(App):
                def build(self):
                    return Label(
                        text=f"Startup Error:\n\n{_err_trace}",
                        halign="left",
                        valign="top",
                    )

            _CrashFallbackApp().run()
        except Exception:  # noqa: BLE001
            raise
