"""Edición vectorial de tablas: conservar el estilo y la identidad de la página."""
from __future__ import annotations

import math
import re

import pymupdf as fitz

EPS = 0.15
COL_TOL = 1.5
_SLIVER_EPS = 1.35


class InsufficientPageSpaceError(ValueError):
    """Espacio insuficiente al pie de la página para mantener su altura actual."""

_NUM_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")
_PAGE_WRAP_RE = re.compile(r"^\s*(?:q\s+/([A-Za-z0-9_.-]+)\s+Do\s+Q\s*)+$")
_FORM_WRAP_RE = re.compile(r"^\s*/([A-Za-z0-9_.-]+)\s+Do\s*$")
_XOBJ_ENTRY_RE = re.compile(r"/([A-Za-z0-9_.-]+)\s+(\d+)\s+0\s+R")


def _fitz_to_pdf_rect(r: fitz.Rect, page_h: float) -> tuple[float, float, float, float]:
    return (r.x0, page_h - r.y1, r.x1, page_h - r.y0)


def _rect_transform(src_pdf: tuple[float, float, float, float], dst_pdf: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    sw = src_pdf[2] - src_pdf[0]
    sh = src_pdf[3] - src_pdf[1]
    dw = dst_pdf[2] - dst_pdf[0]
    dh = dst_pdf[3] - dst_pdf[1]
    if abs(dw - sw) < 1e-4:
        sx = 1.0
        tx = dst_pdf[0] - src_pdf[0]
    else:
        sx = dw / sw
        tx = dst_pdf[0] - src_pdf[0] * sx
    if abs(dh - sh) < 1e-4:
        sy = 1.0
        ty = dst_pdf[1] - src_pdf[1]
    else:
        sy = dh / sh
        ty = dst_pdf[1] - src_pdf[1] * sy
    return (sx, sy, tx, ty)


def _compose_mat(m2: tuple[float, float, float, float], m1: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (m2[0] * m1[0], m2[1] * m1[1], m2[0] * m1[2] + m2[2], m2[1] * m1[3] + m2[3])


def _apply_mat_rect(m: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (m[0] * b[0] + m[2], m[1] * b[1] + m[3], m[0] * b[2] + m[2], m[1] * b[3] + m[3])


def _inv_mat_rect(m: tuple[float, float, float, float], r: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return ((r[0] - m[2]) / m[0], (r[1] - m[3]) / m[1], (r[2] - m[2]) / m[0], (r[3] - m[3]) / m[1])


def _parse_xobj_map(doc: fitz.Document, obj_xref: int) -> dict[str, int]:
    kind, val = doc.xref_get_key(obj_xref, "Resources/XObject")
    if kind == "xref":
        val = doc.xref_object(int(val.split()[0]))
    elif kind != "dict":
        return {}
    return {name: int(xid) for name, xid in _XOBJ_ENTRY_RE.findall(val)}


def _parse_nums(doc: fitz.Document, xref: int, key: str) -> list[float] | None:
    kind, val = doc.xref_get_key(xref, key)
    if kind != "array":
        return None
    return [float(n) for n in _NUM_RE.findall(val)]


def _extract_layers(doc: fitz.Document, page: fitz.Page):
    """Extrae capas planas (target_xref, bbox_pdf, mat) si la página sólo envuelve Form XObjects."""
    try:
        raw = page.read_contents().decode("latin1")
    except Exception:
        return None
    if not _PAGE_WRAP_RE.match(raw):
        return None
    names = re.findall(r"/([A-Za-z0-9_.-]+)\s+Do", raw)
    if not names:
        return None
    xmap = _parse_xobj_map(doc, page.xref)
    layers = []
    for name in names:
        fx = xmap.get(name)
        if not fx or doc.xref_get_key(fx, "Subtype")[1] != "/Form":
            return None
        if doc.xref_get_key(fx, "Group")[0] != "null" or doc.xref_get_key(fx, "OC")[0] != "null":
            return None
        bbox = _parse_nums(doc, fx, "BBox")
        if not bbox or len(bbox) != 4:
            return None
        mat_raw = _parse_nums(doc, fx, "Matrix")
        if mat_raw is None:
            mat = (1.0, 1.0, 0.0, 0.0)
        elif len(mat_raw) == 6 and abs(mat_raw[1]) < 1e-7 and abs(mat_raw[2]) < 1e-7 and mat_raw[0] > 0 and mat_raw[3] > 0:
            mat = (mat_raw[0], mat_raw[3], mat_raw[4], mat_raw[5])
        else:
            return None
        try:
            fraw = doc.xref_stream(fx).decode("latin1")
        except Exception:
            return None
        m = _FORM_WRAP_RE.match(fraw)
        if m:
            inner_map = _parse_xobj_map(doc, fx)
            target = inner_map.get(m.group(1))
            if not target or doc.xref_get_key(target, "Subtype")[1] != "/Form":
                return None
            layers.append((target, tuple(bbox), mat))
        else:
            if mat != (1.0, 1.0, 0.0, 0.0):
                return None
            layers.append((fx, tuple(bbox), mat))
    return layers


def _import_page_as_form(doc: fitz.Document, src_doc: fitz.Document) -> int:
    """Importa la página 0 de src_doc en doc como un único Form XObject reutilizable."""
    w, h = src_doc[0].rect.width, src_doc[0].rect.height
    tmp = doc.new_page(width=w, height=h)
    try:
        wrap_xref = tmp.show_pdf_page(tmp.rect, src_doc, 0, keep_proportion=False)
        mat_raw = _parse_nums(doc, wrap_xref, "Matrix")
        is_identity = mat_raw is None or (
            len(mat_raw) == 6
            and abs(mat_raw[0] - 1.0) < 1e-6
            and abs(mat_raw[1]) < 1e-6
            and abs(mat_raw[2]) < 1e-6
            and abs(mat_raw[3] - 1.0) < 1e-6
            and abs(mat_raw[4]) < 1e-6
            and abs(mat_raw[5]) < 1e-6
        )
        if is_identity:
            inner_map = _parse_xobj_map(doc, wrap_xref)
            if len(inner_map) == 1:
                inner_xref = next(iter(inner_map.values()))
                if doc.xref_get_key(inner_xref, "Subtype")[1] == "/Form":
                    return inner_xref
        return wrap_xref
    finally:
        doc.delete_page(tmp.number)


def _build_composed(doc: fitz.Document, pno: int, regions, *, overlay_doc=None, overlay_bbox_fitz=None, new_height=None) -> fitz.Page:
    """Compone una página con Form XObjects planos de profundidad 1, evitando anidación exponencial."""
    page = doc[pno]
    w, h = page.rect.width, page.rect.height
    out_h = h if new_height is None else new_height
    layers = _extract_layers(doc, page)
    if layers is None:
        with fitz.open() as src:
            src.insert_pdf(doc, from_page=pno, to_page=pno)
            base_xref = _import_page_as_form(doc, src)
        layers = [(base_xref, (0.0, 0.0, w, h), (1.0, 1.0, 0.0, 0.0))]

    out_layers = []
    for clip_fitz, dest_fitz in regions:
        clip_r = fitz.Rect(clip_fitz)
        dest_r = fitz.Rect(dest_fitz)
        if clip_r.width <= 0.01 or clip_r.height <= 0.01 or dest_r.width <= 0.01 or dest_r.height <= 0.01:
            continue
        c_pdf = _fitz_to_pdf_rect(clip_r, h)
        d_pdf = _fitz_to_pdf_rect(dest_r, out_h)
        t_mat = _rect_transform(c_pdf, d_pdf)
        cw = c_pdf[2] - c_pdf[0]
        ch = c_pdf[3] - c_pdf[1]
        for target_xref, lbbox, lmat in layers:
            placed = _apply_mat_rect(lmat, lbbox)
            ix0 = max(placed[0], c_pdf[0])
            iy0 = max(placed[1], c_pdf[1])
            ix1 = min(placed[2], c_pdf[2])
            iy1 = min(placed[3], c_pdf[3])
            iw = ix1 - ix0
            ih = iy1 - iy0
            if iw <= 0.01 or ih <= 0.01:
                continue
            pw = placed[2] - placed[0]
            ph = placed[3] - placed[1]
            if (iw < _SLIVER_EPS and pw > 4.0 and cw > 4.0) or (ih < _SLIVER_EPS and ph > 4.0 and ch > 4.0):
                continue
            new_bbox = _inv_mat_rect(lmat, (ix0, iy0, ix1, iy1))
            new_mat = _compose_mat(t_mat, lmat)
            out_layers.append((target_xref, new_bbox, new_mat))

    if overlay_doc is not None:
        ov_xref = _import_page_as_form(doc, overlay_doc)
        if overlay_bbox_fitz is not None:
            ov_bbox = _fitz_to_pdf_rect(fitz.Rect(overlay_bbox_fitz), out_h)
        else:
            ov_bbox = (0.0, 0.0, w, out_h)
        out_layers.append((ov_xref, ov_bbox, (1.0, 1.0, 0.0, 0.0)))

    composed = doc.new_page(width=w, height=out_h)
    xobj_entries = []
    stream_parts = []
    for idx, (target_xref, bbox, mat) in enumerate(out_layers):
        name = f"TeFrm{idx}"
        fx = doc.get_new_xref()
        obj_str = (
            f"<< /Type /XObject /Subtype /Form "
            f"/BBox [{bbox[0]:.6f} {bbox[1]:.6f} {bbox[2]:.6f} {bbox[3]:.6f}] "
            f"/Matrix [{mat[0]:.6f} 0 0 {mat[1]:.6f} {mat[2]:.6f} {mat[3]:.6f}] "
            f"/Resources << /XObject << /Base {target_xref} 0 R >> >> >>"
        )
        doc.update_object(fx, obj_str)
        doc.update_stream(fx, b"/Base Do")
        xobj_entries.append(f"/{name} {fx} 0 R")
        stream_parts.append(f"q /{name} Do Q")
    res_xref = doc.get_new_xref()
    doc.update_object(res_xref, f"<< /XObject << {' '.join(xobj_entries)} >> >>")
    cnt_xref = doc.get_new_xref()
    doc.update_object(cnt_xref, "<< >>")
    doc.update_stream(cnt_xref, "\n".join(stream_parts).encode("ascii"))
    doc.xref_set_key(composed.xref, "Resources", f"{res_xref} 0 R")
    doc.xref_set_key(composed.xref, "Contents", f"{cnt_xref} 0 R")
    return composed


def _merge_cell_regions(mapped_cells):
    """Agrupa celdas contiguas que comparten la misma transformación afín horizontal."""
    by_row: dict[tuple[float, float], list[list[float]]] = {}
    for x0, y0, x1, y1, left, right in mapped_cells:
        if x1 - x0 <= EPS or y1 - y0 <= EPS:
            continue
        sx = (right - left) / (x1 - x0)
        tx = left - x0 * sx
        by_row.setdefault((round(y0, 2), round(y1, 2)), []).append([x0, y0, x1, y1, left, right, sx, tx])
    horiz = []
    for items in by_row.values():
        items.sort(key=lambda v: v[0])
        cur = items[0]
        for nxt in items[1:]:
            if abs(cur[2] - nxt[0]) < 1.0 and abs(cur[6] - nxt[6]) < 1e-4 and abs(cur[7] - nxt[7]) < 0.05:
                cur[2] = nxt[2]
                cur[5] = nxt[5]
            else:
                horiz.append(cur)
                cur = nxt
        horiz.append(cur)
    horiz.sort(key=lambda v: (round(v[0], 2), round(v[2], 2), v[1]))
    merged = []
    for item in horiz:
        if (
            merged
            and abs(merged[-1][0] - item[0]) < 0.5
            and abs(merged[-1][2] - item[2]) < 0.5
            and abs(merged[-1][3] - item[1]) < 1.0
            and abs(merged[-1][6] - item[6]) < 1e-4
            and abs(merged[-1][7] - item[7]) < 0.05
        ):
            merged[-1][3] = item[3]
        else:
            merged.append(item)
    return [(v[0], v[1], v[2], v[3], v[4], v[5]) for v in merged]


def visible_paths(page):
    """Recorta trazos a sus clips reales, también después de varias ediciones."""
    clips = {}
    result = []
    for path in page.get_drawings(extended=True):
        level = path.get("level", 0)
        clips = {k: v for k, v in clips.items() if k < level}
        if path["type"] == "clip":
            clips[level] = fitz.Rect(path["scissor"])
            continue
        if path["type"] == "group":
            continue
        clip = fitz.Rect(page.rect)
        for bounds in clips.values():
            clip &= bounds
        if clip.is_empty:
            continue
        items = []
        fills = []
        for item in path["items"]:
            segments = []
            if item[0] == "re":
                r = item[1]
                if path.get("fill") is not None:
                    rect = r & clip
                    if not rect.is_empty:
                        fills.append(("re", rect, item[2]))
                    if "s" not in path["type"]:
                        continue
                segments = [(r.tl, r.tr), (r.tr, r.br), (r.br, r.bl), (r.bl, r.tl)]
            elif item[0] == "l":
                segments = [(item[1], item[2])]
            elif clip.contains(path["rect"]):
                items.append(item)
            for a, b in segments:
                if abs(a.x - b.x) < EPS and clip.x0 - EPS <= a.x <= clip.x1 + EPS:
                    lo, hi = max(min(a.y, b.y), clip.y0), min(max(a.y, b.y), clip.y1)
                    if hi > lo + .01:
                        items.append(("l", fitz.Point(a.x, lo), fitz.Point(a.x, hi)))
                elif abs(a.y - b.y) < EPS and clip.y0 - EPS <= a.y <= clip.y1 + EPS:
                    lo, hi = max(min(a.x, b.x), clip.x0), min(max(a.x, b.x), clip.x1)
                    if hi > lo + .01:
                        items.append(("l", fitz.Point(lo, a.y), fitz.Point(hi, a.y)))
                elif clip.contains(a) and clip.contains(b):
                    items.append(("l", a, b))
        if fills:
            fill_path = dict(path, items=fills, type="f", color=None, width=None,
                             rect=path["rect"] & clip)
            result.append(fill_path)
        if items:
            copy = dict(path)
            if fills:
                copy.update(type="s", fill=None)
            copy["items"] = items
            r = path["rect"]
            copy["rect"] = fitz.Rect(max(r.x0, clip.x0), max(r.y0, clip.y0),
                                     min(r.x1, clip.x1), min(r.y1, clip.y1))
            result.append(copy)
    return result


def _is_page_background(path: dict, page_rect: fitz.Rect) -> bool:
    """Detecta rellenos de fondo que cubren casi toda la página (p. ej. lienzo blanco)."""
    if path.get("fill") is None or "s" in path.get("type", ""):
        return False
    r = fitz.Rect(path["rect"])
    pw, ph = page_rect.width, page_rect.height
    if pw <= 0 or ph <= 0:
        return False
    if r.width >= pw * 0.9 and r.height >= ph * 0.9:
        return True
    area_ratio = (r.width * r.height) / (pw * ph)
    edges = (
        (abs(r.x0 - page_rect.x0) <= 2.0)
        + (abs(r.y0 - page_rect.y0) <= 2.0)
        + (abs(r.x1 - page_rect.x1) <= 2.0)
        + (abs(r.y1 - page_rect.y1) <= 2.0)
    )
    return area_ratio >= 0.8 and edges >= 3


def _same_fill(f1, f2) -> bool:
    if f1 is None or f2 is None or len(f1) != len(f2):
        return False
    return all(abs(a - b) <= 0.02 for a, b in zip(f1, f2))


def _build_filled_index(all_paths: list[dict] | None) -> list[tuple[tuple | list | None, fitz.Rect]]:
    """Pre-filtra solo caminos con relleno válido para acelerar _is_filled_slice."""
    if not all_paths:
        return []
    out = []
    for p in all_paths:
        ofill = p.get("fill")
        if ofill is not None:
            r = fitz.Rect(p["rect"])
            if r.width > 4.0 or r.height > 4.0:
                out.append((ofill, r))
    return out


def _is_filled_slice(r: fitz.Rect, fill, horiz: bool, filled_index: list[tuple] | None) -> bool:
    if not filled_index:
        return False
    rx0, ry0, rx1, ry1 = r.x0, r.y0, r.x1, r.y1
    for ofill, or_ in filled_index:
        if ofill is not fill and not _same_fill(fill, ofill):
            continue
        if or_ == r:
            continue
        if horiz:
            if or_.height > 4.0 and or_.x0 <= rx0 + 1.5 and or_.x1 >= rx1 - 1.5:
                if abs(or_.y1 - ry0) <= 0.5 or abs(or_.y0 - ry1) <= 0.5:
                    return True
        else:
            if or_.width > 4.0 and or_.y0 <= ry0 + 1.5 and or_.y1 >= ry1 - 1.5:
                if abs(or_.x1 - rx0) <= 0.5 or abs(or_.x0 - rx1) <= 0.5:
                    return True
    return False


def _thin_filled_bar_segments(path: dict, filled_index: list[tuple] | None = None):
    """Extrae segmentos horizontales o verticales de rectángulos rellenos finos (bordes HTML/PDF)."""
    fill = path.get("fill")
    if fill is None or "s" in path.get("type", ""):
        return
    if isinstance(fill, (tuple, list)) and fill and min(fill) >= 0.98:
        return
    style = {
        "color": fill,
        "width": 0.5,
        "dashes": None,
        "stroke_opacity": path.get("fill_opacity", 1),
    }
    for item in path["items"]:
        if item[0] != "re":
            continue
        r = fitz.Rect(item[1])
        if 0.05 <= r.width <= 2.5 and r.height >= 4.0:
            if _is_filled_slice(r, fill, False, filled_index):
                continue
            x = (r.x0 + r.x1) / 2.0
            yield (
                fitz.Point(x, r.y0),
                fitz.Point(x, r.y1),
                dict(style, width=max(0.5, r.width)),
            )
        elif 0.05 <= r.height <= 2.5 and r.width >= 4.0:
            if _is_filled_slice(r, fill, True, filled_index):
                continue
            y = (r.y0 + r.y1) / 2.0
            yield (
                fitz.Point(r.x0, y),
                fitz.Point(r.x1, y),
                dict(style, width=max(0.5, r.height)),
            )


def _segments(paths):
    filled_index = _build_filled_index(paths)
    for path in paths:
        if path.get("color") is not None and "s" in path["type"]:
            for item in path["items"]:
                if item[0] == "l":
                    yield item[1], item[2], path
                elif item[0] == "re":
                    r = item[1]
                    for a, b in [(r.tl, r.tr), (r.tr, r.br), (r.br, r.bl), (r.bl, r.tl)]:
                        yield a, b, path
        else:
            for a, b, style in _thin_filled_bar_segments(path, filled_index):
                yield a, b, style


def _synthetic_stroke(base_path: dict, items: list, rect: fitz.Rect, color, width: float, stroke_opacity: float) -> dict:
    """Construye un trazo compatible con PyMuPDF find_tables copiando metadatos de ruta."""
    p = dict(base_path)
    p.update({
        "type": "s",
        "color": color,
        "width": width,
        "dashes": base_path.get("dashes") or "[] 0",
        "stroke_opacity": stroke_opacity if stroke_opacity is not None else 1.0,
        "closePath": False,
        "lineCap": base_path.get("lineCap") or (0, 0, 0),
        "lineJoin": base_path.get("lineJoin") if base_path.get("lineJoin") is not None else 0.0,
        "even_odd": None,
        "fill": None,
        "fill_opacity": None,
        "items": items,
        "rect": rect,
    })
    return p


def table_border_paths(paths: list[dict]) -> list[dict]:
    """Prepara trazos para detección de tablas, incluyendo bordes finos rellenos y encabezados sin trazo."""
    filled_index = _build_filled_index(paths)
    result = [p for p in paths if p.get("color") is not None and "s" in p["type"]]
    for path in paths:
        for a, b, style in _thin_filled_bar_segments(path, filled_index):
            rect = fitz.Rect(min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y))
            result.append(_synthetic_stroke(
                path, [("l", a, b)], rect, style["color"], style["width"], style.get("stroke_opacity", 1.0),
            ))

    horiz_spans: list[tuple[float, float, float]] = []
    vert_xs: list[tuple[float, float, float]] = []
    for a, b, _style in _segments(result):
        if abs(a.y - b.y) < EPS:
            horiz_spans.append((min(a.x, b.x), max(a.x, b.x), (a.y + b.y) / 2.0))
        elif abs(a.x - b.x) < EPS:
            vert_xs.append(((a.x + b.x) / 2.0, min(a.y, b.y), max(a.y, b.y)))

    existing_rects = [
        fitz.Rect(item[1])
        for p in result
        for item in p.get("items", ())
        if item[0] == "re"
    ]

    for path in paths:
        fill = path.get("fill")
        if fill is None or "s" in path.get("type", ""):
            continue
        if isinstance(fill, (tuple, list)) and fill and min(fill) >= 0.92:
            continue
        for item in path["items"]:
            if item[0] != "re":
                continue
            r = fitz.Rect(item[1])
            if r.width < 40.0 or not (12.0 <= r.height <= 90.0):
                continue
            if any(
                abs(er.x0 - r.x0) <= 1.5 and abs(er.y0 - r.y0) <= 1.5
                and abs(er.x1 - r.x1) <= 1.5 and abs(er.y1 - r.y1) <= 1.5
                for er in existing_rects
            ):
                continue
            # Si los bordes verticales ya cubren esta altura (p. ej. fila redimensionada),
            # no sintetizar líneas horizontales internas.
            already_enclosed_v = (
                any(abs(vx - r.x0) <= 1.5 and vy0 <= r.y0 + 1.5 and vy1 >= r.y1 - 1.5 for vx, vy0, vy1 in vert_xs)
                and any(abs(vx - r.x1) <= 1.5 and vy0 <= r.y0 + 1.5 and vy1 >= r.y1 - 1.5 for vx, vy0, vy1 in vert_xs)
            )
            if already_enclosed_v:
                continue
            flush_h = any(
                abs(r.y1 - y) <= 0.8 and abs(hx0 - r.x0) <= 2.5 and abs(hx1 - r.x1) <= 2.5
                for hx0, hx1, y in horiz_spans
            )
            aligns_v = (
                any(abs(vx - r.x0) <= 2.5 and vy0 <= r.y1 + 0.8 and vy1 > r.y1 + 4.0 for vx, vy0, vy1 in vert_xs)
                and any(abs(vx - r.x1) <= 2.5 and vy0 <= r.y1 + 0.8 and vy1 > r.y1 + 4.0 for vx, vy0, vy1 in vert_xs)
                and any(abs(r.y1 - y) <= 0.8 and hx0 <= r.x1 + 2.5 and hx1 >= r.x0 - 2.5 for hx0, hx1, y in horiz_spans)
            )
            if flush_h or aligns_v:
                result.append(_synthetic_stroke(
                    path, [("re", r, 1)], r, fill, 0.5, path.get("fill_opacity", 1.0),
                ))
    return result


def _fill_at(paths, point):
    color = (1, 1, 1)
    for path in paths:
        if path.get("fill") is not None and path["rect"].contains(point):
            color = path["fill"]
    return color


def _line(page, a, b, style):
    page.draw_line(a, b, color=style["color"], width=style.get("width") or .5,
                   dashes=style.get("dashes"), stroke_opacity=style.get("stroke_opacity", 1))


def _blank_row(page, paths, row, y0, y1, *, horizontal=False, bottom=False, top_style_y=None):
    """Extiende sólo las divisiones que existen en esta fila, no toda la tabla."""
    cells = [fitz.Rect(c) for c in row["cells"] if c]
    sample_y = (row["bbox"][1] + row["bbox"][3]) / 2
    for cell in cells:
        page.draw_rect(fitz.Rect(cell.x0, y0, cell.x1, y1), color=None,
                       fill=_fill_at(paths, fitz.Point((cell.x0 + cell.x1) / 2, sample_y)))
    bounds = fitz.Rect(row["bbox"])
    all_segs = list(_segments(paths))
    drawn_x: set[float] = set()
    for a, b, style in all_segs:
        if abs(a.x - b.x) < EPS and min(a.y, b.y) <= sample_y <= max(a.y, b.y):
            if bounds.x0 - 2 <= a.x <= bounds.x1 + 2:
                kx = round(a.x, 1)
                if kx not in drawn_x:
                    drawn_x.add(kx)
                    _line(page, fitz.Point(a.x, y0), fitz.Point(a.x, y1), style)
    if horizontal or bottom:
        def _horiz_cands(target_y):
            return [
                (abs(a.y - target_y), a, b, style)
                for a, b, style in all_segs
                if abs(a.y - b.y) < EPS and min(a.x, b.x) < bounds.x1
                and max(a.x, b.x) > bounds.x0 and abs(a.y - target_y) < 2
            ]

        bot_cands = _horiz_cands(bounds.y1) or _horiz_cands(bounds.y0)
        top_cands = (_horiz_cands(top_style_y) if top_style_y is not None else []) or bot_cands
        if horizontal and top_cands:
            _, _a, _b, style = min(top_cands, key=lambda v: v[0])
            _line(page, fitz.Point(bounds.x0, y0), fitz.Point(bounds.x1, y0), style)
        if bottom and bot_cands:
            _, _a, _b, style = min(bot_cands, key=lambda v: v[0])
            _line(page, fitz.Point(bounds.x0, y1), fitz.Point(bounds.x1, y1), style)


def _check_page(page):
    if page.rotation or page.cropbox_position != fitz.Point(0, 0):
        raise ValueError("La edición de tablas requiere una página sin rotación ni recorte desplazado.")


def _object_moves(page, split, delta):
    """Mover también enlaces, notas y formularios; nunca eliminar sus objetos."""
    moves = []
    for xref, kind_id, _ in page.annot_xrefs():
        if kind_id == fitz.PDF_ANNOT_POPUP:
            continue
        kind, raw = page.parent.xref_get_key(xref, "Rect")
        if kind != "array":
            continue
        coords = [float(n) for n in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", raw)]
        if len(coords) != 4:
            continue
        r = fitz.Rect(coords) * page.transformation_matrix
        if r.y0 < split - EPS < r.y1 or (delta < 0 and r.y1 > split + delta + EPS and r.y0 < split - EPS):
            raise ValueError("El borde elegido atraviesa una nota, enlace o formulario. Elegí otra fila.")
        if r.y0 >= split - EPS:
            moves.append(xref)
    return moves


def _commit(doc, pno, composed, moves=(), delta=0):
    """Sustituye contenido y recursos sin reemplazar el objeto Page ni sus referencias."""
    original = doc[pno]
    height_delta = composed.rect.height - original.rect.height
    for key in ("Contents", "Resources"):
        _, value = doc.xref_get_key(composed.xref, key)
        doc.xref_set_key(original.xref, key, value)
    targets = set(moves)
    if height_delta:
        targets.update(x for x, _, _ in original.annot_xrefs())
    for xref in targets:
        for key in ("Rect", "QuadPoints", "Vertices", "InkList", "L", "CL"):
            kind, value = doc.xref_get_key(xref, key)
            if kind != "array":
                continue
            index = 0
            def translate(match):
                nonlocal index
                index += 1
                offset = height_delta - (delta if xref in moves else 0)
                v = float(match.group()) + (offset if index % 2 == 0 else 0)
                return f"{v:.6f}"
            doc.xref_set_key(xref, key, re.sub(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", translate, value))
    if height_delta:
        original.set_mediabox(composed.rect)
    doc.delete_page(composed.number)
    doc.reload_page(doc[pno])


def edit_row(doc, pno, table, row_index, *, height=None, insert=None, expand_page=False, extend_borders=True):
    """Inserta una fila vacía o cambia su alto, manteniendo el tamaño de la página."""
    page = doc[pno]
    _check_page(page)
    row = table["rows"][row_index]
    bounds = fitz.Rect(row["bbox"])
    if any(c and (c[1] < bounds.y0 - 1 or c[3] > bounds.y1 + 1)
           for r in table["rows"] for c in r.get("cells", [])
           if c and c[1] < bounds.y1 - EPS and c[3] > bounds.y0 + EPS):
        raise ValueError("Esta fila tiene celdas combinadas verticalmente. Elegí una fila sin esa combinación.")
    style_row = row
    if insert == "below" and row_index == 0 and len(table["rows"]) > 1:
        next_row = table["rows"][1]
        cur_cnt = sum(c is not None for c in row.get("cells", []))
        nxt_cnt = sum(c is not None for c in next_row.get("cells", []))
        if cur_cnt < nxt_cnt:
            style_row = next_row
    if height is None:
        height = fitz.Rect(style_row["bbox"]).height
    if not math.isfinite(height) or height < 5 or height > 600:
        raise ValueError("El alto debe estar entre 5 y 600 puntos.")
    paths = visible_paths(page)
    if insert:
        split = bounds.y0 if insert == "above" else bounds.y1
        delta = height
    else:
        delta = height - bounds.height
        if abs(delta) < .05:
            return
        # El corte cae antes del borde horizontal, para trasladarlo una sola vez.
        split = bounds.y1 - 1.5
        words = page.get_text("words", clip=bounds)
        text_bottom = max((w[3] for w in words), default=bounds.y0)
        if bounds.y0 + height < text_bottom + 3:
            raise ValueError("Ese alto cortaría el texto. Aumentá el alto de la fila.")
    # El desplazamiento afecta el ancho completo de la página: proteger también
    # textos e imágenes situados al costado de la tabla.
    for w in page.get_text("words"):
        content = fitz.Rect(w[:4])
        if insert and content.x0 >= bounds.x0 - 2.0 and content.x1 <= bounds.x1 + 2.0:
            overhang = min(2.5, content.height * 0.25)
            crosses = content.y0 + overhang < split < content.y1 - overhang
        else:
            crosses = content.y0 + EPS < split < content.y1 - EPS
        removed = delta < 0 and content.y1 > split + delta + EPS and content.y0 < split - EPS
        if crosses or removed:
            raise ValueError("El cambio cortaría texto o una imagen junto a la tabla. Elegí otro borde o un alto mayor.")
    for img in page.get_image_info():
        content = fitz.Rect(img["bbox"])
        crosses = content.y0 + EPS < split < content.y1 - EPS
        removed = delta < 0 and content.y1 > split + delta + EPS and content.y0 < split - EPS
        if crosses or removed:
            raise ValueError("El cambio cortaría texto o una imagen junto a la tabla. Elegí otro borde o un alto mayor.")
    moves = _object_moves(page, split, delta)
    if delta > 0 and not expand_page:
        bottoms = [b[3] for b in page.get_text("blocks")]
        bottoms += [
            p["rect"].y1 for p in paths
            if not _is_page_background(p, page.rect)
            and not ("s" not in p.get("type", "") and isinstance(p.get("fill"), (tuple, list)) and p["fill"] and min(p["fill"]) >= 0.98)
        ]
        bottoms += [i["bbox"][3] for i in page.get_image_info()]
        bottoms += [(fitz.Rect([float(n) for n in doc.xref_get_key(x, "Rect")[1].strip("[]").split()]) * page.transformation_matrix).y1
                    for x in moves]
        if max(bottoms, default=0) + delta > page.rect.height - 2:
            raise InsufficientPageSpaceError("No hay espacio suficiente al pie de la página. Reducí el alto para conservar el tamaño del PDF.")
    w, h = page.rect.width, page.rect.height
    new_h = h + delta if expand_page else h
    regions = [
        ((0, 0, w, split + min(delta, 0)), (0, 0, w, split + min(delta, 0))),
        (
            (0, split, w, h if expand_page else h - max(delta, 0)),
            (0, split + delta, w, h + delta if expand_page else h + min(delta, 0)),
        ),
    ]
    ov_doc = None
    ov_bbox = None
    if delta > 0 and extend_borders:
        ov_doc = fitz.open()
        ov_page = ov_doc.new_page(width=w, height=new_h)
        _blank_row(
            ov_page,
            paths,
            style_row,
            split,
            split + delta,
            horizontal=bool(insert),
            bottom=bool(insert),
            top_style_y=bounds.y0 if insert == "above" else None,
        )
        ov_bbox = fitz.Rect(bounds.x0 - 3.0, split - 0.6, bounds.x1 + 3.0, split + delta + 0.6) & fitz.Rect(0, 0, w, new_h)
    try:
        composed = _build_composed(doc, pno, regions, overlay_doc=ov_doc, overlay_bbox_fitz=ov_bbox, new_height=new_h)
        _commit(doc, pno, composed, moves, delta)
    finally:
        if ov_doc is not None:
            ov_doc.close()


def _outer_pad(segs, bbox: fitz.Rect) -> float:
    """Calcula el margen necesario para incluir bordes exteriores sin dejar huecos."""
    max_w = 0.5
    for a, b, style in segs:
        w = style.get("width") or 0.5
        if abs(a.y - b.y) < EPS and min(a.x, b.x) <= bbox.x1 + 1.5 and max(a.x, b.x) >= bbox.x0 - 1.5:
            if abs(a.y - bbox.y0) <= 1.5 or abs(a.y - bbox.y1) <= 1.5:
                max_w = max(max_w, w)
        elif abs(a.x - b.x) < EPS and min(a.y, b.y) <= bbox.y1 + 1.5 and max(a.y, b.y) >= bbox.y0 - 1.5:
            if abs(a.x - bbox.x0) <= 1.5 or abs(a.x - bbox.x1) <= 1.5:
                max_w = max(max_w, w)
    return min(1.5, max(0.6, max_w / 2.0 + 0.15))


def _cell_col_span(cell: fitz.Rect, xs: list[float]) -> int:
    return sum(1 for a, b in zip(xs, xs[1:]) if cell.x0 - 0.5 <= (a + b) / 2.0 <= cell.x1 + 0.5)


def _clipped_cell_region(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    left: float,
    right: float,
    bbox: fitz.Rect,
    outer: fitz.Rect,
    pad: float,
    *,
    trim_left: float = 0.0,
    trim_right: float = 0.0,
):
    pad_l = -trim_left if trim_left > 0 else (pad if abs(x0 - bbox.x0) <= COL_TOL else 0.6)
    pad_r = -trim_right if trim_right > 0 else (pad if abs(x1 - bbox.x1) <= COL_TOL else 0.6)
    pad_t = pad if abs(y0 - bbox.y0) <= COL_TOL else 0.6
    pad_b = pad if abs(y1 - bbox.y1) <= COL_TOL else 0.6
    clip = fitz.Rect(x0 - pad_l, y0 - pad_t, x1 + pad_r, y1 + pad_b) & outer
    sx = (right - left) / (x1 - x0)
    actual_pl = x0 - clip.x0
    actual_pr = clip.x1 - x1
    actual_pt = y0 - clip.y0
    actual_pb = clip.y1 - y1
    target = fitz.Rect(left - actual_pl * sx, y0 - actual_pt, right + actual_pr * sx, y1 + actual_pb)
    return clip, target


def insert_column(doc, pno, table, column_index, *, before=False):
    """Agrega una columna vacía redistribuyendo el ancho de la tabla y sus celdas."""
    page = doc[pno]
    _check_page(page)
    bbox = fitz.Rect(table["bbox"])
    xs = table["column_xs"]
    col_w = xs[column_index + 1] - xs[column_index]
    width = min(col_w, max(48.0, bbox.width / len(xs))) if len(xs) > 2 else col_w
    factor = bbox.width / (bbox.width + width)
    extra = width * factor
    split = xs[column_index if before else column_index + 1]
    if min(b - a for a, b in zip(xs, xs[1:])) * factor < 12:
        raise ValueError("Las columnas quedarían demasiado angostas. Usá una tabla con más ancho disponible.")
    for xref, kind_id, _ in page.annot_xrefs():
        if kind_id == fitz.PDF_ANNOT_POPUP:
            continue
        kind, raw = doc.xref_get_key(xref, "Rect")
        if kind == "array" and (fitz.Rect([float(n) for n in raw.strip("[]").split()]) * page.transformation_matrix).intersects(bbox):
            raise ValueError("Esta tabla contiene una nota, enlace o formulario. Movelo fuera de la tabla antes de redistribuir columnas.")
    paths = visible_paths(page)
    segs = list(_segments(paths))
    pad = _outer_pad(segs, bbox)
    cells = {tuple(c) for r in table["rows"] for c in r["cells"] if c}
    outer = fitz.Rect(bbox.x0 - pad, bbox.y0 - pad, bbox.x1 + pad, bbox.y1 + pad) & page.rect
    w, h = page.rect.width, page.rect.height
    regions = [
        ((0, 0, w, outer.y0), (0, 0, w, outer.y0)),
        ((0, outer.y1, w, h), (0, outer.y1, w, h)),
        ((0, outer.y0, outer.x0, outer.y1), (0, outer.y0, outer.x0, outer.y1)),
        ((outer.x1, outer.y0, w, outer.y1), (outer.x1, outer.y0, w, outer.y1)),
    ]
    mapped = []
    ov_cells = []
    for cell_tuple in sorted(cells, key=lambda c: (c[1], c[0])):
        cell = fitz.Rect(cell_tuple)
        merged = _cell_col_span(cell, xs) > 1
        covers = (cell.x0 + COL_TOL < split < cell.x1 - COL_TOL) or (
            merged and ((before and abs(cell.x0 - split) <= COL_TOL) or (not before and abs(cell.x1 - split) <= COL_TOL))
        )
        left = bbox.x0 + (cell.x0 - bbox.x0) * factor
        right = bbox.x0 + (cell.x1 - bbox.x0) * factor
        if cell.x0 >= split - COL_TOL and not (covers and before):
            left += extra
        if cell.x1 > split + COL_TOL or covers:
            right += extra
        mapped.append((cell.x0, cell.y0, cell.x1, cell.y1, left, right))
        at_boundary = abs((cell.x0 if before else cell.x1) - split) <= COL_TOL
        if at_boundary and not covers:
            ov_cells.append(cell)

    is_outer_left = before and column_index == 0
    is_outer_right = (not before) and column_index == len(xs) - 2
    outer_trim = max(0.4, pad)

    for x0, y0, x1, y1, left, right in _merge_cell_regions(mapped):
        # Cada región contigua se copia completa: el texto de un encabezado combinado no se corta.
        t_left = outer_trim if (is_outer_left and abs(x0 - bbox.x0) <= COL_TOL and left > bbox.x0 + 1.0) else 0.0
        t_right = outer_trim if (is_outer_right and abs(x1 - bbox.x1) <= COL_TOL and right < bbox.x1 - 1.0) else 0.0
        regions.append(_clipped_cell_region(x0, y0, x1, y1, left, right, bbox, outer, pad, trim_left=t_left, trim_right=t_right))

    ov_doc = None
    ov_bbox = None
    if ov_cells:
        ov_doc = fitz.open()
        ov_page = ov_doc.new_page(width=w, height=h)
        nx0 = bbox.x0 + (split - bbox.x0) * factor
        nx1 = nx0 + extra
        fill_pad_l = outer_trim * factor + 0.2 if is_outer_right else 0.0
        fill_pad_r = outer_trim * factor + 0.2 if is_outer_left else 0.0
        ov_bbox = fitz.Rect(
            nx0 - max(pad, fill_pad_l),
            min(c.y0 for c in ov_cells) - pad,
            nx1 + max(pad, fill_pad_r),
            max(c.y1 for c in ov_cells) + pad,
        ) & page.rect
        # Pasada 1: fondos completos; Pasada 2: bordes encima para no tapar divisores entre filas.
        for cell in ov_cells:
            fill_rect = fitz.Rect(nx0 - fill_pad_l, cell.y0, nx1 + fill_pad_r, cell.y1)
            fill = _fill_at(paths, fitz.Point((cell.x0 + cell.x1) / 2, (cell.y0 + cell.y1) / 2))
            ov_page.draw_rect(fill_rect, color=None, fill=fill)
        drawn_h: set[float] = set()
        drawn_v: set[tuple[float, float, float]] = set()
        for cell in ov_cells:
            new = fitz.Rect(nx0, cell.y0, nx1, cell.y1)
            top_cands = []
            bot_cands = []
            split_v = []
            inner_v = []
            for a, b, style in segs:
                if abs(a.y - b.y) < EPS and min(a.x, b.x) < cell.x1 and max(a.x, b.x) > cell.x0:
                    if abs(a.y - cell.y0) < 1.2:
                        top_cands.append((abs(a.y - cell.y0), a.y, style))
                    if abs(a.y - cell.y1) < 1.2:
                        bot_cands.append((abs(a.y - cell.y1), a.y, style))
                elif abs(a.x - b.x) < EPS and min(a.y, b.y) <= cell.y0 + 2 and max(a.y, b.y) >= cell.y1 - 2:
                    if abs(a.x - split) <= COL_TOL:
                        split_v.append((abs(a.x - split), style))
                    elif any(abs(a.x - ix) <= COL_TOL for ix in xs[1:-1]):
                        inner_v.append((abs(a.x - cell.x0), style))
            for cands in (top_cands, bot_cands):
                if cands:
                    _, ay, style = min(cands, key=lambda v: v[0])
                    hkey = round(ay, 1)
                    if hkey not in drawn_h:
                        drawn_h.add(hkey)
                        _line(ov_page, fitz.Point(new.x0, ay), fitz.Point(new.x1, ay), style)
            left_cands = split_v if is_outer_left else (inner_v or split_v)
            right_cands = split_v if is_outer_right else (inner_v or split_v)
            for vx, vcands in ((new.x0, left_cands), (new.x1, right_cands)):
                if vcands:
                    _, style = min(vcands, key=lambda v: v[0])
                    vkey = (round(vx, 1), round(cell.y0, 1), round(cell.y1, 1))
                    if vkey not in drawn_v:
                        drawn_v.add(vkey)
                        _line(ov_page, fitz.Point(vx, cell.y0), fitz.Point(vx, cell.y1), style)
    try:
        composed = _build_composed(doc, pno, regions, overlay_doc=ov_doc, overlay_bbox_fitz=ov_bbox)
        _commit(doc, pno, composed)
    finally:
        if ov_doc is not None:
            ov_doc.close()


def delete_row(doc, pno, table, row_index):
    """Quita la fila y su contenido; sube el contenido inferior sin cambiar la página."""
    page = doc[pno]
    _check_page(page)
    if table["row_count"] <= 1:
        raise ValueError("La tabla debe conservar al menos una fila.")
    bounds = fitz.Rect(table["rows"][row_index]["bbox"])
    for row in table["rows"]:
        for cell in row["cells"]:
            if cell and cell[1] < bounds.y1 - EPS and cell[3] > bounds.y0 + EPS:
                if cell[1] < bounds.y0 - 1 or cell[3] > bounds.y1 + 1:
                    raise ValueError("No se puede eliminar una fila atravesada por celdas combinadas verticalmente.")
    content = [fitz.Rect(w[:4]) for w in page.get_text("words")]
    content += [fitz.Rect(i["bbox"]) for i in page.get_image_info()]
    for rect in content:
        if rect.y1 > bounds.y0 + EPS and rect.y0 < bounds.y1 - EPS:
            if rect.x0 < bounds.x0 - 1 or rect.x1 > bounds.x1 + 1 or rect.y0 < bounds.y0 - 1 or rect.y1 > bounds.y1 + 1:
                raise ValueError("Hay contenido junto a la fila o atravesando su borde. No se puede eliminar sin recortarlo.")
    for path in visible_paths(page):
        if _is_page_background(path, page.rect):
            continue
        fill = path.get("fill")
        if "s" not in path.get("type", "") and isinstance(fill, (tuple, list)) and fill and min(fill) >= 0.98:
            continue
        rect = path["rect"]
        if rect.y1 > bounds.y0 + EPS and rect.y0 < bounds.y1 - EPS:
            if rect.x0 < bounds.x0 - 2 or rect.x1 > bounds.x1 + 2:
                raise ValueError("Hay gráficos junto a la fila. No se puede eliminar sin recortarlos.")
    delta = -bounds.height
    moves = _object_moves(page, bounds.y1, delta)
    w, h = page.rect.width, page.rect.height
    regions = [
        ((0, 0, w, bounds.y0), (0, 0, w, bounds.y0)),
        ((0, bounds.y1, w, h), (0, bounds.y0, w, h + delta)),
    ]
    composed = _build_composed(doc, pno, regions)
    _commit(doc, pno, composed, moves, delta)


def delete_column(doc, pno, table, column_index):
    """Quita las celdas de una columna y distribuye las restantes en el mismo ancho."""
    page = doc[pno]
    _check_page(page)
    xs = table["column_xs"]
    if len(xs) <= 2:
        raise ValueError("La tabla debe conservar al menos una columna.")
    bbox = fitz.Rect(table["bbox"])
    left, right = xs[column_index:column_index + 2]
    width = right - left
    factor = bbox.width / (bbox.width - width)
    for xref, kind_id, _ in page.annot_xrefs():
        if kind_id == fitz.PDF_ANNOT_POPUP:
            continue
        kind, raw = doc.xref_get_key(xref, "Rect")
        if kind == "array" and (fitz.Rect([float(n) for n in raw.strip("[]").split()]) * page.transformation_matrix).intersects(bbox):
            raise ValueError("La tabla contiene una nota, enlace o formulario. Movelo fuera antes de eliminar columnas.")
    def mapped(x):
        return bbox.x0 + (x - bbox.x0 - min(width, max(0, x - left))) * factor
    segs = list(_segments(visible_paths(page)))
    pad = _outer_pad(segs, bbox)
    outer = fitz.Rect(bbox.x0 - pad, bbox.y0 - pad, bbox.x1 + pad, bbox.y1 + pad) & page.rect
    cells = {tuple(c) for row in table["rows"] for c in row["cells"] if c}
    w, h = page.rect.width, page.rect.height
    regions = [
        ((0, 0, w, outer.y0), (0, 0, w, outer.y0)),
        ((0, outer.y1, w, h), (0, outer.y1, w, h)),
        ((0, outer.y0, outer.x0, outer.y1), (0, outer.y0, outer.x0, outer.y1)),
        ((outer.x1, outer.y0, w, outer.y1), (outer.x1, outer.y0, w, outer.y1)),
    ]
    kept = []
    for coords in sorted(cells, key=lambda c: (c[1], c[0])):
        cell = fitz.Rect(coords)
        if cell.x0 >= left - COL_TOL and cell.x1 <= right + COL_TOL:
            continue
        x0, x1 = mapped(cell.x0), mapped(cell.x1)
        if x1 - x0 < EPS:
            continue
        kept.append((cell.x0, cell.y0, cell.x1, cell.y1, x0, x1))
    for cx0, cy0, cx1, cy1, tx0, tx1 in _merge_cell_regions(kept):
        regions.append(_clipped_cell_region(cx0, cy0, cx1, cy1, tx0, tx1, bbox, outer, pad))
    composed = _build_composed(doc, pno, regions)
    _commit(doc, pno, composed)
