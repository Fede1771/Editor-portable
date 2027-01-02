"""Módulo de seguridad: escaneo pasivo de amenazas, sanitización y protección anti-phishing."""
from __future__ import annotations

import html
import ipaddress
import os
import re
from urllib.parse import unquote, urlparse

import pymupdf as fitz

_BIDI_CTRL_RE = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def plain_tooltip(text: str) -> str:
    """Escapa texto no confiable para QToolTip/setToolTip evitando RichText/HTML y Bidi."""
    cleaned = _BIDI_CTRL_RE.sub("", str(text or ""))
    return f"<p style='white-space:pre-wrap'>{html.escape(cleaned, quote=True)}</p>"

DANGEROUS_EXTENSIONS = {
    ".exe", ".bat", ".cmd", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
    ".ps1", ".psm1", ".scr", ".pif", ".com", ".jar", ".reg", ".msi", ".dll",
    ".hta", ".cpl", ".lnk", ".iso", ".chm", ".url", ".docm", ".xlsm", ".pptm",
    ".dotm", ".xltm", ".potm", ".wsc", ".inf", ".scf",
    ".msp", ".mst", ".appx", ".msix", ".appref-ms", ".settingcontent-ms", ".library-ms",
    ".img", ".vhd", ".vhdx", ".application", ".gadget", ".msc", ".ps1xml", ".psc1",
    ".psd1", ".sys", ".drv", ".ocx", ".xll", ".xlam", ".ppam", ".sldm", ".xlsb",
    ".one", ".website", ".vb", ".shb", ".shs", ".ws", ".sct", ".py", ".pyw",
}

ALLOWED_BROWSER_SCHEMES = {"http", "https"}
_DANGEROUS_ACTIONS = {
    "/JavaScript", "/Launch", "/ImportData", "/SubmitForm", "/RichMediaExecute",
    "/GoToR", "/GoToE", "/Sound", "/Movie", "/Rendition",
}
_ACTION_EVENTS = {
    "/E", "/X", "/D", "/U", "/Fo", "/Bl", "/PO", "/PC", "/PV", "/PI",
    "/O", "/C", "/K", "/F", "/V", "/WC", "/WS", "/DS", "/WP", "/DP",
    "/NA", "/PA", "/Next",
}


class UnsupportedActiveContentError(ValueError):
    pass


def has_xfa(doc: fitz.Document) -> bool:
    return doc.xref_get_key(doc.pdf_catalog(), "AcroForm/XFA")[0] != "null"


def _action_types(doc, value) -> set[str]:
    """Sólo diccionarios de acción, eventos y /Next; no strings ni backlinks /P."""
    from ..Documentos.pdf_objects import ArrayObject, DictionaryObject, IndirectObject, NameObject, resolve
    pending = [value]
    visited = set()
    types = set()
    count = 0
    while pending:
        count += 1
        if count > 10000:
            raise ValueError("El árbol de acciones supera el límite de inspección.")
        obj = pending.pop()
        if isinstance(obj, IndirectObject):
            if obj.idnum in visited:
                continue
            visited.add(obj.idnum)
        obj = resolve(doc, obj)
        if isinstance(obj, ArrayObject):
            pending.extend(obj)
        elif isinstance(obj, DictionaryObject):
            kind = resolve(doc, obj.get("/S"))
            if isinstance(kind, NameObject):
                types.add(str(kind))
                if obj.get("/Next") is not None:
                    pending.append(obj.get("/Next"))
            pending.extend(v for k, v in obj.items() if k in _ACTION_EVENTS
                           and isinstance(v, (DictionaryObject, ArrayObject, IndirectObject)))
    return types


def _iter_page_annot_xrefs(doc, page) -> list[int]:
    from ..Documentos.pdf_objects import get_value, ArrayObject, IndirectObject, field_chain
    result = set()
    values = get_value(doc, page.xref, "Annots")
    if isinstance(values, ArrayObject):
        for value in values:
            if isinstance(value, IndirectObject):
                result.update(field_chain(doc, value.idnum))
    return sorted(result)


def _action_locations(doc):
    """Ubicaciones reales de acciones, compartidas por escáner y limpiador."""
    from ..Documentos.pdf_objects import (
        get_value, iter_acroform_field_xrefs, iter_outline_xrefs,
    )
    cat = doc.pdf_catalog()
    for key in ("OpenAction", "AA"):
        value = get_value(doc, cat, key)
        if value is not None:
            yield cat, key, value, "catálogo"
    for bm_xref in iter_outline_xrefs(doc):
        for key in ("A", "AA"):
            value = get_value(doc, bm_xref, key)
            if value is not None:
                yield bm_xref, key, value, "marcador"
    seen_field_xrefs: set[int] = set()
    for pno, page in enumerate(doc):
        for key in ("AA", "PresSteps"):
            value = get_value(doc, page.xref, key)
            if value is not None:
                yield page.xref, key, value, f"página {pno + 1}"
        for xref in _iter_page_annot_xrefs(doc, page):
            seen_field_xrefs.add(xref)
            for key in ("A", "AA"):
                value = get_value(doc, xref, key)
                if value is not None:
                    yield xref, key, value, f"anotación/campo de página {pno + 1}"
    for xref in iter_acroform_field_xrefs(doc):
        if xref in seen_field_xrefs:
            continue
        for key in ("A", "AA"):
            value = get_value(doc, xref, key)
            if value is not None:
                yield xref, key, value, "campo de formulario"


def _iter_inline_dict_threats(doc) -> list[tuple[str, str, int, int, object]]:
    """Detecta acciones /A, /AA y subtipos /RichMedia o /3D en diccionarios directos de /Annots y /AcroForm/Fields."""
    from ..Documentos.pdf_objects import ArrayObject, DictionaryObject, IndirectObject, NameObject, get_value, resolve
    findings: list[tuple[str, str, int, int, object]] = []
    containers: list[tuple[int, str, str]] = []
    for pno, page in enumerate(doc):
        containers.append((page.xref, "Annots", f"página {pno + 1}"))
    cat = doc.pdf_catalog()
    containers.append((cat, "AcroForm/Fields", "AcroForm/Fields"))
    for owner_xref, key_path, label in containers:
        arr = get_value(doc, owner_xref, key_path)
        if not isinstance(arr, ArrayObject):
            continue
        for idx, item in enumerate(arr):
            if isinstance(item, IndirectObject):
                continue
            d = resolve(doc, item)
            if not isinstance(d, DictionaryObject):
                continue
            subtype = resolve(doc, d.get("/Subtype"))
            if isinstance(subtype, NameObject) and str(subtype) in {"/RichMedia", "/3D"}:
                findings.append((f"{label} (inline #{idx + 1})", "Subtype", owner_xref, idx, d))
            for k in ("A", "AA"):
                val = d.get("/" + k)
                if val is not None:
                    findings.append((f"{label} (inline #{idx + 1})", k, owner_xref, idx, val))
    return findings


def scan_document_security(doc: fitz.Document) -> dict:
    from ..Documentos.attachments import classify_attachment, get_all_attachments, KIND_PASSIVE, KIND_PDF
    details = []
    has_js = has_launch = has_open_action = False
    incomplete = False
    xfa = has_xfa(doc)
    if xfa:
        details.append("Formulario XFA no inspeccionable: puede contener scripts y datos alternativos")
    try:
        cat = doc.pdf_catalog()
        if doc.xref_get_key(cat, "Names/JavaScript")[0] != "null":
            has_js = True
            details.append("Scripts interactivos embebidos (Names/JavaScript)")
        for xref, key, value, label in _action_locations(doc):
            types = _action_types(doc, value)
            has_js |= "/JavaScript" in types
            has_launch |= "/Launch" in types
            has_open_action |= key == "OpenAction"
            active = types & _DANGEROUS_ACTIONS
            if key in {"AA", "OpenAction", "PresSteps"} or active:
                details.append(f"Acción en {label} ({key}: {', '.join(sorted(types)) or 'automática'})")
        for label, key, _owner_xref, _idx, val in _iter_inline_dict_threats(doc):
            if key == "Subtype":
                details.append(f"Contenido interactivo embebido en {label} (RichMedia/3D)")
            else:
                types = _action_types(doc, val)
                has_js |= "/JavaScript" in types
                has_launch |= "/Launch" in types
                if key == "AA" or (types & _DANGEROUS_ACTIONS):
                    details.append(f"Acción inline en {label} ({key}: {', '.join(sorted(types)) or 'automática'})")
        for pno, page in enumerate(doc):
            for axref in _iter_page_annot_xrefs(doc, page):
                st_k, st_v = doc.xref_get_key(axref, "Subtype")
                if st_k == "name" and st_v in {"/RichMedia", "/3D"}:
                    details.append(f"Contenido interactivo embebido en página {pno + 1} ({st_v})")
    except Exception as exc:
        incomplete = True
        details.append(f"Inspección de acciones incompleta: {exc}")
    risky = [a.get("filename") or a.get("name") or "" for a in get_all_attachments(doc)
             if classify_attachment(a.get("filename") or a.get("name") or "") not in {KIND_PASSIVE, KIND_PDF}]
    if risky:
        details.append("Adjuntos potencialmente peligrosos o no verificados: " + ", ".join(risky))
    return {"has_threats": bool(details), "has_js": has_js, "has_launch": has_launch,
            "has_open_action": has_open_action, "has_xfa": xfa, "incomplete": incomplete,
            "threat_details": list(dict.fromkeys(details))}


def _collect_indirect_action_xrefs(doc, xref: int, key_path: str) -> list[int]:
    """Recopila objetos indirectos de acción bajo `key_path` para limpiarlos en memoria."""
    from ..Documentos.pdf_objects import ArrayObject, DictionaryObject, IndirectObject, NameObject, parse_object, resolve, MAX_TRAVERSAL_NODES
    parts = [p for p in key_path.split("/") if p]
    cur_xref = xref
    prefix: list[str] = []
    for part in parts[:-1]:
        sub_key = "/".join(prefix + [part])
        kind, val = doc.xref_get_key(cur_xref, sub_key)
        if kind == "xref":
            cur_xref = int(val.split()[0])
            prefix = []
        elif kind == "null":
            return []
        else:
            prefix.append(part)
    final_key = "/".join(prefix + [parts[-1]])
    kind, raw = doc.xref_get_key(cur_xref, final_key)
    if kind == "null":
        return []
    name_tree = key_path == "Names/JavaScript"
    pending = [(parse_object(raw), name_tree)]
    visited: set[int] = set()
    action_xrefs: list[int] = []
    steps = 0
    while pending:
        steps += 1
        if steps > MAX_TRAVERSAL_NODES:
            raise UnsupportedActiveContentError("Demasiadas acciones para inspeccionar su saneamiento.")
        obj, in_name_tree = pending.pop()
        indirect = None
        if isinstance(obj, IndirectObject):
            if obj.idnum in visited or obj.idnum <= 0:
                continue
            visited.add(obj.idnum)
            indirect = obj.idnum
            obj = parse_object(doc.xref_object(obj.idnum))
        if isinstance(obj, ArrayObject):
            pending.extend((value, in_name_tree) for value in obj
                           if isinstance(value, (DictionaryObject, ArrayObject, IndirectObject)))
        elif isinstance(obj, DictionaryObject):
            kind = resolve(doc, obj.get("/S"))
            if isinstance(kind, NameObject):
                if indirect is not None:
                    action_xrefs.append(indirect)
                if obj.get("/Next") is not None:
                    pending.append((obj.get("/Next"), False))
            keys = {"/Kids", "/Names"} if in_name_tree else _ACTION_EVENTS
            pending.extend((value, in_name_tree) for key, value in obj.items() if key in keys
                           and isinstance(value, (DictionaryObject, ArrayObject, IndirectObject)))
    return action_xrefs


def sanitize_document(doc: fitz.Document, *, remove_xfa: bool = False) -> int:
    """Limpiar claves de acción; XFA sólo con consentimiento explícito de pérdida."""
    from ..Documentos.pdf_objects import DictionaryObject, NameObject, get_value, resolve, set_pdf_key_null, reachable_xrefs
    xfa = has_xfa(doc)
    if xfa and not remove_xfa:
        raise UnsupportedActiveContentError(
            "El PDF contiene XFA. No se puede garantizar su saneamiento sin eliminar ese formulario."
        )
    # Inspeccionar todo antes de comenzar: un error no debe producir limpieza parcial.
    locations = list(_action_locations(doc))
    changes: list[tuple[int, str]] = []
    for xref, key, value, label in locations:
        kinds = _action_types(doc, value)
        if key in {"AA", "OpenAction", "PresSteps"} or kinds & _DANGEROUS_ACTIONS:
            root_kind = resolve(doc, value.get("/S")) if isinstance(value, DictionaryObject) else None
            # Conservar navegación simple (/URI, /GoTo, /Named) y quitar únicamente su continuación activa.
            if key == "A" and isinstance(root_kind, NameObject) and str(root_kind) in {"/URI", "/GoTo", "/Named"}:
                changes.append((xref, "A/Next"))
            else:
                changes.append((xref, key))
    inline_removals: dict[tuple[int, str], set[int]] = {}
    for _label, key, owner_xref, idx, val in _iter_inline_dict_threats(doc):
        if key == "Subtype":
            path_key = "Annots" if owner_xref != doc.pdf_catalog() else "AcroForm/Fields"
            inline_removals.setdefault((owner_xref, path_key), set()).add(idx)
        else:
            types = _action_types(doc, val)
            if key == "AA" or (types & _DANGEROUS_ACTIONS):
                path_key = "Annots" if owner_xref != doc.pdf_catalog() else "AcroForm/Fields"
                inline_removals.setdefault((owner_xref, path_key), set()).add(idx)
    cat = doc.pdf_catalog()
    if doc.xref_get_key(cat, "Names/JavaScript")[0] != "null":
        changes.append((cat, "Names/JavaScript"))
    if xfa:
        changes.append((cat, "AcroForm/XFA"))
    detached_xrefs: set[int] = set()
    # Completar la inspección antes de mutar y conservar acciones compartidas
    # que sigan siendo alcanzables desde navegación no afectada.
    for xref, key in changes:
        detached_xrefs.update(_collect_indirect_action_xrefs(doc, xref, key))
    if changes or inline_removals:
        reachable_xrefs(doc)  # verificar límites antes de desconectar claves
    for xref, key in changes:
        set_pdf_key_null(doc, xref, key)
    removed_count = 0
    for (owner_xref, path_key), bad_indices in inline_removals.items():
        arr = get_value(doc, owner_xref, path_key)
        if arr is None:
            continue
        kept = [it for i, it in enumerate(arr) if i not in bad_indices]
        removed_count += len(bad_indices)
        doc.xref_set_key(owner_xref, path_key, "[" + " ".join(it.serialize() if hasattr(it, "serialize") else str(it) for it in kept) + "]")
    preserved = reachable_xrefs(doc)
    for act_xref in detached_xrefs - preserved:
        for k in ("S", "JS", "F", "Win", "Unix", "Mac", "Next", "URI"):
            doc.xref_set_key(act_xref, k, "null")
    return len(changes) + removed_count


def sanitize_metadata(doc: fitz.Document) -> None:
    """Despoja al documento de nombres de usuario, rutas de disco, software de autoría, rastros XMP y autores de anotaciones."""
    doc.set_metadata({
        "title": "",
        "author": "",
        "subject": "",
        "keywords": "",
        "creator": "Editor PDF Portable",
        "producer": "Editor PDF Portable",
        "creationDate": "",
        "modDate": "",
    })
    try:
        doc.del_xml_metadata()
    except Exception:
        pass

    # Anonimizar metadatos de autor y fechas en todas las anotaciones existentes (H11)
    try:
        for page in doc:
            for annot in page.annots():
                info = dict(annot.info or {})
                changed = False
                if info.get("title"):
                    info["title"] = "Usuario"
                    changed = True
                if info.get("creationDate"):
                    info["creationDate"] = ""
                    changed = True
                if info.get("modDate"):
                    info["modDate"] = ""
                    changed = True
                if changed:
                    annot.set_info(info)
    except Exception:
        pass


def create_sanitized_copy(doc: fitz.Document, out_path: str, *, remove_xfa: bool = False) -> None:
    """Genera una copia anónima y sanitizada preservando la estructura documental (marcadores y adjuntos, H19)."""
    from ..Documentos.document_io import clone_pdf, save_pdf
    copy_doc = clone_pdf(doc)
    try:
        sanitize_metadata(copy_doc)
        sanitize_document(copy_doc, remove_xfa=remove_xfa)
        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        save_pdf(copy_doc, out_path, deflate=True, garbage=4)
    finally:
        copy_doc.close()


def _is_ip_literal(host: str) -> bool:
    if not host:
        return False
    candidate = host.strip("[]")
    try:
        ipaddress.ip_address(candidate)
        return True
    except ValueError:
        pass
    return bool(re.match(r"^\d{1,3}(\.\d{1,3}){3}$", candidate))


def check_url_safety(url: str, visible_text: str = "") -> dict:
    """Evalúa estructura, esquema y señales heurísticas de un enlace (H42, H43).

    Nota: la ausencia de señales locales (`warnings == []`) significa `'no_signals_detected'`,
    nunca una garantía criptográfica ni de reputación del destino remoto.
    """
    raw = (url or "").strip()
    warnings: list[str] = []
    has_ctrl = bool(re.search(r"[\x00-\x1f\x7f]", raw))
    if has_ctrl:
        warnings.append("El enlace contiene caracteres de control no imprimibles.")

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()

    can_open = True
    if scheme not in ALLOWED_BROWSER_SCHEMES:
        can_open = False
        warnings.append(
            f"Protocolo bloqueado para apertura en navegador ('{scheme or 'sin esquema'}:'). "
            "Solo se permiten enlaces web http:// y https://."
        )

    if scheme in ALLOWED_BROWSER_SCHEMES and not host:
        can_open = False
        warnings.append("El enlace no contiene un dominio o host de destino válido.")

    if has_ctrl:
        can_open = False

    if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
        warnings.append("El enlace incluye credenciales o prefijo 'usuario@host' que puede ocultar el destino real.")

    if host and _is_ip_literal(host):
        warnings.append(f"El enlace apunta directamente a una dirección IP literal ({host}) en lugar de un nombre de dominio.")

    if host and ("xn--" in host or any(ord(ch) > 127 for ch in host)):
        warnings.append(f"El dominio ({host}) utiliza codificación internacional (IDN/Punycode); verificá posibles homógrafos.")

    from ..Documentos.attachments import canonical_extension
    decoded_path = unquote(parsed.path or "")
    last_segment = os.path.basename(decoded_path.rstrip("/"))
    ext = canonical_extension(last_segment) if last_segment else ""
    if ext in DANGEROUS_EXTENSIONS or any(decoded_path.lower().rstrip(" .").endswith(e) for e in DANGEROUS_EXTENSIONS):
        warnings.append("El enlace apunta a la descarga directa de un programa o archivo activo/ejecutable.")

    text_clean = unquote((visible_text or "").strip()).lower()
    if "." in text_clean and " " not in text_clean and "<" not in text_clean:
        text_parsed = urlparse("https://" + text_clean if not text_clean.startswith(("http://", "https://")) else text_clean)
        text_host = (text_parsed.hostname or "").lower()
        if text_host and host and text_host != host and not host.endswith("." + text_host):
            warnings.append(f"El texto visible aparenta ser '{text_clean}', pero el destino real es '{host}'.")

    is_safe = bool(can_open and len(warnings) == 0)
    return {
        "is_safe": is_safe,
        "can_open": can_open,
        "status": "no_signals_detected" if is_safe else ("blocked" if not can_open else "suspicious"),
        "url": raw,
        "scheme": scheme,
        "host": host,
        "warnings": warnings,
    }


def _visible_literal(text: str) -> str:
    """Representa caracteres de control de forma visible sin interpretar HTML (H44)."""
    return re.sub(r"[\x00-\x1f\x7f]", lambda m: f"\\x{ord(m.group(0)):02x}", text or "")


def __getattr__(name: str):
    if name in ("SecurityBanner", "SafeLinkDialog"):
        from . import security_ui
        val = getattr(security_ui, name)
        globals()[name] = val
        return val
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
