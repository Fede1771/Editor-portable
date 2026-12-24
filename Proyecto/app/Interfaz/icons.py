"""Cargador unificado de iconos vectoriales Lucide con adaptación HiDPI y QPalette."""
from __future__ import annotations

import os
import sys
from functools import lru_cache

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication


def resolve_icons_dir() -> str:
    """Devuelve la carpeta `data/icons` tanto en ejecución desde fuentes como en binario empaquetado."""
    candidates: list[str] = []
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        meipass = getattr(sys, "_MEIPASS", exe_dir)
        candidates.extend([
            os.path.join(meipass, "data", "icons"),
            os.path.join(exe_dir, "_internal", "data", "icons"),
            os.path.join(exe_dir, "data", "icons"),
        ])
    app_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    candidates.append(os.path.join(app_root, "data", "icons"))
    for cand in candidates:
        if os.path.isdir(cand):
            return cand
    return candidates[-1]


def _palette_colors() -> tuple[str, str]:
    app = QApplication.instance()
    if app is None:
        return ("#1f2328", "#888888")
    pal = app.palette()
    normal = pal.color(QPalette.ColorGroup.Normal, QPalette.ColorRole.WindowText).name()
    disabled = pal.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText).name()
    if disabled == normal:
        c = QColor(normal)
        disabled = "#7a7a7a" if c.lightness() < 128 else "#9a9a9a"
    return (normal, disabled)


@lru_cache(maxsize=256)
def _render_icon_cached(name: str, normal_hex: str, disabled_hex: str, size: int) -> QIcon:
    svg_path = os.path.join(resolve_icons_dir(), f"{name}.svg")
    if not os.path.isfile(svg_path):
        return QIcon()
    with open(svg_path, "r", encoding="utf-8") as fh:
        raw_svg = fh.read()

    icon = QIcon()
    # Renderizar a 2x para conservar nitidez en pantallas HiDPI
    render_px = max(16, size * 2)
    for color_hex, mode in ((normal_hex, QIcon.Mode.Normal), (disabled_hex, QIcon.Mode.Disabled)):
        svg = raw_svg.replace("currentColor", color_hex)
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        pix = QPixmap(QSize(render_px, render_px))
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        renderer.render(painter)
        painter.end()
        pix.setDevicePixelRatio(2.0)
        icon.addPixmap(pix, mode)
    return icon


def lucide_icon(name: str, size: int = 18) -> QIcon:
    """Devuelve un QIcon vectorial de Lucide coloreado según la paleta activa."""
    normal_hex, disabled_hex = _palette_colors()
    return _render_icon_cached(name, normal_hex, disabled_hex, size)


def clear_icon_cache() -> None:
    """Limpia la caché al cambiar el tema del sistema."""
    _render_icon_cached.cache_clear()
