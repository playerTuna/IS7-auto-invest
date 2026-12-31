#!/usr/bin/env python3
"""
Helper script to copy PaddleOCR ONNX models (det.onnx, rec.onnx, keys.txt)
from an existing MAA installation into `resource/model/ocr/` for MaaFramework v6.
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
DEFAULT_DEST_DIR = PROJECT_ROOT / "resource" / "model" / "ocr"


def normalize_wsl_path(raw: str) -> pathlib.Path:
    """Convert a Windows path like C:\\Users\\... to /mnt/c/Users/... when running in WSL."""
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", raw.strip())
    if m:
        drive = m.group(1).lower()
        rest = m.group(2).replace("\\", "/")
        return pathlib.Path(f"/mnt/{drive}/{rest}")
    return pathlib.Path(raw).expanduser()


def find_first_existing(base: pathlib.Path, rel_candidates: list[str]) -> pathlib.Path | None:
    for rel in rel_candidates:
        p = base / rel
        if p.is_file():
            return p
    return None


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
        description="Copy PaddleOCR ONNX models from MAA into resource/model/ocr/ for MaaFramework v6."
    )
    parser.add_argument(
        "--maa-dir",
        type=str,
        default=load_default_maa_dir(),
        help=f"Path to MAA installation directory (Windows or WSL path). Default: {DEFAULT_MAA_DIR}",
    )
    parser.add_argument(
        "--dest",
        type=pathlib.Path,
        default=DEFAULT_DEST_DIR,
        help=f"Destination directory for OCR models. Default: {DEFAULT_DEST_DIR}",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify copied models can be loaded by MaaFramework Resource.post_ocr_model()",
    )
    args = parser.parse_args(argv)

    maa_dir = normalize_wsl_path(args.maa_dir)
    if not maa_dir.exists():
        print(f"[ERROR] MAA directory not found: {maa_dir}", file=sys.stderr)
        print(
            "Pass your MAA folder path with --maa-dir, e.g.:\n"
            "  .venv/bin/python scripts/setup_ocr.py --maa-dir '/mnt/c/Users/.../MAA'",
            file=sys.stderr,
        )
        return 1

    # MAA v6 stores multilingual PP-OCRv6 (supports English + CJK) under resource/PaddleOCR/
    det_src = find_first_existing(
        maa_dir,
        [
            "resource/PaddleOCR/det/inference.onnx",
            "resource/PaddleOCR/det.onnx",
            "resource/model/ocr/det.onnx",
        ],
    )
    rec_src = find_first_existing(
        maa_dir,
        [
            "resource/PaddleOCR/rec/inference.onnx",
            "resource/PaddleOCR/rec.onnx",
            "resource/model/ocr/rec.onnx",
        ],
    )
    keys_src = find_first_existing(
        maa_dir,
        [
            "resource/PaddleOCR/rec/keys.txt",
            "resource/PaddleOCR/keys.txt",
            "resource/model/ocr/keys.txt",
        ],
    )

    missing = []
    if not det_src:
        missing.append("det (inference.onnx / det.onnx)")
    if not rec_src:
        missing.append("rec (inference.onnx / rec.onnx)")
    if not keys_src:
        missing.append("keys.txt")

    if missing:
        print(f"[ERROR] Could not find OCR files in {maa_dir}: {', '.join(missing)}", file=sys.stderr)
        return 1

    dest_dir: pathlib.Path = args.dest
    dest_dir.mkdir(parents=True, exist_ok=True)

    mapping = [
        (det_src, dest_dir / "det.onnx"),
        (rec_src, dest_dir / "rec.onnx"),
        (keys_src, dest_dir / "keys.txt"),
    ]

    for src, dst in mapping:
        assert src is not None
        shutil.copy2(src, dst)
        size_mb = dst.stat().st_size / (1024 * 1024)
        print(f"[OK] Copied {src} -> {dst} ({size_mb:.2f} MB)")

    if args.verify:
        from maa.resource import Resource

        res = Resource()
        job = res.post_ocr_model(dest_dir).wait()
        if job.succeeded:
            print(f"[OK] MaaFramework verified OCR models in {dest_dir}")
        else:
            print(f"[ERROR] MaaFramework failed to load OCR models from {dest_dir}", file=sys.stderr)
            return 1

    print("\nDone! OCR models are ready in:", dest_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
