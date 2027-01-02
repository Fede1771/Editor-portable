"""Regresión de hallazgos de la auditoría de seguridad en Editor PDF Portable."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pymupdf as fitz
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.Documentos import attachments as att_mod
from app.Documentos import compare as cmp_mod
from app.Documentos import content_ops as ops_mod
from app.Infraestructura import cli, logging_setup
from app.Seguridad import redaction_audit as audit_mod
from app.Seguridad import security as sec_mod


def _simple_pdf(path: Path, text: str = "Texto de prueba") -> Path:
    doc = fitz.open()
    page = doc.new_page(width=400, height=400)
    page.insert_text((72, 100), text)
    doc.save(str(path))
    doc.close()
    return path


def test_indirect_s_action_detected_and_sanitized():
    doc = fitz.open()
    page = doc.new_page(width=400, height=400)
    s_xref = doc.get_new_xref()
    doc.update_object(s_xref, "/JavaScript")
    act_xref = doc.get_new_xref()
    doc.update_object(act_xref, f"<< /S {s_xref} 0 R /JS (app.alert(1)) >>")
    annot_xref = doc.get_new_xref()
    doc.update_object(annot_xref, f"<< /Type /Annot /Subtype /Text /Rect [10 10 40 40] /A {act_xref} 0 R >>")
    doc.xref_set_key(page.xref, "Annots", f"[{annot_xref} 0 R]")

    rep = sec_mod.scan_document_security(doc)
    assert rep["has_threats"] is True
    assert rep["has_js"] is True

    sec_mod.sanitize_document(doc)
    rep_after = sec_mod.scan_document_security(doc)
    assert rep_after["has_threats"] is False
    doc.close()


def test_inline_annot_action_detected_and_sanitized():
    doc = fitz.open()
    page = doc.new_page(width=400, height=400)
    doc.xref_set_key(
        page.xref,
        "Annots",
        "[<< /Type /Annot /Subtype /Text /Rect [10 10 40 40] /A << /S /Launch /F (cmd.exe) >> >>]",
    )

    rep = sec_mod.scan_document_security(doc)
    assert rep["has_threats"] is True
    assert rep["has_launch"] is True

    sec_mod.sanitize_document(doc)
    rep_after = sec_mod.scan_document_security(doc)
    assert rep_after["has_threats"] is False
    doc.close()


def test_redact_removes_overlapping_links_and_audit_detects_remaining_link(tmp_path):
    pdf_path = tmp_path / "linked.pdf"
    doc = fitz.open()
    page = doc.new_page(width=400, height=400)
    page.insert_text((72, 100), "secreto@ejemplo.com")
    r = page.search_for("secreto@ejemplo.com")[0]
    page.insert_link({"kind": fitz.LINK_URI, "from": r, "uri": "mailto:secreto@ejemplo.com"})
    doc.save(str(pdf_path))
    doc.close()

    pre = audit_mod.audit_redacted_pdf(str(pdf_path), terms=["secreto@ejemplo.com"])
    assert pre["clean"] is False
    assert any("/Link" in w for w in pre["annotation_warnings"])

    with fitz.open(str(pdf_path)) as doc:
        ops_mod.apply_redaction(doc, 0, r)
        assert not doc[0].get_links()
        out = tmp_path / "linked_clean.pdf"
        doc.save(str(out))

    post = audit_mod.audit_redacted_pdf(str(out), terms=["secreto@ejemplo.com"])
    assert post["clean"] is True


def test_remove_xfa_resolves_indirect_array():
    doc = fitz.open()
    doc.new_page(width=300, height=300)
    stream_xref = doc.get_new_xref()
    doc.update_object(stream_xref, "<< /Length 0 >>")
    doc.update_stream(stream_xref, b"<xfa>CONFIDENCIAL_XFA</xfa>", compress=False)
    arr_xref = doc.get_new_xref()
    doc.update_object(arr_xref, f"[(datasets) {stream_xref} 0 R]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<< /XFA {arr_xref} 0 R >>")

    ops_mod._remove_xfa_completely(doc)
    assert sec_mod.has_xfa(doc) is False
    assert b"CONFIDENCIAL_XFA" not in (doc.xref_stream(stream_xref) or b"")
    doc.close()


def test_audit_redacted_pdf_fails_closed_on_exception(tmp_path, monkeypatch):
    pdf_path = _simple_pdf(tmp_path / "clean.pdf", "Hola mundo")

    real_open = audit_mod._open_for_audit

    def _boom_open(src, password=None):
        d = real_open(src, password=password)
        monkeypatch.setattr(d, "get_toc", lambda: (_ for _ in ()).throw(RuntimeError("toc boom")))
        return d

    monkeypatch.setattr(audit_mod, "_open_for_audit", _boom_open)
    rep = audit_mod.audit_redacted_pdf(str(pdf_path), terms=["secreto"])
    assert rep["clean"] is False
    assert rep["incomplete"] is True
    assert rep["audit_errors"]


def test_audit_redacted_pdf_rejects_redos_pattern(tmp_path):
    pdf_path = _simple_pdf(tmp_path / "redos.pdf", "aaaaaaa")
    with pytest.raises(ValueError, match="ReDoS"):
        audit_mod.audit_redacted_pdf(str(pdf_path), patterns=[r"(a+)+$"])


def test_passive_extensions_tightened_and_tooltip_escaped():
    for risky in (".zip", ".eml", ".msg", ".odt", ".ods", ".odp", ".docx", ".xlsx", ".pptx", ".rtf", ".xml"):
        assert risky not in att_mod.PASSIVE_EXTENSIONS
        assert att_mod.classify_attachment(f"archivo{risky}") != att_mod.KIND_PASSIVE

    escaped = sec_mod.plain_tooltip('<img src="\\\\evil\\share\\x"> \u202etxt')
    assert "<img" not in escaped
    assert "&lt;img" in escaped
    assert "\u202e" not in escaped
    assert "\u202e" not in att_mod.safe_local_name("fact\u202egnp.exe")


def test_cli_batch_exit_code_and_overwrite_guard(tmp_path, capsys):
    _simple_pdf(tmp_path / "dirty.pdf", "SECRETO_123")
    code = cli.run_cli(["batch", str(tmp_path), "--op", "audit", "--term", "SECRETO_123", "--json"])
    assert code == 2
    out = json.loads(capsys.readouterr().out)
    assert out["failed_audits"] == 1

    code_same = cli.run_cli(["batch", str(tmp_path), "--op", "compress", "--out-dir", str(tmp_path), "--json"])
    assert code_same == 1


def test_compare_visual_diff_uses_bounded_pixmap(tmp_path):
    a = _simple_pdf(tmp_path / "a.pdf", "Uno")
    b = _simple_pdf(tmp_path / "b.pdf", "Uno")
    res = cmp_mod.compare_pdfs(str(a), str(b), include_visual=True)
    assert res["are_equal"] is True


def test_logging_redacts_windows_paths():
    msg = logging_setup._sanitize_exception_message(r"No se encontró C:\Users\Juan\Confidencial\contrato.pdf")
    assert "Confidencial" not in msg
    assert "<ruta>" in msg
