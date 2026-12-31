import json
import pathlib
import unittest

from maa.resource import Resource

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestPipelineBundle(unittest.TestCase):
    def test_no_duplicate_nodes_and_bundle_loads(self) -> None:
        farm_path = PROJECT_ROOT / "resource" / "pipeline" / "is7_farm.json"
        rec_path = PROJECT_ROOT / "resource" / "pipeline" / "is7_recovery.json"
        self.assertTrue(rec_path.is_file(), f"Missing recovery pipeline: {rec_path}")

        farm = json.loads(farm_path.read_text(encoding="utf-8"))
        rec = json.loads(rec_path.read_text(encoding="utf-8"))

        overlap = set(farm.keys()) & set(rec.keys())
        self.assertEqual(overlap, set(), f"Duplicate pipeline nodes: {overlap}")

        self.assertIn("IS7_RecoverToIS7", rec)
        self.assertIn("IS7_RecoverDone", rec)

        # Critical #1: 2-step QuickSwitch (top-bar button -> expanded dropdown Home)
        self.assertIn("IS7_RecoverOpenQuickSwitch", rec)
        self.assertIn("IS7_RecoverClickDropdownHome", rec)
        self.assertNotIn("IS7_RecoverClickHome", rec)
        self.assertEqual(
            rec["IS7_RecoverOpenQuickSwitch"]["recognition"]["param"]["template"],
            ["is7_topbar_quickswitch.png"],
        )
        self.assertIn(
            "IS7_RecoverClickDropdownHome",
            rec["IS7_RecoverOpenQuickSwitch"]["next"],
        )

        # Important #5: Never click static body text "Data updated" in popup dismiss
        popup_ocr = rec["IS7_RecoverDismissPopup"]["recognition"]["param"]["any_of"][1]
        self.assertNotIn("Data updated", popup_ocr["recognition"]["param"]["expected"])

        # Important #3: post_wait_freezes on preceding transition nodes (not pre_wait_freezes)
        for node_name in (
            "IS7_EnterAfterRecruit",
            "IS7_MapZoomOut",
            "IS7_EquipEngineOpen",
            "IS7_MovePreviewEnter",
        ):
            self.assertGreaterEqual(
                farm[node_name].get("post_wait_freezes", {}).get("time", 0),
                250,
                f"Expected post_wait_freezes on {node_name}",
            )
        for node_name in (
            "IS7_MapZoomOut",
            "IS7_EquipStructuralPrinciple",
            "IS7_MapOnScreen",
            "IS7_InTraderShop",
        ):
            self.assertNotIn("pre_wait_freezes", farm[node_name])

        for node_name in (
            "IS7_RecoverDismissPopup",
            "IS7_NavHomeToTerminal",
            "IS7_NavTerminalToIS",
            "IS7_NavSelectBlackFlow",
            "IS7_RecoverOpenQuickSwitch",
            "IS7_RecoverClickDropdownHome",
            "IS7_RecoverClickBack",
        ):
            self.assertNotIn("pre_wait_freezes", rec[node_name])
            self.assertGreaterEqual(
                rec[node_name].get("post_wait_freezes", {}).get("time", 0),
                250,
                f"Expected post_wait_freezes on {node_name}",
            )

        # Important #6 (live task-598): IS7_EquipEngineOpen threshold <= 0.74 and wait before DirectHit fallback
        self.assertLessEqual(
            farm["IS7_EquipEngineOpen"]["recognition"]["param"]["threshold"][0],
            0.74,
        )
        self.assertEqual(farm["IS7_MapZoomOut"]["next"], ["IS7_EquipEngineOpen"])
        self.assertEqual(farm["IS7_MapZoomOut"].get("on_error"), ["IS7_MapPlanAndMove"])

        res = Resource()
        job = res.post_bundle(PROJECT_ROOT / "resource").wait()
        self.assertTrue(job.succeeded and res.loaded)
        self.assertIn("IS7_RecoverToIS7", res.node_list)
        self.assertIn("IS7_Entry", res.node_list)


if __name__ == "__main__":
    unittest.main()
