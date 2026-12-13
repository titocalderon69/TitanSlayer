# -*- coding: utf-8 -*-
"""Focused regression tests for TitanSlayer runtime and licensing fixes."""
import http.client
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import key_validator
from titanslayer import services, vision
from titanslayer.config import Config
from titanslayer.engine import Engine, LoadingDetector, Session
from titanslayer.stats import Stats


class FakeResponse:
    def __init__(self, status, payload):
        self.status = status
        self._body = json.dumps(payload).encode("utf-8") if isinstance(payload, dict) else payload

    def read(self, _limit=-1):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class FakeScreen:
    left = 0
    top = 0

    def __init__(self, frames):
        self._frames = iter(frames)

    def grab(self):
        return next(self._frames)


class DummyInputs:
    def __init__(self):
        self.clicks = 0

    def move_abs(self, _x, _y):
        pass

    def move_rel(self, _dx, _dy):
        pass

    def down(self, kind, _name):
        if kind == "button":
            self.clicks += 1

    def up(self, _kind, _name):
        pass

    def release_all(self):
        pass


class LicenseManagerTests(unittest.TestCase):
    def test_expires_zero_is_rejected_as_expired(self):
        mgr = key_validator.LicenseManager(
            opener=lambda _req, timeout=10: FakeResponse(
                200, {"status": "valid", "hwid": "abc", "expires_at": 0}
            ),
            clock=lambda: 1_700_000_000.0,
            hwid="abc",
        )
        status, _ = mgr.validate("TITAN-TEST-1234")
        self.assertEqual(status, "expired")
        self.assertFalse(mgr.is_active())

    def test_empty_hwid_field_in_response_is_rejected(self):
        mgr = key_validator.LicenseManager(
            opener=lambda _req, timeout=10: FakeResponse(
                200, {"status": "valid", "hwid": "", "expires_at": 1_700_003_600.0}
            ),
            clock=lambda: 1_700_000_000.0,
            hwid="abc",
        )
        status, _ = mgr.validate("TITAN-TEST-1234")
        self.assertEqual(status, "hwid_invalid")
        self.assertFalse(mgr.is_active())

    def test_http_exception_is_treated_as_offline(self):
        def failing_opener(_req, timeout=10):
            raise http.client.IncompleteRead(b"partial")

        mgr = key_validator.LicenseManager(opener=failing_opener, hwid="abc")
        status, _ = mgr.validate("TITAN-TEST-1234")
        self.assertEqual(status, "offline")

    def test_http_error_response_is_closed(self):
        closed = {"flag": False}

        class TrackedBytesIO(io.BytesIO):
            def close(self):
                closed["flag"] = True
                super().close()

        def err_opener(req, timeout=10):
            raise urllib.error.HTTPError(
                req.full_url, 403, "Forbidden", {}, TrackedBytesIO(b'{"status":"invalid"}')
            )

        mgr = key_validator.LicenseManager(opener=err_opener, hwid="abc")
        status, _ = mgr.validate("TITAN-TEST-1234")
        self.assertEqual(status, "invalid")
        self.assertTrue(closed["flag"])

    def test_refresh_does_not_clobber_newer_session(self):
        now = 1_700_000_000.0
        mgr = key_validator.LicenseManager(
            opener=lambda _req, timeout=10: FakeResponse(
                200, {"status": "valid", "hwid": "abc", "expires_at": now + 3600}
            ),
            clock=lambda: now,
            hwid="abc",
        )
        self.assertEqual(mgr.validate("OLD-KEY")[0], "valid")

        def race_opener(_req, timeout=10):
            # Simulate user activating a new key while old refresh is in flight
            mgr.opener = lambda _r, timeout=10: FakeResponse(
                200, {"status": "valid", "hwid": "abc", "expires_at": now + 7200}
            )
            mgr.validate("NEW-KEY")
            return FakeResponse(200, {"status": "invalid"})

        mgr.opener = race_opener
        status, _ = mgr.refresh()
        self.assertEqual(status, "valid")
        self.assertEqual(mgr.stored_key(), "NEW-KEY")
        self.assertTrue(mgr.is_active())


class MacroEngineAndVisionTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.cfg = Config(os.path.join(self.tmpdir.name, "config.json"))
        self.stats = Stats(self.cfg, now=lambda: 100.0)
        self.inputs = DummyInputs()
        self.engine = Engine(self.cfg, self.stats, self.inputs, self.tmpdir.name)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_abandon_run_resets_run_recorded(self):
        self.stats.begin_run()
        self.stats.record_result("win")
        self.assertTrue(self.stats.run_recorded)
        self.stats.abandon_run()
        self.assertFalse(self.stats.run_open)
        self.assertFalse(self.stats.run_recorded)

    def test_loading_detector_requires_two_hits_and_three_misses(self):
        det = LoadingDetector(np.zeros((10, 10), dtype=np.uint8))
        seq = iter([(True, 0.9), (False, 0.1), (True, 0.9), (True, 0.9),
                    (False, 0.1), (False, 0.1), (False, 0.1)])
        with mock.patch("titanslayer.vision.detectar_carga_mapa", side_effect=lambda *_: next(seq)):
            self.assertFalse(det.update(None))  # 1 hit: stays off
            self.assertFalse(det.update(None))  # miss resets hits
            self.assertFalse(det.update(None))  # 1 hit: stays off
            self.assertTrue(det.update(None))   # 2 consecutive hits: turns on
            self.assertTrue(det.update(None))   # 1 miss: stays on
            self.assertTrue(det.update(None))   # 2 misses: stays on
            self.assertFalse(det.update(None))  # 3 misses: turns off

    def test_retry_false_positive_without_click_aborts_cleanly(self):
        self.stats.begin_run()
        self.stats.record_result("win")
        session = Session("macro")
        screen = FakeScreen([np.zeros((10, 10, 3), dtype=np.uint8)] * 4)

        with mock.patch.object(self.engine, "wait", return_value=False), \
             mock.patch("titanslayer.vision.detectar_boton_retry", return_value=None), \
             mock.patch("titanslayer.vision.detectar_starting_verde", return_value=False):
            ok = self.engine._retry(session, screen, None, (100, 100, 0.9), 0.0)

        self.assertFalse(ok)
        self.assertEqual(self.inputs.clicks, 0)
        self.assertTrue(self.stats.run_open)
        self.assertTrue(self.stats.run_recorded)

    def test_retry_after_click_clears_run_recorded(self):
        self.stats.begin_run()
        self.stats.record_result("win")
        session = Session("macro")
        screen = FakeScreen([np.zeros((10, 10, 3), dtype=np.uint8)] * 5)
        detections = iter([(100, 100, 0.95), None, None])

        with mock.patch.object(self.engine, "wait", return_value=False), \
             mock.patch("titanslayer.vision.detectar_boton_retry", side_effect=lambda *_: next(detections)), \
             mock.patch("titanslayer.vision.detectar_starting_verde", return_value=False):
            ok = self.engine._retry(session, screen, None, (100, 100, 0.95), 0.0)

        self.assertTrue(ok)
        self.assertEqual(self.inputs.clicks, 1)
        self.assertFalse(self.stats.run_open)
        self.assertFalse(self.stats.run_recorded)

    def test_detectar_boton_retry_handles_empty_or_none(self):
        self.assertIsNone(vision.detectar_boton_retry(None))
        self.assertIsNone(vision.detectar_boton_retry(np.empty((0, 0, 3), dtype=np.uint8)))

    def test_check_updates_handles_http_exception(self):
        def failing_opener(_req, timeout=8):
            raise http.client.BadStatusLine("bad")

        msg, url = services.check_updates("https://example.invalid", opener=failing_opener)
        self.assertIn("Sin conexión", msg)
        self.assertIsNone(url)


if __name__ == "__main__":
    unittest.main()
