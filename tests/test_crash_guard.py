import pathlib
import tempfile
import threading
import unittest

import numpy as np

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent


class _FakeJob:
    def __init__(self, succeeded: bool, result=None) -> None:
        self._succeeded = succeeded
        self._result = result

    @property
    def done(self) -> bool:
        return True

    @property
    def succeeded(self) -> bool:
        return self._succeeded

    def wait(self) -> "_FakeJob":
        return self

    def get(self):
        return self._result


class _FakeController:
    def __init__(self, shell_responses: dict[str, str], screencap_img: np.ndarray | None = None) -> None:
        self.shell_responses = shell_responses
        self.shell_calls: list[str] = []
        self.screencap_img = (
            screencap_img
            if screencap_img is not None
            else np.zeros((16, 16, 3), dtype=np.uint8)
        )

    def post_shell(self, cmd: str, timeout: int = 20000) -> _FakeJob:
        self.shell_calls.append(cmd)
        for key, val in self.shell_responses.items():
            if key in cmd:
                return _FakeJob(True, val)
        return _FakeJob(True, "")

    def post_screencap(self) -> _FakeJob:
        return _FakeJob(True, self.screencap_img)


class _FakeTasker:
    def __init__(self, succeed: bool) -> None:
        self.succeed = succeed
        self.entries: list[str] = []

    def post_task(self, entry: str, pipeline_override=None) -> _FakeJob:
        self.entries.append(entry)
        return _FakeJob(self.succeed)


class TestCrashGuardAndRecovery(unittest.TestCase):
    def test_foreground_true_when_dumpsys_shows_arknights(self) -> None:
        from main import is_arknights_foreground

        ctrl = _FakeController(
            {
                "dumpsys window": (
                    "  mCurrentFocus=Window{1234 u0 com.YoStarEN.Arknights/"
                    "com.u8.sdk.U8UnityContext}\n"
                )
            }
        )
        self.assertTrue(is_arknights_foreground(ctrl))
        self.assertEqual(len(ctrl.shell_calls), 1)

    def test_foreground_false_when_crashed_to_launcher(self) -> None:
        from main import is_arknights_foreground

        ctrl = _FakeController(
            {
                "dumpsys window": (
                    "  mCurrentFocus=Window{9999 u0 com.android.launcher3/"
                    "com.android.launcher3.Launcher}\n"
                )
            }
        )
        self.assertFalse(is_arknights_foreground(ctrl))
        self.assertEqual(len(ctrl.shell_calls), 1)

    def test_foreground_fallback_to_pidof_on_empty_dumpsys(self) -> None:
        from main import is_arknights_foreground

        ctrl_alive = _FakeController({"dumpsys window": "", "pidof": "4321\n"})
        self.assertTrue(is_arknights_foreground(ctrl_alive))

        ctrl_dead = _FakeController({"dumpsys window": "", "pidof": ""})
        self.assertFalse(is_arknights_foreground(ctrl_dead))

    def test_foreground_fallback_to_pidof_on_null_focus(self) -> None:
        from main import is_arknights_foreground

        ctrl_alive = _FakeController(
            {
                "dumpsys window": "  mCurrentFocus=null\n  mFocusedApp=null\n",
                "pidof": "4321\n",
            }
        )
        self.assertTrue(is_arknights_foreground(ctrl_alive))
        self.assertEqual(len(ctrl_alive.shell_calls), 2)

        ctrl_dead = _FakeController(
            {
                "dumpsys window": "  mCurrentFocus=null\n",
                "pidof": "",
            }
        )
        self.assertFalse(is_arknights_foreground(ctrl_dead))
        self.assertEqual(len(ctrl_dead.shell_calls), 2)

    def test_consecutive_failures_not_reset_by_recovery_alone(self) -> None:
        from main import should_stop_after_recovery

        # Recovery returning True must NOT allow infinite failures when IS7_Entry keeps failing
        self.assertFalse(should_stop_after_recovery(1, max_recovery_attempts=3, recovered=True))
        self.assertFalse(should_stop_after_recovery(2, max_recovery_attempts=3, recovered=True))
        self.assertFalse(should_stop_after_recovery(3, max_recovery_attempts=3, recovered=True))
        # After 3 recoveries already failed to produce a successful farm run, 4th failure stops
        self.assertTrue(should_stop_after_recovery(4, max_recovery_attempts=3, recovered=True))
        # When recovery itself fails on the 3rd consecutive failure, stop immediately
        self.assertFalse(should_stop_after_recovery(2, max_recovery_attempts=3, recovered=False))
        self.assertTrue(should_stop_after_recovery(3, max_recovery_attempts=3, recovered=False))

    def test_main_does_not_reset_consecutive_failures_on_recovered(self) -> None:
        src = (PROJECT_ROOT / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("if recovered:\n                    consecutive_failures = 0", src)

    def test_no_blind_top_left_click_in_main(self) -> None:
        src = (PROJECT_ROOT / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("post_click(44, 36)", src)

    def test_recovery_saves_debug_png_on_failure(self) -> None:
        from main import run_recovery_task

        ctrl = _FakeController({})
        tasker = _FakeTasker(succeed=False)
        stop_event = threading.Event()
        with tempfile.TemporaryDirectory() as td:
            debug_dir = pathlib.Path(td)
            ok = run_recovery_task(tasker, ctrl, debug_dir, stop_event)
            self.assertFalse(ok)
            self.assertEqual(tasker.entries, ["IS7_RecoverToIS7"])
            self.assertTrue((debug_dir / "recovery_failed.png").is_file())


if __name__ == "__main__":
    unittest.main()
