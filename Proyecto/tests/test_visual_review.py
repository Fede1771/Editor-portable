"""Escenas Qt aisladas. conftest.py redirige las preferencias a un INI temporal."""
import os
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFont, QFontDatabase, QFontMetrics
from PySide6.QtTest import QTest

from app.Interfaz.main_window import MainWindow
from app.Interfaz.tools_panel import ToolFinder


@pytest.mark.parametrize("width,height", [(1024, 720), (1440, 900)])
def test_document_and_keyboard_search(qapp, tmp_path, width, height):
    def capture(widget, name):
        qapp.processEvents()
        frame = widget.grab()
        assert not frame.isNull()
        if output := os.getenv("EDITORPDF_REVIEW_OUTPUT"):
            assert frame.save(str(Path(output) / f"{width}-{name}.png"))

    pdf = tmp_path / "Documento de prueba para revisar las herramientas del editor.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 90), "Documento sintetico - revision local")
        doc.save(pdf)
    # Qt offscreen on Windows may start without any system font registered.
    original_font = qapp.font()
    font_id = -1
    if not QFontMetrics(original_font).inFont("A"):
        font_path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/segoeui.ttf"
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        assert font_id >= 0, "Se requiere Segoe UI para las capturas sin pantalla"
        qapp.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0], 9))
    window = MainWindow()
    try:
        window.resize(width, height)
        window.show()
        window.open_file(str(pdf))
        assert window.current_tab() is not None
        capture(window, "documento")
        finder = ToolFinder([action for action in vars(window).values()
                             if isinstance(action, QAction) and action is not window.a_commands], window)
        finder.show()
        finder.activateWindow()
        qapp.processEvents()
        assert finder.search.hasFocus()
        assert finder.search.fontMetrics().inFontUcs4(ord("á"))
        QTest.keyClicks(finder.search, "buscar")
        assert finder.items.count() >= 1
        QTest.keyClick(finder.search, Qt.Key_Tab)
        assert finder.items.hasFocus()
        capture(finder, "buscador")
        QTest.keyClick(finder.items, Qt.Key_Escape)
        assert not finder.isVisible()
    finally:
        window.close()
        if font_id >= 0:
            qapp.setFont(original_font)
            QFontDatabase.removeApplicationFont(font_id)
