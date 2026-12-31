# Design: Windows-Native Zero-Config Launcher, MAA-Style ADB/Screenshot Check & EXE Packaging

**Date:** 2026-12-31  
**Status:** Proposed (awaiting user approval)  
**Scope:** Make `IS7-auto-invest` effortless for any Windows user (no WSL required), with MAA-style emulator/ADB auto-detection, MAA-style screenshot verification, a 1-file `.bat` auto-bootstrap launcher, and a clean Windows `.exe` packaging pipeline.

---

## 1. Intent & Why

The tool currently works reliably in the author's WSL + LDPlayer 14 setup, but other users cloning the repository face three friction points:
1. `start_farm.bat` calls `wsl.exe`, forcing Windows users to install WSL Ubuntu.
2. `config.json` hardcodes `/mnt/f/LDPlayer/LDPlayer14/adb.exe` and `emulator-5554`, requiring manual editing.
3. There is no MAA-style screenshot verification (auto-detect emulator, validate 16:9 aspect ratio & non-black frame, measure capture latency, and open the captured image for visual confirmation), nor a build pipeline for distributing a standalone Windows `.exe`.

**Goal:** Another Windows user should be able to either:
- **Source route:** Download repo -> open emulator & game -> double-click `start_farm.bat` (zero manual config, zero WSL, zero CLI typing).
- **Release route:** Download portable `.zip` -> extract -> open emulator & game -> double-click `IS7-Auto-Invest.exe` (zero Python installation required).

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **True Windows-native execution** (no WSL required) while keeping WSL/Linux compatibility intact for development.
- **MAA-style Emulator & ADB Auto-Detection** using `maafw==6.0.0`'s native `Toolkit.find_adb_devices()` plus fallback scanning of common emulator install paths (LDPlayer 9/14, MuMu 12, BlueStacks, Nox, MEmu) across drives `C:`–`F:`.
- **MAA-style Screenshot Check (`--check-screenshot` / upgraded `--check-adb`):**
  - Auto-detect emulator & connect.
  - Benchmark/validate screencap method (falling back cleanly if the default method fails or returns a black screen).
  - Verify image dimensions, **16:9 aspect ratio** (ideal `1280×720`), non-black luminance (`mean > 5.0`), and capture latency (`ms`).
  - Save `debug/screen.png` and open it in the default OS viewer when `--open` (or interactive menu `[2]`) is used.
- **Unified Interactive Menu inside `main.py`** (`--menu`, and default when launched with no CLI args — e.g., double-clicking `IS7-Auto-Invest.exe` or running `start_farm.bat`).
- **Single-file Windows Auto-Bootstrap (`start_farm.bat`)**: checks for Python 3 (offers 1-key `winget` install if missing), creates `.venv-win`, installs `requirements.txt`, and opens the menu.
- **PyInstaller `.exe` Packaging (`scripts/build_exe.ps1` + `.github/workflows/build-windows.yml`)**: builds a `--onedir` portable bundle (`IS7-Auto-Invest.exe` + external `resource/` & `config.json`) with proper frozen-path resolution (`sys.frozen`).
- **Updated `README.md`** covering Windows 1-click usage, EXE release usage, Structural Principle mechanics, and troubleshooting.

### Non-Goals
- Building a full Qt/Electron desktop GUI (keep a clean, instant-start console menu — zero extra heavy GUI dependencies, tiny footprint, easy to maintain).
- Bundling Android emulators or auto-launching/auto-logging into Arknights.

### Anti-Goals
- Breaking existing CLI flags (`--check-adb`, `--run`, `--max-runs`, `--capture`, `--debug`, `--adb-path`, `--address`) or breaking WSL execution.
- Hardcoding user-specific machine paths (like `F:\LDPlayer\LDPlayer14` or `C:\Users\votie\...`) as required defaults in `config.json`.
- Packing `resource/` inside a `--onefile` temp extractor (slow startup, breaks easy `config.json` / template edits, and triggers more antivirus false positives).

---

## 3. Approaches Considered

| Approach | User Steps (Windows) | Trade-offs |
| :--- | :--- | :--- |
| **1. Single `start_farm.bat` auto-bootstrap only** | Download repo -> open game -> double-click `start_farm.bat` | Cleanest source repo, no build artifacts; still needs Python (or 1-key `winget`). |
| **2. EXE / Portable `.zip` release only** | Download Release `.zip` -> extract -> double-click `.exe` | Zero Python needed; heavier (~150 MB), requires rebuild on each change, potential Defender warning on unsigned `.exe`. |
| **3. Both (`start_farm.bat` auto-bootstrap + PyInstaller `--onedir` build script & GitHub Actions workflow)** *(Selected)* | Source users use `start_farm.bat`; non-technical users use Release `.exe` `.zip` | Covers both GitHub source users and 0-install Release users with ONE shared interactive menu in `main.py`. |

---

## 4. Detailed Design

### 4.1 Frozen-Aware Path Resolution (`main.py`)
Add `get_app_root() -> pathlib.Path`:
- When `getattr(sys, "frozen", False)` is `True` (PyInstaller `.exe`): return `pathlib.Path(sys.executable).resolve().parent`.
- Otherwise: return `pathlib.Path(__file__).resolve().parent`.
- `PROJECT_ROOT = get_app_root()` ensures `config.json`, `resource/`, and `debug/` always live right next to `IS7-Auto-Invest.exe` (readable & editable by users).

### 4.2 Portable `config.json` Defaults & OS-Aware ADB Discovery
Update `config.json` defaults to portable auto-detection:
```json
{
  "adb": {
    "adb_path": "auto",
    "address": "auto",
    "screencap_methods": "Default",
    "input_methods": "Default",
    "default_port": 5555,
    "fallback_windows_adb_paths": [],
    "config": {}
  }
}
```
Create a dedicated, cleanly testable module `adb_discovery.py` with:
1. **`is_wsl() -> bool`** and **`is_windows() -> bool`** helpers.
2. **`discover_adb_devices(cfg, cli_adb_path=None, cli_address=None) -> list[DetectedDevice]`**:
   - **Priority 1 (Explicit override):** If CLI `--adb-path`/`--address` or non-`"auto"` `config.json` values are provided and valid, include them first.
   - **Priority 2 (Native MAA discovery):** Call `Toolkit.find_adb_devices()` (with `specified_adb=None` on Windows so MaaFramework scans running LDPlayer, MuMu, BlueStacks, Nox, MEmu processes natively and returns each device's `name`, `adb_path`, `address`, `screencap_methods`, `input_methods`, and `config` extras!).
   - **Priority 3 (Fallback emulator path scan):** If no running device was returned by `Toolkit.find_adb_devices()`, scan common emulator `adb.exe` locations across `C:`–`F:` (Windows format `C:\...` on Windows; `/mnt/c/...` on WSL) for LDPlayer (`LDPlayer9`, `LDPlayer14`, `LDPlayer4.0`), MuMu (`MuMuPlayerGlobal-12.0`, `MuMu Player 12`), BlueStacks (`HD-Adb.exe`), Nox (`nox_adb.exe`), MEmu (`adb.exe`), and query `Toolkit.find_adb_devices(found_adb)` on each found binary.
   - **WSL compatibility rule:** When `is_wsl()` is `True` and `adb_path` ends with `.exe`, automatically enforce `RawWithGzip` + `AdbShell` unless explicitly overridden (preventing the Linux-path push error). On native Windows, use the device's native `screencap_methods` / `input_methods` from `Toolkit.find_adb_devices()` (or `Default`).
3. **`select_device(devices, interactive=False, device_index=None) -> DetectedDevice`**:
   - If 1 device found -> select automatically.
   - If multiple found and `interactive=True` -> print numbered list (`[1] LDPlayer (emulator-5554)`, etc.) and let user pick.
   - Otherwise pick index `device_index` (default `0`).
4. **`save_adb_to_config(config_path, device)`**: Optional helper invoked from menu `[4]` or `--save-adb` to persist a chosen emulator into `config.json` (while keeping `"auto"` as the default so switching emulators works effortlessly).

### 4.3 MAA-Style Screenshot Check (`validate_screenshot` & `--check-screenshot`)
Upgrade `--check-adb` and add `--check-screenshot` (plus `--open` flag) backed by `validate_screenshot(img: np.ndarray) -> ScreenshotReport`:
1. **Capture & Fallback:** Attempt screencap with the device's configured method and measure elapsed `ms`. If screencap fails or produces an empty/black image, automatically retry safe fallback methods (`RawWithGzip`, `Encode`, `RawByNetcat`) and report which method succeeded.
2. **Quality Checks:**
   - **Resolution & Aspect Ratio:** Verify `width > 0 and height > 0` and check `abs((w / h) - (16 / 9)) <= 0.03`. Report `OK (1280x720, 16:9)` or `WARN: expected 16:9 (1280x720), got WxH`.
   - **Non-Black Frame:** Compute mean grayscale intensity (`float(img.mean())`). Warn if `< 5.0` (likely blank/black screencap method mismatch).
   - **Arknights Foreground Hint:** Run `is_arknights_foreground()` and display whether Arknights (`com.YoStarEN.Arknights`) is currently open in foreground.
3. **Save & Preview:** Save to `debug/screen.png`. When `--open` is passed (or triggered from menu `[2]`), open `debug/screen.png` via `os.startfile()` on Windows (or `explorer.exe` / `xdg-open` on WSL/Linux).

### 4.4 Unified Interactive Menu (`main.py --menu` / no-arg launch)
When `main.py` is run with `--menu` **or with no mode flags at all** (such as double-clicking `IS7-Auto-Invest.exe`):
- Run auto-detection once on startup and show the detected emulator summary banner.
- Present a clean 5-option menu:
  - `[1] Start Auto-Farm IS7 (infinite loop, Ctrl+C to stop)`
  - `[2] Auto-Detect Emulator & Check Screenshot (MAA-style + open image)`
  - `[3] Run 1 Test Farm Cycle (--max-runs 1)`
  - `[4] Select Emulator / Save ADB Config (or reset to auto)`
  - `[0] Exit`
- All existing non-interactive CLI flags (`--run`, `--check-adb`, `--check-screenshot`, `--detect-adb`, `--capture`, `--max-runs`, `--debug`, `--save-adb`, `--open`) remain 100% supported.

### 4.5 Windows 1-Click Auto-Bootstrap (`start_farm.bat`)
Replace the WSL-dependent `start_farm.bat` with a pure Windows batch launcher:
1. `cd /d "%~dp0"`
2. If `.venv-win\Scripts\python.exe` exists -> jump straight to launching `main.py --menu`.
3. Otherwise (first run):
   - Locate Windows Python (`py -3` or `python`, verifying not the empty Microsoft Store stub).
   - If Python is missing, offer to run `winget install -e --id Python.Python.3.12 --scope user` (with clear fallback link to `python.org`).
   - Create `.venv-win`, upgrade `pip`, install `requirements.txt`.
4. Run `.venv-win\Scripts\python.exe main.py --menu %*` (or forward CLI args directly if arguments were passed to `start_farm.bat`).

### 4.6 Windows EXE Packaging (`scripts/build_exe.ps1` + `.github/workflows/build-windows.yml`)
- **`scripts/build_exe.ps1`:**
  - Uses Windows `.venv-win` + `pyinstaller` (`--onedir --console --name IS7-Auto-Invest --collect-all maa main.py`).
  - Copies `resource/` (excluding `extra_resources/` if desired, or keeping templates + `map/` + `model/ocr/` + `pipeline/`), `config.json`, and `README.md` alongside `dist/IS7-Auto-Invest/IS7-Auto-Invest.exe`.
  - Compresses `dist/IS7-Auto-Invest` into `dist/IS7-Auto-Invest-win64.zip`.
- **`.github/workflows/build-windows.yml`:**
  - Triggers on `workflow_dispatch` and `v*` git tags on `windows-latest`.
  - Installs Python 3.12 + `requirements.txt` + `pyinstaller`, runs unit tests, runs `scripts/build_exe.ps1`, and uploads `IS7-Auto-Invest-win64.zip` as a build artifact (and attaches it to GitHub Release on tag push).

---

## 5. Verification Plan
- **Unit tests (`tests/test_adb_discovery.py`, `tests/test_screenshot_check.py` + existing 9 tests):**
  - Test `get_app_root()` in normal and mocked `sys.frozen` mode.
  - Test `discover_adb_devices()` priority (explicit config vs `Toolkit.find_adb_devices()` vs fallback path scan) and WSL `.exe` `RawWithGzip` + `AdbShell` enforcement vs Windows native defaults.
  - Test `validate_screenshot()` for valid `1280×720`, non-16:9 warning, and black-screen failure detection.
  - Test `--menu` / no-arg CLI parsing and `--check-screenshot` / `--detect-adb` CLI options.
- **Live WSL -> LDPlayer verification:**
  - Verify `--detect-adb` and `--check-screenshot` work live against the running LDPlayer 14 instance and existing `tests/` suite remains 100% green.
- **Note on Windows `.exe` build verification:** Because the current environment is WSL Ubuntu without Windows Python installed in `.venv-win`, `scripts/build_exe.ps1` will be verified for syntax/structure locally and can be executed directly on Windows PowerShell or via GitHub Actions `windows-latest`.

---

## 6. Decisions / Defaults Made (Confirm or Override)
1. **Default ADB config stays `"auto"`** so moving/sharing the folder across PCs works out of the box, with menu option `[4]` available if a user wants to pin a specific emulator into `config.json`.
2. **PyInstaller `--onedir` (zipped portable folder)** instead of `--onefile`: faster startup with `maafw` + PaddleOCR ONNX DLLs, keeps `config.json` & `resource/` editable, and lower antivirus false-positive rate.
3. **Interactive menu lives in `main.py`**, so both `start_farm.bat` and double-clicking `IS7-Auto-Invest.exe` provide the exact same UX.
