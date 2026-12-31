import argparse
import json
import pathlib
import signal
import tempfile
import unittest
from unittest import mock
import numpy as np

from adb_discovery import DetectedDevice
from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum


class _Job:
    def __init__(self, ok: bool, val=None) -> None:
        self.succeeded = ok
        self.done = True
        self._val = val

    def wait(self):
        return self

    def get(self):
        return self._val


class _StubCtrl:
    def __init__(self, img: np.ndarray | None, connected: bool = True) -> None:
        self.connected = connected
        self._img = img
        self.uuid = "stub-uuid"
        self.resolution = (1280, 720)

    def post_connection(self):
        return _Job(self.connected)

    def post_screencap(self):
        return _Job(self._img is not None, self._img)


class TestScreenshotCheckAndMenuCli(unittest.TestCase):
    def test_validate_screenshot_valid_16_9(self) -> None:
        from main import validate_screenshot

        img = np.full((720, 1280, 3), 120, dtype=np.uint8)
        report = validate_screenshot(img, elapsed_ms=42.5, method_name="RawWithGzip")
        self.assertTrue(report.ok)
        self.assertTrue(report.is_16_9)
        self.assertFalse(report.is_black)
        self.assertEqual((report.width, report.height), (1280, 720))
        self.assertEqual(report.warnings, [])

    def test_validate_screenshot_rejects_black_and_empty(self) -> None:
        from main import validate_screenshot

        black = np.zeros((720, 1280, 3), dtype=np.uint8)
        r_black = validate_screenshot(black)
        self.assertFalse(r_black.ok)
        self.assertTrue(r_black.is_black)

        r_none = validate_screenshot(None)
        self.assertFalse(r_none.ok)

    def test_validate_screenshot_warns_non_16_9(self) -> None:
        from main import validate_screenshot

        img_4_3 = np.full((1200, 1600, 3), 100, dtype=np.uint8)
        report = validate_screenshot(img_4_3)
        self.assertTrue(report.ok)
        self.assertFalse(report.is_16_9)
        self.assertTrue(any("16:9" in w for w in report.warnings))

    def test_capture_with_fallback_retries_when_first_frame_is_black(self) -> None:
        from main import capture_with_fallback

        dev = DetectedDevice(
            "LDPlayer",
            "adb.exe",
            "emulator-5554",
            int(MaaAdbScreencapMethodEnum.Default),
            int(MaaAdbInputMethodEnum.Default),
            {},
            "auto",
        )
        black = np.zeros((720, 1280, 3), dtype=np.uint8)
        good = np.full((720, 1280, 3), 90, dtype=np.uint8)
        seen_methods: list[int] = []

        def factory(adb_path, address, adb_cfg):
            m = int(adb_cfg["screencap_methods"])
            seen_methods.append(m)
            return _StubCtrl(good if m == int(MaaAdbScreencapMethodEnum.RawWithGzip) else black)

        _ctrl, img, report = capture_with_fallback(dev, {}, controller_factory=factory)
        self.assertTrue(report.ok)
        self.assertEqual(report.method_name, "RawWithGzip")
        self.assertEqual(img.shape, (720, 1280, 3))
        self.assertGreaterEqual(len(seen_methods), 2)

    def test_parse_args_no_args_defaults_to_menu(self) -> None:
        from main import parse_args

        args = parse_args([])
        self.assertTrue(args.menu)
        self.assertFalse(args.run)

    def test_parse_args_check_screenshot_and_detect_flags(self) -> None:
        from main import parse_args

        a1 = parse_args(["--check-screenshot", "--open", "--device-index", "1"])
        self.assertTrue(a1.check_screenshot)
        self.assertTrue(a1.open)
        self.assertEqual(a1.device_index, 1)

        a2 = parse_args(["--detect-adb", "--save-adb"])
        self.assertTrue(a2.detect_adb)
        self.assertTrue(a2.save_adb)

    def test_screencap_method_name_handles_bitmasks_and_unsigned_ulong(self) -> None:
        from main import _screencap_method_name

        # Unsigned 64-bit representation of Default (-57 & 0xFFFFFFFFFFFFFFFF)
        unsigned_default = int(MaaAdbScreencapMethodEnum.Default) & 0xFFFFFFFFFFFFFFFF
        self.assertEqual(_screencap_method_name(unsigned_default), "Default")

        # Combined bitmask (e.g. RawWithGzip | Encode | EmulatorExtras)
        combined = (
            int(MaaAdbScreencapMethodEnum.RawWithGzip)
            | int(MaaAdbScreencapMethodEnum.Encode)
            | int(MaaAdbScreencapMethodEnum.EmulatorExtras)
        )
        name = _screencap_method_name(combined)
        self.assertIn("EmulatorExtras", name)
        self.assertIn("RawWithGzip", name)
        self.assertIn("Encode", name)

    def test_connect_controller_explicit_device_index_does_not_fallback_to_other_emulator(self) -> None:
        from main import connect_controller

        d0 = DetectedDevice("LDPlayer", "adb0", "emulator-5554", 0, 0, {}, "toolkit")
        d1 = DetectedDevice("MuMu12", "adb1", "127.0.0.1:16384", 0, 0, {}, "toolkit")
        tried: list[str] = []

        def fake_create(adb_path, address, _cfg):
            tried.append(address)
            return _StubCtrl(None, connected=(address == "emulator-5554"))

        with mock.patch("main.discover_adb_devices", return_value=[d0, d1]), mock.patch(
            "main.create_controller", side_effect=fake_create
        ):
            with self.assertRaises(RuntimeError):
                connect_controller({"adb": {}}, try_fallbacks=True, device_index=1)
        self.assertEqual(tried, ["127.0.0.1:16384"])

    def test_cmd_menu_saving_non_first_device_targets_saved_device(self) -> None:
        from main import cmd_menu, parse_args

        d0 = DetectedDevice("LDPlayer", "adb0", "emulator-5554", 0, 0, {}, "toolkit")
        d1 = DetectedDevice("MuMu12", "adb1", "127.0.0.1:16384", 0, 0, {}, "toolkit")
        run_device_indices: list[int | None] = []

        def fake_discover(adb_cfg, **_kw):
            # Once MuMu12 is saved in config.json, discover puts explicit MuMu12 at index 0
            if adb_cfg.get("address") == "127.0.0.1:16384":
                return [d1, d0]
            return [d0, d1]

        def fake_run(run_args, _cfg):
            run_device_indices.append(run_args.device_index)
            return 0

        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            cfg_data = {"adb": {"adb_path": "auto", "address": "auto"}, "runtime": {"debug_dir": td}}
            cfg_path.write_text(json.dumps(cfg_data), encoding="utf-8")

            args = parse_args(["--config", str(cfg_path), "--menu"])
            # User picks [3] -> [2] (select & save #2 = MuMu12), then [1] (start farm), then [0] (exit)
            inputs = iter(["3", "2", "2", "1", "0"])
            from adb_discovery import select_device as real_select_device

            with mock.patch("main.Toolkit.init_option"), mock.patch(
                "main.discover_adb_devices", side_effect=fake_discover
            ), mock.patch("main.cmd_run", side_effect=fake_run), mock.patch(
                "main.select_device",
                side_effect=lambda devs, interactive=False, device_index=None: real_select_device(
                    devs, interactive=interactive, device_index=device_index, input_fn=lambda _p="": next(inputs)
                ),
            ), mock.patch(
                "builtins.input", side_effect=lambda _prompt="": next(inputs)
            ):
                rc = cmd_menu(args, cfg_data)

            self.assertEqual(rc, 0)
            # After saving MuMu12 (now index 0), running farm must target index 0 (or None -> index 0), NOT 1!
            self.assertEqual(len(run_device_indices), 1)
            self.assertIn(run_device_indices[0], (0, None))

    def test_cmd_menu_catches_cmd_run_runtime_error_and_stays_open(self) -> None:
        from main import cmd_menu, parse_args

        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            cfg_data = {"adb": {"adb_path": "auto", "address": "auto"}, "runtime": {"debug_dir": td}}
            cfg_path.write_text(json.dumps(cfg_data), encoding="utf-8")

            args = parse_args(["--config", str(cfg_path), "--menu"])
            inputs = iter(["1", "0"])
            with mock.patch("main.Toolkit.init_option"), mock.patch(
                "main.discover_adb_devices", return_value=[]
            ), mock.patch("main.cmd_run", side_effect=RuntimeError("No emulator")), mock.patch(
                "builtins.input", side_effect=lambda _prompt="": next(inputs)
            ):
                rc = cmd_menu(args, cfg_data)
            self.assertEqual(rc, 0)

    def test_cmd_run_restores_signal_handlers_on_exit(self) -> None:
        from main import cmd_run, parse_args

        prev_int = signal.getsignal(signal.SIGINT)
        prev_term = signal.getsignal(signal.SIGTERM)

        with tempfile.TemporaryDirectory() as td:
            cfg = {
                "adb": {"adb_path": "auto", "address": "auto"},
                "is7": {"max_runs": 1, "package": "com.YoStarEN.Arknights"},
                "runtime": {
                    "resource_dir": str(pathlib.Path(__file__).resolve().parent.parent / "resource"),
                    "floor1_map_templates": str(
                        pathlib.Path(__file__).resolve().parent.parent / "resource" / "map" / "floor1_templates.json"
                    ),
                    "debug_dir": td,
                },
            }
            args = parse_args(["--run", "--max-runs", "1"])

            class _FakeTasker:
                running = False
                def bind(self, *_a): return True
                def add_sink(self, *_a): pass
                def add_context_sink(self, *_a): pass
                def post_task(self, *_a): return _Job(True)
                def clear_cache(self): pass

            fake_ctrl = _StubCtrl(None, connected=True)
            fake_ctrl.set_screenshot_target_short_side = lambda _n: None

            with mock.patch("main.Toolkit.init_option"), mock.patch(
                "main.connect_controller", return_value=(fake_ctrl, "adb", "emulator-5554")
            ), mock.patch("main.Tasker", return_value=_FakeTasker()), mock.patch(
                "main.is_arknights_foreground", return_value=True
            ):
                rc = cmd_run(args, cfg)

        self.assertEqual(rc, 0)
        self.assertIs(signal.getsignal(signal.SIGINT), prev_int)
        self.assertIs(signal.getsignal(signal.SIGTERM), prev_term)


if __name__ == "__main__":
    unittest.main()
