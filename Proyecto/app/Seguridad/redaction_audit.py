"""Auditoría verificable post-censura y detección de rastros residuales (sin dependencias Qt)."""
from __future__ import annotations

import re
from typing import Any

import pymupdf as fitz


def _open_for_audit(source: str | bytes | bytearray, password: str | None = None) -> fitz.Document:
    if isinstance(source, (bytes, bytearray)):
        doc = fitz.open("pdf", bytes(source))
    else:
        doc = fitz.open(str(source))
    if doc.needs_pass:
        if password is None or not doc.authenticate(password):
            doc.close()
            raise ValueError("El documento requiere contraseña válida para auditarlo.")
    return doc


def strip_sensitive_metadata(doc: fitz.Document) -> list[str]:
    """Limpia metadatos `/Info` y XMP del documento y devuelve los campos limpiados."""
    cleared: list[str] = []
    meta = dict(doc.metadata or {})
    for key in ("title", "author", "subject", "keywords", "creator", "producer", "creationDate", "modDate"):
        if meta.get(key):
            cleared.append(key)
    doc.set_metadata({})
    try:
        if doc.get_xml_metadata():
            doc.del_xml_metadata()
            cleared.append("XMP")
    except Exception:
        pass
    return cleared


_MAX_PATTERN_LEN = 500
_NESTED_QUANTIFIER_RE = re.compile(r"\([^)]*[+*?][^)]*\)\s*(?:[+*?]|\{\d+,)")


def _validate_regex_pattern(pat: str) -> None:
    if len(pat) > _MAX_PATTERN_LEN:
        raise ValueError(f"El patrón regex supera el máximo permitido ({_MAX_PATTERN_LEN} caracteres).")
    if _NESTED_QUANTIFIER_RE.search(pat):
        raise ValueError("El patrón regex contiene cuantificadores anidados no permitidos (riesgo de ReDoS).")


def audit_redacted_pdf(
    source: str | bytes | bytearray,
    *,
    terms: list[str] | None = None,
    patterns: list[str] | None = None,
    password: str | None = None,
) -> dict[str, Any]:
    """Reabre un PDF desde disco o bytes y verifica ausencia de texto censurado, metadatos y objetos ocultos."""
    clean_terms = [t.strip() for t in (terms or []) if t and t.strip()]
    compiled_patterns: list[tuple[str, re.Pattern[str]]] = []
    for pat in patterns or []:
        if pat and pat.strip():
            _validate_regex_pattern(pat)
            compiled_patterns.append((pat, re.compile(pat, re.IGNORECASE)))

    def _matches(value: str) -> bool:
        if not value:
            return False
        low = value.lower()
        return any(t.lower() in low for t in clean_terms) or any(r.search(value) for _, r in compiled_patterns)

    doc = _open_for_audit(source, password=password)
    try:
        remaining_matches: list[dict[str, Any]] = []
        annotation_warnings: list[str] = []
        bookmark_warnings: list[str] = []
        metadata_warnings: list[str] = []
        audit_errors: list[str] = []

        for pno, page in enumerate(doc):
            text = page.get_text("text") or ""
            text_lower = text.lower()
            for term in clean_terms:
                cnt = text_lower.count(term.lower())
                if cnt > 0:
                    remaining_matches.append({
                        "page": pno + 1,
                        "kind": "term",
                        "query": term,
                        "count": cnt,
                    })
            for pat_raw, pat_re in compiled_patterns:
                hits = pat_re.findall(text)
                if hits:
                    remaining_matches.append({
                        "page": pno + 1,
                        "kind": "pattern",
                        "query": pat_raw,
                        "count": len(hits),
                    })

            try:
                for annot in page.annots() or []:
                    info = getattr(annot, "info", {}) or {}
                    content = str(info.get("content") or "")
                    title = str(info.get("title") or "")
                    subject = str(info.get("subject") or "")
                    combined = f"{title} {subject} {content}".strip()
                    if combined and (not (clean_terms or compiled_patterns) or _matches(combined)):
                        annotation_warnings.append(
                            f"Página {pno + 1}: anotación con texto residual ({combined[:60]})"
                        )
            except Exception as exc:
                audit_errors.append(f"Página {pno + 1}: no se pudieron inspeccionar anotaciones ({exc})")

            try:
                for link in page.get_links() or []:
                    uri = str(link.get("uri") or "")
                    lfile = str(link.get("file") or "")
                    dest = f"{uri} {lfile}".strip()
                    if dest and (clean_terms or compiled_patterns) and _matches(dest):
                        annotation_warnings.append(
                            f"Página {pno + 1}: enlace /Link contiene texto censurado ({dest[:80]})"
                        )
            except Exception as exc:
                audit_errors.append(f"Página {pno + 1}: no se pudieron inspeccionar enlaces ({exc})")

            try:
                for w in page.widgets() or []:
                    val = str(getattr(w, "field_value", "") or "")
                    label = str(getattr(w, "field_label", "") or "")
                    combined_w = f"{label} {val}".strip()
                    if combined_w and (not (clean_terms or compiled_patterns) or _matches(combined_w)):
                        annotation_warnings.append(
                            f"Página {pno + 1}: campo de formulario '{getattr(w, 'field_name', '')}' con valor ({combined_w[:40]})"
                        )
            except Exception as exc:
                audit_errors.append(f"Página {pno + 1}: no se pudieron inspeccionar campos de formulario ({exc})")

        try:
            from .security import has_xfa
            if has_xfa(doc):
                annotation_warnings.append("El documento conserva formulario XFA (puede contener datos alternativos no censurados).")
        except Exception as exc:
            audit_errors.append(f"No se pudo verificar presencia de XFA ({exc})")

        meta = doc.metadata or {}
        for key in ("title", "author", "subject", "keywords", "creator", "producer"):
            val = str(meta.get(key) or "").strip()
            if val:
                if not (clean_terms or compiled_patterns):
                    metadata_warnings.append(f"/Info.{key}: {val[:80]}")
                elif any(t.lower() in val.lower() for t in clean_terms) or any(
                    r.search(val) for _, r in compiled_patterns
                ):
                    metadata_warnings.append(f"Coincidencia en /Info.{key}: {val[:80]}")

        try:
            xmp = doc.get_xml_metadata() or ""
        except Exception as exc:
            xmp = ""
            audit_errors.append(f"No se pudieron leer metadatos XMP ({exc})")
        if xmp.strip():
            if not (clean_terms or compiled_patterns):
                metadata_warnings.append("Contiene bloque de metadatos XMP embebido.")
            elif _matches(xmp):
                metadata_warnings.append("Coincidencia detectada dentro de metadatos XMP.")

        try:
            toc = doc.get_toc() or []
            for item in toc:
                title = str(item[1]) if len(item) > 1 else ""
                if title and _matches(title):
                    bookmark_warnings.append(f"Marcador contiene texto buscado: {title[:60]}")
        except Exception as exc:
            audit_errors.append(f"No se pudieron inspeccionar marcadores ({exc})")

        try:
            attachments = list(doc.embfile_names() or [])
        except Exception as exc:
            attachments = []
            audit_errors.append(f"No se pudieron inspeccionar adjuntos ({exc})")

        clean = (
            not remaining_matches
            and not metadata_warnings
            and not bookmark_warnings
            and not annotation_warnings
            and not audit_errors
            and len(attachments) == 0
        )

        parts: list[str] = []
        if remaining_matches:
            total_hits = sum(m["count"] for m in remaining_matches)
            parts.append(f"{total_hits} coincidencia(s) aún legible(s) en páginas")
        else:
            parts.append("0 coincidencias en texto de páginas")
        if metadata_warnings:
            parts.append(f"{len(metadata_warnings)} aviso(s) de metadatos")
        if bookmark_warnings:
            parts.append(f"{len(bookmark_warnings)} aviso(s) en marcadores")
        if annotation_warnings:
            parts.append(f"{len(annotation_warnings)} aviso(s) en anotaciones/formularios")
        if attachments:
            parts.append(f"{len(attachments)} adjunto(s) embebido(s)")
        if audit_errors:
            parts.append(f"{len(audit_errors)} error(es) de inspección")

        return {
            "clean": clean,
            "incomplete": bool(audit_errors),
            "audit_errors": audit_errors,
            "page_count": doc.page_count,
            "remaining_matches": remaining_matches,
            "metadata_warnings": metadata_warnings,
            "bookmark_warnings": bookmark_warnings,
            "annotation_warnings": annotation_warnings,
            "attachment_count": len(attachments),
            "attachments": attachments,
            "summary": " · ".join(parts),
        }
    finally:
        doc.close()
