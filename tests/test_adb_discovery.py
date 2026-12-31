import json
import pathlib
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum


class TestAdbDiscovery(unittest.TestCase):
    def test_get_app_root_normal_and_frozen(self) -> None:
        from adb_discovery import get_app_root

        normal = get_app_root(__file__)
        self.assertEqual(normal, pathlib.Path(__file__).resolve().parent)

        with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(
            sys, "executable", "/tmp/fake_dist/IS7-Auto-Invest.exe"
        ):
            frozen = get_app_root(__file__)
            self.assertEqual(frozen, pathlib.Path("/tmp/fake_dist").resolve())

    def test_discover_native_windows_uses_toolkit_and_deduplicates(self) -> None:
        from adb_discovery import discover_adb_devices

        fake_dev = SimpleNamespace(
            name="LDPlayer",
            adb_path=r"F:\LDPlayer\LDPlayer14\adb.exe",
            address="emulator-5554",
            screencap_methods=int(MaaAdbScreencapMethodEnum.EmulatorExtras),
            input_methods=int(MaaAdbInputMethodEnum.Maatouch),
            config={"extras": {"ld": {"path": r"F:\LDPlayer\LDPlayer14"}}},
        )
        calls: list[str | None] = []

        def fake_finder(specified_adb=None):
            calls.append(specified_adb)
            return [fake_dev, fake_dev]

        devices = discover_adb_devices(
            {"adb_path": "auto", "address": "auto"},
            finder=fake_finder,
            windows_mode=True,
            wsl_mode=False,
        )
        self.assertEqual(calls, [None])
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0].name, "LDPlayer")
        self.assertEqual(devices[0].screencap_methods, int(MaaAdbScreencapMethodEnum.EmulatorExtras))
        self.assertEqual(devices[0].input_methods, int(MaaAdbInputMethodEnum.Maatouch))

    def test_discover_wsl_forces_raw_with_gzip_and_adb_shell_for_exe(self) -> None:
        from adb_discovery import discover_adb_devices

        fake_dev = SimpleNamespace(
            name="LDPlayer",
            adb_path="/mnt/f/LDPlayer/LDPlayer14/adb.exe",
            address="emulator-5554",
            screencap_methods=int(MaaAdbScreencapMethodEnum.Default),
            input_methods=int(MaaAdbInputMethodEnum.Default),
            config={},
        )
        devices = discover_adb_devices(
            {
                "adb_path": "auto",
                "address": "auto",
                "screencap_methods": "Default",
                "input_methods": "Default",
            },
            finder=lambda _adb=None: [fake_dev],
            windows_mode=False,
            wsl_mode=True,
        )
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0].screencap_methods, int(MaaAdbScreencapMethodEnum.RawWithGzip))
        self.assertEqual(devices[0].input_methods, int(MaaAdbInputMethodEnum.AdbShell))

    def test_discover_falls_back_when_configured_adb_path_missing(self) -> None:
        from adb_discovery import discover_adb_devices

        fake_dev = SimpleNamespace(
            name="MuMu12",
            adb_path=r"C:\Program Files\Netease\MuMuPlayerGlobal-12.0\shell\adb.exe",
            address="127.0.0.1:16384",
            screencap_methods=int(MaaAdbScreencapMethodEnum.Default),
            input_methods=int(MaaAdbInputMethodEnum.Default),
            config={},
        )
        devices = discover_adb_devices(
            {"adb_path": "/nonexistent/moved/adb.exe", "address": "emulator-5554"},
            finder=lambda adb=None: [fake_dev] if adb is None else [],
            windows_mode=True,
            wsl_mode=False,
        )
        self.assertEqual(len(devices), 1)
        self.assertEqual(devices[0].name, "MuMu12")

    def test_select_device_interactive_and_out_of_range(self) -> None:
        from adb_discovery import DetectedDevice, select_device

        d1 = DetectedDevice("LDPlayer", "adb1", "emulator-5554", 0, 0, {}, "auto")
        d2 = DetectedDevice("MuMu12", "adb2", "127.0.0.1:16384", 0, 0, {}, "auto")

        self.assertEqual(select_device([d1]), d1)
        self.assertEqual(select_device([d1, d2], device_index=1), d2)
        self.assertEqual(select_device([d1, d2], interactive=True, input_fn=lambda _: "2"), d2)
        with self.assertRaises(ValueError):
            select_device([d1, d2], device_index=5)

    def test_save_adb_to_config_persist_and_reset_auto(self) -> None:
        from adb_discovery import DetectedDevice, save_adb_to_config

        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            cfg_path.write_text(json.dumps({"adb": {"adb_path": "auto", "address": "auto"}}), encoding="utf-8")

            dev = DetectedDevice("LDPlayer", r"F:\LDPlayer\LDPlayer14\adb.exe", "emulator-5554", 0, 0, {}, "auto")
            save_adb_to_config(cfg_path, dev)
            saved = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["adb"]["adb_path"], r"F:\LDPlayer\LDPlayer14\adb.exe")
            self.assertEqual(saved["adb"]["address"], "emulator-5554")

            save_adb_to_config(cfg_path, None)
            reset = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(reset["adb"]["adb_path"], "auto")
            self.assertEqual(reset["adb"]["address"], "auto")

    def test_explicit_config_preserves_toolkit_methods_and_extras(self) -> None:
        from adb_discovery import discover_adb_devices

        with tempfile.TemporaryDirectory() as td:
            fake_adb = pathlib.Path(td) / "adb.exe"
            fake_adb.write_bytes(b"")
            adb_str = str(fake_adb)

            tk_ld = SimpleNamespace(
                name="LDPlayer",
                adb_path=adb_str,
                address="emulator-5554",
                screencap_methods=int(MaaAdbScreencapMethodEnum.EmulatorExtras),
                input_methods=int(MaaAdbInputMethodEnum.Maatouch),
                config={"extras": {"ld": {"path": td}}},
            )
            tk_other = SimpleNamespace(
                name="MuMu12",
                adb_path=r"C:\MuMu\adb.exe",
                address="127.0.0.1:16384",
                screencap_methods=int(MaaAdbScreencapMethodEnum.Default),
                input_methods=int(MaaAdbInputMethodEnum.Default),
                config={},
            )

            devices = discover_adb_devices(
                {
                    "adb_path": adb_str,
                    "address": "emulator-5554",
                    "screencap_methods": "Default",
                    "input_methods": "Default",
                },
                finder=lambda adb=None: [tk_other, tk_ld] if adb is None else [],
                windows_mode=True,
                wsl_mode=False,
            )
            self.assertEqual(len(devices), 2)
            # Explicit device must stay first AND retain Toolkit's optimal methods & extras config
            self.assertEqual(devices[0].address, "emulator-5554")
            self.assertEqual(devices[0].name, "LDPlayer")
            self.assertEqual(devices[0].screencap_methods, int(MaaAdbScreencapMethodEnum.EmulatorExtras))
            self.assertEqual(devices[0].input_methods, int(MaaAdbInputMethodEnum.Maatouch))
            self.assertEqual(devices[0].config, {"extras": {"ld": {"path": td}}})


if __name__ == "__main__":
    unittest.main()
