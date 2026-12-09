"""
tests/test_security_gate.py — Unit tests for unified Face + Voice + Spoken Passphrase gate.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core.credential_store import CredentialStore
from core.face_engine import FaceGuardDaemon
from core.security_gate import SecurityGate, is_sensitive_tool, normalize_passphrase
from plugins import voice_security


class _FakeClock:
    def __init__(self, t: float = 1000.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


class TestSecurityGate(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = CredentialStore(vault_path=Path(self._tmp.name) / "vault.enc")
        self.clock = _FakeClock(1000.0)
        self.gate = SecurityGate(clock=self.clock)
        self.gate._cred_store = lambda: self.vault  # isolate vault per test

    def tearDown(self):
        self._tmp.cleanup()

    def test_passphrase_hashed_and_spoken_wrappers_work(self):
        ok, _ = self.gate.set_passphrase("Blue Falcon Seven")
        self.assertTrue(ok)
        self.assertTrue(self.gate.has_passphrase())

        # Plaintext must never appear in encrypted vault JSON/bytes
        raw_vault = self.vault.vault_path.read_bytes()
        self.assertNotIn(b"Blue Falcon Seven", raw_vault)
        self.assertNotIn(b"blue falcon seven", raw_vault)

        # Lock and verify spoken wrapper from Gemini Live transcript
        self.gate.lock()
        self.assertFalse(self.gate.is_trusted())

        ok_v, _ = self.gate.verify_passphrase("My passphrase is Blue Falcon Seven!")
        self.assertTrue(ok_v)
        self.assertTrue(self.gate.is_trusted())

    def test_passphrase_rate_limit_cooldown(self):
        self.gate.set_passphrase("alpha bravo charlie")
        self.gate.lock()

        for _ in range(4):
            ok, msg = self.gate.verify_passphrase("wrong phrase")
            self.assertFalse(ok)
            self.assertIn("Incorrect", msg)

        ok, msg = self.gate.verify_passphrase("wrong phrase")
        self.assertFalse(ok)
        self.assertIn("Locked for", msg)

        # Even correct phrase is blocked during cooldown
        ok_early, _ = self.gate.verify_passphrase("alpha bravo charlie")
        self.assertFalse(ok_early)

        self.clock.advance(31.0)
        ok_after, _ = self.gate.verify_passphrase("alpha bravo charlie")
        self.assertTrue(ok_after)

    def test_off_camera_falls_through_to_voice_then_passphrase_on_cold(self):
        self.gate.set_passphrase("winter pine river")
        self.gate.lock()

        fake_pcm = np.ones(16000, dtype=np.int16)

        class _MockSid:
            is_enrolled = True

            def __init__(self, match: bool, score: float):
                self._match = match
                self._score = score

            def verify_strict(self, audio, sample_rate=16000):
                return self._match, self._score, ("matched" if self._match else "mismatch")

        # 1) No face (behind laptop), voice matches -> unlocked via voice!
        with patch.object(self.gate, "enrolled_factors", return_value={"face": True, "voice": True, "passphrase": True}), \
             patch("core.face_engine.verify_present_user", return_value=(False, "No face detected in camera view", 0.0)), \
             patch("core.speaker_id.get_speaker_identifier", return_value=_MockSid(True, 0.82)):
            allowed, method, _ = self.gate.verify_access(pcm_audio=fake_pcm)
            self.assertTrue(allowed)
            self.assertEqual(method, "voice")

        # 2) No face + voice mismatch (user has a cold) -> challenges for passphrase
        self.gate.lock()
        with patch.object(self.gate, "enrolled_factors", return_value={"face": True, "voice": True, "passphrase": True}), \
             patch("core.face_engine.verify_present_user", return_value=(False, "No face detected in camera view", 0.0)), \
             patch("core.speaker_id.get_speaker_identifier", return_value=_MockSid(False, 0.35)):
            allowed, status, _ = self.gate.verify_access(pcm_audio=fake_pcm)
            self.assertFalse(allowed)
            self.assertEqual(status, "challenge_passphrase")
            self.assertTrue(self.gate.is_challenged())

        # 3) Stranger in front of camera -> blocks voice bypass even if voice matches
        self.gate.lock()
        with patch.object(self.gate, "enrolled_factors", return_value={"face": True, "voice": True, "passphrase": True}), \
             patch("core.face_engine.verify_present_user", return_value=(False, "Unknown Individual", 0.12)), \
             patch("core.speaker_id.get_speaker_identifier", return_value=_MockSid(True, 0.90)):
            allowed, status, _ = self.gate.verify_access(pcm_audio=fake_pcm)
            self.assertFalse(allowed)
            self.assertEqual(status, "challenge_passphrase")

    def test_sensitive_tool_classification(self):
        self.assertTrue(is_sensitive_tool("gmail_control", {"action": "send"}))
        self.assertFalse(is_sensitive_tool("gmail_control", {"action": "read"}))
        self.assertTrue(is_sensitive_tool("file_controller", {"action": "delete"}))
        self.assertFalse(is_sensitive_tool("file_controller", {"action": "list"}))
        self.assertTrue(is_sensitive_tool("tool_swarm", {}))
        self.assertFalse(is_sensitive_tool("voice_security", {"action": "verify_passphrase"}))

    def test_credential_store_fails_closed_when_encryption_unavailable(self):
        from core import credential_store as cs

        with patch.object(cs, "_has_dpapi", return_value=False), \
             patch("cryptography.fernet.Fernet.encrypt", side_effect=RuntimeError("crypto disabled")):
            with self.assertRaises(RuntimeError):
                cs._encrypt_bytes(b"top-secret")

    def test_config_manager_dpapi_secret_protection(self):
        import json
        import memory.config_manager as cm
        from core import secretstore

        if not secretstore.available():
            self.skipTest("Secret protection unavailable on this host")

        cfg_dir = Path(self._tmp.name) / "cfg"
        cfg_file = cfg_dir / "api_keys.json"
        with patch.object(cm, "CONFIG_DIR", cfg_dir), patch.object(cm, "CONFIG_FILE", cfg_file):
            cm.save_api_keys("AIzaSyTestKey1234567890")
            cm.save_plugin_config("telegram_remote", {"bot_token": "99999:SECRET_TOK"})

            on_disk = json.loads(cfg_file.read_text(encoding="utf-8"))
            self.assertTrue(secretstore.is_protected(on_disk["gemini_api_key"]))
            self.assertNotIn("AIzaSyTestKey", on_disk["gemini_api_key"])
            self.assertTrue(secretstore.is_protected(on_disk["plugin_config"]["telegram_remote"]["bot_token"]))
            self.assertNotIn("SECRET_TOK", on_disk["plugin_config"]["telegram_remote"]["bot_token"])

            # In-memory getters still reveal exact secrets transparently
            self.assertEqual(cm.get_gemini_key(), "AIzaSyTestKey1234567890")
            self.assertEqual(cm.get_plugin_config("telegram_remote")["bot_token"], "99999:SECRET_TOK")

    def test_presence_guard_pauses_while_conversing_behind_laptop(self):
        daemon = FaceGuardDaemon()
        daemon._lock_timeout = 45
        daemon._last_seen = 100.0

        with patch("core.face_engine.verify_present_user", return_value=(False, "No face detected in camera view", 0.0)), \
             patch.object(daemon, "_is_speech_paused", return_value=True), \
             patch("core.face_engine.lock_workstation") as mock_lock:
            daemon._step_presence(now=200.0)
            mock_lock.assert_not_called()
            self.assertEqual(daemon._last_seen, 200.0)

        # When unknown face is in front of camera, never pause even if speech was recent
        daemon._last_seen = 100.0
        with patch("core.face_engine.verify_present_user", return_value=(False, "Unknown Individual", 0.1)), \
             patch.object(daemon, "_is_speech_paused", return_value=True), \
             patch("core.face_engine.lock_workstation") as mock_lock, \
             patch("time.sleep"):
            daemon._step_presence(now=200.0)
            mock_lock.assert_called_once()

    def test_voice_security_plugin_actions(self):
        with patch("plugins.voice_security.get_security_gate", return_value=self.gate):
            r1 = voice_security.run({"action": "set_passphrase", "passphrase": "oak tree nine"})
            self.assertIn("saved", r1.lower())
            self.assertTrue(self.gate.is_trusted())

            r_lock = voice_security.run({"action": "lock"})
            self.assertIn("locked", r_lock.lower())
            self.assertFalse(self.gate.is_trusted())

            r_ok = voice_security.run({"action": "verify_passphrase", "passphrase": "oak tree nine"})
            self.assertIn("verified", r_ok.lower())
            self.assertTrue(self.gate.is_trusted())

            r_stat = voice_security.run({"action": "status"})
            self.assertIn("recovery passphrase is set", r_stat.lower())

    def test_silence_rejected_and_enrollment_cancels_without_speech(self):
        from core.speaker_id import SpeakerIdentifier

        sid = SpeakerIdentifier(profile_path=Path(self._tmp.name) / "vp.npy")
        quiet_noise = (np.random.randn(32000) * 0.005).astype(np.float32)
        self.assertIsNone(sid.extract_embedding(quiet_noise, sample_rate=16000))

        class _SilentPlayer:
            def __init__(self):
                self.logs = []
                self.contents = []

            def write_log(self, msg):
                self.logs.append(msg)

            def show_content(self, title, text):
                self.contents.append((title, text))

            def request_say(self, msg):
                pass

            def capture_voice_sample(self, **_kw):
                return None  # user did not speak

        pl = _SilentPlayer()
        with patch("core.speaker_id.get_speaker_identifier", return_value=sid), \
             patch.object(sid, "enroll") as mock_enroll:
            voice_security._run_voice_enrollment(pl)
            mock_enroll.assert_not_called()
            self.assertTrue(any("cancelled" in m.lower() for m in pl.logs))


class TestPhase2DashboardAndTelemetry(unittest.TestCase):
    def test_login_html_accepts_8_char_keys(self):
        html = (Path(__file__).resolve().parents[1] / "dashboard" / "static" / "login.html").read_text(encoding="utf-8")
        self.assertIn('maxlength="8"', html)
        self.assertNotIn('maxlength="6"', html)
        self.assertIn("length === 8", html)
        self.assertIn("length < 8", html)

    def test_dashboard_8char_login_device_expiry_throttle_and_headers(self):
        import time
        from fastapi.testclient import TestClient
        from dashboard.server import DashboardServer, _LOGIN_MAX_TRIES

        srv = DashboardServer()
        client = TestClient(srv.app)

        # Manual 8-char pairing key login via POST /login {"pin": key}
        key = srv.new_key()
        self.assertEqual(len(key), 8)
        r = client.post("/login", json={"pin": key})
        self.assertEqual(r.status_code, 200)
        self.assertIn("token", r.json())

        # QR auto-login registers a device_token with expires_at
        qr_key = srv.new_key()
        r_qr = client.get(f"/auto-login?key={qr_key}")
        self.assertEqual(r_qr.status_code, 200)
        self.assertEqual(len(srv._device_sessions), 1)
        dtok = next(iter(srv._device_sessions))
        self.assertIn("expires_at", srv._device_sessions[dtok])

        # Valid device login works
        r2 = client.post("/api/device-login", json={"device_token": dtok})
        self.assertEqual(r2.status_code, 200)
        self.assertIn("token", r2.json())

        # Expired device token is rejected and purged
        srv._device_sessions[dtok]["expires_at"] = time.time() - 5
        r3 = client.post("/api/device-login", json={"device_token": dtok})
        self.assertEqual(r3.status_code, 401)
        self.assertNotIn(dtok, srv._device_sessions)

        # Rate limiting blocks repeated invalid /api/device-login attempts
        for _ in range(_LOGIN_MAX_TRIES - 1):
            resp = client.post("/api/device-login", json={"device_token": "bad-token"})
            self.assertEqual(resp.status_code, 401)
        resp = client.post("/api/device-login", json={"device_token": "bad-token"})
        self.assertEqual(resp.status_code, 429)

    def test_auto_login_headers_and_rate_limit(self):
        from fastapi.testclient import TestClient
        from dashboard.server import DashboardServer, _LOGIN_MAX_TRIES

        srv = DashboardServer()
        client = TestClient(srv.app)

        valid_key = srv.new_key()
        ok = client.get(f"/auto-login?key={valid_key}")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.headers.get("cache-control"), "no-store")
        self.assertEqual(ok.headers.get("referrer-policy"), "no-referrer")

        # Repeated invalid /auto-login attempts hit 429
        for _ in range(_LOGIN_MAX_TRIES):
            r = client.get("/auto-login?key=WRONGGGG")
            self.assertEqual(r.status_code, 401)
            self.assertEqual(r.headers.get("cache-control"), "no-store")
            self.assertEqual(r.headers.get("referrer-policy"), "no-referrer")
        r_blocked = client.get("/auto-login?key=WRONGGGG")
        self.assertEqual(r_blocked.status_code, 429)

    def test_uploads_containment_and_traversal_block(self):
        from fastapi.testclient import TestClient
        from dashboard.server import DashboardServer

        srv = DashboardServer()
        client = TestClient(srv.app)
        key = srv.new_key()
        tok = client.post("/login", json={"pin": key}).json()["token"]

        with tempfile.TemporaryDirectory() as tmp:
            uploads = Path(tmp) / "uploads"
            uploads.mkdir()
            (uploads / "hello.txt").write_text("hi", encoding="utf-8")
            (Path(tmp) / "outside.txt").write_text("secret", encoding="utf-8")
            srv._uploads_dir = uploads

            no_auth = client.get("/uploads/hello.txt")
            self.assertEqual(no_auth.status_code, 401)

            ok = client.get(f"/uploads/hello.txt?token={tok}")
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.text, "hi")

            bad1 = client.get(f"/uploads/..%2Foutside.txt?token={tok}")
            self.assertIn(bad1.status_code, (400, 404))
            bad2 = client.get(f"/uploads/.?token={tok}")
            self.assertIn(bad2.status_code, (400, 404))

    def test_ssl_enabled_default_and_opt_out(self):
        import json as _json
        import dashboard.server as ds

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            cfg_dir = base / "config"
            cfg_dir.mkdir(parents=True)
            (cfg_dir / "api_keys.json").write_text("{}", encoding="utf-8")
            with patch.object(ds, "BASE_DIR", base):
                srv = ds.DashboardServer()
                self.assertTrue(srv._ssl_enabled())
                self.assertTrue(srv.get_url().startswith("https://"))
                (cfg_dir / "api_keys.json").write_text(_json.dumps({"dashboard_https": False}), encoding="utf-8")
                self.assertFalse(srv._ssl_enabled())
                self.assertTrue(srv.get_url().startswith("http://"))

    def test_telemetry_server_loopback_and_origin_guard(self):
        import threading
        import urllib.error
        import urllib.request
        from http.server import HTTPServer
        from dashboard.telemetry_server import TelemetryHandler

        srv = HTTPServer(("127.0.0.1", 0), TelemetryHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/stats", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIsNone(resp.headers.get("Access-Control-Allow-Origin"))

            for bad_headers in (
                {"Origin": "https://evil.example"},
                {"Referer": "https://evil.example/attack.html"},
                {"Host": "evil.example"},
            ):
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/stats", headers=bad_headers)
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=3)
                self.assertEqual(ctx.exception.code, 403)

            post_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/reset",
                method="POST",
                headers={"Origin": "https://evil.example"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(post_req, timeout=3)
            self.assertEqual(ctx.exception.code, 403)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
