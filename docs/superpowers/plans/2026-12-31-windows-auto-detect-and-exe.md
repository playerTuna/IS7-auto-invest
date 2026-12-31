# Windows Zero-Config Launcher, MAA-Style ADB/Screenshot Check & EXE Packaging Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enable any Windows user to run `IS7-auto-invest` with zero WSL and zero manual ADB configuration via a single auto-bootstrapping `start_farm.bat` or standalone PyInstaller `.exe`, complete with MAA-style emulator/ADB auto-detection and screenshot verification.

**Architecture:** Extract emulator/ADB discovery and cross-platform path resolution into a focused `adb_discovery.py` module backed by `maafw==6.0.0`'s `Toolkit.find_adb_devices()` plus common-path fallback scanning. Wire `main.py` to use `get_app_root()` (PyInstaller `sys.frozen`-safe), add MAA-style screenshot validation with automatic screencap fallback, and expose a compact 3-option interactive menu as the default when launched with no arguments (shared by `start_farm.bat` and `IS7-Auto-Invest.exe`). Package standalone Windows releases via `scripts/build_exe.ps1` (`--onedir`) and `.github/workflows/build-windows.yml`.

**Tech Stack:** Python 3.10+ (tested on 3.14), `maafw==6.0.0`, `numpy`, Windows Batch (`start_farm.bat`), PowerShell + PyInstaller (`scripts/build_exe.ps1`), GitHub Actions (`windows-latest`), `unittest`.

**Spec:** [docs/superpowers/specs/2026-12-31-windows-auto-detect-and-exe-design.md](../specs/2026-12-31-windows-auto-detect-and-exe-design.md)

## Global Constraints

- Dependencies remain strictly `maafw==6.0.0` and `numpy` in `requirements.txt` (no OpenCV, no Pillow, no Qt/GUI frameworks).
- Preserve all existing CLI flags (`--check-adb`, `--capture`, `--run`, `--max-runs`, `--roi`, `--debug`, `--adb-path`, `--address`, `--config`) and keep WSL/Linux development compatibility intact.
- `config.json` defaults must be portable (`"adb_path": "auto"`, `"address": "auto"`, `"screencap_methods": "Default"`, `"input_methods": "Default"`) with no hardcoded user-specific paths (`/mnt/f/...`, `C:\Users\votie\...`).
- On WSL when invoking Windows `adb.exe`, automatically default to `RawWithGzip` + `AdbShell` unless explicitly overridden.
- PyInstaller packaging uses `--onedir` (not `--onefile`) so `config.json`, `resource/`, and `debug/` remain external and editable next to `IS7-Auto-Invest.exe`.
- Interactive menu stays compact: `[1]` Auto-Farm (default on Enter), `[2]` Auto-Detect & Check Screenshot (opens image), `[3]` Test 1 run / Select Emulator, `[0]` Exit.

## Review Focus

- Configured `adb_path` in `config.json` points to a non-existent file (e.g., user moved LDPlayer) -> must warn and fall back seamlessly to `Toolkit.find_adb_devices()` + common-path scan instead of crashing.
- Running under WSL with a Windows `adb.exe` vs running natively on Windows -> WSL must force `RawWithGzip` + `AdbShell` to avoid Linux-path push failures, while native Windows preserves `Toolkit.find_adb_devices()`'s optimal methods.
- Multiple emulator instances running simultaneously -> `discover_adb_devices()` must deduplicate `(adb_path, address)` entries, and `select_device()` must handle out-of-range `--device-index` cleanly without crashing.
- Screencap returning an all-black frame (`mean < 5.0`) or non-16:9 aspect ratio (e.g., `1600x1200` 4:3) -> `capture_with_fallback()` must retry fallback screencap methods on black frames, and `validate_screenshot()` must clearly flag black frames as invalid and non-16:9 as aspect-ratio warnings.
- Launching `main.py` or `IS7-Auto-Invest.exe` with zero CLI arguments (double-click) or in `sys.frozen` mode -> must open the interactive menu instead of failing argparse, and must resolve `PROJECT_ROOT` to `sys.executable`'s parent directory when frozen.

---

### Task 1: Cross-Platform ADB & Emulator Auto-Discovery (`adb_discovery.py`)

**Files:**
- Create: `adb_discovery.py`
- Test: `tests/test_adb_discovery.py`

**Interfaces:**
- Consumes: `maa.toolkit.Toolkit.find_adb_devices`, `maa.define.MaaAdbScreencapMethodEnum`, `maa.define.MaaAdbInputMethodEnum`
- Produces:
  - `DetectedDevice(name: str, adb_path: str, address: str, screencap_methods: int, input_methods: int, config: dict[str, Any], source: str)` (dataclass)
  - `get_app_root(module_file: str | pathlib.Path | None = None) -> pathlib.Path`
  - `is_windows() -> bool`
  - `is_wsl() -> bool`
  - `scan_common_emulator_adb_paths(windows_mode: bool | None = None) -> list[str]`
  - `discover_adb_devices(adb_cfg: dict[str, Any], cli_adb_path: str | None = None, cli_address: str | None = None, finder: Callable[[str | None], list[Any]] | None = None, windows_mode: bool | None = None, wsl_mode: bool | None = None) -> list[DetectedDevice]`
  - `select_device(devices: list[DetectedDevice], interactive: bool = False, device_index: int | None = None, input_fn: Callable[[str], str] = input) -> DetectedDevice`
  - `save_adb_to_config(config_path: pathlib.Path, device: DetectedDevice | None) -> None` (`None` resets to `"auto"`)

- [ ] **Step 1: Write failing tests in `tests/test_adb_discovery.py`**

Cover all behaviors and Review Focus items 1–3 & 5 (`get_app_root` normal vs mocked `sys.frozen`; `discover_adb_devices` using native `Toolkit.find_adb_devices(None)` on Windows; missing configured `adb_path` falling back to auto-discovery; WSL `.exe` forcing `RawWithGzip` + `AdbShell` while native Windows preserves device methods; deduplication of duplicate `(adb_path, address)` entries; `select_device` with single device, interactive choice, and out-of-range `device_index` raising `ValueError`; `save_adb_to_config` persisting device and resetting to `"auto"`).

```python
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
```

- [ ] **Step 2: Run test to verify it fails (RED)**

Run: `.venv/bin/python -m unittest tests/test_adb_discovery.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'adb_discovery'`.

- [ ] **Step 3: Implement `adb_discovery.py`**

Implement `DetectedDevice`, `get_app_root`, `is_windows`, `is_wsl`, `resolve_adb_enum`, `scan_common_emulator_adb_paths`, `discover_adb_devices`, `select_device`, and `save_adb_to_config`.
- Common emulator relative patterns across drives `C, D, E, F`:
  - `LDPlayer/LDPlayer14/adb.exe`, `LDPlayer/LDPlayer9/adb.exe`, `LDPlayer/LDPlayer4.0/adb.exe`
  - `Program Files/Netease/MuMuPlayerGlobal-12.0/shell/adb.exe`, `Program Files/Netease/MuMu Player 12/shell/adb.exe`, `MuMuPlayerGlobal-12.0/shell/adb.exe`
  - `Program Files/BlueStacks_nxt/HD-Adb.exe`
  - `Program Files (x86)/Nox/bin/nox_adb.exe`, `Nox/bin/nox_adb.exe`
  - `Program Files/Microvirt/MEmu/adb.exe`
- In `discover_adb_devices`:
  1. Check explicit CLI/config `adb_path` & `address` (ignoring `"auto"` or empty strings); if `adb_path` is an explicit path that does not exist on disk and isn't on `PATH`, log a warning and skip it rather than aborting.
  2. Call `finder(None)` (default `Toolkit.find_adb_devices`) on Windows (or Linux native) to get live running emulators with native `screencap_methods`, `input_methods`, and `config`.
  3. If no devices found yet (e.g., WSL where `finder(None)` only sees Linux processes, or Windows emulator not auto-discovered), scan `fallback_windows_adb_paths` + `scan_common_emulator_adb_paths()` and call `finder(adb_bin)` on each existing binary (plus append `(adb_bin, "emulator-5554")` / `(adb_bin, "127.0.0.1:5555")` as direct candidates if `finder(adb_bin)` returns empty).
  4. Apply WSL `.exe` rule: when `wsl_mode` is `True` and `adb_path.lower().endswith(".exe")`, override `Default` screencap/input with `RawWithGzip` + `AdbShell`.
  5. Deduplicate by `(str(adb_path).lower(), address)`.

- [ ] **Step 4: Run test to verify it passes (GREEN)**

Run: `.venv/bin/python -m unittest tests/test_adb_discovery.py -v`
Expected: `Ran 6 tests ... OK`.

- [ ] **Step 5: Commit**

```bash
git add adb_discovery.py tests/test_adb_discovery.py
git commit -m "feat: add cross-platform MAA-style ADB and emulator auto-discovery"
```

---

### Task 2: MAA-Style Screenshot Check, Portable Config & Interactive Menu (`main.py`, `config.json`)

**Files:**
- Modify: `main.py`
- Modify: `config.json`
- Test: `tests/test_screenshot_check.py`

**Interfaces:**
- Consumes: `adb_discovery.DetectedDevice`, `get_app_root`, `is_windows`, `is_wsl`, `discover_adb_devices`, `select_device`, `save_adb_to_config`
- Produces:
  - `ScreenshotReport(ok: bool, width: int, height: int, aspect_ratio: float, is_16_9: bool, mean_luminance: float, is_black: bool, elapsed_ms: float, method_name: str, warnings: list[str])` (dataclass in `main.py`)
  - `validate_screenshot(img: np.ndarray | None, elapsed_ms: float = 0.0, method_name: str = "Default") -> ScreenshotReport`
  - `capture_with_fallback(device: DetectedDevice, adb_cfg: dict[str, Any], controller_factory=create_controller) -> tuple[Any, np.ndarray, ScreenshotReport]`
  - `open_image_file(path: pathlib.Path) -> bool`
  - CLI modes in `parse_args()`: `--run`, `--check-adb`, `--check-screenshot`, `--detect-adb`, `--capture SLOT`, `--menu` (default when no mode flag passed), plus `--open`, `--save-adb`, `--device-index INT`.
  - `cmd_detect_adb(args, cfg) -> int`, `cmd_check_screenshot(args, cfg) -> int`, `cmd_menu(args, cfg) -> int`.

- [ ] **Step 1: Write failing tests in `tests/test_screenshot_check.py`**

Cover Review Focus items 4 & 5:
- `validate_screenshot` with normal `1280x720` colorful image (`ok=True`, `is_16_9=True`, `is_black=False`, `warnings=[]`).
- `validate_screenshot` with all-black `1280x720` image (`ok=False`, `is_black=True`).
- `validate_screenshot` with non-16:9 `1600x1200` image (`ok=True`, `is_16_9=False`, non-empty `warnings` mentioning `16:9`).
- `validate_screenshot` with `None` or empty array (`ok=False`).
- `capture_with_fallback` retrying `RawWithGzip` when initial screencap returns a black frame and returning the valid frame + updated `method_name`.
- `parse_args([])` (zero arguments — simulating double-clicking `.exe`) defaulting to `menu=True` without raising `SystemExit`.
- `parse_args(["--check-screenshot", "--open"])` and `parse_args(["--detect-adb", "--save-adb"])`.
- `PROJECT_ROOT` in `main.py` resolved via `get_app_root`.

```python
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
```

- [ ] **Step 2: Run test to verify it fails (RED)**

Run: `.venv/bin/python -m unittest tests/test_screenshot_check.py -v`
Expected: FAIL (`ImportError: cannot import name 'validate_screenshot' from 'main'`).

- [ ] **Step 3: Implement `ScreenshotReport`, `validate_screenshot`, `capture_with_fallback`, `open_image_file`, updated `connect_controller`, CLI flags & interactive `cmd_menu` in `main.py`, and update `config.json` to portable `"auto"` defaults**

Key details:
- `PROJECT_ROOT = get_app_root(__file__)`.
- `connect_controller(cfg, cli_adb_path=None, cli_address=None, try_fallbacks=True, device_index=None, interactive=False)` uses `discover_adb_devices()` (returning `(controller, adb_path, address)` as before so all existing callers stay compatible) and also expose `connect_detected_device(device, adb_cfg)` for screenshot check & menu.
- `validate_screenshot(img, elapsed_ms=0.0, method_name="Default")`: checks `img is not None and img.size > 0 and img.ndim == 3`, computes `h, w = img.shape[:2]`, `aspect = w / h`, `is_16_9 = abs(aspect - (16.0 / 9.0)) <= 0.03`, `mean_lum = float(img.mean())`, `is_black = mean_lum < 5.0`, `ok = not is_black`.
- `capture_with_fallback`: tries device's configured method first; if connection/screencap fails or `report.is_black`, retries `RawWithGzip`, `Encode`, `RawByNetcat` (skipping duplicates) until a valid non-black frame is captured.
- `cmd_check_adb` delegates to `cmd_check_screenshot` (preserving `--check-adb` 100% while upgrading it with latency, 16:9, non-black, Arknights foreground checks, and `--open` preview!).
- `cmd_menu`:
  - Auto-detects emulators on entry and displays the active emulator banner.
  - Compact loop:
    - `[1] Start Auto-Farm IS7 (Default - press Enter)`
    - `[2] Auto-Detect Emulator & Check Screenshot (MAA-style + open image)`
    - `[3] Test 1 Farm Cycle (--max-runs 1) / Select Emulator` (sub-prompt: `1` = run 1 cycle, `2` = pick/save emulator or reset to `auto`)
    - `[0] Exit`
- Update `config.json`: `"adb_path": "auto"`, `"address": "auto"`, `"screencap_methods": "Default"`, `"input_methods": "Default"`, `"fallback_windows_adb_paths": []`, remove hardcoded `"maa_install_dir": "/mnt/c/Users/votie/..."` (set `""`).

- [ ] **Step 4: Run full unit test suite to verify GREEN**

Run: `.venv/bin/python -m py_compile adb_discovery.py main.py is7_navigator.py && .venv/bin/python -m unittest discover -s tests -v`
Expected: All existing 9 tests + 6 discovery tests + 6 screenshot/CLI tests (`21` total) PASS.

- [ ] **Step 5: Commit**

```bash
git add main.py config.json tests/test_screenshot_check.py
git commit -m "feat: add MAA-style screenshot check, portable auto-config, and unified interactive menu"
```

---

### Task 3: Windows 1-Click Launcher, EXE Build Pipeline & Documentation

**Files:**
- Modify: `start_farm.bat`
- Create: `scripts/build_exe.ps1`
- Create: `.github/workflows/build-windows.yml`
- Modify: `.gitignore`
- Modify: `README.md`
- Test: `tests/test_packaging_artifacts.py`

**Interfaces:**
- Consumes: `main.py` (`--menu`, `--run`, `--check-screenshot`, `get_app_root()`), `requirements.txt`, `config.json`
- Produces:
  - Pure Windows `start_farm.bat` (CRLF, zero `wsl.exe`, auto-bootstraps `.venv-win` + optional `winget` Python 3.12 install, runs `main.py --menu %*`).
  - `scripts/build_exe.ps1` (PyInstaller `--onedir --console --name IS7-Auto-Invest --collect-all maa main.py` -> copies `resource/`, `config.json`, `README.md` -> compresses `dist/IS7-Auto-Invest-win64.zip`).
  - `.github/workflows/build-windows.yml` (runs `unittest` + `scripts/build_exe.ps1` on `windows-latest` for `workflow_dispatch` and `v*` tags; uploads artifact and attaches Release zip on tags).
  - Updated `README.md` prioritizing 0-install Windows Release `.zip`/`.exe` and 1-click `start_farm.bat`, plus MAA-style ADB/Screenshot check and Structural Principle documentation.

- [ ] **Step 1: Write failing test in `tests/test_packaging_artifacts.py`**

Assert:
- `start_farm.bat` exists, uses CRLF (`\r\n`), does NOT invoke `wsl.exe`, creates/uses `.venv-win`, and runs `main.py`.
- `config.json` has `"adb_path": "auto"`, `"address": "auto"`, and contains no hardcoded `/mnt/` or `votie` paths.
- `scripts/build_exe.ps1` exists and contains `--onedir`, `--collect-all maa`, `IS7-Auto-Invest`, and `Compress-Archive`.
- `.github/workflows/build-windows.yml` exists and runs on `windows-latest` with `unittest` and `build_exe.ps1`.
- `.gitignore` ignores `.venv-win/`, `build/`, `dist/`, and `*.spec`.

```python
import json
import pathlib
import unittest

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestPackagingArtifacts(unittest.TestCase):
    def test_start_farm_bat_is_pure_windows_crlf(self) -> None:
        raw = (PROJECT_ROOT / "start_farm.bat").read_bytes()
        self.assertIn(b"\r\n", raw)
        text = raw.decode("utf-8")
        self.assertNotIn("wsl.exe", text.lower())
        self.assertIn(".venv-win", text)
        self.assertIn("main.py", text)

    def test_config_json_is_portable_auto(self) -> None:
        raw = (PROJECT_ROOT / "config.json").read_text(encoding="utf-8")
        self.assertNotIn("/mnt/", raw)
        self.assertNotIn("votie", raw.lower())
        cfg = json.loads(raw)
        self.assertEqual(cfg["adb"]["adb_path"], "auto")
        self.assertEqual(cfg["adb"]["address"], "auto")

    def test_exe_build_script_and_workflow_exist(self) -> None:
        ps1 = (PROJECT_ROOT / "scripts" / "build_exe.ps1").read_text(encoding="utf-8")
        self.assertIn("--onedir", ps1)
        self.assertIn("--collect-all maa", ps1)
        self.assertIn("IS7-Auto-Invest", ps1)
        self.assertIn("Compress-Archive", ps1)

        wf = (PROJECT_ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
        self.assertIn("windows-latest", wf)
        self.assertIn("unittest", wf)
        self.assertIn("build_exe.ps1", wf)

    def test_gitignore_excludes_windows_build_artifacts(self) -> None:
        gi = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in (".venv-win/", "build/", "dist/", "*.spec"):
            self.assertIn(entry, gi)
```

- [ ] **Step 2: Run test to verify it fails (RED)**

Run: `.venv/bin/python -m unittest tests/test_packaging_artifacts.py -v`
Expected: FAIL (`start_farm.bat` still contains `wsl.exe`, `build_exe.ps1` missing).

- [ ] **Step 3: Implement `start_farm.bat`, `scripts/build_exe.ps1`, `.github/workflows/build-windows.yml`, `.gitignore`, and update `README.md`**

- `start_farm.bat` (saved with `\r\n` CRLF):
  - `setlocal EnableExtensions` + `cd /d "%~dp0"`.
  - If `.venv-win\Scripts\python.exe` exists -> run it directly.
  - Otherwise find real Windows Python (`py -3 -c "import sys; print(sys.executable)"` then `python -c "import sys; print(sys.executable)"` ensuring not Store stub). If missing, prompt `[Y/N]` to run `winget install -e --id Python.Python.3.12 --scope user` or show `https://www.python.org/downloads/`.
  - Create `.venv-win`, install `requirements.txt`, then run `.venv-win\Scripts\python.exe main.py %*` (when no args passed, `main.py` opens the interactive menu automatically!).
- `scripts/build_exe.ps1`: builds `dist\IS7-Auto-Invest\IS7-Auto-Invest.exe` via PyInstaller `--onedir --console --name IS7-Auto-Invest --collect-all maa main.py`, copies `resource\`, `config.json`, `README.md` alongside the `.exe`, and zips to `dist\IS7-Auto-Invest-win64.zip`.
- `.github/workflows/build-windows.yml`: runs on `windows-latest` with Python 3.12, runs `python -m unittest discover -s tests -v`, executes `scripts/build_exe.ps1`, uploads artifact `IS7-Auto-Invest-win64.zip`, and publishes GitHub Release on `v*` tag pushes via `softprops/action-gh-release@v2`.
- Update `.gitignore` to add `.venv-win/`, `build/`, `dist/`, `*.spec`.
- Update `README.md` to lead with **Cách 1: Tải bản Release `.exe` (0 bước cài đặt)** and **Cách 2: Tải Source code & bấm đúp `start_farm.bat` (Windows, không cần WSL)**, document MAA-style `--detect-adb` & `--check-screenshot`, keep full **Structural Principle** & Floor 1 map guide, and add section on building `.exe` locally (`scripts/build_exe.ps1`) or via GitHub Actions.

- [ ] **Step 4: Run full unit test suite to verify GREEN**

Run: `.venv/bin/python -m unittest discover -s tests -v`
Expected: All 25 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add start_farm.bat scripts/build_exe.ps1 .github/workflows/build-windows.yml .gitignore README.md tests/test_packaging_artifacts.py
git commit -m "feat: add pure-Windows auto-bootstrap launcher, PyInstaller EXE pipeline, and updated docs"
```

---

## Final Verification (Live + Full Suite)

- [ ] Run full compile & unit test suite:
  `.venv/bin/python -m py_compile adb_discovery.py main.py is7_navigator.py && .venv/bin/python -m unittest discover -s tests -v`
  Expected: `exit 0`, all tests `OK`.
- [ ] Run live auto-detect & screenshot check against running LDPlayer 14 from WSL (verifying portable `"auto"` config detects `/mnt/f/LDPlayer/LDPlayer14/adb.exe` + `emulator-5554`, applies `RawWithGzip` + `AdbShell`, captures valid `1280x720` non-black frame, and detects Arknights foreground):
  `.venv/bin/python main.py --detect-adb && .venv/bin/python main.py --check-screenshot`
  Expected: `exit 0`, prints detected LDPlayer device, `1280x720 (16:9)`, `Arknights foreground: True`, and saves `debug/screen.png`.
