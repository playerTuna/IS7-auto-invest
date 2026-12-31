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
from dataclasses import dataclass, field
from typing import Any, Callable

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

from adb_discovery import (
    DetectedDevice,
    detect_windows_host_ip,
    discover_adb_devices,
    get_app_root,
    is_windows,
    is_wsl,
    resolve_adb_enum,
    save_adb_to_config,
    select_device,
)
from is7_navigator import IS7Floor1Navigator, IS7NavResetAction, IS7SetMovementModeAction

PROJECT_ROOT = get_app_root(__file__)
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


def resolve_adb_binary(configured_adb: str, fallback_paths: list[str]) -> str:
    if configured_adb and configured_adb.strip().lower() != "auto":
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


def _screencap_method_name(method_val: int) -> str:
    mask64 = 0xFFFFFFFFFFFFFFFF
    v64 = int(method_val) & mask64
    if v64 == 0:
        return "Null"
    if v64 == (int(MaaAdbScreencapMethodEnum.Default) & mask64):
        return "Default"
    if hasattr(MaaAdbScreencapMethodEnum, "All") and v64 == (int(MaaAdbScreencapMethodEnum.All) & mask64):
        return "All"

    flags: list[str] = []
    for attr in (
        "EmulatorExtras",
        "RawWithGzip",
        "RawByNetcat",
        "Encode",
        "EncodeToFileAndPull",
        "MinicapDirect",
        "MinicapStream",
    ):
        if hasattr(MaaAdbScreencapMethodEnum, attr):
            fval = int(getattr(MaaAdbScreencapMethodEnum, attr)) & mask64
            if fval and (v64 & fval) == fval:
                flags.append(attr)
    if flags:
        return "|".join(flags)
    return str(method_val)


@dataclass
class ScreenshotReport:
    ok: bool
    width: int
    height: int
    aspect_ratio: float
    is_16_9: bool
    mean_luminance: float
    is_black: bool
    elapsed_ms: float
    method_name: str
    warnings: list[str] = field(default_factory=list)


def validate_screenshot(
    img: np.ndarray | None,
    elapsed_ms: float = 0.0,
    method_name: str = "Default",
) -> ScreenshotReport:
    """Validate screenshot dimensions, 16:9 aspect ratio, and non-black frame (MAA-style)."""
    if img is None or not isinstance(img, np.ndarray) or img.size == 0 or img.ndim != 3:
        return ScreenshotReport(
            ok=False,
            width=0,
            height=0,
            aspect_ratio=0.0,
            is_16_9=False,
            mean_luminance=0.0,
            is_black=True,
            elapsed_ms=elapsed_ms,
            method_name=method_name,
            warnings=["Captured screenshot is empty or invalid."],
        )

    height, width = int(img.shape[0]), int(img.shape[1])
    aspect = (width / height) if height > 0 else 0.0
    is_16_9 = abs(aspect - (16.0 / 9.0)) <= 0.03
    mean_lum = float(img.mean())
    is_black = mean_lum < 5.0
    warnings: list[str] = []

    if is_black:
        warnings.append(
            f"Captured frame appears black/blank (mean luminance={mean_lum:.2f} < 5.0)."
        )
    if not is_16_9:
        warnings.append(
            f"Aspect ratio {width}x{height} ({aspect:.2f}) is not 16:9; set emulator to 1280x720 (16:9) for accurate matching."
        )

    return ScreenshotReport(
        ok=not is_black,
        width=width,
        height=height,
        aspect_ratio=aspect,
        is_16_9=is_16_9,
        mean_luminance=mean_lum,
        is_black=is_black,
        elapsed_ms=elapsed_ms,
        method_name=method_name,
        warnings=warnings,
    )


def _pre_connect_if_network_adb(adb_path: str, address: str) -> None:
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


def capture_with_fallback(
    device: DetectedDevice,
    adb_cfg: dict[str, Any],
    controller_factory: Callable[[str, str, dict[str, Any]], Any] = create_controller,
) -> tuple[Any, np.ndarray, ScreenshotReport]:
    """
    Connect to `device` and capture a screenshot; if capture fails or returns a black frame,
    automatically retry fallback screencap methods (RawWithGzip, Encode, RawByNetcat).
    """
    candidate_methods: list[tuple[str, int]] = [
        (_screencap_method_name(device.screencap_methods), int(device.screencap_methods)),
        ("RawWithGzip", int(MaaAdbScreencapMethodEnum.RawWithGzip)),
        ("Encode", int(MaaAdbScreencapMethodEnum.Encode)),
        ("RawByNetcat", int(MaaAdbScreencapMethodEnum.RawByNetcat)),
    ]
    seen_methods: set[int] = set()
    ordered_methods: list[tuple[str, int]] = []
    for label, m_val in candidate_methods:
        if m_val not in seen_methods:
            seen_methods.add(m_val)
            ordered_methods.append((label, m_val))

    last_ctrl: Any = None
    last_img: np.ndarray | None = None
    last_report: ScreenshotReport = validate_screenshot(None)

    _pre_connect_if_network_adb(device.adb_path, device.address)

    for method_name, method_val in ordered_methods:
        merged_cfg = {
            **adb_cfg,
            "screencap_methods": method_val,
            "input_methods": device.input_methods,
            "config": device.config or adb_cfg.get("config") or {},
        }
        ctrl = controller_factory(device.adb_path, device.address, merged_cfg)
        conn_job = ctrl.post_connection().wait()
        if not (conn_job.succeeded and ctrl.connected):
            logger.debug("Screencap method %s failed to connect.", method_name)
            continue

        t0 = time.perf_counter()
        cap_job = ctrl.post_screencap().wait()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        img = cap_job.get() if cap_job.succeeded else None
        report = validate_screenshot(img, elapsed_ms=elapsed_ms, method_name=method_name)

        last_ctrl, last_img, last_report = ctrl, img, report
        if report.ok and img is not None:
            return ctrl, img, report

        logger.warning(
            "Screencap via %s failed validation (%s); trying next fallback method...",
            method_name,
            "; ".join(report.warnings) or "empty frame",
        )

    return last_ctrl, (last_img if last_img is not None else np.zeros((0, 0, 3), dtype=np.uint8)), last_report


def open_image_file(path: pathlib.Path) -> bool:
    """Open a saved screenshot in the default OS image viewer (Windows/WSL/Linux)."""
    resolved = path.resolve()
    try:
        if is_windows():
            os.startfile(str(resolved))  # type: ignore[attr-defined]
            return True
        if is_wsl():
            win_path = subprocess.check_output(
                ["wslpath", "-w", str(resolved)], text=True, stderr=subprocess.DEVNULL
            ).strip()
            subprocess.Popen(
                ["explorer.exe", win_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return True
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, str(resolved)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    except Exception as exc:
        logger.debug("Could not open image preview for %s: %s", resolved, exc)
    return False


def connect_controller(
    cfg: dict[str, Any],
    cli_adb_path: str | None = None,
    cli_address: str | None = None,
    try_fallbacks: bool = True,
    device_index: int | None = None,
    interactive: bool = False,
) -> tuple[AdbController, str, str]:
    adb_cfg = cfg.get("adb", {})
    devices = discover_adb_devices(adb_cfg, cli_adb_path=cli_adb_path, cli_address=cli_address)
    if not devices:
        raise RuntimeError(
            "Could not detect any running Android emulator / ADB device.\n"
            "Tips:\n"
            "  1. Start LDPlayer / MuMu / BlueStacks and enable ADB debugging in emulator settings.\n"
            "  2. Run `--detect-adb` or pass `--adb-path` and `--address` manually."
        )

    ordered: list[DetectedDevice]
    if device_index is not None:
        ordered = [select_device(devices, interactive=False, device_index=device_index)]
    elif interactive:
        chosen = select_device(devices, interactive=True)
        ordered = [chosen] + ([d for d in devices if d != chosen] if try_fallbacks else [])
    else:
        ordered = devices if try_fallbacks else devices[:1]

    last_err = "Unknown connection error"
    for dev in ordered:
        logger.info(
            "Trying ADB connection: name=%s | adb_path=%s | address=%s",
            dev.name,
            dev.adb_path,
            dev.address,
        )
        _pre_connect_if_network_adb(dev.adb_path, dev.address)
        dev_adb_cfg = {
            **adb_cfg,
            "screencap_methods": dev.screencap_methods,
            "input_methods": dev.input_methods,
            "config": dev.config or adb_cfg.get("config") or {},
        }
        controller = create_controller(dev.adb_path, dev.address, dev_adb_cfg)
        job = controller.post_connection().wait()
        if job.succeeded and controller.connected:
            logger.info(
                "Connected to %s! uuid=%s | resolution=%s",
                dev.name,
                controller.uuid,
                controller.resolution,
            )
            return controller, dev.adb_path, dev.address
        last_err = f"Failed to connect via {dev.adb_path} -> {dev.address}"
        logger.warning("%s", last_err)

    raise RuntimeError(
        f"Could not connect to emulator via ADB. Last error: {last_err}\n"
        "Tips:\n"
        "  1. Enable ADB debugging in LDPlayer / MuMu / BlueStacks settings.\n"
        "  2. Run `--check-screenshot` to verify emulator detection and screencap."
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


def cmd_detect_adb(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    debug_dir = resolve_project_path(cfg.get("runtime", {}).get("debug_dir", "debug"))
    debug_dir.mkdir(parents=True, exist_ok=True)
    Toolkit.init_option(debug_dir)

    adb_cfg = cfg.get("adb", {})
    devices = discover_adb_devices(adb_cfg, cli_adb_path=args.adb_path, cli_address=args.address)
    if not devices:
        logger.error(
            "No running emulator / ADB device detected. Start LDPlayer / MuMu / BlueStacks with ADB debugging enabled."
        )
        return 1

    print(f"Detected {len(devices)} emulator / ADB device(s):")
    for idx, dev in enumerate(devices):
        print(
            f"  [{idx}] {dev.name} | address={dev.address} | adb={dev.adb_path} "
            f"| screencap={_screencap_method_name(dev.screencap_methods)} | source={dev.source}"
        )

    if getattr(args, "save_adb", False):
        chosen = select_device(devices, interactive=False, device_index=getattr(args, "device_index", None))
        save_adb_to_config(args.config, chosen)
        logger.info("Saved %s (%s) into %s", chosen.name, chosen.address, args.config)
    return 0


def cmd_check_screenshot(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    debug_dir = resolve_project_path(cfg.get("runtime", {}).get("debug_dir", "debug"))
    debug_dir.mkdir(parents=True, exist_ok=True)
    Toolkit.init_option(debug_dir)

    adb_cfg = cfg.get("adb", {})
    devices = discover_adb_devices(adb_cfg, cli_adb_path=args.adb_path, cli_address=args.address)
    if not devices:
        logger.error(
            "No running emulator / ADB device detected. Start LDPlayer / MuMu / BlueStacks with ADB debugging enabled."
        )
        return 1

    for idx, dev in enumerate(devices):
        logger.info(
            "  [%d] %s | address=%s | adb=%s | source=%s",
            idx,
            dev.name,
            dev.address,
            dev.adb_path,
            dev.source,
        )

    device_index = getattr(args, "device_index", None)
    if device_index is not None:
        candidates = [select_device(devices, interactive=False, device_index=device_index)]
    else:
        candidates = devices

    chosen_dev: DetectedDevice | None = None
    controller: Any = None
    img: np.ndarray | None = None
    report = validate_screenshot(None)

    for dev in candidates:
        ctrl, captured, rep = capture_with_fallback(dev, adb_cfg)
        if rep.ok and captured.size > 0:
            chosen_dev, controller, img, report = dev, ctrl, captured, rep
            break
        chosen_dev, controller, img, report = dev, ctrl, captured, rep

    if not report.ok or img is None or img.size == 0 or chosen_dev is None:
        logger.error(
            "Screenshot check FAILED: %s",
            "; ".join(report.warnings) or "Unable to connect or capture frame.",
        )
        return 1

    out_path = debug_dir / "screen.png"
    save_bgr_as_png(img, out_path)

    package_name = str(cfg.get("is7", {}).get("package", "com.YoStarEN.Arknights"))
    fg = is_arknights_foreground(controller, package_name) if controller is not None else False
    aspect_label = "16:9 OK" if report.is_16_9 else f"NON-16:9 ({report.aspect_ratio:.2f})"

    print("\n=== MAA-Style Screenshot Check PASSED ===")
    print(f"  Emulator   : {chosen_dev.name} ({chosen_dev.address})")
    print(f"  ADB binary : {chosen_dev.adb_path}")
    print(f"  Screencap  : {report.method_name} ({report.elapsed_ms:.0f} ms)")
    print(f"  Resolution : {report.width}x{report.height} [{aspect_label}]")
    print(f"  Brightness : mean={report.mean_luminance:.1f} (non-black OK)")
    print(f"  Arknights  : {'Foreground (READY)' if fg else 'Not detected in foreground'}")
    print(f"  Saved to   : {out_path}")
    for warn in report.warnings:
        logger.warning("  [WARN] %s", warn)

    if getattr(args, "save_adb", False):
        save_adb_to_config(args.config, chosen_dev)
        logger.info("Saved %s (%s) into %s", chosen_dev.name, chosen_dev.address, args.config)

    if getattr(args, "open", False):
        if open_image_file(out_path):
            print(f"  Preview    : Opened {out_path.name} in default image viewer.")
        else:
            print(f"  Preview    : Open {out_path} manually to inspect.")

    return 0


def cmd_check_adb(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    return cmd_check_screenshot(args, cfg)


def cmd_menu(args: argparse.Namespace, cfg: dict[str, Any]) -> int:
    """Unified interactive menu for both `start_farm.bat` and double-clicking `IS7-Auto-Invest.exe`."""
    debug_dir = resolve_project_path(cfg.get("runtime", {}).get("debug_dir", "debug"))
    debug_dir.mkdir(parents=True, exist_ok=True)
    Toolkit.init_option(debug_dir)

    selected_index: int | None = getattr(args, "device_index", None)

    while True:
        cfg = load_config(args.config)
        adb_cfg = cfg.get("adb", {})
        devices = discover_adb_devices(adb_cfg, cli_adb_path=args.adb_path, cli_address=args.address)
        if devices:
            idx = selected_index if (selected_index is not None and 0 <= selected_index < len(devices)) else 0
            active = devices[idx]
            emu_summary = f"{active.name} ({active.address}) [{active.source}]"
        else:
            emu_summary = "NOT DETECTED (start LDPlayer / MuMu / BlueStacks with ADB enabled)"

        print("\n========================================================")
        print("  Arknights IS7 (BlackFlow) — Originium Ingot Farmer")
        print(f"  Emulator : {emu_summary}")
        print("========================================================")
        print("  [1] Start Auto-Farm IS7 (Default - press Enter)")
        print("  [2] Auto-Detect Emulator & Check Screenshot (open image)")
        print("  [3] Test 1 Farm Cycle / Select Emulator")
        print("  [0] Exit")

        try:
            choice = input("\nSelect [1]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        if choice in ("", "1"):
            run_args = argparse.Namespace(**vars(args))
            run_args.device_index = selected_index
            run_args.max_runs = args.max_runs
            try:
                cmd_run(run_args, cfg)
            except Exception as exc:
                logger.error("Could not start farm run: %s", exc)
        elif choice == "2":
            chk_args = argparse.Namespace(**vars(args))
            chk_args.device_index = selected_index
            chk_args.open = True
            cmd_check_screenshot(chk_args, cfg)
        elif choice == "3":
            print("\n  [1] Run 1 Test Farm Cycle (--max-runs 1)")
            print("  [2] Select & Save Emulator to config.json")
            print("  [3] Reset config.json ADB back to 'auto'")
            print("  [0] Back")
            try:
                sub = input("Select [1]: ").strip()
            except (EOFError, KeyboardInterrupt):
                continue
            if sub in ("", "1"):
                test_args = argparse.Namespace(**vars(args))
                test_args.device_index = selected_index
                test_args.max_runs = 1
                try:
                    cmd_run(test_args, cfg)
                except Exception as exc:
                    logger.error("Could not start test farm cycle: %s", exc)
            elif sub == "2":
                if not devices:
                    print("No emulator detected. Start your emulator first, then retry.")
                    continue
                try:
                    picked = select_device(devices, interactive=True)
                    save_adb_to_config(args.config, picked)
                    # Saved explicit device is placed at index 0 on the next discovery pass
                    selected_index = 0
                    print(f"Saved {picked.name} ({picked.address}) to {args.config}.")
                except ValueError as exc:
                    print(f"Selection error: {exc}")
            elif sub == "3":
                save_adb_to_config(args.config, None)
                selected_index = None
                print(f"Reset {args.config} ADB settings to 'auto'.")
        elif choice == "0":
            return 0
        else:
            print(f"Unknown option '{choice}'. Enter 1, 2, 3, or 0.")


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
        cfg,
        cli_adb_path=args.adb_path,
        cli_address=args.address,
        try_fallbacks=True,
        device_index=getattr(args, "device_index", None),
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

    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)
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
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)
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
    parser.add_argument(
        "--device-index",
        type=int,
        default=None,
        help="0-based index from `--detect-adb` when multiple emulators are running",
    )
    parser.add_argument("--max-runs", type=int, default=None, help="Stop after N runs (0 = infinite)")
    parser.add_argument(
        "--roi",
        type=str,
        default=None,
        help="Custom crop ROI `x,y,w,h` when using --capture <slot>",
    )
    parser.add_argument("--open", action="store_true", help="Open saved debug/screen.png after screenshot check")
    parser.add_argument("--save-adb", action="store_true", help="Save auto-detected emulator ADB into config.json")
    parser.add_argument("--debug", action="store_true", help="Enable verbose debug logs & save draw images")

    mode_group = parser.add_mutually_exclusive_group(required=False)
    mode_group.add_argument(
        "--menu",
        action="store_true",
        help="Launch interactive menu (default when started with no mode flags)",
    )
    mode_group.add_argument(
        "--detect-adb",
        action="store_true",
        help="Auto-detect running Android emulators and print their ADB paths/addresses (MAA-style)",
    )
    mode_group.add_argument(
        "--check-screenshot",
        action="store_true",
        help="Auto-detect emulator, validate 16:9 non-black screenshot, and save debug/screen.png",
    )
    mode_group.add_argument(
        "--check-adb",
        action="store_true",
        help="Alias of --check-screenshot: verify ADB connection and save debug/screen.png",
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
    args = parser.parse_args(argv)
    if not any(
        (args.menu, args.detect_adb, args.check_screenshot, args.check_adb, args.capture, args.run)
    ):
        args.menu = True
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(debug=args.debug)

    try:
        cfg = load_config(args.config)
        if args.menu:
            return cmd_menu(args, cfg)
        if args.detect_adb:
            return cmd_detect_adb(args, cfg)
        if args.check_screenshot or args.check_adb:
            return cmd_check_screenshot(args, cfg)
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
