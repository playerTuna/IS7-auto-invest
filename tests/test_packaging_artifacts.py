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
        # Important #2: guard against half-initialized venv with a post-install marker
        self.assertIn(".deps_ok", text)
        # Important #3: check winget exit code before claiming Python installed
        winget_idx = text.lower().index("winget install")
        ok_idx = text.index("[OK] Python installed!")
        self.assertIn("errorlevel", text[winget_idx:ok_idx].lower())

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
        # Critical #1: bundle MaaAgentBinary explicitly and assert it exists in _internal
        self.assertIn("MaaAgentBinary", ps1)
        self.assertIn("AGENT_BINARY_PATH", ps1)
        self.assertIn("--add-data", ps1)
        # Important #4: check native command exit codes in PowerShell 5.1
        self.assertIn("$LASTEXITCODE", ps1)

        wf = (PROJECT_ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
        self.assertIn("windows-latest", wf)
        self.assertIn("unittest", wf)
        self.assertIn("build_exe.ps1", wf)

    def test_gitignore_excludes_windows_build_artifacts(self) -> None:
        gi = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in (".venv-win/", "build/", "dist/", "*.spec"):
            self.assertIn(entry, gi)


if __name__ == "__main__":
    unittest.main()
