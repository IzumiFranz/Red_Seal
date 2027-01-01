"""Generate multi-size Windows .ico from Redseal's QPainter shield icon."""

from __future__ import annotations

import os
from pathlib import Path
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from redseal.ui.theme import CRIMSON, INPUT_BORDER, SURFACE_BG, make_shield_icon

SIZES = (16, 24, 32, 48, 64, 128, 256)
OUT_ICO = Path(__file__).resolve().parent / "redseal.ico"


def _render_png_bytes(size: int) -> bytes:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    margin = max(1.0, size * 0.04)
    rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    radius = size * 0.22
    p.setPen(QPen(QColor(INPUT_BORDER), max(0.8, size * 0.03)))
    p.setBrush(QColor(SURFACE_BG))
    p.drawRoundedRect(rect, radius, radius)

    inner_sz = max(10, int(round(size * 0.68)))
    shield_pm = make_shield_icon(color=CRIMSON, size=inner_sz).pixmap(inner_sz, inner_sz)
    x = (size - inner_sz) / 2.0
    y = (size - inner_sz) / 2.0
    p.drawPixmap(QRectF(x, y, inner_sz, inner_sz), shield_pm, QRectF(shield_pm.rect()))
    p.end()

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    if not pm.save(buf, "PNG"):
        raise RuntimeError(f"Failed to encode {size}px PNG frame")
    return bytes(buf.data())


def _write_ico(frames: list[tuple[int, bytes]], out_path: Path) -> None:
    """Write a PNG-encoded multi-resolution Windows ICO file."""
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = bytearray()
    payload = bytearray()

    for size, data in frames:
        dim = 0 if size >= 256 else size
        entries.extend(
            struct.pack(
                "<BBBBHHII",
                dim,
                dim,
                0,
                0,
                1,
                32,
                len(data),
                offset,
            )
        )
        payload.extend(data)
        offset += len(data)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(header + bytes(entries) + bytes(payload))


def main() -> int:
    _app = QApplication.instance() or QApplication(sys.argv)
    frames = [(sz, _render_png_bytes(sz)) for sz in SIZES]
    _write_ico(frames, OUT_ICO)
    print(f"Generated {OUT_ICO} ({OUT_ICO.stat().st_size} bytes, {len(frames)} sizes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
