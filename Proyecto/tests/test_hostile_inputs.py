"""Suite de entradas hostiles y verificación de auditoría, firmas, OCR, comparación y CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pymupdf as fitz
import pytest
from PySide6.QtWidgets import QApplication

from app.Documentos import attachments as att_mod
from app.Infraestructura import cli
from app.Documentos import compare as cmp_mod
from app.Documentos import document_io as dio
from app.Interfaz import icons as icons_mod
from app.OCR import ocr as ocr_mod
from app.Seguridad import redaction_audit as audit_mod
from app.Seguridad import security as sec_mod
from app.Infraestructura import settings_store


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_pdf(path: Path, pages: list[str], *, title: str = "", author: str = "") -> Path:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page(width=595, height=842)
        if text:
            page.insert_text((72, 72), text, fontsize=12)
    if title or author:
        doc.set_metadata({"title": title, "author": author})
    doc.save(str(path))
    doc.close()
    return path


def test_hostile_corrupt_and_truncated_pdfs(tmp_path):
    bad_empty = tmp_path / "empty.pdf"
    bad_empty.write_bytes(b"")
    bad_hdr = tmp_path / "not_pdf.pdf"
    bad_hdr.write_bytes(b"NOT A PDF AT ALL \x00\xff\xfe")
    truncated = tmp_path / "truncated.pdf"
    truncated.write_bytes(b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog")

    for bad in (bad_empty, bad_hdr, truncated):
        with pytest.raises(Exception):
            dio.open_pdf(bad.read_bytes())
        with pytest.raises(Exception):
            audit_mod.audit_redacted_pdf(str(bad))


def test_hostile_circular_actions_bounded_in_security_scan():
    doc = fitz.open()
    doc.new_page()
    a1 = doc.get_new_xref()
    a2 = doc.get_new_xref()
    doc.update_object(a1, f"<< /S /JavaScript /JS (app.alert(1)) /Next {a2} 0 R >>")
    doc.update_object(a2, f"<< /S /Launch /F (cmd.exe) /Next {a1} 0 R >>")
    doc.xref_set_key(doc.pdf_catalog(), "OpenAction", f"{a1} 0 R")
    report = sec_mod.scan_document_security(doc)
    doc.close()
    assert report["has_threats"] is True
    assert report["has_js"] is True
    assert report["has_launch"] is True


def test_hostile_attachment_names_and_extensions():
    assert att_mod.safe_local_name(r"..\..\Windows\System32\evil.exe") == "evil.exe"
    assert att_mod.safe_local_name("COM1.txt") != "COM1.txt"
    assert att_mod.classify_attachment("payload.ps1") == att_mod.KIND_ACTIVE
    assert att_mod.classify_attachment("factura.pdf") == att_mod.KIND_PDF


def test_signature_detection_and_incremental_save_rules(tmp_path):
    pdf_path = tmp_path / "signed_like.pdf"
    raw_path = _make_pdf(tmp_path / "signed_raw.pdf", ["Contrato original"])
    with fitz.open(str(raw_path)) as doc:
        sig_xref = doc.get_new_xref()
        doc.update_object(sig_xref, "<< /Type /Sig /Filter /Adobe.PPKLite /ByteRange [0 10 20 30] /Contents <00> >>")
        field_xref = doc.get_new_xref()
        doc.update_object(field_xref, f"<< /FT /Sig /T (Firma1) /V {sig_xref} 0 R >>")
        doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<< /Fields [{field_xref} 0 R] /SigFlags 3 >>")
        doc.save(str(pdf_path), garbage=0)

    with fitz.open(str(pdf_path)) as doc:
        sigs = dio.detect_digital_signatures(doc)
        assert len(sigs) >= 1
        assert any(s["signed"] for s in sigs)
        assert dio.can_save_incrementally(doc, str(pdf_path), requires_full_rewrite=False) is True
        assert dio.can_save_incrementally(doc, str(pdf_path), requires_full_rewrite=True) is False
        doc[0].insert_text((72, 120), "Anotacion incremental")
        dio.save_pdf(doc, str(pdf_path), incremental=True)

    with fitz.open(str(pdf_path)) as check:
        assert "Contrato original" in check[0].get_text()
        assert "Anotacion incremental" in check[0].get_text()


def test_redaction_audit_detects_leaks_and_strips_metadata(tmp_path):
    raw_path = _make_pdf(
        tmp_path / "audit_raw.pdf",
        ["Documento confidencial de Juan Perez"],
        title="Legajo Juan Perez",
        author="Secreto Interno",
    )
    pdf_path = tmp_path / "audit.pdf"
    with fitz.open(str(raw_path)) as doc:
        doc.set_toc([[1, "Seccion Juan Perez", 1]])
        doc.embfile_add("anexo.txt", b"datos")
        doc.save(str(pdf_path))

    res = audit_mod.audit_redacted_pdf(str(pdf_path), terms=["Juan Perez"])
    assert res["clean"] is False
    assert len(res["remaining_matches"]) == 1
    assert res["remaining_matches"][0]["count"] == 1
    assert res["metadata_warnings"]
    assert res["bookmark_warnings"]
    assert res["attachment_count"] == 1

    with fitz.open(str(pdf_path)) as doc:
        cleared = audit_mod.strip_sensitive_metadata(doc)
        assert "title" in cleared and "author" in cleared
        assert not doc.metadata.get("title")


def test_ocr_preprocess_scan_pixmap_handles_skew_and_noise():
    import cv2

    img = np.full((300, 420), 235, dtype=np.uint8)
    for y in (90, 140, 190):
        cv2.line(img, (40, y), (380, y), 20, 4)
    mat = cv2.getRotationMatrix2D((210, 150), 4.0, 1.0)
    rotated = cv2.warpAffine(img, mat, (420, 300), borderValue=235)
    rgb = cv2.cvtColor(rotated, cv2.COLOR_GRAY2RGB)
    pix = fitz.Pixmap(fitz.csRGB, 420, 300, rgb.tobytes(), False)

    cleaned, info = ocr_mod.preprocess_scan_pixmap(pix)
    assert info["applied"] is True
    assert info["cleaned_background"] is True
    assert info["despeckled"] is True
    assert abs(info["skew_angle"]) >= 0.35
    assert cleaned.width == 420 and cleaned.height == 300


def test_compare_pdfs_reports_identical_modified_and_added(tmp_path):
    a = _make_pdf(tmp_path / "a.pdf", ["Linea uno\nLinea dos", "Pagina dos"])
    b_same = _make_pdf(tmp_path / "b_same.pdf", ["Linea uno\nLinea dos", "Pagina dos"])
    b_diff = _make_pdf(tmp_path / "b_diff.pdf", ["Linea uno\nLinea modificada", "Pagina dos", "Pagina nueva"])

    same_res = cmp_mod.compare_pdfs(str(a), str(b_same), include_visual=True)
    assert same_res["are_equal"] is True
    assert same_res["identical_pages"] == 2

    diff_res = cmp_mod.compare_pdfs(str(a), str(b_diff), include_visual=True)
    assert diff_res["are_equal"] is False
    assert diff_res["modified_pages"] == 1
    assert diff_res["added_pages"] == 1
    assert "Linea modificada" in cmp_mod.format_compare_report(diff_res)


def test_cli_headless_subcommands_and_main_dispatch(tmp_path, capsys):
    a = _make_pdf(tmp_path / "c1.pdf", ["Texto CLI uno"], title="TituloCLI")
    b = _make_pdf(tmp_path / "c2.pdf", ["Texto CLI dos"])
    out_comb = tmp_path / "comb.pdf"

    assert cli.run_cli(["info", str(a), "--json"]) == 0
    info_out = json.loads(capsys.readouterr().out)
    assert info_out["pages"] == 1
    assert info_out["metadata"]["title"] == "TituloCLI"

    assert cli.run_cli(["audit", str(a), "--term", "Texto CLI", "--json"]) == 2
    audit_out = json.loads(capsys.readouterr().out)
    assert audit_out["clean"] is False

    assert cli.run_cli(["combine", str(a), str(b), "--out", str(out_comb), "--json"]) == 0
    comb_out = json.loads(capsys.readouterr().out)
    assert comb_out["pages"] == 2 and out_comb.is_file()

    assert cli.run_cli(["compare", str(a), str(b), "--json"]) == 1
    cmp_out = json.loads(capsys.readouterr().out)
    assert cmp_out["modified_pages"] == 1

    batch_out_dir = tmp_path / "batch_out"
    assert cli.run_cli(["batch", str(tmp_path), "--op", "audit", "--term", "inexistente", "--json"]) == 0
    batch_out = json.loads(capsys.readouterr().out)
    assert batch_out["total"] == 3 and batch_out["errors"] == 0
    assert not batch_out_dir.exists()

    main_py = Path(__file__).resolve().parent.parent / "main.py"
    proc = subprocess.run(
        [sys.executable, str(main_py), "cli", "info", str(a), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    sub_json = json.loads(proc.stdout)
    assert sub_json["pages"] == 1


def test_settings_store_portable_txt_priority(tmp_path, monkeypatch):
    anchor = tmp_path / "portable_root"
    anchor.mkdir()
    (anchor / "portable.txt").write_text("1\n", encoding="utf-8")

    monkeypatch.delenv("EDITORPDF_SETTINGS_DIR", raising=False)
    monkeypatch.setattr(settings_store, "_portable_anchor_candidates", lambda: [str(anchor)])
    assert settings_store.is_portable_mode() is True
    data_dir = settings_store.portable_data_dir()
    assert data_dir == str(anchor / "EditorPDFData")
    settings = settings_store.app_settings()
    assert os.path.normcase(settings.fileName()) == os.path.normcase(str(anchor / "EditorPDFData" / "settings.ini"))

    override_dir = tmp_path / "override"
    monkeypatch.setenv("EDITORPDF_SETTINGS_DIR", str(override_dir))
    assert settings_store.is_portable_mode() is False
    assert os.path.normcase(settings_store.app_settings().fileName()) == os.path.normcase(
        str(override_dir / "settings.ini")
    )


def test_lucide_icons_render_all_required_svgs(qapp):
    icons_dir = Path(icons_mod.resolve_icons_dir())
    assert icons_dir.is_dir()
    icons_mod.clear_icon_cache()
    required = [
        "file", "folder-open", "save", "undo-2", "redo-2", "panel-left",
        "chevron-left", "chevron-right", "chevron-up", "chevron-down",
        "minus", "plus", "move-horizontal", "maximize-2", "search",
        "mouse-pointer-2", "type", "image-plus", "eye-off", "hand", "search-x",
        "table-2", "highlighter", "files", "file-cog",
        "layout-grid", "bookmark", "book-bookmark", "message-square", "paperclip",
        "printer", "scan-text", "minimize-2", "git-compare", "shield-check",
        "shield-exclamation-point", "triangle-exclamation-point",
        "file-plus", "scissors", "rotate-ccw", "rotate-cw", "copy", "trash",
        "crop", "x",
    ]
    for name in required:
        ic = icons_mod.lucide_icon(name, 18)
        assert not ic.isNull(), f"Icono Lucide faltante o inválido: {name}"
        pix = ic.pixmap(18, 18)
        assert not pix.isNull() and pix.width() > 0
