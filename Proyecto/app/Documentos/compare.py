"""Comparación textual y visual entre dos versiones de un documento PDF (sin Qt)."""
from __future__ import annotations

import difflib
from typing import Any

import pymupdf as fitz
from .render_utils import render_bounded_pixmap


def _open_pdf(source: str | bytes | bytearray, password: str | None = None) -> fitz.Document:
    if isinstance(source, (bytes, bytearray)):
        doc = fitz.open("pdf", bytes(source))
    else:
        doc = fitz.open(str(source))
    if doc.needs_pass:
        if password is None or not doc.authenticate(password):
            doc.close()
            raise ValueError("El documento requiere contraseña válida para compararlo.")
    return doc


def _visual_diff_ratio(page_a: fitz.Page, page_b: fitz.Page, dpi: int = 72) -> float | None:
    try:
        import numpy as np
    except Exception:
        return None
    pix_a = render_bounded_pixmap(page_a, dpi=dpi, alpha=False)
    pix_b = render_bounded_pixmap(page_b, dpi=dpi, alpha=False)
    arr_a = np.frombuffer(pix_a.samples, dtype=np.uint8).reshape(pix_a.height, pix_a.width, pix_a.n)
    arr_b = np.frombuffer(pix_b.samples, dtype=np.uint8).reshape(pix_b.height, pix_b.width, pix_b.n)
    h = min(arr_a.shape[0], arr_b.shape[0])
    w = min(arr_a.shape[1], arr_b.shape[1])
    if h == 0 or w == 0:
        return 1.0
    diff = np.abs(arr_a[:h, :w].astype(np.int16) - arr_b[:h, :w].astype(np.int16))
    changed = np.any(diff > 18, axis=2)
    size_penalty = 0.0 if arr_a.shape == arr_b.shape else 0.1
    return round(min(1.0, float(np.mean(changed)) + size_penalty), 4)


def compare_pdfs(
    source_a: str | bytes | bytearray,
    source_b: str | bytes | bytearray,
    *,
    password_a: str | None = None,
    password_b: str | None = None,
    include_visual: bool = False,
) -> dict[str, Any]:
    """Compara dos PDFs página por página y devuelve estadísticas, diff unificado y estado."""
    doc_a = _open_pdf(source_a, password=password_a)
    try:
        doc_b = _open_pdf(source_b, password=password_b)
        try:
            count_a = doc_a.page_count
            count_b = doc_b.page_count
            max_pages = max(count_a, count_b)
            pages_report: list[dict[str, Any]] = []
            identical_count = 0
            modified_count = 0
            added_count = 0
            removed_count = 0

            for idx in range(max_pages):
                if idx >= count_a:
                    text_b = doc_b[idx].get_text("text") or ""
                    added_count += 1
                    pages_report.append({
                        "page": idx + 1,
                        "status": "added",
                        "similarity": 0.0,
                        "visual_diff_ratio": None,
                        "diff": f"+ Página {idx + 1} agregada ({len(text_b.splitlines())} líneas).",
                    })
                    continue
                if idx >= count_b:
                    text_a = doc_a[idx].get_text("text") or ""
                    removed_count += 1
                    pages_report.append({
                        "page": idx + 1,
                        "status": "removed",
                        "similarity": 0.0,
                        "visual_diff_ratio": None,
                        "diff": f"- Página {idx + 1} eliminada ({len(text_a.splitlines())} líneas).",
                    })
                    continue

                lines_a = [ln.rstrip() for ln in (doc_a[idx].get_text("text") or "").splitlines()]
                lines_b = [ln.rstrip() for ln in (doc_b[idx].get_text("text") or "").splitlines()]
                vis_ratio = _visual_diff_ratio(doc_a[idx], doc_b[idx]) if include_visual else None

                if lines_a == lines_b and (vis_ratio is None or vis_ratio < 0.005):
                    identical_count += 1
                    pages_report.append({
                        "page": idx + 1,
                        "status": "identical",
                        "similarity": 1.0,
                        "visual_diff_ratio": vis_ratio,
                        "diff": "",
                    })
                else:
                    modified_count += 1
                    ratio = round(difflib.SequenceMatcher(None, lines_a, lines_b).ratio(), 4)
                    diff_lines = list(difflib.unified_diff(
                        lines_a,
                        lines_b,
                        fromfile=f"Original pág. {idx + 1}",
                        tofile=f"Comparado pág. {idx + 1}",
                        lineterm="",
                        n=2,
                    ))
                    pages_report.append({
                        "page": idx + 1,
                        "status": "modified",
                        "similarity": ratio,
                        "visual_diff_ratio": vis_ratio,
                        "diff": "\n".join(diff_lines),
                    })

            meta_diffs: list[str] = []
            meta_a = doc_a.metadata or {}
            meta_b = doc_b.metadata or {}
            for key in ("title", "author", "subject", "keywords", "creator", "producer"):
                va = (meta_a.get(key) or "").strip()
                vb = (meta_b.get(key) or "").strip()
                if va != vb:
                    meta_diffs.append(f"{key}: «{va or '—'}» → «{vb or '—'}»")

            return {
                "pages_a": count_a,
                "pages_b": count_b,
                "identical_pages": identical_count,
                "modified_pages": modified_count,
                "added_pages": added_count,
                "removed_pages": removed_count,
                "metadata_diffs": meta_diffs,
                "pages": pages_report,
                "are_equal": modified_count == 0 and added_count == 0 and removed_count == 0 and not meta_diffs,
            }
        finally:
            doc_b.close()
    finally:
        doc_a.close()


def format_compare_report(result: dict[str, Any]) -> str:
    """Formatea un resumen legible en texto plano para mostrar o exportar."""
    lines = [
        f"Páginas: A={result['pages_a']} · B={result['pages_b']}",
        f"Idénticas: {result['identical_pages']} | Modificadas: {result['modified_pages']} | "
        f"Agregadas: {result['added_pages']} | Eliminadas: {result['removed_pages']}",
    ]
    if result["metadata_diffs"]:
        lines.append("")
        lines.append("Diferencias en metadatos:")
        for md in result["metadata_diffs"]:
            lines.append(f"  - {md}")
    for p in result["pages"]:
        if p["status"] == "identical":
            continue
        lines.append("")
        vis = (
            f" · dif. visual {p['visual_diff_ratio'] * 100:.1f}%"
            if p["visual_diff_ratio"] is not None
            else ""
        )
        lines.append(f"=== Página {p['page']} [{p['status']}] (similitud {p['similarity'] * 100:.1f}%{vis}) ===")
        if p["diff"]:
            lines.append(p["diff"])
    return "\n".join(lines)
