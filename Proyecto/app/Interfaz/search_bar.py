"""Barra de búsqueda flotante moderna estilo navegador (Ctrl+F)."""
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QToolButton,
)

from .icons import lucide_icon


class FloatingSearchBar(QFrame):
    """Barra flotante compacta superpuesta sobre el visor."""

    findNext = Signal()
    findPrev = Signal()
    searchTextChanged = Signal(str)
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setObjectName("FloatingSearchBar")
        self.setAutoFillBackground(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(4)

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(200)
        self._debounce_timer.timeout.connect(lambda: self.searchTextChanged.emit(self.edit.text()))

        self.edit = QLineEdit()
        self.edit.setAccessibleName("Buscar texto en el PDF")
        self.edit.setPlaceholderText("Buscar en el PDF…")
        self.edit.textChanged.connect(self._on_text_changed)
        self.edit.returnPressed.connect(self._flush_and_next)

        self.lbl_count = QLabel("")
        self.lbl_count.setMinimumWidth(78)
        self.lbl_count.setAlignment(Qt.AlignCenter)

        self.btn_prev = QToolButton()
        self.btn_prev.setIcon(lucide_icon("chevron-up", 16))
        self.btn_prev.setAccessibleName("Coincidencia anterior")
        self.btn_prev.setToolTip("Buscar anterior (Shift+F3)")
        self.btn_prev.clicked.connect(self.findPrev.emit)

        self.btn_next = QToolButton()
        self.btn_next.setIcon(lucide_icon("chevron-down", 16))
        self.btn_next.setAccessibleName("Coincidencia siguiente")
        self.btn_next.setToolTip("Buscar siguiente (F3 o Enter)")
        self.btn_next.clicked.connect(self.findNext.emit)

        self.btn_close = QToolButton()
        self.btn_close.setIcon(lucide_icon("x", 16))
        self.btn_close.setAccessibleName("Cerrar búsqueda")
        self.btn_close.setToolTip("Cerrar búsqueda (Esc)")
        self.btn_close.clicked.connect(self.hide_bar)

        layout.addWidget(self.edit)
        layout.addWidget(self.lbl_count)
        layout.addWidget(self.btn_prev)
        layout.addWidget(self.btn_next)
        layout.addWidget(self.btn_close)

        self.hide()

    def _on_text_changed(self, text: str):
        if not text:
            self._debounce_timer.stop()
            self.searchTextChanged.emit("")
        else:
            self._debounce_timer.start()

    def _flush_and_next(self):
        if self._debounce_timer.isActive():
            self._debounce_timer.stop()
            self.searchTextChanged.emit(self.edit.text())
        self.findNext.emit()

    def reposition(self):
        parent = self.parentWidget()
        if parent is None:
            return
        self.adjustSize()
        margin = 12
        w = max(280, min(self.sizeHint().width(), max(220, parent.width() - margin * 2)))
        self.setFixedWidth(w)
        x = max(margin, parent.width() - w - margin)
        self.move(x, margin)

    def show_and_focus(self, initial_text: str = ""):
        if initial_text:
            self.edit.setText(initial_text)
        self.reposition()
        self.show()
        self.raise_()
        self.edit.setFocus()
        self.edit.selectAll()

    def hide_bar(self):
        self.hide()
        self.closed.emit()

    def set_result_status(self, current: int, total: int):
        if total <= 0:
            self.lbl_count.setText("Sin resultados" if self.edit.text().strip() else "")
        else:
            self.lbl_count.setText(f"{current} de {total}")
        self.reposition()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide_bar()
            event.accept()
        else:
            super().keyPressEvent(event)
