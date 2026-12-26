"""Pruebas de endurecimiento: debounce, logging privado, timeouts, WebP y undo limpio."""
from __future__ import annotations

import pymupdf as fitz
import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from app.Documentos import creation
from app.Infraestructura import background, logging_setup, settings_store
from app.Interfaz.doc_tab import DocTab
from app.Interfaz.search_bar import FloatingSearchBar
from app.Seguridad import privacy


def test_webp_supported_in_creation():
    assert ".webp" in creation.IMAGE_EXTS
    assert "*.webp" in creation.file_filter()


def test_search_bar_debounces_text_changes(qapp):
    bar = FloatingSearchBar()
    emitted: list[str] = []
    bar.searchTextChanged.connect(emitted.append)

    bar.edit.setText("h")
    bar.edit.setText("ho")
    bar.edit.setText("hola")
    assert emitted == []

    bar._flush_and_next()
    assert emitted == ["hola"]

    bar.edit.setText("")
    assert emitted == ["hola", ""]
    bar.deleteLater()
    QApplication.processEvents()


def test_logging_respects_private_mode():
    privacy._SESSION_PRIVATE_MODE = True
    entry = logging_setup.log_event("info", "test_private_event", code=1)
    assert entry["event"] == "test_private_event"
    assert any(e["event"] == "test_private_event" for e in logging_setup.get_recent_logs())


def test_logging_uses_isolated_settings_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITORPDF_SETTINGS_DIR", str(tmp_path))
    assert settings_store.settings_dir() == str(tmp_path)
    assert logging_setup._log_dir() == tmp_path / "logs"


def test_run_pdf_job_timeout_terminates_cleanly(qapp):
    doc = fitz.open()
    doc.new_page()
    try:
        with pytest.raises((TimeoutError, RuntimeError)):
            background.run_pdf_job(
                None,
                "Prueba de timeout…",
                "inspect",
                doc,
                timeout_seconds=0.05,
                cancellable=True,
            )
    finally:
        doc.close()


def test_doc_tab_undo_restores_clean_modified_state(qapp):
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Inicial")
    tab = DocTab("", doc)
    try:
        assert tab.modified is False
        tab.run_edit(lambda d: d[0].insert_text((72, 100), "Cambio"))
        assert tab.modified is True
        tab.undo()
        assert tab.modified is False
        tab.redo()
        assert tab.modified is True
    finally:
        tab.close_document()
        tab.deleteLater()
        QCoreApplication.processEvents()
