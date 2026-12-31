#!/usr/bin/env python3
"""
Sync language-independent BlackFlow map icons, YoStarEN investment templates,
and Floor 1 map topology graphs from an existing MAA installation into `resource/`.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import sys

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"
DEFAULT_MAA_DIR = "/mnt/c/Users/votie/Downloads/MAA-v6.23.5-win-x64"
IMAGE_DEST_DIR = PROJECT_ROOT / "resource" / "image"
MAP_DEST_FILE = PROJECT_ROOT / "resource" / "map" / "floor1_templates.json"

# (relative source path under MAA/resource, destination filename under resource/image)
ASSET_MAPPINGS: list[tuple[str, str]] = [
    # --- BlackFlow language-independent Floor 1 map node icons ---
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@shop.png", "bf_node_shop.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@scrap_shop.png", "bf_node_scrap_shop.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@incident.png", "bf_node_incident.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@rest.png", "bf_node_rest.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@wish.png", "bf_node_wish.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@light.png", "bf_node_light.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@empty.png", "bf_node_empty.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@battle_normal.png", "bf_node_battle_normal.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@battle_elite.png", "bf_node_battle_elite.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@battle_savage.png", "bf_node_battle_savage.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@hide_battle.png", "bf_node_hide_battle.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@hide_invisible.png", "bf_node_hide_invisible.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@final.png", "bf_node_final.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@evacuate.png", "bf_node_evacuate.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@current_marker.png", "bf_current_marker.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@MapZoomOut.png", "bf_map_zoom_out.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@MapZoomIn.png", "bf_map_zoom_in.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@CloseEvent.png", "bf_close_event.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@CloseCollection.png", "bf_close_collection.png"),
    ("template/Roguelike/BlackFlow/BlackFlow@Roguelike@Movement-M11.png", "bf_movement_m11.png"),
    (
        "template/Roguelike/BlackFlow/BlackFlow@RoguelikeEncounterOptionAnalyzer-OptionHeaderBar-40.png",
        "bf_encounter_option_bar.png",
    ),
    # --- Language-independent base icons ---
    ("template/Roguelike/base/Roguelike@ExitThenAbandon.png", "bf_exit_then_abandon.png"),
    ("template/Roguelike/base/Roguelike@StageTraderInvest-Arrow.png", "bf_invest_arrow.png"),
    ("template/QuickSwitch/Home.png", "bf_quick_home.png"),
    ("template/ReturnButton/Return.png", "bf_return_btn.png"),
    ("template/Roguelike/base/Roguelike@IntegratedStrategies.png", "bf_integrated_strategies.png"),
    # --- YoStarEN Investment System & Trader templates ---
    (
        "global/YoStarEN/resource/template/Roguelike/base/Roguelike@StageTraderInvestSystem.png",
        "en_trader_invest_system.png",
    ),
    (
        "global/YoStarEN/resource/template/Roguelike/base/Roguelike@StageTraderInvestSystemEnter.png",
        "en_trader_invest_enter.png",
    ),
    (
        "global/YoStarEN/resource/template/Roguelike/base/Roguelike@StageTraderInvestConfirm.png",
        "en_trader_invest_confirm.png",
    ),
    (
        "global/YoStarEN/resource/template/Roguelike/base/Roguelike@StageTraderInvestCancel.png",
        "en_trader_invest_cancel.png",
    ),
    (
        "global/YoStarEN/resource/template/Roguelike/base/Roguelike@StageTraderInvestSystemLeave.png",
        "en_trader_invest_leave.png",
    ),
    (
        "global/YoStarEN/resource/template/Roguelike/base/Roguelike@StageTraderLeave.png",
        "en_trader_leave.png",
    ),
    (
        "global/YoStarEN/resource/template/Roguelike/base/Roguelike@StageTraderLeaveConfirm.png",
        "en_trader_leave_confirm.png",
    ),
]


def normalize_wsl_path(raw: str) -> pathlib.Path:
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", raw.strip())
    if m:
        drive = m.group(1).lower()
        rest = m.group(2).replace("\\", "/")
        return pathlib.Path(f"/mnt/{drive}/{rest}")
    return pathlib.Path(raw).expanduser()


def load_default_maa_dir() -> str:
    if DEFAULT_CONFIG_PATH.exists():
        try:
            cfg = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
            val = cfg.get("runtime", {}).get("maa_install_dir")
            if val:
                return str(val)
        except Exception:
            pass
    return DEFAULT_MAA_DIR


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sync BlackFlow map icons, YoStarEN investment templates, and Floor 1 graphs from MAA."
    )
    parser.add_argument(
        "--maa-dir",
        type=str,
        default=load_default_maa_dir(),
        help=f"Path to MAA installation directory. Default: {DEFAULT_MAA_DIR}",
    )
    args = parser.parse_args(argv)

    maa_dir = normalize_wsl_path(args.maa_dir)
    maa_res = maa_dir / "resource"
    if not maa_res.is_dir():
        print(f"[ERROR] MAA resource folder not found: {maa_res}", file=sys.stderr)
        return 1

    IMAGE_DEST_DIR.mkdir(parents=True, exist_ok=True)
    copied = 0
    missing = 0
    for rel_src, dst_name in ASSET_MAPPINGS:
        src = maa_res / rel_src
        dst = IMAGE_DEST_DIR / dst_name
        if src.is_file():
            shutil.copy2(src, dst)
            copied += 1
        else:
            print(f"[WARN] Missing in MAA: {src}", file=sys.stderr)
            missing += 1

    print(f"[OK] Synced {copied}/{len(ASSET_MAPPINGS)} templates to {IMAGE_DEST_DIR} (missing={missing})")

    # Extract Floor 1 map topology templates
    map_src = maa_res / "roguelike" / "BlackFlow" / "map_templates.json"
    if map_src.is_file():
        raw_maps = json.loads(map_src.read_text(encoding="utf-8"))
        floor1 = [t for t in raw_maps.get("templates", []) if t.get("floor") == 1]
        MAP_DEST_FILE.parent.mkdir(parents=True, exist_ok=True)
        MAP_DEST_FILE.write_text(
            json.dumps({"floor": 1, "templates": floor1}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        ids = [t["id"] for t in floor1]
        print(f"[OK] Exported {len(floor1)} Floor 1 map topologies to {MAP_DEST_FILE}: {ids}")
    else:
        print(f"[WARN] BlackFlow map_templates.json not found at {map_src}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
