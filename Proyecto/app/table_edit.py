"""Edición vectorial de tablas: conservar el estilo y la identidad de la página."""
from __future__ import annotations

import math
import re

import pymupdf as fitz

EPS = 0.15
_SLIVER_EPS = 1.35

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


def _segments(paths):
    for path in paths:
        if path.get("color") is None or "s" not in path["type"]:
            continue
        for item in path["items"]:
            if item[0] == "l":
                yield item[1], item[2], path
            elif item[0] == "re":
                r = item[1]
                for a, b in [(r.tl, r.tr), (r.tr, r.br), (r.br, r.bl), (r.bl, r.tl)]:
                    yield a, b, path


def _fill_at(paths, point):
    color = (1, 1, 1)
    for path in paths:
        if path.get("fill") is not None and path["rect"].contains(point):
            color = path["fill"]
    return color


def _line(page, a, b, style):
    page.draw_line(a, b, color=style["color"], width=style.get("width") or .5,
                   dashes=style.get("dashes"), stroke_opacity=style.get("stroke_opacity", 1))


def _blank_row(page, paths, row, y0, y1, *, horizontal=False, bottom=False):
    """Extiende sólo las divisiones que existen en esta fila, no toda la tabla."""
    cells = [fitz.Rect(c) for c in row["cells"] if c]
    sample_y = (row["bbox"][1] + row["bbox"][3]) / 2
    for cell in cells:
        page.draw_rect(fitz.Rect(cell.x0, y0, cell.x1, y1), color=None,
                       fill=_fill_at(paths, fitz.Point((cell.x0 + cell.x1) / 2, sample_y)))
    bounds = fitz.Rect(row["bbox"])
    drawn_x: set[float] = set()
    for a, b, style in _segments(paths):
        if abs(a.x - b.x) < EPS and min(a.y, b.y) <= sample_y <= max(a.y, b.y):
            if bounds.x0 - 2 <= a.x <= bounds.x1 + 2:
                kx = round(a.x, 1)
                if kx not in drawn_x:
                    drawn_x.add(kx)
                    _line(page, fitz.Point(a.x, y0), fitz.Point(a.x, y1), style)
    if horizontal or bottom:
        candidates = [(abs(a.y - bounds.y1), a, b, style) for a, b, style in _segments(paths)
                      if abs(a.y - b.y) < EPS and min(a.x, b.x) < bounds.x1
                      and max(a.x, b.x) > bounds.x0 and abs(a.y - bounds.y1) < 2]
        if candidates:
            _, a, b, style = min(candidates, key=lambda v: v[0])
            if horizontal:
                _line(page, fitz.Point(bounds.x0, y0), fitz.Point(bounds.x1, y0), style)
            if bottom:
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
    if height is None:
        height = bounds.height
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
    occupied = [fitz.Rect(w[:4]) for w in page.get_text("words")]
    occupied += [fitz.Rect(i["bbox"]) for i in page.get_image_info()]
    for content in occupied:
        crosses = content.y0 + EPS < split < content.y1 - EPS
        removed = delta < 0 and content.y1 > split + delta + EPS and content.y0 < split - EPS
        if crosses or removed:
            raise ValueError("El cambio cortaría texto o una imagen junto a la tabla. Elegí otro borde o un alto mayor.")
    moves = _object_moves(page, split, delta)
    if delta > 0 and not expand_page:
        bottoms = [b[3] for b in page.get_text("blocks")]
        bottoms += [p["rect"].y1 for p in paths]
        bottoms += [i["bbox"][3] for i in page.get_image_info()]
        bottoms += [(fitz.Rect([float(n) for n in doc.xref_get_key(x, "Rect")[1].strip("[]").split()]) * page.transformation_matrix).y1
                    for x in moves]
        if max(bottoms, default=0) + delta > page.rect.height - 2:
            raise ValueError("No hay espacio suficiente al pie de la página. Reducí el alto para conservar el tamaño del PDF.")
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
        _blank_row(ov_page, paths, row, split, split + delta, horizontal=bool(insert), bottom=(insert == "below"))
        ov_bbox = fitz.Rect(bounds.x0 - 3.0, split - 0.6, bounds.x1 + 3.0, split + delta + 0.6) & fitz.Rect(0, 0, w, new_h)
    try:
        composed = _build_composed(doc, pno, regions, overlay_doc=ov_doc, overlay_bbox_fitz=ov_bbox, new_height=new_h)
        _commit(doc, pno, composed, moves, delta)
    finally:
        if ov_doc is not None:
            ov_doc.close()


def insert_column(doc, pno, table, column_index, *, before=False):
    """Agrega una columna vacía redistribuyendo el ancho de la tabla y sus celdas."""
    page = doc[pno]
    _check_page(page)
    bbox = fitz.Rect(table["bbox"])
    xs = table["column_xs"]
    width = xs[column_index + 1] - xs[column_index]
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
    cells = {tuple(c) for r in table["rows"] for c in r["cells"] if c}
    # Incluir el grosor exterior para no dejar restos de la grilla anterior.
    outer = fitz.Rect(bbox.x0 - 2, bbox.y0 - 2, bbox.x1 + 2, bbox.y1 + 2) & page.rect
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
        merged = cell.width > width + 2
        covers = cell.x0 + EPS < split < cell.x1 - EPS
        covers |= merged and ((before and abs(cell.x0 - split) < EPS) or (not before and abs(cell.x1 - split) < EPS))
        left = bbox.x0 + (cell.x0 - bbox.x0) * factor
        right = bbox.x0 + (cell.x1 - bbox.x0) * factor
        if cell.x0 >= split - EPS and not (covers and before):
            left += extra
        if cell.x1 > split + EPS or covers:
            right += extra
        mapped.append((cell.x0, cell.y0, cell.x1, cell.y1, left, right))
        at_boundary = abs((cell.x0 if before else cell.x1) - split) < EPS
        if at_boundary and not covers:
            ov_cells.append(cell)

    for x0, y0, x1, y1, left, right in _merge_cell_regions(mapped):
        # Cada región contigua se copia completa: el texto de un encabezado combinado no se corta.
        clip = fitz.Rect(x0 - .6, y0 - .6, x1 + .6, y1 + .6) & outer
        padding = .6 * (right - left) / (x1 - x0)
        target = fitz.Rect(left - padding, y0 - .6, right + padding, y1 + .6)
        regions.append((clip, target))

    ov_doc = None
    ov_bbox = None
    if ov_cells:
        ov_doc = fitz.open()
        ov_page = ov_doc.new_page(width=w, height=h)
        nx0 = bbox.x0 + (split - bbox.x0) * factor
        nx1 = nx0 + extra
        ov_bbox = fitz.Rect(nx0 - 0.6, min(c.y0 for c in ov_cells) - 0.6, nx1 + 0.6, max(c.y1 for c in ov_cells) + 0.6) & page.rect
        drawn_h: set[float] = set()
        drawn_v: set[tuple[float, float]] = set()
        for cell in ov_cells:
            new = fitz.Rect(nx0, cell.y0, nx1, cell.y1)
            fill = _fill_at(paths, fitz.Point((cell.x0 + cell.x1) / 2, (cell.y0 + cell.y1) / 2))
            ov_page.draw_rect(new, color=None, fill=fill)
            # Copiar estilos de los bordes de la celda contigua sin duplicar segmentos superpuestos.
            top_cands = []
            bot_cands = []
            vert_cands = []
            for a, b, style in segs:
                if abs(a.y - b.y) < EPS and min(a.x, b.x) < cell.x1 and max(a.x, b.x) > cell.x0:
                    if abs(a.y - cell.y0) < 1.2:
                        top_cands.append((abs(a.y - cell.y0), a.y, style))
                    if abs(a.y - cell.y1) < 1.2:
                        bot_cands.append((abs(a.y - cell.y1), a.y, style))
                elif abs(a.x - b.x) < EPS and abs(a.x - split) < 1.2 and min(a.y, b.y) <= cell.y0 + 2 and max(a.y, b.y) >= cell.y1 - 2:
                    vert_cands.append((abs(a.x - split), style))
            for cands in (top_cands, bot_cands):
                if cands:
                    _, ay, style = min(cands, key=lambda v: v[0])
                    hkey = round(ay, 1)
                    if hkey not in drawn_h:
                        drawn_h.add(hkey)
                        _line(ov_page, fitz.Point(new.x0, ay), fitz.Point(new.x1, ay), style)
            if vert_cands:
                _, style = min(vert_cands, key=lambda v: v[0])
                vkey = (round(cell.y0, 1), round(cell.y1, 1))
                if vkey not in drawn_v:
                    drawn_v.add(vkey)
                    _line(ov_page, fitz.Point(new.x0, cell.y0), fitz.Point(new.x0, cell.y1), style)
                    _line(ov_page, fitz.Point(new.x1, cell.y0), fitz.Point(new.x1, cell.y1), style)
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
    outer = fitz.Rect(bbox.x0 - 2, bbox.y0 - 2, bbox.x1 + 2, bbox.y1 + 2) & page.rect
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
        if cell.x0 >= left - EPS and cell.x1 <= right + EPS:
            continue
        x0, x1 = mapped(cell.x0), mapped(cell.x1)
        if x1 - x0 < EPS:
            continue
        kept.append((cell.x0, cell.y0, cell.x1, cell.y1, x0, x1))
    for cx0, cy0, cx1, cy1, tx0, tx1 in _merge_cell_regions(kept):
        clip = fitz.Rect(cx0 - .6, cy0 - .6, cx1 + .6, cy1 + .6) & outer
        padding = .6 * (tx1 - tx0) / (cx1 - cx0)
        regions.append((clip, (tx0 - padding, cy0 - .6, tx1 + padding, cy1 + .6)))
    composed = _build_composed(doc, pno, regions)
    _commit(doc, pno, composed)
