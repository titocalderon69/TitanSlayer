# -*- coding: utf-8 -*-
"""Focused regression tests for TitanSlayer runtime and licensing fixes."""
import ctypes
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.error
from unittest import mock

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import key_validator
from titanslayer import inputs as ts_inputs, services, vision
from titanslayer.config import Config, sanitize
from titanslayer.engine import Engine, LoadingDetector, PREP, RECORDING, Session
from titanslayer.stats import Stats
from titanslayer.ui import theme
from titanslayer.ui.banner import banner_text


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

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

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

    def test_retry_detects_dimmer_gold_two_button_row_ignoring_upper_gold_box(self):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        # Unrelated upper gold rectangle inside ROI (e.g. reward/title banner at y=58%)
        cv2.rectangle(frame, (450, 415), (620, 445), (30, 115, 150), -1)
        # Bottom two-button row at y=80%: left button + rightmost Retry button (dimmer gold V~150)
        cv2.rectangle(frame, (430, 565), (585, 600), (30, 115, 150), -1)
        cv2.rectangle(frame, (640, 565), (795, 600), (30, 115, 150), -1)

        found = vision.detectar_boton_retry(frame)
        self.assertIsNotNone(found)
        cx, cy, conf = found
        self.assertGreater(conf, 0.5)
        self.assertAlmostEqual(cx, 717, delta=15)
        self.assertAlmostEqual(cy, 582, delta=15)

    def test_retry_template_canny_edge_fallback_and_scale(self):
        # High-contrast button template
        tpl_bgr = np.zeros((32, 110, 3), dtype=np.uint8)
        cv2.rectangle(tpl_bgr, (2, 2), (107, 29), (240, 240, 240), 2)
        cv2.putText(tpl_bgr, "RETRY", (18, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (240, 240, 240), 2)
        tpl_gray = cv2.cvtColor(tpl_bgr, cv2.COLOR_BGR2GRAY)

        # Frame with bright background and dark border/text (grayscale correlation is negative, edges match)
        frame = np.full((720, 1280, 3), 220, dtype=np.uint8)
        scaled = cv2.resize(tpl_gray, (int(110 * 1.55), int(32 * 1.55)), interpolation=cv2.INTER_CUBIC)
        inv = 255 - scaled
        x0, y0 = 640, 520
        frame[y0:y0 + inv.shape[0], x0:x0 + inv.shape[1]] = cv2.cvtColor(inv, cv2.COLOR_GRAY2BGR)

        found = vision.detectar_boton_retry(frame, retry_tpl=tpl_gray)
        self.assertIsNotNone(found)
        cx, cy, _conf = found
        self.assertAlmostEqual(cx, x0 + inv.shape[1] // 2, delta=10)
        self.assertAlmostEqual(cy, y0 + inv.shape[0] // 2, delta=10)

    def test_engine_retry_template_checks_indicadores_and_prefers_spawns(self):
        os.makedirs(os.path.join(self.tmpdir.name, "spawns"), exist_ok=True)
        os.makedirs(os.path.join(self.tmpdir.name, "indicadores"), exist_ok=True)
        ind_img = np.full((16, 40, 3), 111, dtype=np.uint8)
        spn_img = np.full((16, 40, 3), 222, dtype=np.uint8)
        cv2.imwrite(os.path.join(self.tmpdir.name, "indicadores", "retry.png"), ind_img)

        tpl = self.engine.retry_template()
        self.assertIsNotNone(tpl)
        self.assertEqual(int(tpl[0, 0]), 111)

        cv2.imwrite(os.path.join(self.tmpdir.name, "spawns", "retry.png"), spn_img)
        tpl2 = self.engine.retry_template()
        self.assertIsNotNone(tpl2)
        self.assertEqual(int(tpl2[0, 0]), 222)

    def test_record_sets_spawn_name_and_banner_displays_it(self):
        self.cfg.data["macros"] = [{"name": "spawn_07", "image": "", "actions": ""}]
        self.cfg.data["selected"] = "spawn_07"
        with mock.patch.object(self.engine, "_launch"):
            ok = self.engine.record()
        self.assertTrue(ok)
        self.assertEqual(self.engine.spawn_name, "spawn_07")

        for view in (
            {"state": PREP, "paused": False, "loading": False, "spawn": "spawn_07",
             "countdown_text": "grabación en 3…", "stop_key": "f8", "pause_key": "f5", "elapsed": 0},
            {"state": PREP, "paused": False, "loading": True, "spawn": "spawn_07",
             "countdown_text": "grabación en 3…", "stop_key": "f8", "pause_key": "f5", "elapsed": 0},
            {"state": RECORDING, "paused": False, "loading": False, "spawn": "spawn_07",
             "countdown_text": "", "stop_key": "f8", "pause_key": "f5", "elapsed": 4},
            {"state": RECORDING, "paused": False, "loading": True, "spawn": "spawn_07",
             "countdown_text": "", "stop_key": "f8", "pause_key": "f5", "elapsed": 5},
        ):
            self.assertIn("(spawn_07)", banner_text(view))

        empty_rec = banner_text({
            "state": RECORDING, "paused": False, "loading": False, "spawn": "",
            "countdown_text": "", "stop_key": "f8", "pause_key": "f5", "elapsed": 2,
        })
        self.assertIn("GRABANDO RUTA", empty_rec)
        self.assertNotIn("()", empty_rec)

    def test_record_loop_logs_best_spawn_match_even_below_threshold(self):
        self.cfg.data["macros"] = [
            {"name": "spawn_01", "image": "", "actions": ""},
            {"name": "spawn_02", "image": "", "actions": ""},
        ]
        self.cfg.data["selected"] = "spawn_01"
        self.cfg.data["sensibilidad"] = 90
        session = Session("record")
        session.stop.wait = mock.MagicMock(return_value=True)
        self.engine.session = session
        self.engine.state = PREP
        self.engine.capture_factory = lambda: FakeScreen([np.zeros((10, 10, 3), dtype=np.uint8)])

        with mock.patch.object(self.engine, "spawn_refs", return_value=[{"name": "spawn_02"}]), \
             mock.patch.object(self.engine, "rank", return_value=(0.34, 0.01, {"name": "spawn_02"})), \
             mock.patch.object(self.engine, "hook_keyboard", return_value=lambda: None), \
             mock.patch.object(self.engine, "_launch"):
            self.engine._record_loop(session, self.cfg.snapshot())

        self.assertAlmostEqual(self.engine.match, 34.0, places=1)
        logs = []
        while not self.engine.events.empty():
            kind, payload = self.engine.events.get_nowait()
            if kind == "log":
                logs.append(payload)
        self.assertTrue(any("spawn_02" in msg and "34.0%" in msg for msg in logs), logs)

    def test_retry_tolerates_two_flicker_frames_and_focuses_window(self):
        backend = mock.MagicMock()
        backend.focus_window.return_value = True
        self.inputs.backend = backend
        self.stats.begin_run()
        self.stats.record_result("win")
        session = Session("macro")
        screen = FakeScreen([np.zeros((10, 10, 3), dtype=np.uint8)] * 6)
        detections = iter([None, None, (100, 100, 0.9), None, None])
        starts = iter([False, False, False, False, True])

        with mock.patch.object(self.engine, "wait", return_value=False), \
             mock.patch("titanslayer.vision.detectar_boton_retry", side_effect=lambda *_: next(detections)), \
             mock.patch("titanslayer.vision.detectar_starting_verde", side_effect=lambda *_: next(starts)):
            ok = self.engine._retry(session, screen, None, (100, 100, 0.9), 0.0)

        self.assertTrue(ok)
        self.assertEqual(self.inputs.clicks, 1)
        backend.focus_window.assert_called_with("Roblox")

    def test_controls_diagnostic_runs_camera_wasd_clicks_and_logs(self):
        backend = ts_inputs.NullBackend()
        inputs = ts_inputs.InputController(backend)
        eng = Engine(self.cfg, self.stats, inputs, self.tmpdir.name)
        session = Session("diag")
        session.stop.wait = mock.MagicMock(return_value=False)
        eng.session = session
        eng.state = PREP

        with mock.patch.object(eng, "wait", return_value=False):
            eng._test_controls_loop(session)

        rel_calls = [c for c in backend.calls if c[0] == "rel"]
        self.assertTrue(any(dx > 0 and dy == 0 for _, dx, dy in rel_calls), rel_calls)
        self.assertTrue(any(dx < 0 and dy == 0 for _, dx, dy in rel_calls), rel_calls)
        self.assertTrue(any(dx == 0 and dy < 0 for _, dx, dy in rel_calls), rel_calls)
        self.assertTrue(any(dx == 0 and dy > 0 for _, dx, dy in rel_calls), rel_calls)
        for key in ("w", "a", "s", "d", "space"):
            self.assertIn(("key", key, True), backend.calls)
            self.assertIn(("key", key, False), backend.calls)
        for btn in ("left", "right"):
            self.assertIn(("button", btn, True), backend.calls)
            self.assertIn(("button", btn, False), backend.calls)
        self.assertEqual(inputs.held, ())

        logs = []
        while not eng.events.empty():
            kind, payload = eng.events.get_nowait()
            if kind == "log":
                logs.append(payload)
        self.assertTrue(any("Test Controles" in msg for msg in logs), logs)

    def test_zero_sensitivity_config_and_any_spawn_acceptance(self):
        self.assertEqual(sanitize({"sensibilidad": 0})["sensibilidad"], 0)
        self.cfg.data["sensibilidad"] = 0
        self.cfg.data["modo_multi"] = True
        self.cfg.data["macros"] = [
            {"name": "spawn_empty", "image": "", "actions": ""},
            {"name": "punto_01", "image": "", "actions": "press space"},
        ]
        self.cfg.data["selected"] = "punto_01"

        session = Session("macro")
        self.engine.session = session
        self.engine.state = "scan"
        self.engine.capture_factory = lambda: FakeScreen([np.zeros((10, 10, 3), dtype=np.uint8)] * 3)
        executed = []

        def fake_run(commands, *_args):
            executed.append(commands)

        def stop_round(*_args):
            session.stop.set()

        with mock.patch.object(self.engine, "spawn_refs", return_value=[{"name": "spawn_empty"}, {"name": "punto_01"}]), \
             mock.patch.object(self.engine, "retry_template", return_value=None), \
             mock.patch.object(self.engine, "loading_template", return_value=None), \
             mock.patch.object(self.engine, "rank", return_value=(0.12, 0.0, {"name": "spawn_empty"})), \
             mock.patch.object(self.engine, "wait", side_effect=lambda _s, _sec: session.stop.is_set()), \
             mock.patch.object(self.engine, "_wait_round_end", side_effect=stop_round), \
             mock.patch("titanslayer.vision.detectar_boton_retry", return_value=None), \
             mock.patch("titanslayer.script.run", side_effect=fake_run):
            self.engine._macro_loop(session, self.cfg.snapshot())

        self.assertEqual(len(executed), 1)
        self.assertEqual(executed[0], [("press", ["space"])])
        self.assertEqual(self.engine.spawn_name, "punto_01")


class HotkeysAndWin32OverlayTests(unittest.TestCase):
    def test_win32_hotkeys_fire_with_extra_keys_held_no_repeat_and_combo(self):
        state = {}
        fired = []
        done = threading.Event()

        def poll(vk):
            return 0x8000 if state.get(vk) else 0

        def dispatch(action):
            fired.append(action)
            if len(fired) >= 3:
                done.set()

        hk = services.Hotkeys(dispatch, poll_key_state=poll, poll_interval=0.005, use_win32=True)
        try:
            failed = hk.register({"record": "f6", "window": "alt+caps lock"})
            self.assertEqual(failed, [])

            # Hold W (0x57) and Shift (0x10) like moving in Roblox, then press F6 (0x75)
            state[0x57] = True
            state[0x10] = True
            state[0x75] = True
            time.sleep(0.04)
            # Holding F6 must not auto-repeat
            self.assertEqual(fired, ["record"])

            # Release F6 and press again -> fires a second time
            state[0x75] = False
            time.sleep(0.02)
            state[0x75] = True
            time.sleep(0.03)
            self.assertEqual(fired, ["record", "record"])
            state[0x75] = False

            # Pressing Caps Lock (0x14) alone without Alt (0x12) must not trigger alt+caps lock
            state[0x14] = True
            time.sleep(0.03)
            self.assertEqual(fired, ["record", "record"])

            # Release Caps Lock, hold Alt + press Caps Lock -> fires "window"
            state[0x14] = False
            time.sleep(0.02)
            state[0x12] = True
            state[0x14] = True
            self.assertTrue(done.wait(0.5))
            self.assertEqual(fired, ["record", "record", "window"])
        finally:
            hk.clear()
        self.assertFalse(hk._thread and hk._thread.is_alive())

    def test_theme_no_activate_uses_get_ancestor_and_topmost(self):
        class FakeUser32:
            def __init__(self):
                self.calls = []
                self.GetWindowLongPtrW = mock.MagicMock(return_value=0)
                self.SetWindowLongPtrW = mock.MagicMock(return_value=0)
                self.GetWindowLongW = self.GetWindowLongPtrW
                self.SetWindowLongW = self.SetWindowLongPtrW

            def GetParent(self, hwnd):
                self.calls.append(("GetParent", hwnd))
                return 9999

            def GetAncestor(self, hwnd, flags):
                self.calls.append(("GetAncestor", hwnd, flags))
                return 4321

            def SetWindowPos(self, hwnd, insert_after, x, y, cx, cy, flags):
                self.calls.append(("SetWindowPos", hwnd, insert_after, flags))
                return 1

        fake_user32 = FakeUser32()
        fake_windll = types.SimpleNamespace(user32=fake_user32)

        class FakeWindow:
            def update_idletasks(self):
                pass

            def winfo_id(self):
                return 1234

        with mock.patch.object(theme.sys, "platform", "win32"), \
             mock.patch.object(ctypes, "windll", fake_windll, create=True):
            theme.no_activate(FakeWindow())

        self.assertNotIn(("GetParent", 1234), fake_user32.calls)
        self.assertIn(("GetAncestor", 1234, 2), fake_user32.calls)
        set_pos_calls = [c for c in fake_user32.calls if c[0] == "SetWindowPos"]
        self.assertTrue(set_pos_calls)
        self.assertEqual(set_pos_calls[0][1], 4321)
        # SWP_FRAMECHANGED (0x0020) must be passed when updating styles
        self.assertTrue(set_pos_calls[0][3] & 0x0020)

    def test_theme_prepare_overlay_configures_64bit_signatures_and_detaches_owner(self):
        fake_user32 = types.SimpleNamespace(
            GetAncestor=mock.MagicMock(return_value=0x10000004321),
            GetWindowLongPtrW=mock.MagicMock(return_value=0),
            SetWindowLongPtrW=mock.MagicMock(return_value=0),
            SetWindowPos=mock.MagicMock(return_value=1),
            ShowWindow=mock.MagicMock(return_value=1),
            SetWindowDisplayAffinity=mock.MagicMock(return_value=1),
        )
        fake_windll = types.SimpleNamespace(user32=fake_user32)

        class FakeWindow:
            def update_idletasks(self):
                pass

            def winfo_id(self):
                return 0x10000001234

        win = FakeWindow()
        with mock.patch.object(theme.sys, "platform", "win32"), \
             mock.patch.object(ctypes, "windll", fake_windll, create=True):
            theme.prepare_overlay(win)
            theme.show_overlay(win, 50, 10)
            theme.keep_overlay_topmost(win)
            theme.exclude_from_capture(win)

        self.assertEqual(fake_user32.GetAncestor.restype, ctypes.wintypes.HWND)
        self.assertEqual(fake_user32.GetWindowLongPtrW.restype, ctypes.c_ssize_t)
        self.assertEqual(fake_user32.SetWindowLongPtrW.restype, ctypes.c_ssize_t)
        self.assertEqual(fake_user32.SetWindowPos.argtypes[0], ctypes.wintypes.HWND)
        self.assertEqual(fake_user32.ShowWindow.argtypes[0], ctypes.wintypes.HWND)
        self.assertEqual(fake_user32.SetWindowDisplayAffinity.argtypes[0], ctypes.wintypes.HWND)
        # Owner detached via GWLP_HWNDPARENT (-8) -> 0 using full 64-bit HWND
        fake_user32.SetWindowLongPtrW.assert_any_call(0x10000004321, -8, 0)


if __name__ == "__main__":
    unittest.main()
