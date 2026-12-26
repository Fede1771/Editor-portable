"""Visor de PDF: widget de desplazamiento con renderizado bajo demanda y herramientas de interacción."""
from __future__ import annotations

from collections import OrderedDict
import math

import pymupdf as fitz
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QImage, QPainter, QPalette, QPen, QPixmap, QKeySequence
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QMenu, QToolTip

from .selection_popup import TextSelectionPopup
from .table_toolbar import TableToolbar

MARGIN = 16
GAP = 12
MIN_ZOOM = 0.1
MAX_ZOOM = 8.0
CACHE_SIZE = 40
MAX_CACHE_BYTES = 128 * 1024 * 1024  # 128 MB de presupuesto máximo de pixmaps (H36)
MAX_RENDER_PIXELS = 24_000_000       # límite de píxeles por página renderizada (~6000x4000) (H36)
MAX_THUMB_PIXELS = 65_536            # presupuesto máximo de píxeles para miniaturas (V08)


def bounded_render_matrix(
    page: fitz.Page,
    scale_x: float = 1.0,
    scale_y: float | None = None,
    *,
    rotation: int = 0,
    max_pixels: int = MAX_RENDER_PIXELS,
    max_width: float | None = None,
    max_height: float | None = None,
    clip: fitz.Rect | None = None,
) -> fitz.Matrix:
    """Calcula una matriz de renderizado acotada en ancho, alto y presupuesto total de píxeles (V08)."""
    rect = page.rect if clip is None else (fitz.Rect(clip) & page.rect)
    w = abs(float(rect.width))
    h = abs(float(rect.height))
    if w <= 0.0 or h <= 0.0 or not all(math.isfinite(v) for v in rect):
        raise ValueError("Dimensiones de página inválidas para renderizado.")
    if max_pixels < 1:
        raise ValueError("El presupuesto de renderizado debe ser positivo.")
    eff_w, eff_h = (h, w) if (rotation % 360) in (90, 270) else (w, h)
    if max_width is not None and max_height is not None:
        fit_scale = min(max_width / eff_w, max_height / eff_h)
        sx = sy = fit_scale
    else:
        sx = float(scale_x)
        sy = float(scale_x if scale_y is None else scale_y)
    if not all(math.isfinite(v) and v > 0 for v in (sx, sy)):
        raise ValueError("La escala de renderizado debe ser positiva y finita.")

    est_w = max(1.0, math.ceil(eff_w * sx))
    est_h = max(1.0, math.ceil(eff_h * sy))
    if est_w * est_h > max_pixels:
        factor = math.sqrt(max_pixels / (est_w * est_h)) * 0.99
        sx *= factor
        sy *= factor

    # Acotar también cada eje individual cuando el otro eje queda en 1 px (páginas extremas p. ej. 10 x 100.000)
    if math.ceil(eff_w * sx) * max(1, math.ceil(eff_h * sy)) > max_pixels:
        if math.ceil(eff_w * sx) <= 1:
            sy = min(sy, (max_pixels - 1) / eff_h)
        elif math.ceil(eff_h * sy) <= 1:
            sx = min(sx, (max_pixels - 1) / eff_w)
        else:
            factor2 = math.sqrt(max_pixels / (math.ceil(eff_w * sx) * math.ceil(eff_h * sy))) * 0.98
            sx *= factor2
            sy *= factor2

    # MuPDF redondea los extremos absolutos, no sólo ancho y alto. En un
    # recorte angosto, ese píxel adicional puede duplicar el presupuesto.
    for _ in range(16):
        matrix = fitz.Matrix(sx, sy).prerotate(rotation)
        pixels = (rect * matrix).irect
        count = pixels.width * pixels.height
        if count <= max_pixels:
            return matrix
        factor = math.sqrt(max_pixels / count) * 0.98
        if min(pixels.width, pixels.height) <= 4:
            factor = min(factor, max_pixels / count * 0.98)
        sx *= factor
        sy *= factor
    raise ValueError("No se pudo acotar el rasterizado al presupuesto permitido.")


def render_bounded_pixmap(
    page: fitz.Page,
    *,
    scale: float | None = None,
    dpi: int | None = None,
    rotation: int = 0,
    max_pixels: int = MAX_RENDER_PIXELS,
    max_width: float | None = None,
    max_height: float | None = None,
    alpha: bool = False,
    clip: fitz.Rect | None = None,
) -> fitz.Pixmap:
    """Renderiza un Pixmap garantizando que nunca supere el presupuesto de píxeles (V08)."""
    base_scale = (dpi / 72.0) if dpi is not None else (scale if scale is not None else 1.0)
    mat = bounded_render_matrix(
        page,
        base_scale,
        rotation=rotation,
        max_pixels=max_pixels,
        max_width=max_width,
        max_height=max_height,
        clip=clip,
    )
    pix = page.get_pixmap(matrix=mat, alpha=alpha, clip=clip)
    # matrix= no transmite DPI al Pixmap. El OCR y los formatos de imagen
    # necesitan la resolución efectiva, también cuando actuó el presupuesto.
    pix.set_dpi(max(1, round(72 * math.hypot(mat.a, mat.b))),
                max(1, round(72 * math.hypot(mat.c, mat.d))))
    return pix

MODE_CONTINUOUS = "continuous"
MODE_SINGLE = "single"
MODE_TWO = "two"

FIT_NONE = "none"
FIT_WIDTH = "width"
FIT_PAGE = "page"

TOOL_PAN = "pan"
TOOL_SELECT = "select"
TOOL_TEXT = "text"
TOOL_REDACT = "redact"
TOOL_IMAGE = "image"
TOOL_LINK = "link"
TOOL_PEN = "pen"
TOOL_NOTE = "note"
TOOL_HIGHLIGHT = "highlight"
TOOL_UNDERLINE = "underline"
TOOL_STRIKEOUT = "strikeout"
TOOL_TABLE = "table"


class PdfView(QAbstractScrollArea):
    """Muestra un documento PyMuPDF con zoom, rotación, herramientas de selección y edición."""

    pageChanged = Signal(int)
    zoomChanged = Signal(float)
    modeChanged = Signal(str)
    toolChanged = Signal(str)

    textRequested = Signal(int, object)      # (page_idx, fitz.Rect)
    editBlockRequested = Signal(int, object) # (page_idx, fitz.Rect)
    redactRequested = Signal(int, object)    # (page_idx, fitz.Rect)
    imageRequested = Signal(int, object)     # (page_idx, fitz.Rect)
    linkRequested = Signal(int, object)      # (page_idx, fitz.Rect)
    penStrokeFinished = Signal(int, object)  # (page_idx, list[tuple[float, float]])
    noteRequested = Signal(int, object)      # (page_idx, fitz.Point)
    highlightRequested = Signal(int, object) # (page_idx, fitz.Rect)
    underlineRequested = Signal(int, object) # (page_idx, fitz.Rect)
    strikeoutRequested = Signal(int, object) # (page_idx, fitz.Rect)
    tableRowExpandRequested = Signal(int, float, float, object, object)  # (page_idx, y_split, delta_y, table_bbox, column_xs)
    tableEditRequested = Signal(object)
    tableContextShown = Signal()
    textSelected = Signal(str)               # Texto seleccionado copiado
    searchRequested = Signal(str)            # Solicitar búsqueda de texto
    linkActivated = Signal(str, str)         # (uri, visible_text) enlace externo clickeado

    def __init__(self, doc: fitz.Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.page_count = doc.page_count
        self._sizes = [(p.rect.width, p.rect.height) for p in doc]

        self._zoom = 1.0
        self._fit = FIT_PAGE
        self._mode = MODE_CONTINUOUS
        self._rotation = 0
        self._current = 0
        self._tool = TOOL_SELECT

        self._rows: list[list[int]] = []
        self._row_rects: list[QRectF] = []      # rectángulo de cada fila (coords de contenido)
        self._page_rects: dict[int, QRectF] = {}
        self._content_h = 0.0
        self._content_w = 0.0

        self._cache: OrderedDict[tuple, QPixmap] = OrderedDict()
        self._cache_bytes: int = 0

        self._hits: list[tuple[int, fitz.Rect]] = []
        self._hit_index = -1

        self._panning = False
        self._pan_start = QPointF()
        self._pan_last = QPointF()

        self._dragging = False
        self._drag_start = QPointF()
        self._drag_current = QPointF()
        self._selected_text = ""
        self._selection_page: int = -1
        self._selection_line_rects: list[fitz.Rect] = []
        self._hover_block: tuple[int, fitz.Rect] | None = None
        self._pen_stroke: list[tuple[float, float]] = []
        self._pen_page: int = -1
        self._annots_cache: dict[int, list] = {}
        self._blocks_cache: dict[int, list] = {}
        self._words_cache: dict[int, list] = {}
        self._links_cache: dict[int, list[dict]] = {}
        self._last_selection_target: tuple[int, fitz.Rect] | None = None
        self._tables_cache: dict[int, list[dict]] = {}
        self._hover_table_info = None  # (pno, table_data, row_data, y_split, is_on_splitter)
        self._table_drag_active = False
        self._table_drag_page = -1
        self._table_drag_table = None
        self._table_drag_y_split = 0.0
        self._table_drag_start_y = 0.0
        self._table_drag_current_y = 0.0
        self._table_selection = None
        self._table_preview_height = None

        self._last_click_time = 0.0
        self._last_click_pos = QPointF()
        self._click_count = 0

        self.setFocusPolicy(Qt.StrongFocus)
        self.viewport().setFocusPolicy(Qt.StrongFocus)

        self.popup = TextSelectionPopup(self.viewport())
        self.popup.copyRequested.connect(self._copy_selection)
        self.popup.highlightRequested.connect(self._highlight_selection)
        self.popup.strikeoutRequested.connect(self._strikeout_selection)
        self.popup.editRequested.connect(self._on_edit_selection_requested)
        self.popup.underlineRequested.connect(self._underline_selection)
        self.table_toolbar = TableToolbar(self.viewport())
        self.table_toolbar.actionRequested.connect(self._table_action)
        self.table_toolbar.heightPreviewChanged.connect(self._preview_table_height)
        self.table_toolbar.closed.connect(self.close_table_toolbar)

        self._prefetch_timer = QTimer(self)
        self._prefetch_timer.setSingleShot(True)
        self._prefetch_timer.setInterval(120)
        self._prefetch_timer.timeout.connect(self._prefetch_adjacent_pages)

        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.viewport().setBackgroundRole(self.backgroundRole())
        self.viewport().setObjectName("PdfViewport")
        self.viewport().setStyleSheet("QWidget#PdfViewport { background-color: #525659; }")
        self._update_cursor()
        self.horizontalScrollBar().valueChanged.connect(self._on_scroll)
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)

        self._relayout(keep_position=False)

    # ------------------------------------------------------------------ estado
    @property
    def zoom(self) -> float:
        return self._zoom

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def fit(self) -> str:
        return self._fit

    @property
    def rotation(self) -> int:
        return self._rotation

    @property
    def current_page(self) -> int:
        return self._current

    @property
    def tool(self) -> str:
        return self._tool

    def set_tool(self, tool: str):
        if tool != self._tool:
            self._tool = tool
            self._dragging = False
            self._hover_block = None
            self._hover_table_info = None
            self._table_drag_active = False
            self.close_table_toolbar()
            self._selection_line_rects.clear()
            self._selection_page = -1
            self._selected_text = ""
            self.popup.hide()
            self._update_cursor()
            self.toolChanged.emit(tool)
            self.viewport().update()

    def _copy_selection(self):
        if self._selected_text:
            from ..Seguridad.privacy import copy_to_clipboard
            copy_to_clipboard(self._selected_text)
            self.textSelected.emit(self._selected_text)
        self.popup.hide()

    def _highlight_selection(self):
        if self._selection_line_rects and self._selection_page >= 0:
            self.highlightRequested.emit(self._selection_page, list(self._selection_line_rects))
        elif self._last_selection_target:
            pno, rect = self._last_selection_target
            self.highlightRequested.emit(pno, [rect])
        self.popup.hide()

    def _underline_selection(self):
        if self._selection_line_rects and self._selection_page >= 0:
            self.underlineRequested.emit(self._selection_page, list(self._selection_line_rects))
        elif self._last_selection_target:
            pno, rect = self._last_selection_target
            self.underlineRequested.emit(pno, [rect])
        self.popup.hide()

    def _strikeout_selection(self):
        if self._selection_line_rects and self._selection_page >= 0:
            self.strikeoutRequested.emit(self._selection_page, list(self._selection_line_rects))
        elif self._last_selection_target:
            pno, rect = self._last_selection_target
            self.strikeoutRequested.emit(pno, [rect])
        self.popup.hide()

    def _update_cursor(self):
        if self._tool == TOOL_PAN:
            self.viewport().setCursor(QCursor(Qt.OpenHandCursor))
        elif self._tool in (TOOL_SELECT, TOOL_HIGHLIGHT, TOOL_UNDERLINE, TOOL_STRIKEOUT):
            self.viewport().setCursor(QCursor(Qt.IBeamCursor))
        elif self._tool == TOOL_NOTE:
            self.viewport().setCursor(QCursor(Qt.PointingHandCursor))
        elif self._tool == TOOL_TABLE:
            self.viewport().setCursor(QCursor(Qt.SizeVerCursor))
        else:
            self.viewport().setCursor(QCursor(Qt.CrossCursor))

    # ------------------------------------------------------------- API pública
    def close_table_toolbar(self):
        self.table_toolbar.hide()
        self._table_selection = None
        self._table_preview_height = None
        self.viewport().update()

    def _table_at(self, pno, pt):
        if pno not in self._tables_cache:
            from ..Documentos.operations import detect_tables_on_page
            self._tables_cache[pno] = detect_tables_on_page(self.doc[pno])
        for table in self._tables_cache[pno]:
            bounds = fitz.Rect(table["bbox"])
            if not fitz.Rect(bounds.x0 - 7, bounds.y0 - 7, bounds.x1 + 7, bounds.y1 + 7).contains(pt):
                continue
            for row in table["rows"]:
                if abs(pt.y - row["y_split"]) <= 4 / self.zoom:
                    return pno, table, row, row["y_split"], True
            for row in table["rows"]:
                if fitz.Rect(row["bbox"]).contains(pt):
                    return pno, table, row, row["y_split"], False
        return None

    def select_table_cell(self, pno, table_index, row_index, column_index=0, tables=None):
        if self._tool not in (TOOL_TABLE, TOOL_SELECT) or self._rotation or self.doc[pno].rotation:
            self.close_table_toolbar()
            return
        from ..Documentos.operations import detect_tables_on_page
        if tables is not None:
            self._tables_cache[pno] = tables
        elif pno not in self._tables_cache:
            self._tables_cache[pno] = detect_tables_on_page(self.doc[pno])
        tables = self._tables_cache[pno]
        if not 0 <= table_index < len(tables):
            self.close_table_toolbar()
            return
        table = tables[table_index]
        row = table["rows"][max(0, min(row_index, len(table["rows"]) - 1))]
        column_index = max(0, min(column_index, len(table["column_xs"]) - 2))
        self._table_selection = pno, table, row, column_index
        self._table_preview_height = None
        self.table_toolbar.set_selection(table, row, column_index)
        self.table_toolbar.show()
        self._position_table_toolbar()
        self.tableContextShown.emit()
        self.viewport().update()

    def _position_table_toolbar(self):
        if not self._table_selection or not self.table_toolbar.isVisible():
            return
        pno, table, row, col = self._table_selection
        if pno not in self._page_rects:
            self.table_toolbar.hide()
            return
        page_rect = self._page_rects[pno].translated(-self.horizontalScrollBar().value(), -self.verticalScrollBar().value())
        rect = self._map_rect(pno, fitz.Rect(table["bbox"])).translated(page_rect.topLeft())
        if not rect.intersects(QRectF(self.viewport().rect())):
            self.close_table_toolbar()
            return
        self.table_toolbar.fit_to_width(self.viewport().width() - 16)
        width = self.table_toolbar.width()
        x = max(6, min(int(rect.center().x() - width / 2), self.viewport().width() - width - 6))
        y = int(rect.top() - self.table_toolbar.height() - 8)
        if y < 6:
            y = 6
        self.table_toolbar.move(x, y)
        self.table_toolbar.raise_()

    def _preview_table_height(self, height):
        self._table_preview_height = height
        if self._table_selection:
            row = self._table_selection[2]
            self.table_toolbar.apply_button.setEnabled(abs(height - (row["bbox"][3] - row["bbox"][1])) > .2)
        self.viewport().update()

    def _table_action(self, action):
        if action == "undo":
            self.tableEditRequested.emit({"action": action})
        elif self._table_selection:
            pno, table, row, column = self._table_selection
            self.tableEditRequested.emit({"action": action, "page": pno, "table": table,
                                          "row": row["row_index"], "column": column,
                                          "height": self.table_toolbar.height_spin.value() * 72 / 25.4})

    def set_zoom(self, zoom: float, fit: str = FIT_NONE):
        self._fit = fit
        self._apply_zoom(zoom)

    def zoom_in(self):
        self.set_zoom(self._zoom * 1.25)

    def zoom_out(self):
        self.set_zoom(self._zoom / 1.25)

    def fit_width(self):
        self._fit = FIT_WIDTH
        self._relayout()

    def fit_page(self):
        self._fit = FIT_PAGE
        self._relayout()

    def set_mode(self, mode: str):
        if mode == self._mode:
            return
        self._mode = mode
        self._relayout(keep_position=False)
        self.goto_page(self._current)
        self.modeChanged.emit(mode)

    def rotate_view(self, delta: int):
        self.close_table_toolbar()
        self._rotation = (self._rotation + delta) % 360
        self._relayout(keep_position=False)
        self.goto_page(self._current)

    def goto_page(self, index: int):
        index = max(0, min(self.page_count - 1, index))
        if self._mode == MODE_SINGLE:
            if index != self._current:
                self._current = index
                self._relayout(keep_position=False)
            self.verticalScrollBar().setValue(0)
        else:
            rect = self._page_rects.get(index)
            if rect is not None:
                self.verticalScrollBar().setValue(int(rect.top() - MARGIN))
        self._update_current()
        self.viewport().update()

    def scroll_to_page_rect(self, pno: int, rect: fitz.Rect):
        """Desplaza la vista hasta el área específica de una anotación o elemento."""
        self.goto_page(pno)
        prect = self._page_rects.get(pno)
        if prect is not None and rect is not None:
            mrect = self._map_rect(pno, rect)
            target_y = int(prect.top() + mrect.top() - 50)
            self.verticalScrollBar().setValue(max(0, target_y))

    def next_page(self):
        step = 2 if self._mode == MODE_TWO else 1
        self.goto_page(self._current + step)

    def prev_page(self):
        step = 2 if self._mode == MODE_TWO else 1
        self.goto_page(self._current - step)

    def is_page_visible(self, index: int) -> bool:
        rect = self._page_rects.get(index)
        visible = QRectF(self.horizontalScrollBar().value(), self.verticalScrollBar().value(),
                         self.viewport().width(), self.viewport().height())
        return rect is not None and rect.intersects(visible)

    def reload(self, doc: fitz.Document | None = None):
        """Vuelve a leer el documento (tras modificarlo) invalidando búsquedas y selecciones obsoletas (H23)."""
        selection = self._table_selection
        old_sizes = self._sizes
        old_x = self.horizontalScrollBar().value()
        old_y = self.verticalScrollBar().value()
        if doc is not None:
            self.doc = doc
        self.page_count = self.doc.page_count
        self._sizes = [(p.rect.width, p.rect.height) for p in self.doc]
        self._cache.clear()
        self._cache_bytes = 0
        self._annots_cache.clear()
        self._blocks_cache.clear()
        self._tables_cache.clear()
        self._hover_table_info = None
        self._table_drag_active = False
        self._words_cache.clear()
        self._links_cache.clear()
        self._hits.clear()
        self._hit_index = -1
        self._selected_text = ""
        self._last_selection_target = None
        self._hover_block = None
        self._selection_line_rects.clear()
        self._selection_page = -1
        self.popup.hide()
        self._current = min(self._current, max(0, self.page_count - 1))
        self._relayout()
        if selection and selection[0] < self.page_count:
            pno, table, row, column = selection
            self.select_table_cell(pno, table["index"], row["row_index"], column)
        else:
            self.close_table_toolbar()
        if self._sizes == old_sizes:
            self.horizontalScrollBar().setValue(old_x)
            self.verticalScrollBar().setValue(old_y)

    # ------------------------------------------------------------- búsqueda
    def search(self, text: str) -> int:
        self._hits = []
        self._hit_index = -1
        text = text.strip()
        if text:
            for i in range(self.page_count):
                for rect in self.doc[i].search_for(text):
                    self._hits.append((i, rect))
        if self._hits:
            self._hit_index = 0
            self._show_hit()
        self.viewport().update()
        return len(self._hits)

    def clear_search(self):
        self._hits = []
        self._hit_index = -1
        self.viewport().update()

    def current_hit(self) -> tuple[int, int]:
        if not self._hits or self._hit_index < 0:
            return 0, 0
        return self._hit_index + 1, len(self._hits)

    def next_hit(self) -> tuple[int, int]:
        if self._hits:
            self._hit_index = (self._hit_index + 1) % len(self._hits)
            self._show_hit()
        return self._hit_index + 1, len(self._hits)

    def prev_hit(self) -> tuple[int, int]:
        if self._hits:
            self._hit_index = (self._hit_index - 1) % len(self._hits)
            self._show_hit()
        return self._hit_index + 1, len(self._hits)

    def _show_hit(self):
        page, rect = self._hits[self._hit_index]
        if self._mode == MODE_SINGLE and page != self._current:
            self._current = page
            self._relayout(keep_position=False)
        prect = self._page_rects.get(page)
        if prect is not None:
            hr = self._map_rect(page, rect).translated(prect.topLeft())
            vbar = self.verticalScrollBar()
            hbar = self.horizontalScrollBar()
            vh = self.viewport().height()
            vw = self.viewport().width()
            if not (vbar.value() + 20 < hr.top() and hr.bottom() < vbar.value() + vh - 20):
                vbar.setValue(int(hr.center().y() - vh / 2))
            if not (hbar.value() < hr.left() and hr.right() < hbar.value() + vw):
                hbar.setValue(int(hr.center().x() - vw / 2))
        self._update_current()
        self.viewport().update()

    # -------------------------------------------------------------- geometría
    def _eff_size(self, i: int) -> tuple[float, float]:
        w, h = self._sizes[i]
        if self._rotation in (90, 270):
            w, h = h, w
        return w, h

    def _apply_zoom(self, zoom: float):
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        if abs(zoom - self._zoom) < 1e-6:
            return
        self._zoom = zoom
        self._relayout()

    def _build_rows(self) -> list[list[int]]:
        n = self.page_count
        if n == 0:
            return []
        if self._mode == MODE_SINGLE:
            return [[self._current]]
        if self._mode == MODE_TWO:
            return [[i, i + 1] if i + 1 < n else [i] for i in range(0, n, 2)]
        return [[i] for i in range(n)]

    def _compute_fit_zoom(self) -> float:
        vw = max(50, self.viewport().width())
        vh = max(50, self.viewport().height())
        rows = self._build_rows()
        if not rows:
            return self._zoom
        max_row_w = max(sum(self._eff_size(i)[0] for i in row) for row in rows)
        max_row_gap = max((len(row) - 1) * GAP for row in rows)
        zw = (vw - 2 * MARGIN - max_row_gap) / max_row_w
        if self._fit == FIT_WIDTH:
            z = zw
        else:
            max_row_h = max(max(self._eff_size(i)[1] for i in row) for row in rows)
            zh = (vh - 2 * MARGIN) / max_row_h
            z = min(zw, zh)
        return max(MIN_ZOOM, min(MAX_ZOOM, z))

    def _relayout(self, keep_position: bool = True):
        vbar = self.verticalScrollBar()
        ratio = vbar.value() / self._content_h if (keep_position and self._content_h > 0) else 0.0
        old_zoom = self._zoom

        if self._fit != FIT_NONE:
            self._zoom = self._compute_fit_zoom()

        self._rows = self._build_rows()
        self._row_rects = []
        self._page_rects = {}

        vw = self.viewport().width()
        row_sizes = []
        for row in self._rows:
            w = sum(self._eff_size(i)[0] for i in row) * self._zoom + (len(row) - 1) * GAP
            h = max(self._eff_size(i)[1] for i in row) * self._zoom
            row_sizes.append((w, h))

        self._content_w = (max((w for w, _ in row_sizes), default=0) + 2 * MARGIN)
        total_w = max(self._content_w, vw)

        y = float(MARGIN)
        for row, (rw, rh) in zip(self._rows, row_sizes):
            x = (total_w - rw) / 2
            self._row_rects.append(QRectF(x, y, rw, rh))
            for i in row:
                w, h = self._eff_size(i)
                w *= self._zoom
                h *= self._zoom
                self._page_rects[i] = QRectF(x, y + (rh - h) / 2, w, h)
                x += w + GAP
            y += rh + GAP
        self._content_h = y - GAP + MARGIN if self._rows else 0.0

        hbar = self.horizontalScrollBar()
        vp = self.viewport().size()
        hbar.setRange(0, max(0, int(self._content_w - vp.width())))
        hbar.setPageStep(vp.width())
        vbar.setRange(0, max(0, int(self._content_h - vp.height())))
        vbar.setPageStep(vp.height())
        vbar.setSingleStep(40)
        hbar.setSingleStep(40)

        if keep_position and self._mode != MODE_SINGLE:
            vbar.setValue(int(ratio * self._content_h))

        self._update_current()
        self.viewport().update()
        if abs(old_zoom - self._zoom) > 1e-6:
            self.zoomChanged.emit(self._zoom)

    # --------------------------------------------------------- página actual
    def _update_current(self):
        if not self._rows:
            return
        if self._mode == MODE_SINGLE:
            new = self._current
        else:
            probe = self.verticalScrollBar().value() + self.viewport().height() / 3
            new = self._rows[-1][0]
            for row, rect in zip(self._rows, self._row_rects):
                if probe <= rect.bottom() + GAP / 2:
                    new = row[0]
                    break
        if new != self._current:
            self._current = new
        self.pageChanged.emit(self._current)

    def _on_scroll(self):
        self.popup.hide()
        self._position_table_toolbar()
        self._update_current()
        self.viewport().update()
        if hasattr(self, "_prefetch_timer"):
            self._prefetch_timer.start(120)

    def _doc_is_open(self) -> bool:
        return bool(self.doc) and not getattr(self.doc, "is_closed", False)

    def detach_document(self) -> None:
        if hasattr(self, "_prefetch_timer"):
            self._prefetch_timer.stop()
        self.page_count = 0
        self._rows = []
        self._row_rects = []
        self._page_rects = {}
        self._hits.clear()
        self._selection_line_rects.clear()
        self._selection_page = -1
        self._selected_text = ""
        self._cache.clear()
        self._cache_bytes = 0

    def _prefetch_adjacent_pages(self):
        """Pre-renderiza en segundo plano las páginas adyacentes para scroll fluido e instantáneo."""
        if not self._doc_is_open() or self.page_count <= 1:
            return
        p = self._current
        if self._zoom >= 2.5:
            return
        candidates = []
        if p + 1 < self.page_count:
            candidates.append(p + 1)
        if p - 1 >= 0:
            candidates.append(p - 1)
        for cand in candidates:
            try:
                self._pixmap(cand)
            except Exception:
                pass

    # ------------------------------------------------------------ renderizado
    @staticmethod
    def _pixmap_byte_cost(pix: QPixmap) -> int:
        return max(0, pix.width() * pix.height() * 4)

    def _pixmap(self, i: int) -> QPixmap:
        dpr = self.devicePixelRatioF()
        key = (i, round(self._zoom, 4), self._rotation, dpr)
        pix = self._cache.get(key)
        if pix is not None:
            self._cache.move_to_end(key)
            return pix
        scale = self._zoom * dpr
        matrix = bounded_render_matrix(
            self.doc[i],
            scale,
            rotation=self._rotation,
            max_pixels=MAX_RENDER_PIXELS,
        )
        pm = self.doc[i].get_pixmap(matrix=matrix, alpha=False)
        img = QImage(pm.samples, pm.width, pm.height, pm.stride, QImage.Format_RGB888).copy()
        pix = QPixmap.fromImage(img)
        pix.setDevicePixelRatio(dpr)
        cost = self._pixmap_byte_cost(pix)
        self._cache[key] = pix
        self._cache_bytes += cost
        while len(self._cache) > 1 and (len(self._cache) > CACHE_SIZE or self._cache_bytes > MAX_CACHE_BYTES):
            _, evicted = self._cache.popitem(last=False)
            self._cache_bytes = max(0, self._cache_bytes - self._pixmap_byte_cost(evicted))
        return pix

    def _page_transform(self, i: int) -> tuple[fitz.Matrix, fitz.Rect]:
        """Retorna la matriz compuesta (rotación propia del PDF * vista) y el page_box en la vista (H16)."""
        page = self.doc[i]
        view_m = fitz.Matrix(self._zoom, self._zoom).prerotate(self._rotation)
        total_m = page.rotation_matrix * view_m
        page_box = page.rect * view_m
        return total_m, page_box

    def _map_rect(self, i: int, rect: fitz.Rect) -> QRectF:
        """Convierte un rectángulo en coords de página al espacio de la página mostrada (H16)."""
        total_m, page_box = self._page_transform(i)
        r = (rect * total_m).normalize()
        return QRectF(r.x0 - page_box.x0, r.y0 - page_box.y0, r.width, r.height)

    def _map_point(self, i: int, pt: fitz.Point) -> QPointF:
        """Convierte un punto en coords de página al espacio de la página mostrada (H16)."""
        total_m, page_box = self._page_transform(i)
        p = pt * total_m
        return QPointF(p.x - page_box.x0, p.y - page_box.y0)

    def _viewport_point_on_page(self, pno: int, pt: QPointF, clamp: bool = True) -> fitz.Point | None:
        """Proyecta un punto del viewport en el espacio local de la página `pno`, acotándolo a sus bordes si `clamp=True` (H16, H17)."""
        prect = self._page_rects.get(pno)
        if prect is None:
            return None
        dx = self.horizontalScrollBar().value()
        dy = self.verticalScrollBar().value()
        cpt = pt + QPointF(dx, dy)
        cx = cpt.x()
        cy = cpt.y()
        if clamp:
            cx = max(prect.left(), min(prect.right(), cx))
            cy = max(prect.top(), min(prect.bottom(), cy))
        rel_x = cx - prect.x()
        rel_y = cy - prect.y()
        total_m, page_box = self._page_transform(pno)
        inv_m = ~total_m
        return fitz.Point(rel_x + page_box.x0, rel_y + page_box.y0) * inv_m

    def viewport_to_page_point(self, pt: QPointF) -> tuple[int | None, fitz.Point | None]:
        """Convierte un punto del viewport a coords absolutas de la página PDF."""
        dx = self.horizontalScrollBar().value()
        dy = self.verticalScrollBar().value()
        cpt = pt + QPointF(dx, dy)
        for pno, prect in self._page_rects.items():
            if prect.contains(cpt):
                pdf_pt = self._viewport_point_on_page(pno, pt, clamp=False)
                return pno, pdf_pt
        return None, None

    def viewport_to_page_rect(self, p1: QPointF, p2: QPointF) -> tuple[int | None, fitz.Rect | None]:
        """Convierte una región de arrastre del viewport a un fitz.Rect acotado a la página de origen (H17)."""
        pno1, pt1 = self.viewport_to_page_point(p1)
        if pno1 is not None:
            pno = pno1
            pt2 = self._viewport_point_on_page(pno, p2, clamp=True)
        else:
            pno2, pt2 = self.viewport_to_page_point(p2)
            if pno2 is None:
                return None, None
            pno = pno2
            pt1 = self._viewport_point_on_page(pno, p1, clamp=True)
        if pt1 is None or pt2 is None:
            return None, None
        rect = fitz.Rect(min(pt1.x, pt2.x), min(pt1.y, pt2.y), max(pt1.x, pt2.x), max(pt1.y, pt2.y))
        return pno, rect

    @staticmethod
    def _page_cache_put(cache: dict, key: int, value, max_entries: int = 48) -> None:
        if key in cache:
            cache.pop(key)
        cache[key] = value
        while len(cache) > max_entries:
            oldest = next(iter(cache))
            cache.pop(oldest, None)

    def _get_words(self, pno: int) -> list:
        if pno not in self._words_cache:
            try:
                raw_words = self.doc[pno].get_text("words")
                self._page_cache_put(self._words_cache, pno, sorted(raw_words, key=lambda w: (w[5], w[6], w[7])))
            except Exception:
                self._page_cache_put(self._words_cache, pno, [])
        return self._words_cache.get(pno, [])

    def _get_text_lines_in_rect(self, pno: int, rect: fitz.Rect) -> list[fitz.Rect]:
        """Obtiene los rectángulos individuales de las líneas de texto dentro del área."""
        words = self._get_words(pno)
        selected_words = []
        for w in words:
            w_rect = fitz.Rect(w[0], w[1], w[2], w[3])
            if rect.intersects(w_rect):
                cx = (w[0] + w[2]) * 0.5
                cy = (w[1] + w[3]) * 0.5
                if rect.contains(fitz.Point(cx, cy)) or (rect & w_rect).get_area() >= 0.25 * w_rect.get_area():
                    selected_words.append(w)
        if not selected_words:
            return []
        lines_dict: dict[tuple[int, int], list] = {}
        for w in selected_words:
            lines_dict.setdefault((w[5], w[6]), []).append(w)
        sorted_lines = sorted(lines_dict.values(), key=lambda lw: (min(w[1] for w in lw), min(w[0] for w in lw)))
        res = []
        for lw in sorted_lines:
            res.append(fitz.Rect(min(w[0] for w in lw), min(w[1] for w in lw), max(w[2] for w in lw), max(w[3] for w in lw)))
        return res

    def _find_closest_word_index(self, words: list, pt: fitz.Point) -> int:
        best_idx = -1
        min_dist = float("inf")
        for i, w in enumerate(words):
            wr = fitz.Rect(w[0], w[1], w[2], w[3])
            if wr.contains(pt):
                return i
            cx = (w[0] + w[2]) * 0.5
            cy = (w[1] + w[3]) * 0.5
            d = (cx - pt.x) ** 2 + (cy - pt.y) ** 2
            if d < min_dist:
                min_dist = d
                best_idx = i
        return best_idx

    def _update_text_selection(self, start_pos: QPointF, current_pos: QPointF):
        """Calcula la selección de texto fluida continua en orden de lectura natural (H17)."""
        pno1, pt1 = self.viewport_to_page_point(start_pos)
        if pno1 is not None:
            pno = pno1
            pt2 = self._viewport_point_on_page(pno, current_pos, clamp=True)
        else:
            pno2, pt2 = self.viewport_to_page_point(current_pos)
            if pno2 is None:
                self._selection_line_rects = []
                self._selection_page = -1
                self._selected_text = ""
                return
            pno = pno2
            pt1 = self._viewport_point_on_page(pno, start_pos, clamp=True)

        if pt1 is None or pt2 is None:
            self._selection_line_rects = []
            self._selection_page = -1
            self._selected_text = ""
            return

        words = self._get_words(pno)

        if not words:
            sel_rect = fitz.Rect(min(pt1.x, pt2.x), min(pt1.y, pt2.y), max(pt1.x, pt2.x), max(pt1.y, pt2.y))
            if not sel_rect.is_empty:
                self._selection_page = pno
                self._selection_line_rects = [sel_rect]
                try:
                    self._selected_text = self.doc[pno].get_textbox(sel_rect).strip()
                except Exception:
                    self._selected_text = ""
            return

        i1 = self._find_closest_word_index(words, pt1)
        i2 = self._find_closest_word_index(words, pt2)

        if i1 < 0 or i2 < 0:
            return

        start_idx = min(i1, i2)
        end_idx = max(i1, i2)
        selected_words = words[start_idx : end_idx + 1]

        lines_dict: dict[tuple[int, int], list] = {}
        for w in selected_words:
            lines_dict.setdefault((w[5], w[6]), []).append(w)

        sorted_lines = sorted(lines_dict.values(), key=lambda lw: (min(w[1] for w in lw), min(w[0] for w in lw)))
        line_rects = []
        text_lines = []
        for lw in sorted_lines:
            lw.sort(key=lambda w: (w[0], w[7]))
            line_rects.append(fitz.Rect(min(w[0] for w in lw), min(w[1] for w in lw), max(w[2] for w in lw), max(w[3] for w in lw)))
            text_lines.append(" ".join(w[4] for w in lw))

        self._selection_page = pno
        self._selection_line_rects = line_rects
        self._selected_text = "\n".join(text_lines).strip()

    def paintEvent(self, event):
        if self.page_count == 0 or not self._doc_is_open():
            return
        painter = QPainter(self.viewport())
        dx = -self.horizontalScrollBar().value()
        dy = -self.verticalScrollBar().value()
        view_rect = QRectF(self.viewport().rect())

        hits_by_page: dict[int, list[tuple[int, fitz.Rect]]] = {}
        for idx, (p, r) in enumerate(self._hits):
            hits_by_page.setdefault(p, []).append((idx, r))

        for i, rect in self._page_rects.items():
            target = rect.translated(dx, dy)
            if not target.intersects(view_rect):
                continue
            painter.fillRect(target.translated(3, 3), QColor(0, 0, 0, 60))
            pixmap = self._pixmap(i)
            painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))
            painter.setPen(QPen(QColor(30, 30, 30), 1))
            painter.drawRect(target)
            for idx, r in hits_by_page.get(i, []):
                hr = self._map_rect(i, r).translated(target.topLeft())
                color = QColor(255, 140, 0, 130) if idx == self._hit_index else QColor(255, 235, 0, 110)
                painter.fillRect(hr, color)

            # Selección de texto natural nativa usando color de acento del sistema
            if self._selection_line_rects and self._selection_page == i:
                acc = self.palette().color(QPalette.Highlight)
                sel_color = QColor(acc.red(), acc.green(), acc.blue(), 80)
                for sr in self._selection_line_rects:
                    vr = self._map_rect(i, sr).translated(target.topLeft())
                    painter.fillRect(vr, sel_color)

        # Resaltado al pasar el cursor sobre un bloque de texto existente
        if self._hover_block is not None and not self._dragging and self._tool == TOOL_TEXT:
            hpno, hrect = self._hover_block
            if hpno in self._page_rects:
                target_page = self._page_rects[hpno].translated(dx, dy)
                hr = self._map_rect(hpno, hrect).translated(target_page.topLeft())
                acc = self.palette().color(QPalette.Highlight)
                painter.fillRect(hr, QColor(acc.red(), acc.green(), acc.blue(), 30))
                painter.setPen(QPen(QColor(acc.red(), acc.green(), acc.blue(), 200), 1, Qt.DashLine))
                painter.drawRect(hr)

        # Dibujar arrastre activo de herramientas
        if self._dragging:
            x0 = min(self._drag_start.x(), self._drag_current.x())
            y0 = min(self._drag_start.y(), self._drag_current.y())
            w = abs(self._drag_start.x() - self._drag_current.x())
            h = abs(self._drag_start.y() - self._drag_current.y())
            drag_rect = QRectF(x0, y0, w, h)

            if self._tool == TOOL_SELECT:
                # El resaltado se dibuja directamente sobre el texto con _selection_line_rects
                pass
            elif self._tool == TOOL_REDACT:
                painter.fillRect(drag_rect, QColor(220, 20, 60, 90))
                painter.setPen(QPen(QColor(220, 20, 60), 2, Qt.SolidLine))
                painter.drawRect(drag_rect)
            elif self._tool == TOOL_TEXT:
                painter.fillRect(drag_rect, QColor(30, 144, 255, 50))
                painter.setPen(QPen(QColor(30, 144, 255), 1, Qt.DashLine))
                painter.drawRect(drag_rect)
            elif self._tool == TOOL_IMAGE:
                painter.fillRect(drag_rect, QColor(46, 139, 87, 50))
                painter.setPen(QPen(QColor(46, 139, 87), 1, Qt.DashLine))
                painter.drawRect(drag_rect)
            elif self._tool == TOOL_LINK:
                painter.fillRect(drag_rect, QColor(147, 112, 219, 50))
                painter.setPen(QPen(QColor(147, 112, 219), 1, Qt.DashLine))
                painter.drawRect(drag_rect)
            elif self._tool == TOOL_HIGHLIGHT:
                painter.fillRect(drag_rect, QColor(255, 235, 59, 110))
                painter.setPen(QPen(QColor(251, 192, 45), 1, Qt.DashLine))
                painter.drawRect(drag_rect)
            elif self._tool == TOOL_UNDERLINE:
                painter.fillRect(drag_rect, QColor(33, 150, 243, 60))
                painter.setPen(QPen(QColor(33, 150, 243), 2, Qt.SolidLine))
                painter.drawLine(drag_rect.bottomLeft(), drag_rect.bottomRight())
            elif self._tool == TOOL_STRIKEOUT:
                painter.fillRect(drag_rect, QColor(244, 67, 54, 60))
                painter.setPen(QPen(QColor(244, 67, 54), 2, Qt.SolidLine))
                mid_y = drag_rect.center().y()
                painter.drawLine(QPointF(drag_rect.left(), mid_y), QPointF(drag_rect.right(), mid_y))

        # Dibujar trazo en vivo para herramienta de tinta/lápiz (TOOL_PEN)
        if self._tool == TOOL_PEN and len(self._pen_stroke) > 1 and self._pen_page in self._page_rects:
            target_page = self._page_rects[self._pen_page].translated(dx, dy)
            pen_pen = QPen(QColor(0, 40, 160), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen_pen)
            for i in range(len(self._pen_stroke) - 1):
                p1 = self._map_point(self._pen_page, fitz.Point(self._pen_stroke[i])) + target_page.topLeft()
                p2 = self._map_point(self._pen_page, fitz.Point(self._pen_stroke[i + 1])) + target_page.topLeft()
                painter.drawLine(p1, p2)

        if self._tool in (TOOL_TABLE, TOOL_SELECT) and self._table_selection:
            pno, table, row, col = self._table_selection
            if pno in self._page_rects:
                accent = self.palette().color(QPalette.Highlight)
                preview_accent = self.palette().color(QPalette.Link)
                target_page = self._page_rects[pno].translated(dx, dy)
                selection_rect = self._map_rect(pno, fitz.Rect(row["bbox"])).translated(target_page.topLeft())
                painter.fillRect(selection_rect, QColor(accent.red(), accent.green(), accent.blue(), 25))
                painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 180), 1))
                painter.drawRect(selection_rect)
                xs = table["column_xs"]
                col_mid = (xs[col] + xs[col + 1]) / 2.0
                matched_cell = next(
                    (fitz.Rect(c) for c in row.get("cells", []) if c and c[0] - 1.5 <= col_mid <= c[2] + 1.5),
                    None,
                )
                cell = matched_cell or fitz.Rect(xs[col], row["bbox"][1], xs[col + 1], row["bbox"][3])
                painter.setPen(QPen(accent, 2))
                painter.drawRect(self._map_rect(pno, cell).translated(target_page.topLeft()))
                if self._table_preview_height is not None:
                    rb = row["bbox"]
                    preview = fitz.Rect(rb[0], rb[1], rb[2], rb[1] + self._table_preview_height)
                    painter.setPen(QPen(preview_accent, 1.5, Qt.DashLine))
                    painter.drawRect(self._map_rect(pno, preview).translated(target_page.topLeft()))

        # Visualización interactiva para herramienta de tabla (TOOL_TABLE)
        if self._tool == TOOL_TABLE and self._hover_table_info is not None:
            pno, t, r, y_split, is_on_splitter = self._hover_table_info
            if pno in self._page_rects:
                accent = self.palette().color(QPalette.Highlight)
                preview_accent = self.palette().color(QPalette.Link)
                origin_color = self.palette().color(QPalette.Mid)
                target_page = self._page_rects[pno].translated(dx, dy)
                p_w = self._sizes[pno][0]
                x0 = t["bbox"][0] if t else 30.0
                x1 = t["bbox"][2] if t else (p_w - 30.0)

                # Resaltar la tabla detectada suavemente
                if t is not None:
                    tb = fitz.Rect(t["bbox"])
                    v_tb = self._map_rect(pno, tb).translated(target_page.topLeft())
                    painter.fillRect(v_tb, QColor(accent.red(), accent.green(), accent.blue(), 15))
                    painter.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 80), 1, Qt.DashLine))
                    painter.drawRect(v_tb)

                # Resaltar la fila detectada
                if r is not None:
                    rb = fitz.Rect(r["bbox"])
                    v_rb = self._map_rect(pno, rb).translated(target_page.topLeft())
                    painter.fillRect(v_rb, QColor(accent.red(), accent.green(), accent.blue(), 35))

                split_rect = fitz.Rect(x0, y_split - 1.0, x1, y_split + 1.0)
                v_split = self._map_rect(pno, split_rect).translated(target_page.topLeft())

                if self._table_drag_active:
                    # Zona elástica expandida con color del tema activo
                    delta_y = max(0.0, self._table_drag_current_y - self._table_drag_start_y)
                    if delta_y > 0:
                        exp_rect = fitz.Rect(x0, y_split, x1, y_split + delta_y)
                        v_exp = self._map_rect(pno, exp_rect).translated(target_page.topLeft())
                        painter.fillRect(v_exp, QColor(preview_accent.red(), preview_accent.green(), preview_accent.blue(), 40))
                        painter.setPen(QPen(QColor(preview_accent.red(), preview_accent.green(), preview_accent.blue(), 180), 1, Qt.DashLine))
                        painter.drawRect(v_exp)

                        # Líneas guía verticales de columnas si existen
                        if t and t.get("column_xs"):
                            painter.setPen(QPen(QColor(preview_accent.red(), preview_accent.green(), preview_accent.blue(), 140), 1, Qt.DotLine))
                            for col_x in t["column_xs"]:
                                if x0 <= col_x <= x1:
                                    cr = fitz.Rect(col_x, y_split, col_x, y_split + delta_y)
                                    v_cr = self._map_rect(pno, cr).translated(target_page.topLeft())
                                    painter.drawLine(int(v_cr.left()), int(v_cr.top()), int(v_cr.left()), int(v_cr.bottom()))

                    # Línea de origen (corte inicial)
                    painter.setPen(QPen(QColor(origin_color.red(), origin_color.green(), origin_color.blue(), 200), 1, Qt.DashLine))
                    painter.drawLine(int(v_split.left()), int(v_split.center().y()), int(v_split.right()), int(v_split.center().y()))

                    # Línea elástica arrastrada
                    drag_rect = fitz.Rect(x0, self._table_drag_current_y - 1.5, x1, self._table_drag_current_y + 1.5)
                    v_drag = self._map_rect(pno, drag_rect).translated(target_page.topLeft())
                    painter.setPen(QPen(preview_accent, 2, Qt.SolidLine))
                    painter.drawLine(int(v_drag.left()), int(v_drag.center().y()), int(v_drag.right()), int(v_drag.center().y()))

                    # Puntos de control en extremos y centro
                    mid_x = (v_drag.left() + v_drag.right()) / 2
                    painter.setBrush(QBrush(preview_accent))
                    painter.drawEllipse(QPointF(mid_x, v_drag.center().y()), 4, 4)
                    painter.drawEllipse(QPointF(v_drag.left(), v_drag.center().y()), 3, 3)
                    painter.drawEllipse(QPointF(v_drag.right(), v_drag.center().y()), 3, 3)
                else:
                    # Línea en reposo / hover
                    col = accent if is_on_splitter else QColor(accent.red(), accent.green(), accent.blue(), 160)
                    painter.setPen(QPen(col, 2 if is_on_splitter else 1, Qt.SolidLine if is_on_splitter else Qt.DashLine))
                    painter.drawLine(int(v_split.left()), int(v_split.center().y()), int(v_split.right()), int(v_split.center().y()))
                    if is_on_splitter:
                        mid_x = (v_split.left() + v_split.right()) / 2
                        painter.setBrush(QBrush(col))
                        painter.drawEllipse(QPointF(mid_x, v_split.center().y()), 3.5, 3.5)

        painter.end()

    # ---------------------------------------------------------------- eventos
    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()
        if hasattr(self, "table_toolbar"):
            self._position_table_toolbar()
        if getattr(self, "_search_bar", None) is not None and self._search_bar.isVisible():
            self._search_bar.reposition()

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            delta = event.angleDelta().y()
            if delta:
                self.set_zoom(self._zoom * (1.15 if delta > 0 else 1 / 1.15))
            event.accept()
            return
        if self._mode == MODE_SINGLE:
            vbar = self.verticalScrollBar()
            delta = event.angleDelta().y()
            if delta < 0 and vbar.value() >= vbar.maximum() and self._current < self.page_count - 1:
                self.goto_page(self._current + 1)
                event.accept()
                return
            if delta > 0 and vbar.value() <= vbar.minimum() and self._current > 0:
                self.goto_page(self._current - 1)
                self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())
                event.accept()
                return
        super().wheelEvent(event)

    def mousePressEvent(self, event):
        self.popup.hide()
        now = event.timestamp()
        if (now - self._last_click_time < 350) and (event.position() - self._last_click_pos).manhattanLength() < 5:
            self._click_count += 1
        else:
            self._click_count = 1
        self._last_click_time = now
        self._last_click_pos = event.position()

        # Detección de triple clic para seleccionar el renglón/línea completo
        if event.button() == Qt.LeftButton and self._click_count == 3:
            pno, pt = self.viewport_to_page_point(event.position())
            if pno is not None and pt is not None:
                if pno not in self._words_cache:
                    try:
                        raw_words = self.doc[pno].get_text("words")
                        self._words_cache[pno] = sorted(raw_words, key=lambda w: (w[5], w[6], w[7]))
                    except Exception:
                        self._words_cache[pno] = []
                words = self._words_cache.get(pno, [])
                hit_w = None
                for w in words:
                    if fitz.Rect(w[0], w[1], w[2], w[3]).contains(pt):
                        hit_w = w
                        break
                if hit_w is not None:
                    line_words = [w for w in words if (w[5], w[6]) == (hit_w[5], hit_w[6])]
                    line_words.sort(key=lambda w: (w[0], w[7]))
                    line_r = fitz.Rect(
                        min(w[0] for w in line_words),
                        min(w[1] for w in line_words),
                        max(w[2] for w in line_words),
                        max(w[3] for w in line_words),
                    )
                    self._selection_page = pno
                    self._selection_line_rects = [line_r]
                    self._selected_text = " ".join(w[4] for w in line_words).strip()
                    self._last_selection_target = (pno, line_r)
                    self.textSelected.emit(self._selected_text)
                    self.close_table_toolbar()
                    self.popup.show_at(event.globalPosition().toPoint())
                    self.viewport().update()
                    event.accept()
                    return

        self.setFocus()
        if event.button() == Qt.LeftButton:
            if self._tool == TOOL_TABLE:
                pno, pt = self.viewport_to_page_point(event.position())
                if pno is not None and pt is not None:
                    info = self._table_at(pno, pt)
                    if info is None or self._rotation or self.doc[pno].rotation:
                        self.close_table_toolbar()
                        event.accept()
                        return
                    hpno, t, r, y_split, is_on_splitter = info
                    column = next((i for i, (a, b) in enumerate(zip(t["column_xs"], t["column_xs"][1:])) if a <= pt.x <= b), 0)
                    self.select_table_cell(pno, t["index"], r["row_index"], column)
                    if not is_on_splitter:
                        event.accept()
                        return
                    self._table_drag_active = True
                    self._table_drag_page = hpno
                    self._table_drag_table = t
                    self._table_drag_y_split = y_split
                    self._table_drag_start_y = y_split
                    self._table_drag_current_y = y_split
                    self.viewport().update()
                    event.accept()
                    return
            elif self._tool == TOOL_PAN:
                self._panning = True
                self._pan_start = event.position()
                self._pan_last = event.position()
                self.viewport().setCursor(QCursor(Qt.ClosedHandCursor))
            elif self._tool == TOOL_PEN:
                self._dragging = True
                pno, pt = self.viewport_to_page_point(event.position())
                if pno is not None and pt is not None:
                    self._pen_page = pno
                    self._pen_stroke = [(pt.x, pt.y)]
                else:
                    self._pen_page = -1
                    self._pen_stroke = []

            else:
                self._dragging = True
                self._drag_start = event.position()
                self._drag_current = event.position()
                if self._tool == TOOL_SELECT:
                    self._selection_line_rects.clear()
                    self._selection_page = -1
                    self._selected_text = ""
                self.viewport().update()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        """Doble clic: selecciona instantáneamente la palabra completa bajo el cursor."""
        if event.button() == Qt.LeftButton:
            pno, pt = self.viewport_to_page_point(event.position())
            if pno is not None and pt is not None:
                if pno not in self._words_cache:
                    try:
                        raw_words = self.doc[pno].get_text("words")
                        self._words_cache[pno] = sorted(raw_words, key=lambda w: (w[5], w[6], w[7]))
                    except Exception:
                        self._words_cache[pno] = []
                words = self._words_cache.get(pno, [])
                for w in words:
                    wr = fitz.Rect(w[0], w[1], w[2], w[3])
                    if wr.contains(pt):
                        self._selection_page = pno
                        self._selection_line_rects = [wr]
                        self._selected_text = w[4].strip()
                        self._last_selection_target = (pno, wr)
                        self.textSelected.emit(self._selected_text)
                        self.close_table_toolbar()
                        self.popup.show_at(event.globalPosition().toPoint())
                        self.viewport().update()
                        event.accept()
                        return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        if self._table_drag_active:
            pno, pt = self.viewport_to_page_point(event.position())
            if pt is not None:
                self._table_drag_current_y = max(self._table_drag_start_y, pt.y)
                delta_y = self._table_drag_current_y - self._table_drag_start_y
                delta_mm = delta_y * 25.4 / 72.0
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    f"+{delta_mm:.1f} mm (soltá para ampliar fila)",
                    self.viewport(),
                )
                self.viewport().update()
            event.accept()
            return
        elif self._panning:
            delta = event.position() - self._pan_last
            self._pan_last = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(delta.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(delta.y()))
        elif self._dragging:
            if self._tool == TOOL_PEN:
                pno, pt = self.viewport_to_page_point(event.position())
                if pno == self._pen_page and pt is not None:
                    self._pen_stroke.append((pt.x, pt.y))
            elif self._tool == TOOL_SELECT:
                self._drag_current = event.position()
                self._update_text_selection(self._drag_start, self._drag_current)
            else:
                self._drag_current = event.position()
            self.viewport().update()
        else:
            pno, pt = self.viewport_to_page_point(event.position())
            tip_shown = False
            if pno is not None and pt is not None:
                if pno not in self._annots_cache:
                    cached = []
                    try:
                        page = self.doc[pno]
                        for annot in page.annots():
                            info = annot.info or {}
                            t_type = annot.type[1] if isinstance(annot.type, tuple) else str(annot.type)
                            author = info.get("title", "").strip()
                            content = info.get("content", "").strip()
                            if not content and t_type in ("Highlight", "Underline", "StrikeOut"):
                                try:
                                    content = page.get_text("text", clip=annot.rect).strip()
                                except Exception:
                                    pass
                            cached.append((annot.rect, t_type, author, content))
                    except Exception:
                        pass
                    self._annots_cache[pno] = cached

                for r, t_type, author, content in self._annots_cache.get(pno, []):
                    if r.contains(pt):
                        tip_lines = [f"[{t_type}]"]
                        if author:
                            tip_lines.append(f"Autor: {author}")
                        if content:
                            tip_lines.append(content)
                        QToolTip.showText(event.globalPosition().toPoint(), "\n".join(tip_lines), self.viewport())
                        tip_shown = True
                        break

            if not tip_shown and self._tool != TOOL_TEXT:
                # Comprobar hipervínculos si la herramienta es navegación o selección
                if self._tool in (TOOL_PAN, TOOL_SELECT) and pno is not None and pt is not None:
                    if pno not in self._links_cache:
                        try:
                            self._links_cache[pno] = self.doc[pno].get_links()
                        except Exception:
                            self._links_cache[pno] = []
                    hover_link = None
                    for l in self._links_cache.get(pno, []):
                        if l.get("from") and fitz.Rect(l["from"]).contains(pt):
                            hover_link = l
                            break
                    if hover_link:
                        self.viewport().setCursor(QCursor(Qt.PointingHandCursor))
                        dest = hover_link.get("uri") or f"Ir a página {hover_link.get('page', 0) + 1}"
                        QToolTip.showText(event.globalPosition().toPoint(), dest, self.viewport())
                        tip_shown = True
                    else:
                        self._update_cursor()
                        QToolTip.hideText()
                else:
                    QToolTip.hideText()

            if self._tool == TOOL_TEXT:
                new_hover = None
                if pno is not None and pt is not None:
                    if pno not in self._blocks_cache:
                        try:
                            text_dict = self.doc[pno].get_text("dict")
                            spans = []
                            for b in text_dict.get("blocks", []):
                                for line in b.get("lines", []):
                                    for s in line.get("spans", []):
                                        if s.get("text", "").strip():
                                            spans.append(fitz.Rect(s["bbox"]))
                            rows = []
                            for r in sorted(spans, key=lambda sb: (sb.y0, sb.x0)):
                                placed = False
                                for i_row, row in enumerate(rows):
                                    v_overlap = max(0.0, min(row.y1, r.y1) - max(row.y0, r.y0))
                                    if v_overlap >= 0.4 * min(row.height, r.height):
                                        if r.x0 - row.x1 <= 45.0 and row.x0 - r.x1 <= 45.0:
                                            rows[i_row] = row | r
                                            placed = True
                                            break
                                if not placed:
                                    rows.append(fitz.Rect(r))
                            self._blocks_cache[pno] = rows
                        except Exception:
                            self._blocks_cache[pno] = []

                    for r in self._blocks_cache.get(pno, []):
                        if r.contains(pt):
                            new_hover = (pno, r)
                            break

                if new_hover != self._hover_block:
                    self._hover_block = new_hover
                    if new_hover:
                        self.viewport().setCursor(QCursor(Qt.IBeamCursor))
                    else:
                        self.viewport().setCursor(QCursor(Qt.CrossCursor))
                    self.viewport().update()

            if self._tool == TOOL_TABLE:
                new_table_hover = self._table_at(pno, pt) if pno is not None and pt is not None and not self._rotation else None

                if new_table_hover != self._hover_table_info:
                    self._hover_table_info = new_table_hover
                    self.viewport().update()

                cursor = Qt.SizeVerCursor if new_table_hover and new_table_hover[4] else Qt.PointingHandCursor if new_table_hover else Qt.ArrowCursor
                self.viewport().setCursor(QCursor(cursor))
        super().mouseMoveEvent(event)

    def _check_link_at(self, pno: int, pt: fitz.Point) -> bool:
        """Comprueba y activa un hipervínculo interno o externo en las coordenadas indicadas."""
        if pno not in self._links_cache:
            try:
                self._links_cache[pno] = self.doc[pno].get_links()
            except Exception:
                self._links_cache[pno] = []
        for l in self._links_cache.get(pno, []):
            if l.get("from") and fitz.Rect(l["from"]).contains(pt):
                if l.get("kind") == fitz.LINK_GOTO:
                    self.goto_page(l.get("page", 0))
                    return True
                elif l.get("kind") == fitz.LINK_URI:
                    uri = l.get("uri", "")
                    if uri:
                        txt = ""
                        try:
                            txt = self.doc[pno].get_text("text", clip=l["from"]).strip()
                        except Exception:
                            pass
                        self.linkActivated.emit(uri, txt)
                        return True
        return False

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self._table_drag_active:
                self._table_drag_active = False
                QToolTip.hideText()
                delta_y = max(0.0, self._table_drag_current_y - self._table_drag_start_y)
                pno = self._table_drag_page
                y_split = self._table_drag_y_split
                t = self._table_drag_table
                table_bbox = t["bbox"] if t else None
                column_xs = t.get("column_xs") if t else None
                self.viewport().update()
                if delta_y >= 5.0 and 0 <= pno < self.page_count:
                    self.tableRowExpandRequested.emit(pno, y_split, delta_y, table_bbox, column_xs)
                event.accept()
                return
            elif self._panning:
                self._panning = False
                self.viewport().setCursor(QCursor(Qt.OpenHandCursor))
                dist = (self._pan_start - event.position()).manhattanLength()
                if dist < 5:
                    pno, pt = self.viewport_to_page_point(event.position())
                    if pno is not None and pt is not None:
                        self._check_link_at(pno, pt)
            elif self._dragging:
                self._dragging = False
                if self._tool == TOOL_PEN:
                    if len(self._pen_stroke) > 1 and self._pen_page >= 0:
                        self.penStrokeFinished.emit(self._pen_page, list(self._pen_stroke))
                    self._pen_stroke = []
                    self._pen_page = -1
                    self.viewport().update()
                else:
                    pno, rect = self.viewport_to_page_rect(self._drag_start, self._drag_current)
                    self.viewport().update()

                    if pno is not None and rect is not None:
                        if self._tool == TOOL_SELECT:
                            dist = (self._drag_start - self._drag_current).manhattanLength()
                            if dist >= 4 and self._selected_text and self._selection_line_rects:
                                pno = self._selection_page
                                union_rect = fitz.Rect(
                                    min(r.x0 for r in self._selection_line_rects),
                                    min(r.y0 for r in self._selection_line_rects),
                                    max(r.x1 for r in self._selection_line_rects),
                                    max(r.y1 for r in self._selection_line_rects),
                                )
                                self._last_selection_target = (pno, union_rect)
                                self.textSelected.emit(self._selected_text)
                                self.close_table_toolbar()
                                self.popup.show_at(event.globalPosition().toPoint())
                            else:
                                self._selection_line_rects.clear()
                                self._selection_page = -1
                                self._selected_text = ""
                                self.popup.hide()
                                pt = fitz.Point(rect.x0, rect.y0)
                                info = self._table_at(pno, pt) if dist < 5 else None
                                if info and not self._rotation and not self.doc[pno].rotation:
                                    _, table, row, _, _ = info
                                    column = next((i for i, (a, b) in enumerate(zip(table["column_xs"], table["column_xs"][1:])) if a <= pt.x <= b), 0)
                                    self.select_table_cell(pno, table["index"], row["row_index"], column)
                                else:
                                    self.close_table_toolbar()
                                    self._check_link_at(pno, pt)
                        elif self._tool == TOOL_TEXT:
                            self.textRequested.emit(pno, rect)
                        elif self._tool == TOOL_REDACT:
                            self.redactRequested.emit(pno, rect)
                        elif self._tool == TOOL_IMAGE:
                            self.imageRequested.emit(pno, rect)
                        elif self._tool == TOOL_LINK:
                            self.linkRequested.emit(pno, rect)
                        elif self._tool == TOOL_HIGHLIGHT:
                            line_rects = self._get_text_lines_in_rect(pno, rect)
                            self.highlightRequested.emit(pno, line_rects if line_rects else rect)
                        elif self._tool == TOOL_UNDERLINE:
                            line_rects = self._get_text_lines_in_rect(pno, rect)
                            self.underlineRequested.emit(pno, line_rects if line_rects else rect)
                        elif self._tool == TOOL_STRIKEOUT:
                            line_rects = self._get_text_lines_in_rect(pno, rect)
                            self.strikeoutRequested.emit(pno, line_rects if line_rects else rect)
                        elif self._tool == TOOL_NOTE:
                            self.noteRequested.emit(pno, fitz.Point(rect.x0, rect.y0))

        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        self.popup.hide()
        global_pos = event.globalPos()
        pos = event.pos()

        # Si no hay texto seleccionado previamente, comprobar si el clic derecho fue sobre texto de la página
        if not self._selected_text.strip():
            pno, pt = self.viewport_to_page_point(pos)
            if pno is not None and pt is not None:
                try:
                    words = self.doc[pno].get_text("words")
                    for w in words:
                        w_rect = fitz.Rect(w[0], w[1], w[2], w[3])
                        if w_rect.contains(pt):
                            word_text = w[4].strip()
                            if word_text:
                                self._selection_page = pno
                                self._selection_line_rects = [w_rect]
                                self._selected_text = word_text
                                self._last_selection_target = (pno, w_rect)
                                self.viewport().update()
                            break
                except Exception:
                    pass

        menu = QMenu(self)

        if self._selected_text.strip():
            act_copy = menu.addAction("Copiar")
            act_copy.setShortcut(QKeySequence.Copy)
            act_copy.triggered.connect(self._copy_selection)

            menu.addSeparator()

            act_hl = menu.addAction("Resaltar")
            act_hl.triggered.connect(self._highlight_selection)

            act_ul = menu.addAction("Subrayar")
            act_ul.triggered.connect(self._underline_selection)

            act_so = menu.addAction("Tachar")
            act_so.triggered.connect(self._strikeout_selection)

            menu.addSeparator()

            act_edit = menu.addAction("Editar este texto…")
            act_edit.triggered.connect(self._on_edit_selection_requested)

            snippet = self._selected_text.strip().replace("\n", " ")
            if len(snippet) > 22:
                snippet = snippet[:20] + "…"
            act_search = menu.addAction(f"Buscar «{snippet}»")
            act_search.triggered.connect(lambda: self.searchRequested.emit(self._selected_text.strip()))
        else:
            act_fit_w = menu.addAction("Ajustar al ancho")
            act_fit_w.triggered.connect(self.fit_width)

            act_fit_p = menu.addAction("Ajustar a página completa")
            act_fit_p.triggered.connect(self.fit_page)

            menu.addSeparator()

            act_zoom_in = menu.addAction("Acercar zoom")
            act_zoom_in.triggered.connect(self.zoom_in)

            act_zoom_out = menu.addAction("Alejar zoom")
            act_zoom_out.triggered.connect(self.zoom_out)

        menu.exec(global_pos)

    def _on_edit_selection_requested(self):
        if self._selection_line_rects and self._selection_page >= 0:
            union_rect = fitz.Rect(
                min(r.x0 for r in self._selection_line_rects),
                min(r.y0 for r in self._selection_line_rects),
                max(r.x1 for r in self._selection_line_rects),
                max(r.y1 for r in self._selection_line_rects),
            )
            self.editBlockRequested.emit(self._selection_page, union_rect)
        elif self._last_selection_target:
            pno, rect = self._last_selection_target
            self.editBlockRequested.emit(pno, rect)
        self.popup.hide()

    def keyPressEvent(self, event):
        key = event.key()
        vbar = self.verticalScrollBar()
        step = int(self.viewport().height() * 0.85)

        if (key == Qt.Key_C and event.modifiers() & Qt.ControlModifier) or event.matches(QKeySequence.Copy):
            if self._selected_text:
                self._copy_selection()
                event.accept()
                return

        if self._selected_text:
            if key == Qt.Key_H and (event.modifiers() & Qt.ShiftModifier):
                self._highlight_selection()
                event.accept()
                return
            if key == Qt.Key_U and (event.modifiers() & Qt.ShiftModifier):
                self._underline_selection()
                event.accept()
                return
            if key == Qt.Key_K and (event.modifiers() & Qt.ShiftModifier):
                self._strikeout_selection()
                event.accept()
                return

        if (key == Qt.Key_A and event.modifiers() & Qt.ControlModifier) or event.matches(QKeySequence.SelectAll):
            pno = self._current
            if 0 <= pno < self.page_count:
                if pno not in self._words_cache:
                    try:
                        raw_words = self.doc[pno].get_text("words")
                        self._words_cache[pno] = sorted(raw_words, key=lambda w: (w[5], w[6], w[7]))
                    except Exception:
                        self._words_cache[pno] = []
                words = self._words_cache.get(pno, [])
                if words:
                    lines_dict: dict[tuple[int, int], list] = {}
                    for w in words:
                        lines_dict.setdefault((w[5], w[6]), []).append(w)
                    sorted_lines = sorted(lines_dict.values(), key=lambda lw: (min(w[1] for w in lw), min(w[0] for w in lw)))
                    line_rects = []
                    for lw in sorted_lines:
                        line_rects.append(fitz.Rect(min(w[0] for w in lw), min(w[1] for w in lw), max(w[2] for w in lw), max(w[3] for w in lw)))
                    self._selection_page = pno
                    self._selection_line_rects = line_rects
                    self._selected_text = self.doc[pno].get_text("text").strip()
                    if line_rects:
                        self._last_selection_target = (pno, fitz.Rect(min(r.x0 for r in line_rects), min(r.y0 for r in line_rects), max(r.x1 for r in line_rects), max(r.y1 for r in line_rects)))
                    self.textSelected.emit(self._selected_text)
                    self.viewport().update()
                    event.accept()
                    return

        if key == Qt.Key_Escape:
            self.close_table_toolbar()
            self._selection_line_rects.clear()
            self._selection_page = -1
            self._selected_text = ""
            self.popup.hide()
            self.viewport().update()
            event.accept()
        elif key in (Qt.Key_Right, Qt.Key_PageDown):
            if self._mode == MODE_CONTINUOUS:
                vbar.setValue(vbar.value() + step)
            else:
                self.next_page()
            event.accept()
        elif key in (Qt.Key_Left, Qt.Key_PageUp):
            if self._mode == MODE_CONTINUOUS:
                vbar.setValue(vbar.value() - step)
            else:
                self.prev_page()
            event.accept()
        elif key == Qt.Key_Space:
            if event.modifiers() & Qt.ShiftModifier:
                vbar.setValue(vbar.value() - step)
            else:
                vbar.setValue(vbar.value() + step)
            event.accept()
        elif key in (Qt.Key_Down, Qt.Key_J):
            vbar.setValue(vbar.value() + 50)
            event.accept()
        elif key in (Qt.Key_Up, Qt.Key_K):
            vbar.setValue(vbar.value() - 50)
            event.accept()
        elif key == Qt.Key_Home:
            self.goto_page(0)
            event.accept()
        elif key == Qt.Key_End:
            self.goto_page(self.page_count - 1)
            event.accept()
        elif event.matches(QKeySequence.Copy):
            self._copy_selection()
            event.accept()
        else:
            super().keyPressEvent(event)
