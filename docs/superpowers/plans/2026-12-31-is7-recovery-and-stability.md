# IS7 Recovery (Home -> IS7), Crash Guard & OCR-Safe Smoothness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add safe in-game recovery (`Any Screen -> Home -> Terminal -> Integrated Strategies -> The Black Flow`), automatic game-crash stop via ADB foreground check, and `pre_wait_freezes` stability polish without cutting OCR recognition time.

**Architecture:** Keep `resource/pipeline/is7_farm.json` focused on the IS7 farm loop and add a separate `resource/pipeline/is7_recovery.json` auto-loaded by `Resource.post_bundle("resource")`. Replace blind recovery clicks in `main.py` with a foreground Crash Guard (`com.YoStarEN.Arknights`) plus bounded `IS7_RecoverToIS7` task execution.

**Tech Stack:** Python 3.14 (`.venv/bin/python`), `maafw==6.0.0`, `unittest`, LDPlayer 14 ADB (`RawWithGzip` + `AdbShell`).

**Spec:** [docs/superpowers/specs/2026-12-31-is7-recovery-and-stability-design.md](../../specs/2026-12-31-is7-recovery-and-stability-design.md)

## Global Constraints

- Runtime environment: WSL Ubuntu -> `/mnt/f/LDPlayer/LDPlayer14/adb.exe` (`emulator-5554`, 1280x720, `RawWithGzip` + `AdbShell`), `maafw==6.0.0`.
- Do NOT auto-relaunch or relogin Arknights if the game crashes; stop the script cleanly with a clear log message.
- Never issue blind clicks to `(44, 36)` (conflicts with the `<` Back arrow at the IS7 lobby).
- Do NOT reduce OCR timeouts or aggressively shorten delays on OCR screens (`IS7_EquipStructuralPrinciple`, Home/Terminal navigation); use `pre_wait_freezes` to ensure settled frames before recognition.
- No duplicate pipeline node names across `resource/pipeline/is7_farm.json` and `resource/pipeline/is7_recovery.json`.
- Workspace is not a git repository; verify each task with `.venv/bin/python` tests instead of git commits.

## Review Focus

- **Transient `dumpsys window` empty output while game is still running:** `is_arknights_foreground()` falls back to `pidof com.YoStarEN.Arknights` before declaring a crash so a single empty shell response does not cause a false stop.
- **Game crashed to Android launcher (`com.android.launcher3` / `com.ldmnq.launcher3`):** `is_arknights_foreground()` returns `False` immediately and `cmd_run()` exits cleanly without running recovery.
- **Daily reset (18:00 VN / 04:00 YoStarEN) layered popups (Notice -> Monthly Card / Check-in -> Home):** `IS7_RecoverToIS7` loops popup dismissal cleanly before checking Home / Terminal and has bounded `max_hit` so it cannot infinite-loop.
- **Already inside IS7 lobby or mid-run when `IS7_RecoverToIS7` is triggered:** Recovery exits immediately via `IS7_RecoverDone` without clicking Home or Back.
- **Unrecoverable unknown screen (3 consecutive recovery failures):** Saves `debug/recovery_failed.png` and terminates cleanly instead of looping forever.

---

### Task 1: Sync Home, Back, and Integrated Strategies Icons from MAA

**Files:**
- Modify: `scripts/sync_maa_assets.py`
- Output: `resource/image/bf_quick_home.png`, `resource/image/bf_return_btn.png`, `resource/image/bf_integrated_strategies.png`

**Interfaces:**
- Produces: 3 language-independent icon templates in `resource/image/` consumed by Task 2 (`is7_recovery.json`).

- [ ] **Step 1: Update `ASSET_MAPPINGS` in `scripts/sync_maa_assets.py`**

Add the 3 MAA templates:
- `("template/QuickSwitch/Home.png", "bf_quick_home.png")`
- `("template/ReturnButton/Return.png", "bf_return_btn.png")`
- `("template/Roguelike/base/Roguelike@IntegratedStrategies.png", "bf_integrated_strategies.png")`

- [ ] **Step 2: Run asset sync and verify all 33 templates exist**

Run: `.venv/bin/python scripts/sync_maa_assets.py`
Expected: `[OK] Synced 33/33 templates to .../resource/image (missing=0)` and all 3 new PNGs exist in `resource/image/`.

---

### Task 2: Create `is7_recovery.json` and Add OCR-Safe `pre_wait_freezes` Polish

**Files:**
- Create: `resource/pipeline/is7_recovery.json`
- Modify: `resource/pipeline/is7_farm.json`
- Test: `tests/test_pipeline_bundle.py`

**Interfaces:**
- Consumes: `bf_quick_home.png`, `bf_return_btn.png`, `bf_integrated_strategies.png` (Task 1), plus existing `is7_start_explore.png`, `is7_continue_explore.png`, `is7_abandon.png`, `is7_exit_red_icon.png`, `bf_close_collection.png`.
- Produces: Entry node `IS7_RecoverToIS7` consumed by Task 3 (`main.py`).

- [ ] **Step 1: Write the failing pipeline validation test in `tests/test_pipeline_bundle.py`**

```python
import json, pathlib, unittest
from maa.resource import Resource

class TestPipelineBundle(unittest.TestCase):
    def test_no_duplicate_nodes_and_bundle_loads(self):
        farm = json.loads(pathlib.Path("resource/pipeline/is7_farm.json").read_text(encoding="utf-8"))
        rec = json.loads(pathlib.Path("resource/pipeline/is7_recovery.json").read_text(encoding="utf-8"))
        overlap = set(farm.keys()) & set(rec.keys())
        self.assertEqual(overlap, set(), f"Duplicate pipeline nodes: {overlap}")
        self.assertIn("IS7_RecoverToIS7", rec)
        self.assertIn("IS7_RecoverDone", rec)
        self.assertEqual(farm["IS7_EquipStructuralPrinciple"]["pre_wait_freezes"]["time"], 300)
        res = Resource()
        self.assertTrue(res.post_bundle(pathlib.Path("resource")).wait().succeeded)
        self.assertIn("IS7_RecoverToIS7", res.node_list)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest tests/test_pipeline_bundle.py -v`
Expected: FAIL (`FileNotFoundError: resource/pipeline/is7_recovery.json`).

- [ ] **Step 3: Create `resource/pipeline/is7_recovery.json`**

Implement entry `IS7_RecoverToIS7` with `pre_wait_freezes: {"time": 300}` on OCR nodes and generous `post_delay` (`900–1200ms`):
- `IS7_RecoverAlreadyInIS7`: `Or` matching `is7_start_explore.png`, `is7_continue_explore.png`, `is7_abandon.png`, `is7_exit_red_icon.png` -> `IS7_RecoverDone`.
- `IS7_RecoverDismissPopup`: `Or` matching daily-reset / login / notice popups (OCR `["Data updated", "Confirm", "Receive", "Close", "Claim"]` or `bf_close_collection.png`, `max_hit: 6`) -> click -> `IS7_RecoverToIS7`.
- `IS7_NavHomeToTerminal`: OCR `["Terminal"]` in right-side Home ROI `[740, 110, 500, 290]`, `pre_wait_freezes: {"time": 300}` -> click -> `IS7_NavTerminalToIS`.
- `IS7_NavTerminalToIS`: `Or` (`TemplateMatch` `bf_integrated_strategies.png` or OCR `["Integrated Strategies"]`), `pre_wait_freezes: {"time": 300}` -> click -> `IS7_NavSelectBlackFlow`.
- `IS7_NavSelectBlackFlow`: OCR `["Black Flow", "Drowning Seekers", "The Black Flow"]`, `pre_wait_freezes: {"time": 300}` -> click -> `IS7_RecoverAlreadyInIS7` / `IS7_RecoverToIS7`.
- `IS7_RecoverClickHome`: `TemplateMatch` `bf_quick_home.png` in top bar ROI `[140, 0, 220, 90]`, `max_hit: 4` -> click -> `IS7_RecoverToIS7`.
- `IS7_RecoverClickBack`: `TemplateMatch` `bf_return_btn.png` in top-left ROI `[0, 0, 160, 90]`, `max_hit: 4` -> click -> `IS7_RecoverToIS7`.
- `IS7_RecoverDone`: `DirectHit` + `DoNothing`, `next: []`.

- [ ] **Step 4: Add OCR-safe `pre_wait_freezes` polish in `resource/pipeline/is7_farm.json`**

Add `"pre_wait_freezes": {"time": 300}` to `IS7_EquipStructuralPrinciple`, and `"pre_wait_freezes": {"time": 250}` to `IS7_MapZoomOut` and `IS7_InTraderShop`. Keep all OCR timeouts and `post_delay` values comfortable (do not aggressively cut OCR timings).

- [ ] **Step 5: Run pipeline bundle test to verify it passes**

Run: `.venv/bin/python -m unittest tests/test_pipeline_bundle.py -v`
Expected: PASS.

---

### Task 3: Implement Crash Guard and Safe Recovery Loop in `main.py`

**Files:**
- Modify: `main.py`
- Modify: `config.json` (add `"package": "com.YoStarEN.Arknights"` and `"max_recovery_attempts": 3` under `is7`)
- Test: `tests/test_crash_guard.py`

**Interfaces:**
- Consumes: `IS7_RecoverToIS7` pipeline entry (Task 2).
- Produces:
  - `is_arknights_foreground(controller: Any, package: str = "com.YoStarEN.Arknights") -> bool` in `main.py`
  - `run_recovery_task(tasker: Any, controller: Any, debug_dir: pathlib.Path, stop_event: threading.Event) -> bool` in `main.py`

- [ ] **Step 1: Write failing unit tests in `tests/test_crash_guard.py`**

Test all 5 review-focus cases using lightweight mock `controller` / `tasker`:
1. `test_foreground_true_when_dumpsys_shows_arknights`: `dumpsys window` contains `mCurrentFocus=Window{... com.YoStarEN.Arknights/...}` -> `True`.
2. `test_foreground_false_when_crashed_to_launcher`: `dumpsys window` shows `com.android.launcher3` -> `False` (even if `pidof` is not called).
3. `test_foreground_fallback_to_pidof_on_empty_dumpsys`: `dumpsys window` returns `""` and `pidof` returns `"12345\n"` -> `True`; when `pidof` also returns `""` -> `False`.
4. `test_no_blind_top_left_click_in_main`: inspect `main.py` source to assert `post_click(44, 36)` is removed.
5. `test_recovery_saves_debug_png_on_failure`: when `IS7_RecoverToIS7` fails, `run_recovery_task` returns `False` and writes `debug/recovery_failed.png`.

- [ ] **Step 2: Run unit tests to verify they fail**

Run: `.venv/bin/python -m unittest tests/test_crash_guard.py -v`
Expected: FAIL (`ImportError: cannot import name 'is_arknights_foreground'`).

- [ ] **Step 3: Implement `is_arknights_foreground` and `run_recovery_task` in `main.py` and wire into `cmd_run`**

- `is_arknights_foreground(controller, package="com.YoStarEN.Arknights") -> bool`:
  - Runs `controller.post_shell("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'", timeout=5000).wait()`.
  - If output contains `package` -> return `True`.
  - If output is non-empty and mentions another focus window (e.g. launcher) -> return `False`.
  - Fallback if shell output is empty/unavailable: runs `controller.post_shell(f"pidof {package}", timeout=5000).wait()` -> returns `bool(pid_out.strip())`.
- Update `cmd_run`:
  - Check `is_arknights_foreground(controller, package)` before every run and immediately on any failed run; if `False`, log crash warning and break/exit cleanly with exit code `2`.
  - Remove blind `controller.post_click(44, 36)` and `controller.post_click(100, 100)`.
  - On failed run (while Arknights is still foreground), call `run_recovery_task(...)` which runs `IS7_RecoverToIS7`; after `max_recovery_attempts` (default `3`) consecutive failures, save `debug/recovery_failed.png` and exit cleanly.
- Add `"package": "com.YoStarEN.Arknights"` and `"max_recovery_attempts": 3` to `config.json`.

- [ ] **Step 4: Run all unit tests and syntax check**

Run: `.venv/bin/python -m py_compile main.py is7_navigator.py scripts/sync_maa_assets.py && .venv/bin/python -m unittest discover -s tests -v`
Expected: All tests PASS.

---

### Task 4: Live End-to-End Verification on LDPlayer 14

**Files:**
- Verify against live LDPlayer 14 (`emulator-5554`)

- [ ] **Step 1: Verify Crash Guard live check while Arknights is running**

Run: `.venv/bin/python -c "import pathlib, main as app; cfg=app.load_config(pathlib.Path('config.json')); c,_,_=app.connect_controller(cfg, try_fallbacks=False); print('foreground:', app.is_arknights_foreground(c))"`
Expected: `foreground: True`.

- [ ] **Step 2: Verify `IS7_RecoverToIS7` live from Home screen -> IS7 Lobby**

Navigate to Arknights Home screen on LDPlayer, run `IS7_RecoverToIS7`, inspect `debug/screen.png`, and confirm the bot arrives cleanly at the IS7 `EXPLORE` lobby (`Home -> Terminal -> Integrated Strategies -> The Black Flow`). If any button ROI/OCR string needs tuning on the live YoStarEN Home/Terminal UI, adjust `resource/pipeline/is7_recovery.json` and re-verify.

- [ ] **Step 3: Run 1 full live farm cycle**

Run: `.venv/bin/python main.py --run --max-runs 1`
Expected: `Completed IS7 farm cycle #1`, `Structural Principle` detected cleanly with `pre_wait_freezes`, 1-jump teleport to Rogue Trader, exit code `0`.
