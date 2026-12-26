"""Herramientas por tarea y controles que se acomodan sin menús de desborde."""
import unicodedata

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QIcon, QKeySequence
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QStyle, QToolButton, QVBoxLayout, QWidget,
)

from .icons import lucide_icon

QKeySequenceFormat = QKeySequence.NativeText


class FlowLayout(QLayout):
    """Distribuye controles en tantas líneas como haga falta, conservando su tamaño."""
    def __init__(self, parent=None, margin=0, spacing=6):
        super().__init__(parent)
        self._items = []
        self.setContentsMargins(margin, margin, margin, margin)
        self.setSpacing(spacing)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _arrange(self, rect, measure):
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, line_height = area.x(), area.y(), 0
        for item in self._items:
            if item.widget() and item.widget().isHidden():
                continue
            size = item.sizeHint()
            if x + size.width() > area.right() + 1 and line_height:
                x, y, line_height = area.x(), y + line_height + self.spacing(), 0
            if not measure:
                item.setGeometry(QRect(QPoint(x, y), size))
            x += size.width() + self.spacing()
            line_height = max(line_height, size.height())
        return y + line_height - rect.y() + margins.bottom()


_BUTTON_ICON_MAP = {
    "Abrir": ("folder-open", QStyle.SP_DialogOpenButton),
    "Guardar": ("save", QStyle.SP_DialogSaveButton),
    "Deshacer": ("undo-2", QStyle.SP_ArrowBack),
    "Rehacer": ("redo-2", QStyle.SP_ArrowForward),
    "Buscar texto": ("search", QStyle.SP_FileDialogContentsView),
    "Panel lateral": ("panel-left", QStyle.SP_FileDialogDetailedView),
    "◀": ("chevron-left", QStyle.SP_ArrowLeft),
    "▶": ("chevron-right", QStyle.SP_ArrowRight),
    "Página anterior": ("chevron-left", QStyle.SP_ArrowLeft),
    "Página siguiente": ("chevron-right", QStyle.SP_ArrowRight),
    "－": ("minus", None),
    "＋": ("plus", None),
    "Ancho": ("move-horizontal", QStyle.SP_TitleBarMaxButton),
    "Ajustar ancho": ("move-horizontal", QStyle.SP_TitleBarMaxButton),
    "Página": ("maximize-2", QStyle.SP_TitleBarNormalButton),
    "Ajustar página": ("maximize-2", QStyle.SP_TitleBarNormalButton),
    "Seleccionar": ("mouse-pointer-2", None),
    "Editar texto": ("type", None),
    "Insertar imagen": ("image-plus", None),
    "Censurar": ("eye-off", None),
    "Mano": ("hand", None),
    "Buscar y censurar": ("search-x", None),
    "Seleccionar tabla": ("table-2", None),
}

_GROUP_ICON_MAP = {
    "Tablas": "table-2",
    "Anotar": "highlighter",
    "Páginas": "files",
    "Documento": "file-cog",
}


class ToolsPanel(QWidget):
    """Dos franjas compactas: navegación y herramientas, sin cinta de pestañas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ToolsPanel")
        self.setAccessibleName("Herramientas del documento")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 5)
        layout.setSpacing(3)
        self.quick = QWidget(self)
        self.quick_flow = QHBoxLayout(self.quick)
        self.quick_flow.setContentsMargins(0, 0, 0, 0)
        self.quick_flow.setSpacing(3)
        layout.addWidget(self.quick)
        self.tools = QWidget(self)
        self.tools_flow = FlowLayout(self.tools, spacing=4)
        layout.addWidget(self.tools)
        self.groups = {}
        self.current_group = "Editar"
        self._has_doc = True

    @staticmethod
    def button(action, parent=None, text=None):
        button = QToolButton(parent)
        button.setDefaultAction(action)
        button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        label = text or action.text().replace("&", "")
        button.setProperty("fullLabel", label)
        button.setAccessibleName(label)
        tip = action.statusTip() or action.toolTip() or action.text()
        shortcut = action.shortcut().toString(QKeySequenceFormat)
        is_nav_arrow = label in ("◀", "▶", "Página anterior", "Página siguiente")
        is_compact = is_nav_arrow or label in ("－", "＋", "☰")
        if is_compact:
            button.setProperty("iconOnly", True)
            button.setFixedSize(28, 28)
            if is_nav_arrow:
                button.setIconSize(QSize(14, 14))
        else:
            button.setMinimumHeight(28)

        def sync_label():
            if is_nav_arrow or label in ("－", "＋"):
                button.setText("")
            else:
                button.setText(label)
            entry = _BUTTON_ICON_MAP.get(label)
            if entry is not None:
                icon_name, fallback = entry
                ic = lucide_icon(icon_name, 16)
                if ic.isNull() and fallback is not None:
                    ic = button.style().standardIcon(fallback)
                if not ic.isNull():
                    button.setIcon(ic)
            button.setToolButtonStyle(
                Qt.ToolButtonIconOnly if button.property("iconOnly") else Qt.ToolButtonTextBesideIcon
            )
            button.setToolTip(tip + (f" ({shortcut})" if shortcut and shortcut not in tip else ""))

        action.changed.connect(sync_label)
        sync_label()
        return button

    def add_group(self, name, actions):
        menu = QMenu(self)
        self.groups[name] = menu
        entries = [entry if isinstance(entry, tuple) else (entry, None) for entry in actions]
        if name == "Editar":
            for action, label in entries:
                self.tools_flow.addWidget(self.button(action, self.tools, label))
            for action, _ in entries:
                menu.addAction(action)
        else:
            button = QToolButton(self.tools)
            button.setProperty("hasMenu", True)
            button.setMinimumHeight(28)
            button.setText(name)
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            if name in _GROUP_ICON_MAP:
                button.setProperty("groupIconName", _GROUP_ICON_MAP[name])
                ic = lucide_icon(_GROUP_ICON_MAP[name], 14)
                if not ic.isNull():
                    button.setIcon(ic)
            button.setAccessibleName(f"Herramientas de {name.lower()}")
            button.setToolTip(f"{name}: " + ", ".join(label or action.text() for action, label in entries))
            if name == "Tablas":
                primary, _label = entries[0]
                button.setDefaultAction(primary)
                primary.changed.connect(lambda: button.setText("Tablas"))
                button.setText("Tablas")
                button.setProperty("groupIconName", "table-2")
                ic = lucide_icon("table-2", 14)
                if not ic.isNull():
                    button.setIcon(ic)
                button.setPopupMode(QToolButton.MenuButtonPopup)
            else:
                button.setPopupMode(QToolButton.InstantPopup)
            for action, _ in entries:
                menu.addAction(action)
            button.setMenu(menu)
            self.tools_flow.addWidget(button)
        self._resize_current()

    def set_document_open(self, has_doc: bool):
        self._has_doc = has_doc
        self.tools.setVisible(has_doc)
        for i in range(self.quick_flow.count()):
            w = self.quick_flow.itemAt(i).widget()
            if w is None:
                continue
            keep_visible = (
                w.objectName() == "BtnMain"
                or w.property("fullLabel") == "Abrir"
            )
            w.setVisible(has_doc or keep_visible)
        self._resize_current()

    def refresh_icons(self):
        for btn in self.findChildren(QToolButton):
            label = btn.property("fullLabel")
            if label and label in _BUTTON_ICON_MAP:
                icon_name, fallback = _BUTTON_ICON_MAP[label]
                ic = lucide_icon(icon_name, 16)
                if ic.isNull() and fallback is not None:
                    ic = btn.style().standardIcon(fallback)
                if not ic.isNull():
                    btn.setIcon(ic)
            elif btn.objectName() == "BtnMain":
                ic = lucide_icon("file", 16)
                btn.setIcon(ic if not ic.isNull() else btn.style().standardIcon(QStyle.SP_FileIcon))
            g_icon = btn.property("groupIconName")
            if g_icon and self.width() - 16 >= 800:
                ic = lucide_icon(g_icon, 14)
                if not ic.isNull():
                    btn.setIcon(ic)

    def choose(self, name):
        if name in self.groups:
            self.current_group = name

    def _resize_current(self):
        available = max(1, self.width() - 16)
        compact = available < 1100
        for button in self.quick.findChildren(QToolButton):
            label = button.property("fullLabel")
            if label:
                only = label in ("Deshacer", "Rehacer") or compact and label in (
                    "Abrir", "Guardar", "Buscar texto", "Panel lateral", "Ancho", "Página", "Ajustar ancho", "Ajustar página"
                )
                button.setProperty("iconOnly", only)
                button.setToolButtonStyle(
                    Qt.ToolButtonIconOnly if only else Qt.ToolButtonTextBesideIcon
                )
        for button in self.tools.findChildren(QToolButton):
            g_icon = button.property("groupIconName")
            if g_icon:
                if available < 800:
                    button.setIcon(QIcon())
                    button.setToolButtonStyle(Qt.ToolButtonTextOnly)
                else:
                    ic = lucide_icon(g_icon, 14)
                    if not ic.isNull():
                        button.setIcon(ic)
                    button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.quick.setFixedHeight(34)
        if self._has_doc:
            self.tools.setFixedHeight(max(32, self.tools_flow.heightForWidth(available)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_current()


class ToolFinder(QDialog):
    def __init__(self, actions, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Buscar herramienta")
        self.resize(540, 420)
        self.chosen_action = None
        self.actions = list(dict.fromkeys(actions))
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setAccessibleName("Nombre de la herramienta")
        self.search.setPlaceholderText("Ej.: rotar, OCR, texto, comprimir…")
        self.items = QListWidget()
        self.items.setAccessibleName("Herramientas disponibles")
        layout.addWidget(self.search)
        layout.addWidget(self.items)
        buttons = QDialogButtonBox()
        self.btn_use = buttons.addButton("Usar", QDialogButtonBox.AcceptRole)
        self.btn_cancel = buttons.addButton("Cancelar", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self._pick)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._pick)
        self.items.itemActivated.connect(self._pick)
        self._filter("")
        self.search.setFocus()

    @staticmethod
    def _normal(text):
        return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn")

    @staticmethod
    def _display_label(action):
        clean = action.text().replace("&", "").strip()
        if len(clean) <= 2:
            fallback = (action.statusTip() or action.toolTip() or clean).strip()
            if fallback:
                return fallback
        return clean

    def _filter(self, query):
        self.items.clear()
        q = self._normal(query)
        for action in self.actions:
            display = self._display_label(action)
            if q not in self._normal(display + " " + action.text() + " " + action.toolTip()):
                continue
            shortcut = action.shortcut().toString(QKeySequenceFormat)
            label = display + (f"    {shortcut}" if shortcut else "")
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, action)
            if not action.isEnabled():
                item.setFlags(item.flags() & ~Qt.ItemIsEnabled)
            self.items.addItem(item)
        if self.items.count() == 0:
            empty = QListWidgetItem("Sin coincidencias")
            empty.setFlags(Qt.NoItemFlags)
            self.items.addItem(empty)
            return
        for i in range(self.items.count()):
            if self.items.item(i).flags() & Qt.ItemIsEnabled:
                self.items.setCurrentRow(i)
                break

    def _pick(self, *_):
        item = self.items.currentItem()
        if item and item.flags() & Qt.ItemIsEnabled:
            self.chosen_action = item.data(Qt.UserRole)
            self.accept()
