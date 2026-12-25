"""Pantalla de bienvenida y documentos recientes (Empty State minimalista)."""
import os

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QCursor, QFont
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from ..Infraestructura.settings_store import app_settings
from .icons import lucide_icon
from .visual_style import muted_text

KEY_RECENT_FILES = "recent_files"
MAX_RECENT_FILES = 8


def get_recent_files() -> list[str]:
    from ..Seguridad.privacy import is_private_mode
    if is_private_mode():
        return []
    settings = app_settings()
    val = settings.value(KEY_RECENT_FILES, [])
    if isinstance(val, str):
        return [val] if val else []
    if isinstance(val, list):
        return [str(p) for p in val if p and os.path.exists(str(p))]
    return []


def add_recent_file(file_path: str) -> None:
    from ..Seguridad.privacy import is_private_mode
    if is_private_mode():
        return
    if not file_path or not os.path.exists(file_path):
        return
    file_path = os.path.abspath(file_path)
    current = get_recent_files()
    if file_path in current:
        current.remove(file_path)
    current.insert(0, file_path)
    current = current[:MAX_RECENT_FILES]
    settings = app_settings()
    settings.setValue(KEY_RECENT_FILES, current)


def clear_recent_files() -> None:
    settings = app_settings()
    settings.setValue(KEY_RECENT_FILES, [])


class RecentFileItem(QWidget):
    """Fila para un documento reciente con nombre y ruta."""

    def __init__(self, file_path: str, parent=None):
        super().__init__(parent)
        self.file_path = file_path
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(12)

        self.icon_lbl = QLabel()
        self._apply_icon()

        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)

        name_lbl = QLabel(os.path.basename(file_path))
        name_font = QFont(self.font())
        name_font.setBold(True)
        name_lbl.setFont(name_font)
        name_lbl.setToolTip(os.path.basename(file_path))

        self.path_lbl = QLabel(os.path.dirname(file_path))
        self.path_lbl.setToolTip(os.path.dirname(file_path))
        self.path_lbl.setStyleSheet(f"color: {muted_text(self)};")

        text_layout.addWidget(name_lbl)
        text_layout.addWidget(self.path_lbl)

        layout.addWidget(self.icon_lbl)
        layout.addLayout(text_layout, 1)

    def _apply_icon(self):
        ic = lucide_icon("file", 18)
        if ic.isNull():
            ic = self.style().standardIcon(QStyle.SP_FileIcon)
        self.icon_lbl.setPixmap(ic.pixmap(18, 18))

    def refresh_theme(self):
        self._apply_icon()
        self.path_lbl.setStyleSheet(f"color: {muted_text(self)};")


class WelcomeWidget(QWidget):
    """Pantalla inicial visible cuando no hay documentos abiertos."""

    openFileRequested = Signal()
    openRecentRequested = Signal(str)
    combineRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self._init_ui()

    def _init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setObjectName("WelcomeScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        content = QWidget()
        main_layout = QVBoxLayout(content)
        main_layout.setAlignment(Qt.AlignCenter)
        main_layout.setContentsMargins(20, 20, 20, 20)

        card = QFrame()
        card.setMinimumWidth(440)
        card.setMaximumWidth(580)
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(16)
        card_layout.setContentsMargins(28, 28, 28, 28)

        # Encabezado
        header_layout = QVBoxLayout()
        header_layout.setAlignment(Qt.AlignCenter)
        header_layout.setSpacing(8)

        title_lbl = QLabel("Editor PDF Portable")
        title_font = QFont(self.font())
        base_pt = title_font.pointSizeF() if title_font.pointSizeF() > 0 else 10.0
        title_font.setPointSizeF(base_pt * 1.6)
        title_font.setBold(True)
        title_lbl.setFont(title_font)
        title_lbl.setAlignment(Qt.AlignCenter)

        self.sub_lbl = QLabel("Trabajá con tus PDF localmente, sin subir archivos.")
        self.sub_lbl.setStyleSheet(f"color: {muted_text(self)};")
        self.sub_lbl.setAlignment(Qt.AlignCenter)
        self.sub_lbl.setWordWrap(True)
        self.sub_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)

        header_layout.addWidget(title_lbl)
        header_layout.addWidget(self.sub_lbl)
        card_layout.addLayout(header_layout)

        # Zona central de acción
        self.drop_box = QFrame()
        self.drop_box.setObjectName("WelcomeDropZone")
        self.drop_box.setFrameShape(QFrame.StyledPanel)
        self.drop_box.setProperty("dragActive", False)
        drop_layout = QVBoxLayout(self.drop_box)
        drop_layout.setAlignment(Qt.AlignCenter)
        drop_layout.setSpacing(16)
        drop_layout.setContentsMargins(24, 24, 24, 24)

        drop_msg = QLabel("Arrastrá un PDF acá")
        drop_msg.setAlignment(Qt.AlignCenter)
        drop_layout.addWidget(drop_msg)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.setAlignment(Qt.AlignCenter)

        self.btn_open = QPushButton("Abrir archivo PDF…")
        self.btn_open.setObjectName("WelcomeOpen")
        self.btn_open.setCursor(QCursor(Qt.PointingHandCursor))
        self.btn_open.setMinimumHeight(34)
        self.btn_open.setToolTip("Abrir archivo PDF existente (Ctrl+O)")
        self.btn_open.clicked.connect(self.openFileRequested.emit)
        btn_row.addWidget(self.btn_open)

        self.btn_combine = QPushButton("Combinar archivos…")
        self.btn_combine.setObjectName("WelcomeCombine")
        self.btn_combine.setCursor(QCursor(Qt.PointingHandCursor))
        self.btn_combine.setMinimumHeight(34)
        self.btn_combine.setToolTip("Unir varios archivos PDF o imágenes en un solo documento (Ctrl+Shift+N)")
        self.btn_combine.clicked.connect(self.combineRequested.emit)
        btn_row.addWidget(self.btn_combine)

        self._apply_button_icons()

        drop_layout.addLayout(btn_row)
        card_layout.addWidget(self.drop_box)

        # Sección de archivos recientes
        self.recents_box = QWidget()
        self.recents_layout = QVBoxLayout(self.recents_box)
        self.recents_layout.setContentsMargins(0, 8, 0, 0)
        self.recents_layout.setSpacing(6)

        recents_header = QHBoxLayout()
        rec_title = QLabel("Documentos recientes")
        rec_font = QFont(self.font())
        rec_font.setBold(True)
        rec_title.setFont(rec_font)
        recents_header.addWidget(rec_title)

        recents_header.addStretch()
        btn_clear = QPushButton("Limpiar historial")
        btn_clear.setObjectName("WelcomeClearRecents")
        btn_clear.setAccessibleName("Limpiar historial de documentos recientes")
        btn_clear.setCursor(QCursor(Qt.PointingHandCursor))
        btn_clear.clicked.connect(self._on_clear_recents)
        recents_header.addWidget(btn_clear)

        self.recents_layout.addLayout(recents_header)

        self.recents_list = QListWidget()
        self.recents_list.setObjectName("WelcomeRecents")
        self.recents_list.setAccessibleName("Documentos recientes")
        self.recents_list.setSelectionMode(QListWidget.SingleSelection)
        self.recents_list.setMaximumHeight(240)
        self.recents_list.itemActivated.connect(self._on_recent_item)
        self.recents_list.itemClicked.connect(self._on_recent_item)
        self.recents_layout.addWidget(self.recents_list)

        card_layout.addWidget(self.recents_box)

        main_layout.addWidget(card)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self.refresh_recents()

    def _apply_button_icons(self):
        ic_open = lucide_icon("folder-open", 16)
        self.btn_open.setIcon(ic_open if not ic_open.isNull() else self.style().standardIcon(QStyle.SP_DialogOpenButton))
        ic_comb = lucide_icon("files", 16)
        self.btn_combine.setIcon(
            ic_comb if not ic_comb.isNull() else self.style().standardIcon(QStyle.SP_FileDialogDetailedView)
        )

    def refresh_theme(self):
        self.sub_lbl.setStyleSheet(f"color: {muted_text(self)};")
        self._apply_button_icons()
        for i in range(self.recents_list.count()):
            w = self.recents_list.itemWidget(self.recents_list.item(i))
            if isinstance(w, RecentFileItem):
                w.refresh_theme()

    def _set_drag_active(self, active: bool):
        self.drop_box.setProperty("dragActive", active)
        self.drop_box.style().unpolish(self.drop_box)
        self.drop_box.style().polish(self.drop_box)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            self._set_drag_active(True)
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_active(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._set_drag_active(False)
        if event.mimeData().hasUrls():
            pdfs = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile().lower().endswith(".pdf")]
            if pdfs:
                for p in pdfs:
                    self.openRecentRequested.emit(p)
                event.acceptProposedAction()
                return
        event.ignore()

    def refresh_recents(self):
        self.recents_list.clear()
        recents = get_recent_files()
        if not recents:
            self.recents_box.hide()
            return

        self.recents_box.show()
        for path in recents:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, path)
            widget = RecentFileItem(path)
            item.setSizeHint(QSize(0, 50))
            self.recents_list.addItem(item)
            self.recents_list.setItemWidget(item, widget)

    def _on_recent_item(self, item: QListWidgetItem):
        path = item.data(Qt.UserRole)
        if path:
            self.openRecentRequested.emit(path)

    def _on_clear_recents(self):
        clear_recent_files()
        self.refresh_recents()
