#!/usr/bin/env python3
"""Create a deterministic manifest for screenshot sources."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

SUPPORTED = {".png", ".jpg", ".jpeg", ".webp"}


def _png_size(data: bytes) -> tuple[int, int] | None:
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
        return None
    return struct.unpack(">II", data[16:24])


def _webp_size(data: bytes) -> tuple[int, int] | None:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP" or len(data) < 20:
        return None
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
        return width, height
    if chunk == b"VP8 " and len(data) >= 30:
        # Lossy WebP stores the VP8 frame tag, start code, then 16-bit
        # little-endian width/height in the first frame header.
        frame = data[20:]
        if len(frame) >= 10 and frame[3:6] == b"\x9d\x01\x2a":
            width = int.from_bytes(frame[6:8], "little") & 0x3FFF
            height = int.from_bytes(frame[8:10], "little") & 0x3FFF
            return width, height
    if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        # Lossless WebP packs 14-bit width and height into four bytes.
        b0, b1, b2, b3 = data[21:25]
        width = 1 + (((b1 & 0x3F) << 8) | b0)
        height = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | (b1 >> 6))
        return width, height
    return None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    if data[:2] != b"\xff\xd8":
        return None
    index = 2
    while index + 9 < len(data):
        if data[index] != 0xFF:
            index += 1
            continue
        while index < len(data) and data[index] == 0xFF:
            index += 1
        if index >= len(data):
            break
        marker = data[index]
        index += 1
        if marker in {0xD8, 0xD9}:
            continue
        if index + 2 > len(data):
            break
        segment_length = int.from_bytes(data[index:index + 2], "big")
        if segment_length < 2 or index + segment_length > len(data):
            break
        if marker in set(range(0xC0, 0xC4)) | set(range(0xC5, 0xC8)) | set(range(0xC9, 0xCC)) | set(range(0xCD, 0xD0)):
            if segment_length >= 7:
                height = int.from_bytes(data[index + 3:index + 5], "big")
                width = int.from_bytes(data[index + 5:index + 7], "big")
                return width, height
        index += segment_length
    return None


def image_size(path: Path) -> tuple[int, int] | None:
    data = path.read_bytes()
    return _png_size(data) or _webp_size(data) or _jpeg_size(data)


def build_manifest(source_dir: Path) -> dict:
    if not source_dir.is_dir():
        raise ValueError(f"Input directory does not exist: {source_dir}")

    images = []
    warnings = []
    for path in sorted(p for p in source_dir.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED):
        relative = path.relative_to(source_dir).as_posix()
        data = path.read_bytes()
        dimensions = image_size(path)
        item = {
            "file": relative,
            "extension": path.suffix.lower().lstrip("."),
            "mime": {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}[path.suffix.lower()],
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        if dimensions:
            item["width"], item["height"] = dimensions
        else:
            item["width"] = None
            item["height"] = None
            warnings.append(f"Could not read dimensions: {relative}")
        if len(data) > 10 * 1024 * 1024:
            warnings.append(f"Large image over 10MB: {relative}")
        images.append(item)

    if not images:
        raise ValueError(f"No PNG, JPG, JPEG, or WebP images found in {source_dir}")

    first_by_hash = {}
    for item in images:
        original = first_by_hash.get(item["sha256"])
        if original:
            item["duplicateOf"] = original
            warnings.append(f"Byte-identical duplicate: {item['file']} matches {original}")
        else:
            first_by_hash[item["sha256"]] = item["file"]

    context = source_dir / "context.md"
    return {
        "version": "0.2",
        "sourceDirectory": source_dir.name,
        "images": images,
        "contextFile": "context.md" if context.is_file() else None,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        manifest = build_manifest(args.source_dir)
    except (OSError, ValueError) as exc:
        print(f"inspect_sources: {exc}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(manifest['images'])} image records to {args.output}")
    if manifest["warnings"]:
        for warning in manifest["warnings"]:
            print(f"warning: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
