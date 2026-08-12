"""Small dependency-free writers shared by Blender and validation tools."""

from __future__ import annotations

import json
import os
import struct
import zlib
from pathlib import Path
from typing import Any

import numpy as np


def _png_chunk(kind: bytes, payload: bytes) -> bytes:
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def write_grayscale_png(path: str | os.PathLike[str], image: np.ndarray) -> None:
    """Write a 2-D uint8 or uint16 array as a standards-compliant PNG."""
    array = np.asarray(image)
    if array.ndim != 2:
        raise ValueError("PNG image must be 2-D")
    if array.dtype == np.uint8:
        bit_depth = 8
        payload_array = array
    elif array.dtype == np.uint16:
        bit_depth = 16
        payload_array = array.astype(">u2", copy=False)
    else:
        raise ValueError("PNG image must have dtype uint8 or uint16")

    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    height, width = array.shape
    scanlines = b"".join(
        b"\x00" + payload_array[row].tobytes() for row in range(height)
    )
    header = struct.pack(">IIBBBBB", width, height, bit_depth, 0, 0, 0, 0)
    encoded = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(scanlines, level=6))
        + _png_chunk(b"IEND", b"")
    )
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_bytes(encoded)
    os.replace(temporary, output)

def write_json(path: str | os.PathLike[str], data: Any) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, output)
