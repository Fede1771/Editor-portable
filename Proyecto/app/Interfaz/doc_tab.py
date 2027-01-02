"""Pestaña de documento: visor + panel lateral (miniaturas y marcadores) + edición con deshacer."""
from __future__ import annotations

import os
import tempfile

import pymupdf as fitz
from PySide6.QtCore import QItemSelectionModel, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QSplitter, QStyle, QStyledItemDelegate, QTabWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from .viewer import MAX_THUMB_PIXELS, PdfView, render_bounded_pixmap
from ..Documentos.attachments import AttachmentWidget
from .search_bar import FloatingSearchBar
from ..Seguridad.security import SecurityBanner, scan_document_security, sanitize_document

THUMB_W = 120
THUMB_H = int(THUMB_W * 1.42)
UNDO_LIMIT = 15


class ThumbnailDelegate(QStyledItemDelegate):
    """Renderizado centrado de cada miniatura sin huecos laterales, adaptativo al ancho del panel."""

    def sizeHint(self, option, index):
        thumb_h = int(THUMB_W * 1.42)
        view = getattr(option, "widget", None)
        vw = view.viewport().width() if (view and hasattr(view, "viewport")) else 0
        w = max(vw, THUMB_W + 20)
        return QSize(w, thumb_h + 28)

    def paint(self, painter: QPainter, option, index):
        rect = option.rect
        thumb_h = int(THUMB_W * 1.42)
        thumb_w = THUMB_W
        view = getattr(option, "widget", None)
        view_w = view.viewport().width() if (view and hasattr(view, "viewport")) else rect.width()
        available_w = min(rect.width(), view_w) if view_w > 0 else rect.width()

        # Centrar horizontalmente respecto al ancho visible disponible
        x = rect.x() + max(0, (available_w - thumb_w) // 2)
        y = rect.y() + 4

        # Resaltado de selección centrado alrededor de la miniatura
        if option.state & QStyle.State_Selected:
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            card_w = min(thumb_w + 12, max(20, available_w - 4))
            cx = rect.x() + max(0, (available_w - card_w) // 2)
            card_rect = QRect(cx, y - 2, card_w, thumb_h + 24)
            accent = option.palette.color(QPalette.Highlight)
            accent_fill = QColor(accent.red(), accent.green(), accent.blue(), 32)
            painter.setBrush(accent_fill)
            painter.setPen(QPen(accent, 1.5))
            painter.drawRoundedRect(card_rect, 6, 6)
            painter.restore()

        # Dibujo de la miniatura
        icon = index.data(Qt.DecorationRole)
        if icon and not icon.isNull():
            pix = icon.pixmap(QSize(thumb_w, thumb_h))
            if not pix.isNull():
                tw = pix.width()
                th = pix.height()
                tx = rect.x() + max(0, (available_w - tw) // 2)
                ty = y + (thumb_h - th) // 2
                painter.fillRect(QRect(tx + 2, ty + 2, tw, th), QColor(0, 0, 0, 30))
                painter.drawPixmap(tx, ty, pix)
                painter.setPen(option.palette.color(QPalette.Mid))
                painter.drawRect(tx, ty, tw, th)
        else:
            pw = min(thumb_w, max(48, int(thumb_h * 0.72)))
            tx = rect.x() + max(0, (available_w - pw) // 2)
            painter.save()
            painter.fillRect(QRect(tx, y, pw, thumb_h), option.palette.color(QPalette.AlternateBase))
            painter.setPen(QPen(option.palette.color(QPalette.Mid), 1))
            painter.drawRect(tx, y, pw, thumb_h)
            painter.restore()

        # Número de página centrado abajo
        p_str = index.data(Qt.DisplayRole)
        if p_str:
            painter.save()
            font = painter.font()
            font.setPointSize(9)
            painter.setFont(font)
            is_sel = bool(option.state & QStyle.State_Selected)
            text_color = option.palette.highlight().color() if is_sel else option.palette.text().color()
            painter.setPen(text_color)
            painter.drawText(QRect(rect.x(), y + thumb_h + 2, available_w, 18), Qt.AlignCenter, str(p_str))
            painter.restore()


class ThumbnailList(QListWidget):
    """Miniaturas con selección múltiple y reordenado arrastrando.

    Las miniaturas se generan de a poco para no congelar la interfaz.
    """

    ORIG_ROLE = Qt.UserRole
    orderChanged = Signal(list, list)   # nuevo orden (índices originales), filas seleccionadas

    def __init__(self, doc: fitz.Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setViewMode(QListWidget.ListMode)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setItemDelegate(ThumbnailDelegate(self))
        self.setSpacing(6)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setResizeMode(QListWidget.Adjust)
        self._next = 0
        self._rendered: set[int] = set()
        self._failed_pages: set[int] = set()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_timer_tick)
        self.verticalScrollBar().valueChanged.connect(lambda *_: self._timer.start(15) if len(self._rendered) + len(self._failed_pages) < self.doc.page_count else None)
        self.model().rowsMoved.connect(lambda *_: QTimer.singleShot(0, self._emit_order))
        self.rebuild()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.doItemsLayout()
        self.viewport().update()

    def showEvent(self, event):
        super().showEvent(event)
        self.doItemsLayout()
        self.viewport().update()
        if len(self._rendered) + len(self._failed_pages) < self.doc.page_count:
            self._timer.start(15)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def rebuild(self, select: list[int] | None = None):
        self._timer.stop()
        self.blockSignals(True)
        self.clear()
        self._rendered.clear()
        self._failed_pages.clear()
        thumb_h = THUMB_H
        for i in range(self.doc.page_count):
            item = QListWidgetItem(str(i + 1))
            item.setData(self.ORIG_ROLE, i)
            item.setTextAlignment(Qt.AlignCenter)
            item.setSizeHint(QSize(0, thumb_h + 28))
            self.addItem(item)
        for r in select or []:
            if 0 <= r < self.count():
                self.item(r).setSelected(True)
        if select:
            self.setCurrentRow(select[0], QItemSelectionModel.NoUpdate)
        self.blockSignals(False)
        self._next = 0
        if self.isVisible():
            self._timer.start(15)

    def invalidate_pages(self, pages: set[int], select: list[int] | None = None):
        if self.count() != self.doc.page_count:
            self.rebuild(select)
            return
        for p in pages:
            if 0 <= p < self.count():
                self._rendered.discard(p)
                self._failed_pages.discard(p)
                item = self.item(p)
                if item is not None:
                    item.setIcon(QIcon())
                    item.setToolTip("")
        if select is not None:
            self.blockSignals(True)
            self.clearSelection()
            for r in select:
                if 0 <= r < self.count():
                    self.item(r).setSelected(True)
            if select and 0 <= select[0] < self.count():
                self.setCurrentRow(select[0], QItemSelectionModel.NoUpdate)
            self.blockSignals(False)
        if self.isVisible() and len(self._rendered) + len(self._failed_pages) < self.doc.page_count:
            self._timer.start(15)

    def selected_rows(self) -> list[int]:
        return sorted(self.row(i) for i in self.selectedItems())

    def _emit_order(self):
        order = [self.item(r).data(self.ORIG_ROLE) for r in range(self.count())]
        if order != list(range(len(order))):
            self.orderChanged.emit(order, self.selected_rows())

    def _on_timer_tick(self):
        if not self.isVisible():
            self._timer.stop()
            return
        self._fill_batch()

    def _fill_batch(self):
        if getattr(self.doc, "is_closed", False):
            self._timer.stop()
            return
        total = self.doc.page_count
        if len(self._rendered) + len(self._failed_pages) >= total:
            self._timer.stop()
            return
        # Priorizar únicamente miniaturas visibles en el viewport (O(visibles))
        vp = self.viewport().rect()
        top_idx = self.indexAt(vp.topLeft()).row()
        bot_idx = self.indexAt(vp.bottomRight()).row()
        start = max(0, top_idx) if top_idx >= 0 else 0
        end = min(total - 1, bot_idx + 1) if bot_idx >= 0 else min(total - 1, start + 12)
        candidates: list[int] = []
        for r in range(start, end + 1):
            if r in self._rendered or r in self._failed_pages:
                continue
            item = self.item(r)
            if item is not None and self.visualItemRect(item).intersects(vp):
                candidates.append(r)
                if len(candidates) >= 4:
                    break
        if not candidates:
            self._timer.stop()
            return
        for idx in candidates:
            try:
                self._set_icon(idx)
                self._rendered.add(idx)
            except Exception as exc:
                self._failed_pages.add(idx)
                item = self.item(idx)
                if item is not None:
                    item.setToolTip(f"Miniatura no disponible: {exc}")

    def _set_icon(self, i: int):
        page = self.doc[i]
        pm = render_bounded_pixmap(
            page,
            max_width=THUMB_W,
            max_height=THUMB_H,
            max_pixels=MAX_THUMB_PIXELS,
            alpha=False,
        )
        img = QImage(pm.samples, pm.width, pm.height, pm.stride, QImage.Format_RGB888)
        item = self.item(i)
        if item is not None:
            item.setIcon(QIcon(QPixmap.fromImage(img)))

    def select_page(self, index: int):
        """Sigue a la página actual del visor sin romper una selección múltiple."""
        if not (0 <= index < self.count()):
            return
        if len(self.selectedItems()) > 1:
            self.scrollToItem(self.item(index))
            return
        if self.currentRow() != index or not self.selectedItems():
            self.blockSignals(True)
            self.setCurrentRow(index)
            self.scrollToItem(self.item(index))
            self.blockSignals(False)


class BookmarkTree(QTreeWidget):
    """Árbol de marcadores (tabla de contenidos) del PDF."""

    PAGE_ROLE = Qt.UserRole

    def __init__(self, doc: fitz.Document, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.load(doc)

    def load(self, doc: fitz.Document):
        self.clear()
        stack: list[tuple[int, QTreeWidgetItem]] = []
        for level, title, page in doc.get_toc(simple=True):
            item = QTreeWidgetItem([title])
            item.setData(0, self.PAGE_ROLE, max(0, page - 1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            if stack:
                stack[-1][1].addChild(item)
            else:
                self.addTopLevelItem(item)
            stack.append((level, item))
        self.expandToDepth(0)


_ANNOT_TYPE_ES = {
    "Highlight": "Resaltado",
    "StrikeOut": "Tachado",
    "Underline": "Subrayado",
    "Squiggly": "Ondulado",
    "Text": "Nota",
    "FreeText": "Texto",
    "Ink": "Trazo",
    "Popup": "Nota",
    "Stamp": "Sello",
    "Square": "Rectángulo",
    "Circle": "Círculo",
    "Line": "Línea",
}


class CommentTree(QTreeWidget):
    """Árbol de comentarios y anotaciones embebidas agrupadas por página."""

    PAGE_ROLE = Qt.UserRole
    RECT_ROLE = Qt.UserRole + 1

    def __init__(self, doc: fitz.Document, parent=None):
        super().__init__(parent)
        self.comment_count = 0
        self.setHeaderHidden(True)
        self.setAnimated(True)
        self.load(doc)

    def load(self, doc: fitz.Document) -> int:
        from ..Documentos import annotations as annot_mod
        self.clear()
        annots = annot_mod.get_all_comments_and_annots(doc)
        by_page: dict[int, list[dict]] = {}
        for a in annots:
            by_page.setdefault(a["page"], []).append(a)

        total_comments = len(annots)
        self.comment_count = total_comments
        if not by_page:
            empty_item = QTreeWidgetItem(["Sin comentarios en este documento"])
            empty_item.setFlags(Qt.NoItemFlags)
            self.addTopLevelItem(empty_item)
            return 0

        for pno in sorted(by_page.keys()):
            items = by_page[pno]
            page_item = QTreeWidgetItem([f"Página {pno + 1} ({len(items)})"])
            page_item.setData(0, self.PAGE_ROLE, pno)
            font = page_item.font(0)
            font.setBold(True)
            page_item.setFont(0, font)

            for a in items:
                raw_type = a["type"]
                atype = _ANNOT_TYPE_ES.get(raw_type, raw_type)
                author = a["author"]
                content = a["content"]
                label = f"{atype} ({author}): {content}" if author != "Sin autor" else f"{atype}: {content}"
                child = QTreeWidgetItem([label])
                child.setData(0, self.PAGE_ROLE, pno)
                child.setData(0, self.RECT_ROLE, a["rect"])
                from ..Seguridad.security import plain_tooltip
                child.setToolTip(0, plain_tooltip(f"Tipo: {atype}\nAutor: {author}\nFecha: {a.get('date', '')}\nTexto: {content}"))
                page_item.addChild(child)

            self.addTopLevelItem(page_item)

        self.expandAll()
        return total_comments


import weakref

_ACTIVE_SNAPSHOTS: "weakref.WeakSet[_DocSnapshot]" = weakref.WeakSet()


def _on_private_mode_changed(enabled: bool) -> None:
    """Migra inmediatamente a RAM y destruye en disco cualquier snapshot previo al activar modo privado (H46)."""
    if enabled:
        for snap in list(_ACTIVE_SNAPSHOTS):
            snap.migrate_to_ram()


class _DocSnapshot:
    """Instantánea de documento para Undo/Redo.
    Para PDFs estándar (<15 MB) permanece en memoria RAM para máxima velocidad.
    Para PDFs de gran peso (>=15 MB) se vuelca temporalmente a disco para evitar
    saturación de memoria, salvo en modo privado donde siempre reside en RAM (H46).
    """

    DISK_THRESHOLD = 15 * 1024 * 1024  # 15 MB

    def __init__(self, data: bytes):
        from ..Seguridad.privacy import is_private_mode, register_private_mode_hook, TempManager

        register_private_mode_hook(_on_private_mode_changed)
        self._size = len(data)
        self._temp_path: str | None = None
        if self._size >= self.DISK_THRESHOLD:
            if is_private_mode():
                # En modo privado / cero huella, preservar siempre en RAM para no tocar el disco
                self._data = data
            else:
                fd, path = TempManager.create_temp_file(prefix="editorpdf_snap_", suffix=".tmp")
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                self._temp_path = path
                self._data = None
        else:
            self._data = data
        _ACTIVE_SNAPSHOTS.add(self)

    def migrate_to_ram(self) -> None:
        """Si la instantánea está en disco, la carga en RAM y destruye el archivo temporal (H46)."""
        if self._temp_path:
            if self._data is None and os.path.isfile(self._temp_path):
                with open(self._temp_path, "rb") as f:
                    self._data = f.read()
            old_path = self._temp_path
            self._temp_path = None
            try:
                from ..Seguridad.privacy import TempManager
                TempManager.cleanup_path(old_path)
            except Exception:
                pass

    def get_bytes(self) -> bytes:
        if self._data is not None:
            return self._data
        if self._temp_path and os.path.isfile(self._temp_path):
            with open(self._temp_path, "rb") as f:
                return f.read()
        return b""

    def cleanup(self) -> None:
        if self._temp_path:
            old_path = self._temp_path
            self._temp_path = None
            try:
                from ..Seguridad.privacy import TempManager
                TempManager.cleanup_path(old_path)
            except Exception:
                pass
        self._data = None

    def __del__(self):
        self.cleanup()


from .icons import lucide_icon


class DocTab(QWidget):
    """Un documento abierto, con historial de cambios (deshacer / rehacer)."""

    edited = Signal()   # cambió el contenido o el estado de modificado
    openPdfAttachmentRequested = Signal(bytes, str)  # (bytes, filename) para abrir adjuntos PDF

    def __init__(self, path: str, doc: fitz.Document, parent=None):
        super().__init__(parent)
        self.path = path
        self.doc = doc
        self.modified = False
        self.requires_full_rewrite = False
        self.save_as_only = False
        self.suggested = "documento.pdf"
        self._auth_password: str | None = getattr(doc, "_editorpdf_password", None)
        self._source_bytes: bytes | None = getattr(doc, "_editorpdf_source_bytes", None)
        if self._source_bytes is None and path and os.path.isfile(path):
            try:
                with open(path, "rb") as fh:
                    self._source_bytes = fh.read()
            except Exception:
                self._source_bytes = None
        self._undo: list[_DocSnapshot] = []
        self._redo: list[_DocSnapshot] = []
        self._saved_undo_depth: int | None = 0

        self.view = PdfView(doc)
        self.thumbs = ThumbnailList(doc)
        self.bookmarks = BookmarkTree(doc)
        self.comments = CommentTree(doc)
        self.attachments = AttachmentWidget(doc, parent=self)

        self.side = QTabWidget()
        self.side.setObjectName("SideTabs")
        self.side.setAccessibleName("Paneles laterales")
        self.side.setMinimumWidth(0)
        self.side.minimumSizeHint = lambda: QSize(190, 100)
        self.side.setTabPosition(QTabWidget.West)
        self.side.setIconSize(QSize(20, 20))
        self.side.addTab(self.thumbs, lucide_icon("layout-grid", 18), "")
        self.side.addTab(self.bookmarks, lucide_icon("book-bookmark", 18), "")
        self.side.addTab(self.comments, lucide_icon("message-square", 18), "")
        self.side.addTab(self.attachments, lucide_icon("paperclip", 18), "")
        self.side.setTabToolTip(0, "Miniaturas de páginas")
        self.side.setTabToolTip(1, "Marcadores / Índice")
        self.side.setTabToolTip(2, "Comentarios y notas")
        self.side.setTabToolTip(3, "Archivos adjuntos embebidos")
        self.side.tabBarClicked.connect(self._on_side_tab_clicked)
        self._sync_side_tabs()

        self.security_banner = SecurityBanner(self)
        self.security_banner.sanitizeRequested.connect(self.sanitize_security)

        self.search_bar = FloatingSearchBar(self.view.viewport())
        self.view._search_bar = self.search_bar
        view_container = QWidget()
        view_layout = QVBoxLayout(view_container)
        view_layout.setContentsMargins(0, 0, 0, 0)
        view_layout.setSpacing(0)
        view_layout.addWidget(self.security_banner)
        view_layout.addWidget(self.view)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.side)
        self.splitter.addWidget(view_container)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([190, 950])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.splitter)

        # Plegado inteligente del panel lateral para documentos simples (<= 2 págs sin anexos)
        if (
            doc.page_count <= 2
            and self.bookmarks.topLevelItemCount() == 0
            and self.comments.comment_count == 0
            and self.attachments.count() == 0
        ):
            self.side.hide()

        self.thumbs.currentRowChanged.connect(self.view.goto_page)
        self.thumbs.itemClicked.connect(lambda it: self.view.goto_page(self.thumbs.row(it)))
        self.bookmarks.itemClicked.connect(
            lambda item, _c: self.view.goto_page(item.data(0, BookmarkTree.PAGE_ROLE))
        )
        self.comments.itemClicked.connect(self._on_comment_clicked)
        self.attachments.openPdfRequested.connect(self.openPdfAttachmentRequested)
        self.attachments.attachmentChanged.connect(self._on_attachment_changed)
        self.view.pageChanged.connect(self.thumbs.select_page)
        self.thumbs.orderChanged.connect(self._on_order_changed)
        self.thumbs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.thumbs.customContextMenuRequested.connect(self._on_thumb_context_menu)

        self.search_bar.searchTextChanged.connect(self._on_search_text)
        self.search_bar.findNext.connect(self._find_next)
        self.search_bar.findPrev.connect(self._find_prev)
        self.search_bar.closed.connect(self.view.clear_search)
        self.view.searchRequested.connect(self.show_search)
        self.check_security()

    def get_active_temp_paths(self) -> set[str]:
        """Retorna las rutas temporales de los snapshots activos en esta pestaña."""
        paths = set()
        for snap in self._undo + self._redo:
            if getattr(snap, "_temp_path", None):
                paths.add(snap._temp_path)
        return paths

    def check_security(self):
        """Verifica pasivamente si el documento contiene scripts o acciones automáticas."""
        sec = scan_document_security(self.doc)
        if sec.get("has_threats"):
            self.security_banner.show_threats(sec)
        else:
            self.security_banner.hide()

    def sanitize_security(self):
        """Desactiva y remueve permanentemente scripts y acciones del documento."""
        from ..Seguridad.security import sanitize_document, has_xfa
        remove_xfa = has_xfa(self.doc)
        if remove_xfa and QMessageBox.question(
            self, "Formulario XFA",
            "Para limpiar este PDF hay que eliminar su formulario XFA. "
            "Se conservará el contenido PDF, pero se perderán los datos y funciones de XFA. ¿Continuar?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        try:
            self.run_edit(lambda d: sanitize_document(d, remove_xfa=remove_xfa))
        except Exception as exc:
            QMessageBox.warning(self, "No se pudo limpiar el documento", str(exc))
            return
        sec = scan_document_security(self.doc)
        if sec.get("has_threats"):
            self.security_banner.show_threats(sec)
        else:
            self.security_banner.show_cleaned()

    def _on_attachment_changed(self):
        self.modified = True
        self._sync_side_tabs()
        self.edited.emit()

    def _on_comment_clicked(self, item, _c):
        pno = item.data(0, CommentTree.PAGE_ROLE)
        if pno is not None:
            rect = item.data(0, CommentTree.RECT_ROLE)
            if rect:
                self.view.scroll_to_page_rect(pno, rect)
            else:
                self.view.goto_page(pno)

    def _on_thumb_context_menu(self, pos):
        item = self.thumbs.itemAt(pos)
        if item is not None and not item.isSelected():
            self.thumbs.clearSelection()
            item.setSelected(True)
            self.thumbs.setCurrentItem(item)

        sel = self.thumbs.selected_rows()
        if not sel:
            p = self.view.current_page
            if 0 <= p < self.doc.page_count:
                sel = [p]

        if not sel:
            return

        menu = QMenu(self)

        num_txt = f"{len(sel)} página{'s' if len(sel) > 1 else ''}"

        act_rot_cw = menu.addAction("Girar 90° a la derecha")
        act_rot_cw.triggered.connect(lambda: self._rotate_thumb_pages(sel, 90))

        act_rot_ccw = menu.addAction("Girar 90° a la izquierda")
        act_rot_ccw.triggered.connect(lambda: self._rotate_thumb_pages(sel, 270))

        menu.addSeparator()

        act_dup = menu.addAction(f"Duplicar {num_txt}")
        act_dup.triggered.connect(lambda: self._duplicate_thumb_pages(sel))

        act_del = menu.addAction(f"Eliminar {num_txt}")
        act_del.triggered.connect(lambda: self._delete_thumb_pages(sel))

        menu.addSeparator()

        last_p = sel[-1]
        act_blank = menu.addAction("Insertar página en blanco después")
        act_blank.triggered.connect(lambda: self._insert_blank_after(last_p))

        act_extract = menu.addAction(f"Extraer {num_txt} a nuevo PDF…")
        act_extract.triggered.connect(lambda: self._extract_thumb_pages(sel))

        menu.exec(self.thumbs.viewport().mapToGlobal(pos))

    def _rotate_thumb_pages(self, pages: list[int], angle: int):
        from ..Documentos import operations as ops
        self.run_edit(
            lambda d: ops.rotate_pages(d, pages, angle),
            select=pages,
            changed_pages=set(pages),
            refresh_bookmarks=False,
            refresh_comments=False,
            refresh_attachments=False,
            recheck_security=False,
        )

    def _duplicate_thumb_pages(self, pages: list[int]):
        from ..Documentos import operations as ops
        self.run_edit(
            lambda d: ops.duplicate_pages(d, pages),
            select=pages,
            refresh_attachments=False,
            recheck_security=False,
        )

    def _delete_thumb_pages(self, pages: list[int]):
        from ..Documentos import operations as ops
        if len(pages) >= self.doc.page_count:
            QMessageBox.warning(self, "No permitido", "No podés eliminar todas las páginas del documento.")
            return
        r = QMessageBox.question(
            self,
            "Eliminar páginas",
            f"¿Querés eliminar {len(pages)} página(s) seleccionada(s)? Podés deshacer con Ctrl+Z.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if r == QMessageBox.Yes:
            self.run_edit(
                lambda d: ops.delete_pages(d, pages),
                refresh_attachments=False,
                recheck_security=False,
            )

    def _insert_blank_after(self, page_idx: int):
        from ..Documentos import operations as ops
        target = page_idx + 1
        self.run_edit(
            lambda d: ops.insert_blank(d, target, like=page_idx),
            select=[target],
            goto=target,
            refresh_attachments=False,
            recheck_security=False,
        )

    def _extract_thumb_pages(self, pages: list[int]):
        if not self.confirm_pdf_rewrite():
            return
        from ..Documentos import operations as ops
        base = os.path.splitext(self.path)[0] if self.path else "documento"
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar páginas extraídas",
            f"{base}_paginas.pdf",
            "Documentos PDF (*.pdf)",
        )
        if out_path:
            ops.extract_pages(self.doc, pages, out_path)
            QMessageBox.information(
                self,
                "Páginas extraídas",
                f"Se han extraído {len(pages)} página(s) correctamente en:\n{out_path}",
            )

    # ------------------------------------------------------------------ datos
    def confirm_pdf_rewrite(self) -> bool:
        from ..Documentos.forms import document_has_signatures
        if not document_has_signatures(self.doc):
            return True
        return QMessageBox.warning(
            self, "Firma digital en el documento",
            "Esta operación reescribirá un PDF con firmas digitales. "
            "Las firmas existentes dejarán de ser válidas en el resultado. ¿Querés continuar?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) == QMessageBox.Yes

    @property
    def title(self) -> str:
        return ("• " if self.modified else "") + (os.path.basename(self.path) or "Sin título")

    def selected_pages(self) -> list[int]:
        rows = self.thumbs.selected_rows()
        return rows if rows else [self.view.current_page]

    def _on_side_tab_clicked(self, index: int):
        if index == self.side.currentIndex() and self.side.isVisible():
            self.toggle_sidebar()

    def toggle_sidebar(self):
        visible = not self.side.isVisible()
        self.side.setVisible(visible)
        if visible:
            sizes = self.splitter.sizes()
            if sizes and sizes[0] < 50:
                total = sum(sizes) if sum(sizes) > 0 else 1140
                self.splitter.setSizes([190, max(200, total - 190)])
            self.thumbs.doItemsLayout()

    def _sync_side_tabs(self):
        has_bm = self.bookmarks.topLevelItemCount() > 0
        self.side.setTabEnabled(1, has_bm)
        total_c = self.comments.comment_count
        self.side.setTabToolTip(2, f"Comentarios ({total_c})" if total_c else "Comentarios (0)")
        total_att = self.attachments.count()
        self.side.setTabToolTip(3, f"Archivos adjuntos ({total_att})" if total_att else "Archivos adjuntos (0)")
        if not has_bm and self.side.currentIndex() == 1:
            self.side.setCurrentIndex(0)

    # --------------------------------------------------------------- búsqueda
    def show_search(self, initial_text: str = ""):
        self.search_bar.show_and_focus(initial_text)
        if initial_text:
            self._on_search_text(initial_text)

    def _on_search_text(self, text: str):
        total = self.view.search(text)
        if total > 0:
            i, n = self.view.current_hit()
            self.search_bar.set_result_status(i, n)
        else:
            self.search_bar.set_result_status(0, 0)

    def _find_next(self):
        i, n = self.view.next_hit()
        self.search_bar.set_result_status(i, n)

    def _find_prev(self):
        i, n = self.view.prev_hit()
        self.search_bar.set_result_status(i, n)

    # --------------------------------------------------------------- edición
    @staticmethod
    def _clear_snapshots(snapshots: list[_DocSnapshot]) -> None:
        for s in snapshots:
            s.cleanup()
        snapshots.clear()

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def _serialize_doc_bytes(self) -> bytes:
        """Serializa el documento actual preservando su política de cifrado si fue autenticado (H04)."""
        from ..Documentos.document_io import serialize_pdf
        return serialize_pdf(self.doc)

    def run_edit(
        self,
        fn,
        select: list[int] | None = None,
        goto: int | None = None,
        *,
        changed_pages: set[int] | None = None,
        refresh_bookmarks: bool = True,
        refresh_comments: bool = True,
        refresh_attachments: bool = True,
        recheck_security: bool = True,
    ):
        """Aplica `fn(doc)` guardando una copia para deshacer. Si falla, restaura el documento."""
        snapshot = _DocSnapshot(self._serialize_doc_bytes())
        try:
            fn(self.doc)
        except Exception:
            self._load_bytes(snapshot.get_bytes())
            self._refresh()
            snapshot.cleanup()
            raise
        self._undo.append(snapshot)
        while len(self._undo) > UNDO_LIMIT:
            old_snap = self._undo.pop(0)
            old_snap.cleanup()
            if self._saved_undo_depth is not None:
                self._saved_undo_depth -= 1
                if self._saved_undo_depth < 0:
                    self._saved_undo_depth = None
        self._clear_snapshots(self._redo)
        self.modified = True
        self._source_bytes = None
        self._refresh(
            select,
            goto,
            changed_pages=changed_pages,
            refresh_bookmarks=refresh_bookmarks,
            refresh_comments=refresh_comments,
            refresh_attachments=refresh_attachments,
            recheck_security=recheck_security,
        )

    def mark_requires_full_rewrite(self) -> None:
        self.requires_full_rewrite = True

    def undo(self):
        if self._undo:
            snap = self._undo.pop()
            self._redo.append(_DocSnapshot(self._serialize_doc_bytes()))
            while len(self._redo) > UNDO_LIMIT:
                old_snap = self._redo.pop(0)
                old_snap.cleanup()
            self._load_bytes(snap.get_bytes())
            snap.cleanup()
            self.modified = self._saved_undo_depth != len(self._undo)
            self._source_bytes = None
            self._refresh()

    def redo(self):
        if self._redo:
            snap = self._redo.pop()
            self._undo.append(_DocSnapshot(self._serialize_doc_bytes()))
            while len(self._undo) > UNDO_LIMIT:
                old_snap = self._undo.pop(0)
                old_snap.cleanup()
                if self._saved_undo_depth is not None:
                    self._saved_undo_depth -= 1
                    if self._saved_undo_depth < 0:
                        self._saved_undo_depth = None
            self._load_bytes(snap.get_bytes())
            snap.cleanup()
            self.modified = self._saved_undo_depth != len(self._undo)
            self._source_bytes = None
            self._refresh()

    def _load_bytes(self, data: bytes):
        from ..Documentos.document_io import open_pdf
        new = open_pdf(data, self._auth_password)
        old = self.doc
        self.doc = new
        self.thumbs.doc = new
        self.view.doc = new
        self.attachments.doc = new
        old.close()

    def _refresh(
        self,
        select: list[int] | None = None,
        goto: int | None = None,
        *,
        changed_pages: set[int] | None = None,
        refresh_bookmarks: bool = True,
        refresh_comments: bool = True,
        refresh_attachments: bool = True,
        recheck_security: bool = True,
    ):
        # Una edición en la página visible no debe llevar el visor a su comienzo.
        target = goto if goto is not None else (select[0] if select else None)
        target_visible = target is not None and self.view.is_page_visible(target)
        self.view.reload(self.doc, changed_pages=changed_pages)
        if changed_pages is not None and self.thumbs.count() == self.doc.page_count:
            self.thumbs.invalidate_pages(changed_pages, select)
        else:
            self.thumbs.rebuild(select)
        if refresh_bookmarks:
            self.bookmarks.load(self.doc)
        if refresh_comments:
            self.comments.load(self.doc)
        if refresh_attachments:
            self.attachments.reload()
        if refresh_bookmarks or refresh_comments or refresh_attachments or changed_pages is None:
            self._sync_side_tabs()
        if recheck_security:
            self.check_security()
        if target is not None and not target_visible:
            self.view.goto_page(target)
        if not select:
            self.thumbs.select_page(self.view.current_page)
        self.edited.emit()

    def _on_order_changed(self, order: list[int], selected_rows: list[int]):
        from ..Documentos import operations as ops
        try:
            self.run_edit(
                lambda d: ops.reorder(d, order),
                select=selected_rows,
                refresh_attachments=False,
                recheck_security=False,
            )
        except Exception:  # noqa: BLE001
            self.thumbs.rebuild()

    # ---------------------------------------------------------------- guardar
    def save(self, path: str | None = None, *, incremental: bool = False):
        """Guarda de forma segura (temporal único propio + reemplazo, preservando cifrado y firmas sin editar)."""
        from ..Documentos.document_io import can_save_incrementally, save_pdf

        target = os.path.abspath(path or self.path)
        if not self.modified and self._source_bytes is not None:
            # H49: sin modificaciones, conservar representación binaria exacta (incluye /ByteRange firmados)
            target_dir = os.path.dirname(target) or "."
            os.makedirs(target_dir, exist_ok=True)
            fd, tmp = tempfile.mkstemp(
                prefix=f".{os.path.basename(target)}.",
                suffix=".tmp",
                dir=target_dir,
            )
            os.close(fd)
            own_tmp = True
            try:
                with open(tmp, "wb") as fh:
                    fh.write(self._source_bytes)
                os.replace(tmp, target)
                own_tmp = False
            finally:
                if own_tmp and os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
        elif incremental and can_save_incrementally(
            self.doc, target, requires_full_rewrite=self.requires_full_rewrite
        ):
            save_pdf(self.doc, target, incremental=True)
        else:
            garbage_level = 4 if self.requires_full_rewrite else 3
            save_pdf(self.doc, target, incremental=False, garbage=garbage_level, deflate=True)

        try:
            with open(target, "rb") as fh:
                self._source_bytes = fh.read()
        except Exception:
            pass
        self.path = path or self.path
        self.modified = False
        self._saved_undo_depth = len(self._undo)
        self.requires_full_rewrite = False
        self.edited.emit()

    def close_document(self):
        self.thumbs._timer.stop()
        self.view.detach_document()
        self._clear_snapshots(self._undo)
        self._clear_snapshots(self._redo)
        self.doc.close()
