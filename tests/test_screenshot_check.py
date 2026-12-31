import unittest
import numpy as np

from adb_discovery import DetectedDevice
from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum


class _Job:
    def __init__(self, ok: bool, val=None) -> None:
        self.succeeded = ok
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


if __name__ == "__main__":
    unittest.main()
