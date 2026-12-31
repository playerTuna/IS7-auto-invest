#!/usr/bin/env python3
"""
Arknights IS7 (BlackFlow - YoStarEN) Originium Ingot Auto-Farmer
Pure-pixel (TemplateMatch-first) + Floor 1 3x5 graph BFS navigator.
Built for MaaFramework v6.0.0 (maafw==6.0.0) running in WSL Ubuntu targeting LDPlayer on Windows.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import pathlib
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
import zlib
from typing import Any

import numpy as np
from maa.context import Context, ContextEventSink
from maa.controller import AdbController
from maa.define import (
    LoggingLevelEnum,
    MaaAdbInputMethodEnum,
    MaaAdbScreencapMethodEnum,
)
from maa.event_sink import NotificationType
from maa.resource import Resource
from maa.tasker import Tasker, TaskerEventSink
from maa.toolkit import Toolkit

from is7_navigator import IS7Floor1Navigator, IS7NavResetAction, IS7SetMovementModeAction

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(message)s"
DATE_FORMAT = "%H:%M:%S"
logger = logging.getLogger("is7_farm")

# Preset 1280x720 ROIs from MAA's BlackFlow.json for fast 1-command template capture
# slot_name -> (filename, default_roi [x, y, w, h], description)
CAPTURE_PRESETS: dict[str, tuple[str, tuple[int, int, int, int], str]] = {
    "start_explore": (
        "is7_start_explore.png",
        (980, 560, 260, 110),
        "Nút Start Expedition ở sảnh IS7 BlackFlow",
    ),
    "choose_difficulty": (
        "is7_choose_difficulty.png",
        (1080, 320, 180, 110),
        "Nút xác nhận độ khó MIN (0)",
    ),
    "squad_special": (
        "is7_squad_special.png",
        (460, 220, 360, 180),
        "Thẻ Special Squad (chỉnh --roi nếu thẻ nằm lệch)",
    ),
    "confirm_card_bar": (
        "is7_confirm_card_bar.png",
        (480, 540, 320, 90),
        "Thanh Confirm chung ở dưới màn chọn Squad / Role / LastReward",
    ),
    "role_slow_steady": (
        "is7_role_slow_steady.png",
        (460, 220, 360, 180),
        "Thẻ Slow and Steady Wins the Race (chỉnh --roi nếu nằm lệch)",
    ),
    "recruit_voucher": (
        "is7_recruit_voucher.png",
        (260, 240, 220, 220),
        "Thẻ Recruitment Voucher ban đầu",
    ),
    "choose_oper_confirm": (
        "is7_choose_oper_confirm.png",
        (1040, 620, 210, 80),
        "Nút xác nhận chiêu mộ Operator (góc dưới phải)",
    ),
    "enter_after_recruit": (
        "is7_enter_after_recruit.png",
        (1060, 270, 200, 110),
        "Nút vào bản đồ sau khi chiêu mộ xong",
    ),
    "move_preview_enter": (
        "is7_move_preview_enter.png",
        (1030, 510, 220, 90),
        "Nút Enter/Walk trong bảng Move Preview khi bấm vào 1 node trên bản đồ",
    ),
    "abandon": (
        "is7_abandon.png",
        (1090, 265, 150, 130),
        "Nút Abandon Run ở sảnh IS7 (sau khi bấm nút thoát góc trên trái)",
    ),
    "abandon_confirm": (
        "is7_abandon_confirm.png",
        (745, 445, 200, 100),
        "Nút xác nhận Abandon trong hộp thoại",
    ),
    "op_wisadel": (
        "is7_op_wisadel.png",
        (180, 150, 180, 220),
        "(Tùy chọn) Ảnh mặt/thẻ Wiš'adel trong màn chiêu mộ",
    ),
    "last_reward_ingots": (
        "is7_last_reward_ingots.png",
        (460, 180, 320, 220),
        "(Tùy chọn) Thẻ thưởng +8 Originium Ingots nếu ván trước qua tầng",
    ),
    "move_preview_cannot_enter": (
        "is7_move_preview_cannot_enter.png",
        (1030, 510, 220, 90),
        "(Tùy chọn) Trạng thái không thể đi tới node trong Move Preview",
    ),
    "encounter_leave": (
        "is7_encounter_leave.png",
        (860, 420, 360, 100),
        "(Tùy chọn) Nút Leave trong sự kiện không chiến đấu",
    ),
}


def setup_logging(debug: bool = False) -> None:
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(level=level, format=LOG_FORMAT, datefmt=DATE_FORMAT)


def load_config(config_path: pathlib.Path) -> dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def resolve_project_path(raw_path: str) -> pathlib.Path:
    p = pathlib.Path(raw_path)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def save_bgr_as_png(bgr_image: np.ndarray, output_path: pathlib.Path) -> None:
    """Save a HxWx3 uint8 BGR numpy array to PNG without requiring OpenCV or Pillow."""
    if bgr_image.ndim != 3 or bgr_image.shape[2] not in (3, 4):
        raise ValueError(f"Unsupported image shape for PNG export: {bgr_image.shape}")

    height, width, channels = bgr_image.shape
    if channels == 3:
        rgb = np.ascontiguousarray(bgr_image[:, :, ::-1], dtype=np.uint8)
        color_type = 2
    else:
        rgb = np.ascontiguousarray(bgr_image[:, :, [2, 1, 0, 3]], dtype=np.uint8)
        color_type = 6

    raw_rows = b"".join(b"\x00" + rgb[y].tobytes() for y in range(height))
    compressed = zlib.compress(raw_rows, level=6)

    def make_chunk(chunk_type: bytes, data: bytes) -> bytes:
        length = struct.pack(">I", len(data))
        crc = struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
        return length + chunk_type + data + crc

    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + make_chunk(b"IHDR", ihdr_data)
        + make_chunk(b"IDAT", compressed)
        + make_chunk(b"IEND", b"")
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(png_bytes)


def detect_windows_host_ip() -> str | None:
    try:
        out = subprocess.check_output(
            ["ip", "route", "show", "default"], text=True, stderr=subprocess.DEVNULL
        )
        for line in out.splitlines():
            parts = line.split()
            if "via" in parts:
                return parts[parts.index("via") + 1]
    except Exception:
        pass

    resolv = pathlib.Path("/etc/resolv.conf")
    if resolv.exists():
        for line in resolv.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("nameserver "):
                return line.split()[1]
    return None


def resolve_adb_binary(configured_adb: str, fallback_paths: list[str]) -> str:
    if configured_adb:
        if os.path.isabs(configured_adb) and pathlib.Path(configured_adb).exists():
            return configured_adb
        found = shutil.which(configured_adb)
        if found:
            return found

    for candidate in fallback_paths:
        if pathlib.Path(candidate).exists():
            return candidate

    for name in ("adb", "adb.exe"):
        found = shutil.which(name)
        if found:
            return found

    return configured_adb or "adb"


def resolve_adb_enum(enum_cls: Any, value: Any, default_val: Any) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and hasattr(enum_cls, value):
        return int(getattr(enum_cls, value))
    return int(default_val)


def build_adb_candidates(
    adb_cfg: dict[str, Any],
    cli_adb_path: str | None = None,
    cli_address: str | None = None,
) -> list[tuple[str, str]]:
    fallback_paths = adb_cfg.get("fallback_windows_adb_paths", [])
    port = int(adb_cfg.get("default_port", 5555))
    primary_adb = resolve_adb_binary(
        cli_adb_path or adb_cfg.get("adb_path", "adb"), fallback_paths
    )
    primary_addr = cli_address or adb_cfg.get("address", f"127.0.0.1:{port}")

    candidates: list[tuple[str, str]] = [(primary_adb, primary_addr)]

    if not primary_adb.lower().endswith(".exe") and primary_addr.startswith(
        ("127.0.0.1", "localhost")
    ):
        win_ip = detect_windows_host_ip()
        if win_ip:
            candidates.append((primary_adb, f"{win_ip}:{port}"))

    for win_adb in fallback_paths:
        if pathlib.Path(win_adb).exists():
            candidates.append((win_adb, "emulator-5554"))
            candidates.append((win_adb, f"127.0.0.1:{port}"))

    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str]] = []
    for item in candidates:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


def create_controller(
    adb_path: str,
    address: str,
    adb_cfg: dict[str, Any],
) -> AdbController:
    screencap = resolve_adb_enum(
        MaaAdbScreencapMethodEnum,
        adb_cfg.get("screencap_methods", "Default"),
        MaaAdbScreencapMethodEnum.Default,
    )
    input_method = resolve_adb_enum(
        MaaAdbInputMethodEnum,
        adb_cfg.get("input_methods", "Default"),
        MaaAdbInputMethodEnum.Default,
    )
    extra_config = adb_cfg.get("config") or {}
    return AdbController(
        adb_path=adb_path,
        address=address,
        screencap_methods=screencap,
        input_methods=input_method,
        config=extra_config,
    )


def connect_controller(
    cfg: dict[str, Any],
    cli_adb_path: str | None = None,
    cli_address: str | None = None,
    try_fallbacks: bool = True,
) -> tuple[AdbController, str, str]:
    adb_cfg = cfg.get("adb", {})
    candidates = build_adb_candidates(adb_cfg, cli_adb_path, cli_address)
    if not try_fallbacks:
        candidates = candidates[:1]

    last_err = "Unknown connection error"
    for adb_path, address in candidates:
        logger.info("Trying ADB connection: adb_path=%s | address=%s", adb_path, address)
        if not adb_path.lower().endswith(".exe") and ":" in address:
            try:
                subprocess.run(
                    [adb_path, "connect", address],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=5,
                    check=False,
                )
            except Exception as exc:
                logger.debug("Pre-connect `adb connect %s` skipped: %s", address, exc)

        controller = create_controller(adb_path, address, adb_cfg)
        job = controller.post_connection().wait()
        if job.succeeded and controller.connected:
            logger.info(
                "Connected to LDPlayer! uuid=%s | resolution=%s",
                controller.uuid,
                controller.resolution,
            )
            return controller, adb_path, address
        last_err = f"Failed to connect via {adb_path} -> {address}"
        logger.warning("%s", last_err)

    raise RuntimeError(
        f"Could not connect to LDPlayer via ADB. Last error: {last_err}\n"
        "Tips:\n"
        "  1. Enable ADB debugging in LDPlayer Settings -> Other Settings -> ADB debugging.\n"
        "  2. Set adb.adb_path='/mnt/c/LDPlayer/LDPlayer9/adb.exe' and address='emulator-5554',\n"
        "     OR use Linux adb with your Windows host IP (e.g. '<windows_ip>:5555')."
    )


class FarmTaskerSink(TaskerEventSink):
    def on_tasker_task(
        self,
        tasker: Tasker,
        noti_type: NotificationType,
        detail: TaskerEventSink.TaskerTaskDetail,
    ) -> None:
        if noti_type == NotificationType.Starting:
            logger.info("[Task #%d] Starting entry='%s'", detail.task_id, detail.entry)
        elif noti_type == NotificationType.Succeeded:
            logger.info("[Task #%d] Succeeded entry='%s'", detail.task_id, detail.entry)
        elif noti_type == NotificationType.Failed:
            logger.warning(
                "[Task #%d] Failed entry='%s' (reason=%s)",
                detail.task_id,
                detail.entry,
                detail.reason,
            )


class FarmContextSink(ContextEventSink):
    def __init__(self) -> None:
        super().__init__()
        self.completed_runs = 0
        self.total_invest_clicks = 0
        self.run_invest_clicks = 0

    def reset_run_stats(self) -> None:
        self.run_invest_clicks = 0

    def on_node_action(
        self,
        context: Context,
        noti_type: NotificationType,
        detail: ContextEventSink.NodeActionDetail,
    ) -> None:
        if noti_type == NotificationType.Succeeded:
            logger.info("[Node] Executed: %s", detail.name)
            if detail.name == "IS7_InvestConfirm":
                self.run_invest_clicks += 1
                self.total_invest_clicks += 1
            elif detail.name == "IS7_RunCycleComplete":
                self.completed_runs += 1
                logger.info(
                    "=== Completed IS7 farm cycle #%d (run invest clicks: %d | total: %d) ===",
                    self.completed_runs,
                    self.run_invest_clicks,
                    self.total_invest_clicks,
                )


def parse_roi_arg(raw_roi: str) -> tuple[int, int, int, int]:
    parts = [int(x.strip()) for x in raw_roi.split(",")]
    if len(parts) != 4:
        raise ValueError("--roi must have 4 integers: x,y,w,h")
    return (parts[0], parts[1], parts[2], parts[3])


def is_arknights_foreground(controller: Any, package: str = "com.YoStarEN.Arknights") -> bool:
    """
    Check via ADB shell whether Arknights is currently the active foreground app.
    Uses `dumpsys window` first; falls back to `pidof` if dumpsys returns empty
    output or only transient null focus (`mCurrentFocus=null`).
    Returns False if the game has crashed or exited to the Android launcher.
    """
    try:
        job = controller.post_shell(
            "dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'", timeout=5000
        ).wait()
        out = (job.get() or "") if job.succeeded else ""
        if out.strip():
            if package in out:
                return True
            if any(
                ("/" in line) and ("Window{" in line or "ActivityRecord{" in line)
                for line in out.splitlines()
            ):
                return False
    except Exception as exc:
        logger.debug("dumpsys window check failed: %s", exc)

    try:
        pid_job = controller.post_shell(f"pidof {package}", timeout=5000).wait()
        pid_out = (pid_job.get() or "") if pid_job.succeeded else ""
        return bool(pid_out.strip())
    except Exception as exc:
        logger.debug("pidof fallback check failed: %s", exc)
        return False


def should_stop_after_recovery(
    consecutive_failures: int,
    max_recovery_attempts: int,
    recovered: bool,
) -> bool:
    """
    Decide whether the farming loop must stop after a failed farm run + recovery attempt.
    `consecutive_failures` is ONLY reset when a farm run succeeds, so repeated recovery
    successes without a succeeding farm run still hit the failure cap instead of looping forever.
    """
    if consecutive_failures > max_recovery_attempts:
        return True
    return (not recovered) and (consecutive_failures >= max_recovery_attempts)


def run_recovery_task(
    tasker: Any,
    controller: Any,
    debug_dir: pathlib.Path,
    stop_event: threading.Event,
) -> bool:
    """Run the `IS7_RecoverToIS7` pipeline task; save debug/recovery_failed.png on failure."""
    logger.info("Running safe recovery task 'IS7_RecoverToIS7'...")
    job = tasker.post_task("IS7_RecoverToIS7")
    while not job.done and not stop_event.is_set():
        time.sleep(0.2)

    if stop_event.is_set():
        job.wait()
        return False

    if job.succeeded:
        logger.info("Recovery task 'IS7_RecoverToIS7' succeeded — back in IS7.")
        return True

    logger.warning("Recovery task 'IS7_RecoverToIS7' failed; capturing debug/recovery_failed.png...")
    try:
        cap_job = controller.post_screencap().wait()
        if cap_job.succeeded:
            img = cap_job.get()
            if img is not None and img.size > 0:
                save_bgr_as_png(img, debug_dir / "recovery_failed.png")
    except Exception as exc:
        logger.debug("Failed to save recovery_failed.png: %s", exc)
    return False


def cmd_check_adb(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    debug_dir = resolve_project_path(cfg.get("runtime", {}).get("debug_dir", "debug"))
    debug_dir.mkdir(parents=True, exist_ok=True)
    Toolkit.init_option(debug_dir)

    adb_cfg = cfg.get("adb", {})
    adb_bin = resolve_adb_binary(
        args.adb_path or adb_cfg.get("adb_path", "adb"),
        adb_cfg.get("fallback_windows_adb_paths", []),
    )
    try:
        devices = Toolkit.find_adb_devices(adb_bin)
        if devices:
            for idx, dev in enumerate(devices, 1):
                logger.info("  [%d] name=%s | address=%s | adb_path=%s", idx, dev.name, dev.address, dev.adb_path)
        else:
            logger.info("No devices returned by find_adb_devices(%s); trying direct connect.", adb_bin)
    except Exception as exc:
        logger.debug("Toolkit.find_adb_devices failed: %s", exc)

    controller, used_adb, used_addr = connect_controller(
        cfg, cli_adb_path=args.adb_path, cli_address=args.address, try_fallbacks=True
    )

    cap_job = controller.post_screencap().wait()
    if not cap_job.succeeded:
        logger.error("Screencap failed!")
        return 1

    img = cap_job.get()
    if img is None or img.size == 0:
        logger.error("Captured image is empty.")
        return 1

    out_path = debug_dir / "screen.png"
    save_bgr_as_png(img, out_path)
    h, w = img.shape[:2]
    logger.info(
        "ADB check PASSED! adb_path=%s | address=%s | image=%dx%d saved to %s",
        used_adb,
        used_addr,
        w,
        h,
        out_path,
    )
    return 0


def cmd_capture(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    resource_dir = resolve_project_path(cfg.get("runtime", {}).get("resource_dir", "resource"))
    image_dir = resource_dir / "image"
    slot = args.capture.strip()

    if slot == "list":
        print("Available template capture slots (saved into resource/image/):")
        for name, (fname, roi, desc) in CAPTURE_PRESETS.items():
            exists = (image_dir / fname).is_file()
            status = "OK" if exists else "MISSING"
            print(f"  [{status:7s}] {name:26s} -> {fname:34s} roi={list(roi)} | {desc}")
        return 0

    if slot not in CAPTURE_PRESETS:
        logger.error("Unknown capture slot '%s'. Use `--capture list` to see valid slots.", slot)
        return 1

    fname, default_roi, desc = CAPTURE_PRESETS[slot]
    x, y, w, h = parse_roi_arg(args.roi) if args.roi else default_roi

    debug_dir = resolve_project_path(cfg.get("runtime", {}).get("debug_dir", "debug"))
    debug_dir.mkdir(parents=True, exist_ok=True)
    Toolkit.init_option(debug_dir)

    controller, _, _ = connect_controller(
        cfg, cli_adb_path=args.adb_path, cli_address=args.address, try_fallbacks=True
    )
    controller.set_screenshot_target_short_side(720)

    cap_job = controller.post_screencap().wait()
    if not cap_job.succeeded:
        logger.error("Screencap failed!")
        return 1

    img = cap_job.get()
    img_h, img_w = img.shape[:2]
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(img_w, x + w), min(img_h, y + h)
    if x2 <= x1 or y2 <= y1:
        logger.error("Invalid crop ROI (%d,%d,%d,%d) for image %dx%d", x, y, w, h, img_w, img_h)
        return 1

    crop = img[y1:y2, x1:x2]
    out_path = image_dir / fname
    save_bgr_as_png(crop, out_path)
    save_bgr_as_png(img, debug_dir / f"full_{slot}.png")
    logger.info(
        "Captured '%s' (%s) -> %s (%dx%d from ROI [%d,%d,%d,%d])",
        slot,
        desc,
        out_path,
        x2 - x1,
        y2 - y1,
        x1,
        y1,
        x2 - x1,
        y2 - y1,
    )
    return 0


def cmd_run(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    runtime_cfg = cfg.get("runtime", {})
    is7_cfg = cfg.get("is7", {})
    resource_dir = resolve_project_path(runtime_cfg.get("resource_dir", "resource"))
    image_dir = resource_dir / "image"
    floor1_map_path = resolve_project_path(
        runtime_cfg.get("floor1_map_templates", "resource/map/floor1_templates.json")
    )
    debug_dir = resolve_project_path(runtime_cfg.get("debug_dir", "debug"))
    debug_dir.mkdir(parents=True, exist_ok=True)

    # Warn about missing core YoStarEN IS7 templates
    required_files = [
        "is7_start_explore.png",
        "is7_squad_special.png",
        "is7_confirm_card_bar.png",
        "is7_role_slow_steady.png",
        "is7_recruit_defender.png",
        "is7_op_mechanist.png",
        "is7_choose_oper_confirm.png",
        "is7_recruit_voucher.png",
        "is7_recruit_give_up.png",
        "is7_dialog_red_confirm.png",
        "is7_enter_after_recruit.png",
        "is7_movement_walk_icon.png",
        "is7_movement_engine.png",
        "is7_move_preview_enter.png",
        "is7_trader_invest_system.png",
        "is7_invest_entrance.png",
        "is7_invest_confirm.png",
        "is7_invest_limited.png",
        "is7_exit_red_icon.png",
        "is7_abandon.png",
        "is7_abandon_confirm.png",
        "is7_scatter_screen.png",
        "is7_settlement_confirm.png",
        "is7_special_exp_screen.png",
    ]
    missing_templates = [f for f in required_files if not (image_dir / f).is_file()]
    if missing_templates:
        logger.warning(
            "Missing %d YoStarEN IS7 templates in %s: %s",
            len(missing_templates),
            image_dir,
            ", ".join(missing_templates),
        )

    Toolkit.init_option(debug_dir)
    debug_enabled = bool(args.debug or runtime_cfg.get("debug_mode", False))
    Tasker.set_log_dir(debug_dir)
    Tasker.set_save_draw(bool(args.debug or runtime_cfg.get("save_draw", False)))
    Tasker.set_debug_mode(debug_enabled)
    Tasker.set_reco_image_raw(debug_enabled)
    Tasker.set_reco_image_draws(debug_enabled)
    Tasker.set_stdout_level(LoggingLevelEnum.Info if args.debug else LoggingLevelEnum.Warn)

    # 1. Load resource bundle & register pixel-based Floor 1 navigator
    logger.info("Loading MaaFramework resource bundle from %s ...", resource_dir)
    resource = Resource()
    res_job = resource.post_bundle(resource_dir).wait()
    if not res_job.succeeded or not resource.loaded:
        logger.error("Failed to load resource bundle from %s", resource_dir)
        return 1

    navigator = IS7Floor1Navigator(
        floor1_templates_path=floor1_map_path,
        allow_combat=bool(is7_cfg.get("allow_combat", False)),
        max_jumps=int(is7_cfg.get("max_map_jumps", 3)),
    )
    nav_reset = IS7NavResetAction(navigator)
    nav_set_any_node = IS7SetMovementModeAction(navigator, "any_node")
    if not resource.register_custom_action("IS7_Floor1PlanAndMove", navigator):
        logger.error("Failed to register custom action IS7_Floor1PlanAndMove")
        return 1
    if not resource.register_custom_action("IS7_ResetNavState", nav_reset):
        logger.error("Failed to register custom action IS7_ResetNavState")
        return 1
    if not resource.register_custom_action("IS7_SetModeAnyNode", nav_set_any_node):
        logger.error("Failed to register custom action IS7_SetModeAnyNode")
        return 1
    logger.info("Loaded %d pipeline nodes + Floor 1 navigator actions.", len(resource.node_list))

    # 2. Connect ADB controller
    controller, _, _ = connect_controller(
        cfg, cli_adb_path=args.adb_path, cli_address=args.address, try_fallbacks=True
    )
    controller.set_screenshot_target_short_side(720)

    # 3. Bind Tasker & attach sinks
    tasker = Tasker()
    if not tasker.bind(resource, controller):
        logger.error("Failed to bind Resource and Controller to Tasker.")
        return 1

    tasker_sink = FarmTaskerSink()
    context_sink = FarmContextSink()
    tasker.add_sink(tasker_sink)
    tasker.add_context_sink(context_sink)

    # 4. Safe Ctrl+C handling
    stop_event = threading.Event()

    def handle_sigint(signum: int, _frame: Any) -> None:
        if not stop_event.is_set():
            logger.warning("Received signal %d (Ctrl+C). Stopping Tasker safely...", signum)
            stop_event.set()
            try:
                tasker.post_stop()
            except Exception as exc:
                logger.debug("Error calling tasker.post_stop(): %s", exc)
        else:
            logger.error("Force exiting immediately.")
            sys.exit(130)

    signal.signal(signal.SIGINT, handle_sigint)
    signal.signal(signal.SIGTERM, handle_sigint)

    # 5. Run IS7 farming loop
    max_runs = args.max_runs if args.max_runs is not None else int(is7_cfg.get("max_runs", 0))
    package_name = str(is7_cfg.get("package", "com.YoStarEN.Arknights"))
    max_recovery_attempts = max(1, int(is7_cfg.get("max_recovery_attempts", 3)))
    logger.info(
        "Starting IS7 (BlackFlow) Pure-Pixel Ingot Farm | Difficulty=%s (%s) | Squad=%s | Role=%s | Op=%s | AllowCombat=%s | MaxRuns=%s",
        is7_cfg.get("difficulty_label", "MIN"),
        is7_cfg.get("difficulty", 0),
        is7_cfg.get("squad"),
        is7_cfg.get("starting_role"),
        is7_cfg.get("starting_operator"),
        is7_cfg.get("allow_combat", False),
        "infinite" if max_runs <= 0 else max_runs,
    )

    run_index = 0
    consecutive_failures = 0
    exit_code = 0
    try:
        while not stop_event.is_set():
            if max_runs > 0 and run_index >= max_runs:
                logger.info("Reached target max_runs=%d. Stopping.", max_runs)
                break

            if not is_arknights_foreground(controller, package_name):
                logger.error(
                    "Arknights (%s) is no longer in foreground (game crashed or closed). Stopping safely.",
                    package_name,
                )
                exit_code = 2
                break

            run_index += 1
            context_sink.reset_run_stats()
            t0 = time.monotonic()
            logger.info("--- Starting farm run #%d ---", run_index)
            job = tasker.post_task("IS7_Entry")

            while not job.done and not stop_event.is_set():
                time.sleep(0.2)

            if stop_event.is_set():
                job.wait()
                break

            elapsed = time.monotonic() - t0
            if job.succeeded:
                consecutive_failures = 0
                logger.info(
                    "--- Farm run #%d finished cleanly in %.1fs | Completed: %d | Total invest clicks: %d ---",
                    run_index,
                    elapsed,
                    context_sink.completed_runs,
                    context_sink.total_invest_clicks,
                )
            else:
                if not is_arknights_foreground(controller, package_name):
                    logger.error(
                        "Arknights (%s) crashed or exited during run #%d. Stopping safely.",
                        package_name,
                        run_index,
                    )
                    exit_code = 2
                    break

                consecutive_failures += 1
                if consecutive_failures > max_recovery_attempts:
                    logger.error(
                        "Farm run failed %d consecutive times despite %d recovery attempts. Stopping safely.",
                        consecutive_failures,
                        max_recovery_attempts,
                    )
                    try:
                        cap_job = controller.post_screencap().wait()
                        if cap_job.succeeded:
                            img = cap_job.get()
                            if img is not None and img.size > 0:
                                save_bgr_as_png(img, debug_dir / "recovery_failed.png")
                    except Exception as exc:
                        logger.debug("Failed to save recovery_failed.png: %s", exc)
                    exit_code = 1
                    break

                logger.warning(
                    "--- Farm run #%d ended without success (consecutive_failures=%d/%d, elapsed=%.1fs). Attempting safe recovery... ---",
                    run_index,
                    consecutive_failures,
                    max_recovery_attempts,
                    elapsed,
                )
                recovered = run_recovery_task(tasker, controller, debug_dir, stop_event)
                if stop_event.is_set():
                    break
                if should_stop_after_recovery(consecutive_failures, max_recovery_attempts, recovered):
                    logger.error(
                        "Recovery failed %d consecutive times. Saved debug/recovery_failed.png. Stopping safely.",
                        consecutive_failures,
                    )
                    exit_code = 1
                    break

                for _ in range(15):
                    if stop_event.is_set():
                        break
                    time.sleep(0.2)

            # Free per-run Tasker node/recognition history so RAM stays flat during infinite runs
            tasker.clear_cache()
    finally:
        if tasker.running:
            tasker.post_stop().wait()
        logger.info(
            "IS7 Farmer stopped safely. Total completed cycles: %d | Total invest clicks: %d",
            context_sink.completed_runs,
            context_sink.total_invest_clicks,
        )

    return exit_code


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Arknights IS7 (BlackFlow - YoStarEN) Pure-Pixel Ingot Farmer (MaaFramework 6.0.0)"
    )
    parser.add_argument(
        "--config",
        type=pathlib.Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to config.json (default: ./config.json)",
    )
    parser.add_argument("--adb-path", type=str, default=None, help="Override ADB executable path")
    parser.add_argument("--address", type=str, default=None, help="Override ADB device address")
    parser.add_argument("--max-runs", type=int, default=None, help="Stop after N runs (0 = infinite)")
    parser.add_argument(
        "--roi",
        type=str,
        default=None,
        help="Custom crop ROI `x,y,w,h` when using --capture <slot>",
    )
    parser.add_argument("--debug", action="store_true", help="Enable verbose debug logs & save draw images")

    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--check-adb",
        action="store_true",
        help="Verify ADB connection to LDPlayer and save debug/screen.png",
    )
    mode_group.add_argument(
        "--capture",
        type=str,
        metavar="SLOT",
        help="Capture & auto-crop a YoStarEN IS7 template from LDPlayer (use `--capture list` to view slots)",
    )
    mode_group.add_argument(
        "--run",
        action="store_true",
        help="Load resource/ and run the IS7 Originium Ingots farming loop",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(debug=args.debug)

    try:
        cfg = load_config(args.config)
        if args.check_adb:
            return cmd_check_adb(args, cfg)
        if args.capture:
            return cmd_capture(args, cfg)
        if args.run:
            return cmd_run(args, cfg)
        return 1
    except KeyboardInterrupt:
        logger.warning("Interrupted by user.")
        return 130
    except Exception as exc:
        logger.error("Fatal error: %s", exc, exc_info=args.debug)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
