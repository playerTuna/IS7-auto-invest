"""
Cross-platform MAA-style ADB & Emulator auto-discovery and PyInstaller path helpers.
Works natively on Windows (using MaaFramework's Toolkit.find_adb_devices + common emulator scan)
and preserves full WSL -> Windows adb.exe compatibility.
"""

from __future__ import annotations

import json
import logging
import os
import pathlib
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Any, Callable

from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum
from maa.toolkit import Toolkit

logger = logging.getLogger("is7_farm")

COMMON_EMULATOR_ADB_RELPATHS: tuple[tuple[str, str], ...] = (
    ("LDPlayer 14", "LDPlayer/LDPlayer14/adb.exe"),
    ("LDPlayer 9", "LDPlayer/LDPlayer9/adb.exe"),
    ("LDPlayer 4", "LDPlayer/LDPlayer4.0/adb.exe"),
    ("MuMu Player 12 (Global)", "Program Files/Netease/MuMuPlayerGlobal-12.0/shell/adb.exe"),
    ("MuMu Player 12", "Program Files/Netease/MuMu Player 12/shell/adb.exe"),
    ("MuMu Player 12 (Root)", "MuMuPlayerGlobal-12.0/shell/adb.exe"),
    ("BlueStacks 5", "Program Files/BlueStacks_nxt/HD-Adb.exe"),
    ("NoxPlayer (x86)", "Program Files (x86)/Nox/bin/nox_adb.exe"),
    ("NoxPlayer", "Nox/bin/nox_adb.exe"),
    ("MEmu", "Program Files/Microvirt/MEmu/adb.exe"),
)

SCAN_DRIVES: tuple[str, ...] = ("C", "D", "E", "F")


@dataclass
class DetectedDevice:
    name: str
    adb_path: str
    address: str
    screencap_methods: int
    input_methods: int
    config: dict[str, Any] = field(default_factory=dict)
    source: str = "auto"


def is_windows() -> bool:
    return sys.platform == "win32"


def is_wsl() -> bool:
    if sys.platform != "linux":
        return False
    release = platform.release().lower()
    if "microsoft" in release or "wsl" in release:
        return True
    try:
        proc_ver = pathlib.Path("/proc/version").read_text(encoding="utf-8", errors="ignore").lower()
        return "microsoft" in proc_ver or "wsl" in proc_ver
    except Exception:
        return False


def get_app_root(module_file: str | pathlib.Path | None = None) -> pathlib.Path:
    """Return the external application directory (safe for both source & PyInstaller frozen .exe)."""
    if getattr(sys, "frozen", False):
        return pathlib.Path(sys.executable).resolve().parent
    if module_file is not None:
        return pathlib.Path(module_file).resolve().parent
    return pathlib.Path(__file__).resolve().parent


def resolve_adb_enum(enum_cls: Any, value: Any, default_val: Any) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, str) and hasattr(enum_cls, value):
        return int(getattr(enum_cls, value))
    return int(default_val)


def _is_auto_value(val: str | None) -> bool:
    return not val or val.strip().lower() == "auto"


def _adb_exists(adb_path: str) -> str | None:
    if not adb_path:
        return None
    p = pathlib.Path(adb_path)
    if p.is_file():
        return str(p)
    found = shutil.which(adb_path)
    if found:
        return found
    return None


def _guess_emulator_name(adb_path: str) -> str:
    low = adb_path.lower()
    if "ldplayer" in low:
        return "LDPlayer"
    if "mumu" in low:
        return "MuMu Player"
    if "bluestacks" in low or "hd-adb" in low:
        return "BlueStacks"
    if "nox" in low:
        return "NoxPlayer"
    if "memu" in low or "microvirt" in low:
        return "MEmu"
    return "ADB Device"


def scan_common_emulator_adb_paths(windows_mode: bool | None = None) -> list[str]:
    """Scan common Windows emulator install folders across drives C-F (works on Windows & WSL)."""
    win = is_windows() if windows_mode is None else windows_mode
    found: list[str] = []
    seen: set[str] = set()

    for drive in SCAN_DRIVES:
        for _label, rel in COMMON_EMULATOR_ADB_RELPATHS:
            if win:
                candidate = pathlib.Path(f"{drive}:/{rel}")
            else:
                candidate = pathlib.Path(f"/mnt/{drive.lower()}/{rel}")
            try:
                if candidate.is_file():
                    resolved = str(candidate)
                    key = resolved.lower()
                    if key not in seen:
                        seen.add(key)
                        found.append(resolved)
            except OSError:
                continue

    return found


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


def _normalize_methods(
    adb_path: str,
    screencap_methods: int,
    input_methods: int,
    adb_cfg: dict[str, Any],
    wsl_mode: bool,
) -> tuple[int, int]:
    cfg_sc_raw = adb_cfg.get("screencap_methods", "Default")
    cfg_in_raw = adb_cfg.get("input_methods", "Default")

    sc_explicit = isinstance(cfg_sc_raw, int) or (
        isinstance(cfg_sc_raw, str) and cfg_sc_raw.strip().lower() not in ("", "default", "auto")
    )
    in_explicit = isinstance(cfg_in_raw, int) or (
        isinstance(cfg_in_raw, str) and cfg_in_raw.strip().lower() not in ("", "default", "auto")
    )

    sc = (
        resolve_adb_enum(MaaAdbScreencapMethodEnum, cfg_sc_raw, MaaAdbScreencapMethodEnum.Default)
        if sc_explicit
        else int(screencap_methods or MaaAdbScreencapMethodEnum.Default)
    )
    inp = (
        resolve_adb_enum(MaaAdbInputMethodEnum, cfg_in_raw, MaaAdbInputMethodEnum.Default)
        if in_explicit
        else int(input_methods or MaaAdbInputMethodEnum.Default)
    )

    if wsl_mode and adb_path.lower().endswith(".exe"):
        if not sc_explicit:
            sc = int(MaaAdbScreencapMethodEnum.RawWithGzip)
        if not in_explicit:
            inp = int(MaaAdbInputMethodEnum.AdbShell)

    return sc, inp


def _safe_find(
    finder: Callable[[str | None], list[Any]],
    specified_adb: str | None = None,
) -> list[Any]:
    try:
        if specified_adb is None:
            return list(finder(None) or [])
        return list(finder(specified_adb) or [])
    except TypeError:
        try:
            return list(finder() or []) if specified_adb is None else []
        except Exception as exc:
            logger.debug("ADB finder(%s) failed: %s", specified_adb, exc)
            return []
    except Exception as exc:
        logger.debug("ADB finder(%s) failed: %s", specified_adb, exc)
        return []


def _to_detected_device(
    raw_dev: Any,
    adb_cfg: dict[str, Any],
    wsl_mode: bool,
    source: str,
) -> DetectedDevice:
    adb_path = str(getattr(raw_dev, "adb_path", ""))
    address = str(getattr(raw_dev, "address", ""))
    name = str(getattr(raw_dev, "name", "") or _guess_emulator_name(adb_path))
    raw_sc = int(getattr(raw_dev, "screencap_methods", 0) or 0)
    raw_in = int(getattr(raw_dev, "input_methods", 0) or 0)
    raw_cfg = dict(getattr(raw_dev, "config", None) or {})
    merged_cfg = {**raw_cfg, **(adb_cfg.get("config") or {})}
    sc, inp = _normalize_methods(adb_path, raw_sc, raw_in, adb_cfg, wsl_mode)
    return DetectedDevice(
        name=name,
        adb_path=adb_path,
        address=address,
        screencap_methods=sc,
        input_methods=inp,
        config=merged_cfg,
        source=source,
    )


def discover_adb_devices(
    adb_cfg: dict[str, Any],
    cli_adb_path: str | None = None,
    cli_address: str | None = None,
    finder: Callable[[str | None], list[Any]] | None = None,
    windows_mode: bool | None = None,
    wsl_mode: bool | None = None,
) -> list[DetectedDevice]:
    """
    Discover available Android emulator ADB devices using MAA's Toolkit.find_adb_devices()
    with graceful fallback to common emulator install paths on C:-F:.
    """
    win = is_windows() if windows_mode is None else windows_mode
    wsl = is_wsl() if wsl_mode is None else wsl_mode
    adb_finder = finder or Toolkit.find_adb_devices

    results: list[DetectedDevice] = []
    seen: set[tuple[str, str]] = set()

    def add_device(dev: DetectedDevice) -> None:
        if not dev.adb_path or not dev.address:
            return
        key = (dev.adb_path.lower(), dev.address.lower())
        if key not in seen:
            seen.add(key)
            results.append(dev)

    # 1. Pre-query native MAA discovery so explicit config keeps Toolkit's optimal methods & extras
    toolkit_raw = _safe_find(adb_finder, None)
    toolkit_devices = [
        _to_detected_device(raw_dev, adb_cfg, wsl, source="toolkit")
        for raw_dev in toolkit_raw
    ]
    toolkit_by_key: dict[tuple[str, str], DetectedDevice] = {
        (d.adb_path.lower(), d.address.lower()): d for d in toolkit_devices if d.adb_path and d.address
    }

    # 2. Explicit CLI or configured non-"auto" ADB path/address (placed first)
    raw_adb = cli_adb_path if not _is_auto_value(cli_adb_path) else adb_cfg.get("adb_path")
    raw_addr = cli_address if not _is_auto_value(cli_address) else adb_cfg.get("address")

    if not _is_auto_value(raw_adb):
        resolved_adb = _adb_exists(str(raw_adb))
        if resolved_adb is None:
            logger.warning(
                "Configured adb_path '%s' was not found; falling back to auto-discovery.",
                raw_adb,
            )
        else:
            if not _is_auto_value(raw_addr):
                match_key = (resolved_adb.lower(), str(raw_addr).lower())
                matched_tk = toolkit_by_key.get(match_key)
                if matched_tk is not None:
                    add_device(
                        DetectedDevice(
                            name=matched_tk.name,
                            adb_path=matched_tk.adb_path,
                            address=matched_tk.address,
                            screencap_methods=matched_tk.screencap_methods,
                            input_methods=matched_tk.input_methods,
                            config=dict(matched_tk.config),
                            source="explicit",
                        )
                    )
                else:
                    sc, inp = _normalize_methods(
                        resolved_adb,
                        int(MaaAdbScreencapMethodEnum.Default),
                        int(MaaAdbInputMethodEnum.Default),
                        adb_cfg,
                        wsl,
                    )
                    add_device(
                        DetectedDevice(
                            name=_guess_emulator_name(resolved_adb),
                            adb_path=resolved_adb,
                            address=str(raw_addr),
                            screencap_methods=sc,
                            input_methods=inp,
                            config=dict(adb_cfg.get("config") or {}),
                            source="explicit",
                        )
                    )
            else:
                for raw_dev in _safe_find(adb_finder, resolved_adb):
                    add_device(_to_detected_device(raw_dev, adb_cfg, wsl, source="explicit_scan"))

    # 3. Remaining native MAA discovery devices (running LDPlayer/MuMu/BlueStacks/Nox/MEmu)
    for dev in toolkit_devices:
        add_device(dev)

    # 3. Fallback scan of configured fallback paths + common emulator folders (essential for WSL)
    if not results:
        fallback_bins: list[str] = []
        for p in adb_cfg.get("fallback_windows_adb_paths") or []:
            found = _adb_exists(str(p))
            if found:
                fallback_bins.append(found)
        fallback_bins.extend(scan_common_emulator_adb_paths(windows_mode=win))

        port = int(adb_cfg.get("default_port", 5555))
        seen_bins: set[str] = set()
        for adb_bin in fallback_bins:
            bkey = adb_bin.lower()
            if bkey in seen_bins:
                continue
            seen_bins.add(bkey)

            found_via_bin = _safe_find(adb_finder, adb_bin)
            if found_via_bin:
                for raw_dev in found_via_bin:
                    add_device(_to_detected_device(raw_dev, adb_cfg, wsl, source="path_scan"))
            else:
                sc, inp = _normalize_methods(
                    adb_bin,
                    int(MaaAdbScreencapMethodEnum.Default),
                    int(MaaAdbInputMethodEnum.Default),
                    adb_cfg,
                    wsl,
                )
                for default_addr in ("emulator-5554", f"127.0.0.1:{port}"):
                    add_device(
                        DetectedDevice(
                            name=_guess_emulator_name(adb_bin),
                            adb_path=adb_bin,
                            address=default_addr,
                            screencap_methods=sc,
                            input_methods=inp,
                            config=dict(adb_cfg.get("config") or {}),
                            source="path_fallback",
                        )
                    )

    # 4. Last-resort Linux adb + Windows host IP fallback for WSL
    if not results and wsl:
        linux_adb = shutil.which("adb")
        win_ip = detect_windows_host_ip()
        port = int(adb_cfg.get("default_port", 5555))
        if linux_adb and win_ip:
            sc, inp = _normalize_methods(
                linux_adb,
                int(MaaAdbScreencapMethodEnum.Default),
                int(MaaAdbInputMethodEnum.Default),
                adb_cfg,
                wsl,
            )
            add_device(
                DetectedDevice(
                    name="WSL Host ADB",
                    adb_path=linux_adb,
                    address=f"{win_ip}:{port}",
                    screencap_methods=sc,
                    input_methods=inp,
                    config=dict(adb_cfg.get("config") or {}),
                    source="wsl_host_ip",
                )
            )

    return results


def select_device(
    devices: list[DetectedDevice],
    interactive: bool = False,
    device_index: int | None = None,
    input_fn: Callable[[str], str] | None = None,
) -> DetectedDevice:
    if not devices:
        raise RuntimeError(
            "No Android emulator / ADB device detected.\n"
            "Make sure LDPlayer / MuMu / BlueStacks is running with ADB debugging enabled."
        )

    if device_index is not None:
        if device_index < 0 or device_index >= len(devices):
            raise ValueError(
                f"Invalid --device-index {device_index}: found {len(devices)} device(s) (valid: 0..{len(devices) - 1})."
            )
        return devices[device_index]

    if len(devices) == 1 or not interactive:
        return devices[0]

    print("\nDetected emulators / ADB devices:")
    for idx, dev in enumerate(devices, 1):
        print(f"  [{idx}] {dev.name} | address={dev.address} | adb={dev.adb_path}")
    prompt_fn = input_fn or input
    raw = prompt_fn(f"Select device [1-{len(devices)}] (Enter = 1): ").strip()
    if not raw:
        return devices[0]
    try:
        choice = int(raw)
        if 1 <= choice <= len(devices):
            return devices[choice - 1]
    except ValueError:
        pass
    raise ValueError(f"Invalid selection '{raw}'. Expected a number between 1 and {len(devices)}.")


def save_adb_to_config(config_path: pathlib.Path, device: DetectedDevice | None) -> None:
    """Persist a chosen DetectedDevice into config.json, or reset adb_path/address to 'auto' when None."""
    data = json.loads(config_path.read_text(encoding="utf-8"))
    adb_section = data.setdefault("adb", {})
    if device is None:
        adb_section["adb_path"] = "auto"
        adb_section["address"] = "auto"
    else:
        adb_section["adb_path"] = device.adb_path
        adb_section["address"] = device.address
    config_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
