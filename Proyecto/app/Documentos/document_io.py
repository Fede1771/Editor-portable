"""Copias y guardado PDF que conservan cifrado, permisos, autenticación y firmas."""
from __future__ import annotations

import os
import shutil
import tempfile
from typing import Any

import pymupdf as fitz


def serialize_pdf(doc: fitz.Document) -> bytes:
    # needs_pass=False también ocurre con cifrado owner-only. No degradar a texto claro.
    return doc.tobytes(encryption=fitz.PDF_ENCRYPT_KEEP)


def open_pdf(data: bytes, password: str | None = None) -> fitz.Document:
    doc = fitz.open("pdf", data)
    if doc.needs_pass and (password is None or not doc.authenticate(password)):
        doc.close()
        raise ValueError("No se pudo autenticar la copia protegida del documento.")
    if password is not None:
        doc._editorpdf_password = password
    return doc


def clone_pdf(doc: fitz.Document) -> fitz.Document:
    return open_pdf(serialize_pdf(doc), getattr(doc, "_editorpdf_password", None))


def detect_digital_signatures(doc: fitz.Document) -> list[dict[str, Any]]:
    """Detecta campos y diccionarios de firma digital sin alterar el documento."""
    from .forms import inspect_signatures
    from .pdf_objects import field_chain, iter_acroform_field_xrefs

    summary = inspect_signatures(doc)
    entries: list[dict[str, Any]] = []
    seen_roots: set[int] = set()

    for page_index, page in enumerate(doc):
        try:
            widgets = list(page.widgets() or [])
        except Exception:
            widgets = []
        for w in widgets:
            if w.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE:
                chain = list(field_chain(doc, w.xref))
                root = chain[-1] if chain else w.xref
                if root in seen_roots:
                    continue
                seen_roots.add(root)
                is_signed = bool(getattr(w, "is_signed", False))
                if not is_signed:
                    kind, val = doc.xref_get_key(root, "V")
                    is_signed = kind != "null" and val.strip() not in ("", "null", "<<>>", "<< >>")
                entries.append({
                    "xref": root,
                    "name": getattr(w, "field_name", "") or f"Firma_{root}",
                    "page": page_index + 1,
                    "signed": is_signed,
                })

    for xref in iter_acroform_field_xrefs(doc):
        chain = list(field_chain(doc, xref))
        root = chain[-1] if chain else xref
        if root in seen_roots:
            continue
        kind_ft, val_ft = doc.xref_get_key(root, "FT")
        if kind_ft != "null" and val_ft.strip() == "/Sig":
            seen_roots.add(root)
            kind_v, val_v = doc.xref_get_key(root, "V")
            kind_t, val_t = doc.xref_get_key(root, "T")
            name = val_t.strip("() ") if kind_t != "null" else f"Firma_{root}"
            entries.append({
                "xref": root,
                "name": name or f"Firma_{root}",
                "page": None,
                "signed": kind_v != "null" and val_v.strip() not in ("", "null", "<<>>", "<< >>"),
            })

    if not entries and summary["has_applied_signatures"]:
        entries.append({
            "xref": None,
            "name": "Catalog/Perms" if summary["catalog_perms"] else "Firma detectada",
            "page": None,
            "signed": True,
        })
    return entries


def can_save_incrementally(
    doc: fitz.Document,
    target_path: str | None = None,
    *,
    requires_full_rewrite: bool = False,
) -> bool:
    """Indica si el documento admite guardado incremental seguro en el archivo de origen."""
    if requires_full_rewrite:
        return False
    doc_name = getattr(doc, "name", "") or ""
    if not doc_name or not os.path.isfile(doc_name):
        return False
    if target_path is not None and os.path.abspath(doc_name) != os.path.abspath(target_path):
        return False
    try:
        return bool(doc.can_save_incrementally())
    except Exception:
        return False


def save_pdf(doc: fitz.Document, path: str, *, incremental: bool = False, **options) -> None:
    """Temporal propio, verificación y reemplazo sólo al completarse."""
    target = os.path.abspath(path)
    folder = os.path.dirname(target) or "."
    os.makedirs(folder, exist_ok=True)
    password = getattr(doc, "_editorpdf_password", None)

    if incremental and can_save_incrementally(doc, target):
        fd, backup = tempfile.mkstemp(prefix=f".{os.path.basename(target)}.bak.", suffix=".tmp", dir=folder)
        os.close(fd)
        shutil.copy2(target, backup)
        try:
            doc.save(target, incremental=True, encryption=fitz.PDF_ENCRYPT_KEEP)
            with open(target, "rb") as stream:
                data = stream.read()
            with open_pdf(data, password) as check:
                if check.page_count != doc.page_count:
                    raise ValueError("El PDF guardado no conserva el número de páginas.")
        except Exception:
            if os.path.exists(backup):
                shutil.copy2(backup, target)
            raise
        finally:
            if os.path.exists(backup):
                from ..Seguridad.privacy import secure_wipe_file
                secure_wipe_file(backup)
        return

    fd, temp = tempfile.mkstemp(prefix=f".{os.path.basename(target)}.", suffix=".tmp", dir=folder)
    os.close(fd)
    try:
        doc.save(temp, encryption=fitz.PDF_ENCRYPT_KEEP, **options)
        with open(temp, "rb") as stream:
            data = stream.read()
        with open_pdf(data, password) as check:
            if check.page_count != doc.page_count:
                raise ValueError("El PDF guardado no conserva el número de páginas.")
            if check.metadata.get("encryption") != doc.metadata.get("encryption"):
                raise ValueError("El PDF guardado no conserva el cifrado original.")
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            from ..Seguridad.privacy import secure_wipe_file
            secure_wipe_file(temp)


def selected_copy(doc: fitz.Document, pages: list[int]) -> fitz.Document:
    if not pages or any(p < 0 or p >= doc.page_count for p in pages):
        raise ValueError("La selección de páginas no es válida.")
    result = clone_pdf(doc)
    try:
        result.select(pages)
        for name in list(result.embfile_names()):
            result.embfile_del(name)
        return result
    except Exception:
        result.close()
        raise
