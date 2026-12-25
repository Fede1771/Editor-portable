"""Diálogos de las operaciones de páginas."""
from __future__ import annotations

import os

from PySide6.QtCore import QSize, QStandardPaths, Qt
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QRadioButton, QScrollArea, QSlider, QSpinBox,
    QTextEdit, QVBoxLayout, QWidget,
)

from ..Documentos import operations as ops
from .visual_style import muted_text


class PageScopeBox(QGroupBox):
    """Selector 'Aplicar a': páginas seleccionadas, todas o un rango."""

    def __init__(self, parent=None, total_pages: int | None = None, selected_pages: list[int] | None = None):
        super().__init__("Aplicar a", parent)
        self.r_sel = QRadioButton("Páginas seleccionadas")
        self.r_all = QRadioButton("Todas las páginas")
        self.r_range = QRadioButton("Rango:")
        self.r_sel.setChecked(True)
        self.range_edit = QLineEdit()
        self.range_edit.setPlaceholderText("ej: 1-3, 5, 8-")
        self.range_edit.setEnabled(False)
        self.r_range.toggled.connect(self.range_edit.setEnabled)
        self.set_counts(total_pages, selected_pages)
        lay = QVBoxLayout(self)
        lay.addWidget(self.r_sel)
        lay.addWidget(self.r_all)
        row = QHBoxLayout()
        row.addWidget(self.r_range)
        row.addWidget(self.range_edit)
        lay.addLayout(row)

    def set_counts(self, total_pages: int | None = None, selected_pages: list[int] | None = None):
        if selected_pages:
            uniq = sorted(set(selected_pages))
            if len(uniq) == 1:
                self.r_sel.setText(f"Páginas seleccionadas (pág. {uniq[0] + 1})")
            else:
                self.r_sel.setText(f"Páginas seleccionadas ({len(uniq)})")
        else:
            self.r_sel.setText("Páginas seleccionadas")
        self.r_all.setText(f"Todas las páginas ({total_pages})" if total_pages else "Todas las páginas")

    def pages(self, total: int, selected: list[int]) -> list[int]:
        if self.r_all.isChecked():
            return list(range(total))
        if self.r_range.isChecked():
            return ops.parse_ranges(self.range_edit.text(), total)
        return sorted(set(selected))


class _BaseDialog(QDialog):
    def __init__(self, title: str, parent=None, accept_label: str = "Aplicar",
                 destructive: bool = False, doc_context: str = ""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(380)
        self.outer = QVBoxLayout(self)
        if doc_context:
            ctx_lbl = QLabel(doc_context)
            ctx_lbl.setStyleSheet(f"color: {muted_text(self)};")
            ctx_lbl.setWordWrap(True)
            self.outer.addWidget(ctx_lbl)
        self.form = QFormLayout()
        self.outer.addLayout(self.form)
        self.buttons = QDialogButtonBox()
        self.btn_accept = self.buttons.addButton(accept_label, QDialogButtonBox.AcceptRole)
        self.btn_cancel = self.buttons.addButton("Cancelar", QDialogButtonBox.RejectRole)
        if destructive:
            self.btn_accept.setProperty("destructive", True)
        self.buttons.accepted.connect(self._try_accept)
        self.buttons.rejected.connect(self.reject)

    def finish(self):
        self.outer.addWidget(self.buttons)

    def _validate(self) -> bool:
        return True

    def _try_accept(self):
        try:
            if not self._validate():
                return
        except ValueError as exc:
            QMessageBox.warning(self, "Datos no válidos", str(exc))
            return
        self.accept()


class _ColorButton(QPushButton):
    def __init__(self, color: QColor, parent=None):
        super().__init__(parent)
        self.color = color
        self._refresh()
        self.clicked.connect(self._pick)

    def _refresh(self):
        lum = 0.299 * self.color.red() + 0.587 * self.color.green() + 0.114 * self.color.blue()
        fg = "#FFFFFF" if lum < 128 else "#111111"
        self.setStyleSheet(
            f"background-color: {self.color.name()}; color: {fg}; "
            f"border: 1px solid palette(mid); border-radius: 4px; padding: 3px 8px; min-height: 22px;"
        )
        self.setText(self.color.name().upper())

    def _pick(self):
        c = QColorDialog.getColor(self.color, self, "Elegir color")
        if c.isValid():
            self.color = c
            self._refresh()

    def rgb(self) -> tuple[float, float, float]:
        return (self.color.redF(), self.color.greenF(), self.color.blueF())


class CropDialog(_BaseDialog):
    def __init__(self, parent=None, total_pages: int | None = None, selected_pages: list[int] | None = None):
        super().__init__("Recortar páginas", parent, accept_label="Recortar")
        self.spins = {}
        for key, label in (("left", "Izquierda"), ("top", "Arriba"),
                           ("right", "Derecha"), ("bottom", "Abajo")):
            s = QDoubleSpinBox()
            s.setRange(0, 500)
            s.setDecimals(1)
            s.setSuffix(" mm")
            self.spins[key] = s
            self.form.addRow(f"Margen {label.lower()}:", s)
        self.scope = PageScopeBox(total_pages=total_pages, selected_pages=selected_pages)
        self.outer.addWidget(self.scope)
        self.finish()

    def margins_pt(self) -> dict[str, float]:
        return {k: s.value() * 72 / 25.4 for k, s in self.spins.items()}

    def _validate(self):
        if not any(s.value() > 0 for s in self.spins.values()):
            raise ValueError("Indicá al menos un margen mayor que cero.")
        return True


class WatermarkDialog(_BaseDialog):
    def __init__(self, parent=None, total_pages: int | None = None, selected_pages: list[int] | None = None):
        super().__init__("Marca de agua", parent, accept_label="Aplicar marca de agua")
        self.text = QLineEdit("CONFIDENCIAL")
        self.size = QSpinBox()
        self.size.setRange(8, 400)
        self.size.setValue(72)
        self.angle = QSpinBox()
        self.angle.setRange(-180, 180)
        self.angle.setValue(45)
        self.angle.setSuffix("°")
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(5, 100)
        self.opacity.setValue(25)
        self.opacity_lbl = QLabel("25%")
        self.opacity.valueChanged.connect(lambda v: self.opacity_lbl.setText(f"{v}%"))
        op_row = QHBoxLayout()
        op_row.addWidget(self.opacity)
        op_row.addWidget(self.opacity_lbl)
        self.color = _ColorButton(QColor(200, 0, 0))
        self.behind = QCheckBox("Colocar detrás del contenido")
        self.form.addRow("Texto:", self.text)
        self.form.addRow("Tamaño:", self.size)
        self.form.addRow("Ángulo:", self.angle)
        self.form.addRow("Opacidad:", op_row)
        self.form.addRow("Color:", self.color)
        self.form.addRow("", self.behind)
        self.scope = PageScopeBox(total_pages=total_pages, selected_pages=selected_pages)
        self.outer.addWidget(self.scope)
        self.finish()

    def _validate(self):
        if not self.text.text().strip():
            raise ValueError("Escribí el texto de la marca de agua.")
        return True


class HeaderFooterDialog(_BaseDialog):
    def __init__(self, parent=None, total_pages: int | None = None, selected_pages: list[int] | None = None):
        super().__init__("Encabezado, pie y numeración", parent, accept_label="Aplicar")
        self.text = QLineEdit("Página {n} de {total}")
        self.position = QComboBox()
        self.position.addItems(list(ops.POSITIONS))
        self.position.setCurrentText("Abajo al centro")
        self.size = QSpinBox()
        self.size.setRange(6, 72)
        self.size.setValue(11)
        self.start = QSpinBox()
        self.start.setRange(0, 999999)
        self.start.setValue(1)
        self.digits = QSpinBox()
        self.digits.setRange(1, 12)
        self.digits.setValue(6)
        self.color = _ColorButton(QColor(0, 0, 0))
        self.form.addRow("Texto:", self.text)
        hint = QLabel("Variables: {n} número, {total} total de páginas, {bates} número Bates")
        hint.setStyleSheet(f"color: {muted_text(self)};")
        hint.setWordWrap(True)
        self.form.addRow("", hint)
        self.form.addRow("Posición:", self.position)
        self.form.addRow("Tamaño:", self.size)
        self.form.addRow("Número inicial:", self.start)
        self.form.addRow("Dígitos Bates:", self.digits)
        self.form.addRow("Color:", self.color)
        self.scope = PageScopeBox(total_pages=total_pages, selected_pages=selected_pages)
        self.scope.r_all.setChecked(True)
        self.outer.addWidget(self.scope)
        self.finish()

    def _validate(self):
        if not self.text.text().strip():
            raise ValueError("Escribí el texto.")
        return True


class SplitDialog(_BaseDialog):
    MODES = ["Cada N páginas", "Por rangos", "Por marcadores de primer nivel"]

    def __init__(self, total: int, has_bookmarks: bool, parent=None):
        super().__init__("Dividir documento", parent, accept_label="Dividir")
        self.total = total
        self.mode = QComboBox()
        self.mode.addItems(self.MODES)
        if not has_bookmarks:
            self.mode.model().item(2).setEnabled(False)
        self.count = QSpinBox()
        self.count.setRange(1, max(1, total))
        self.count.setValue(1)
        self.ranges = QLineEdit()
        self.ranges.setPlaceholderText("ej: 1-3; 4-6; 7-")
        self.folder = QLineEdit()
        browse = QPushButton("Examinar…")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.folder)
        row.addWidget(browse)
        self.form.addRow("Dividir:", self.mode)
        self.form.addRow("Páginas por parte:", self.count)
        self.form.addRow("Rangos:", self.ranges)
        self.form.addRow("Carpeta de salida:", row)
        self.mode.currentIndexChanged.connect(self._sync)
        self._sync()
        self.finish()

    def _sync(self):
        i = self.mode.currentIndex()
        self.count.setEnabled(i == 0)
        self.ranges.setEnabled(i == 1)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Carpeta de salida", self.folder.text())
        if d:
            self.folder.setText(d)

    def _validate(self):
        if not self.folder.text().strip():
            raise ValueError("Elegí una carpeta de salida.")
        if self.mode.currentIndex() == 1:
            for chunk in [c for c in self.ranges.text().replace("|", ";").split(";") if c.strip()]:
                ops.parse_ranges(chunk, self.total)
            if not self.ranges.text().strip():
                raise ValueError("Indicá los rangos (separá las partes con ';').")
        return True


class CombineDialog(_BaseDialog):
    """Lista ordenable de archivos para combinar en un PDF."""

    def __init__(self, files: list[str] | None = None, parent=None):
        super().__init__("Combinar archivos en un único PDF", parent, accept_label="Combinar")
        self.setMinimumSize(560, 460)
        from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem
        self._Item = QListWidgetItem
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.outer.insertWidget(0, QLabel("Archivos a combinar (PDF o imágenes). "
                                          "Arrastrá para cambiar el orden:"))
        self.outer.insertWidget(1, self.list, 1)

        row = QHBoxLayout()
        for text, slot in (("Agregar…", self._add), ("Quitar", self._remove),
                           ("Subir", lambda: self._move(-1)), ("Bajar", lambda: self._move(1))):
            b = QPushButton(text)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        self.outer.insertLayout(2, row)

        self.image_mode = QComboBox()
        for label in ops_image_modes():
            self.image_mode.addItem(label)
        self.bookmarks = QCheckBox("Crear un marcador por cada archivo")
        self.bookmarks.setChecked(True)
        self.form.addRow("Tamaño de página para imágenes:", self.image_mode)
        self.form.addRow("", self.bookmarks)
        self.finish()
        for f in files or []:
            self._append(f)

    def _append(self, path: str):
        from ..Documentos import creation
        if creation.classify(path) is None:
            return
        item = self._Item(path)
        item.setToolTip(path)
        self.list.addItem(item)

    def _add(self):
        from ..Documentos import creation
        docs = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or os.path.expanduser("~")
        paths, _ = QFileDialog.getOpenFileNames(self, "Agregar archivos", docs, creation.file_filter())
        for p in paths:
            self._append(p)

    def _remove(self):
        for item in self.list.selectedItems():
            self.list.takeItem(self.list.row(item))

    def _move(self, direction: int):
        rows = sorted(self.list.row(i) for i in self.list.selectedItems())
        if not rows:
            return
        if direction < 0 and rows[0] == 0 or direction > 0 and rows[-1] == self.list.count() - 1:
            return
        for r in (rows if direction < 0 else reversed(rows)):
            item = self.list.takeItem(r)
            self.list.insertItem(r + direction, item)
            item.setSelected(True)

    def files(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())]

    def mode(self) -> str:
        from ..Documentos import creation
        return creation.IMAGE_MODES[self.image_mode.currentText()]

    def _validate(self):
        if not self.files():
            raise ValueError("Agregá al menos un archivo.")
        return True


def ops_image_modes() -> list[str]:
    from ..Documentos import creation
    return list(creation.IMAGE_MODES)



class TextEditDialog(_BaseDialog):
    """Diálogo para editar texto existente o insertar uno nuevo."""

    def __init__(
        self,
        default_text: str = "",
        fontsize: float = 12.0,
        fontname: str = "helv",
        color: tuple[float, float, float] = (0.0, 0.0, 0.0),
        is_editing: bool = False,
        align: int = 0,
        parent=None,
    ):
        title = "Editar texto existente" if is_editing else "Insertar texto en el PDF"
        super().__init__(title, parent, accept_label="Guardar texto" if is_editing else "Insertar texto")
        self.setMinimumWidth(500)
        self.is_editing = is_editing
        from PySide6.QtWidgets import QLabel, QTextEdit, QDoubleSpinBox
        import pymupdf as fitz

        self.text_edit = QTextEdit()
        self.text_edit.setPlainText(default_text)
        self.text_edit.setPlaceholderText("Escribí el texto aquí...")
        self.text_edit.setMinimumHeight(120)

        # Parsear familia, negrita y cursiva a partir del código de fuente
        fn_l = (fontname or "helv").lower()
        if fn_l.startswith("co"):
            family = "cour"
        elif fn_l.startswith("ti"):
            family = "tiro"
        else:
            family = "helv"

        is_bold = fn_l in ("hebo", "hebi", "tibo", "tibi", "cobo", "cobi")
        is_italic = fn_l in ("heit", "hebi", "tiit", "tibi", "coit", "cobi")

        self.font_combo = QComboBox()
        self.font_combo.addItem("Helvetica (Sans-Serif / Arial)", "helv")
        self.font_combo.addItem("Times Roman (Serif)", "tiro")
        self.font_combo.addItem("Courier (Monoespaciada)", "cour")

        idx = self.font_combo.findData(family)
        if idx >= 0:
            self.font_combo.setCurrentIndex(idx)

        self.chk_bold = QCheckBox("Negrita")
        self.chk_bold.setChecked(is_bold)
        self.chk_italic = QCheckBox("Cursiva")
        self.chk_italic.setChecked(is_italic)

        font_row = QHBoxLayout()
        font_row.addWidget(self.font_combo, 2)
        font_row.addWidget(self.chk_bold, 1)
        font_row.addWidget(self.chk_italic, 1)

        self.size_spin = QDoubleSpinBox()
        self.size_spin.setRange(4.0, 144.0)
        self.size_spin.setSingleStep(0.5)
        self.size_spin.setDecimals(1)
        self.size_spin.setValue(max(4.0, float(fontsize)))
        self.size_spin.setSuffix(" pt")

        qc = QColor.fromRgbF(
            max(0.0, min(1.0, color[0])),
            max(0.0, min(1.0, color[1])),
            max(0.0, min(1.0, color[2])),
        )
        self.color_btn = _ColorButton(qc)

        self.align_combo = QComboBox()
        self.align_combo.addItem("Izquierda", fitz.TEXT_ALIGN_LEFT)
        self.align_combo.addItem("Centrado", fitz.TEXT_ALIGN_CENTER)
        self.align_combo.addItem("Derecha", fitz.TEXT_ALIGN_RIGHT)

        align_idx = self.align_combo.findData(align)
        if align_idx >= 0:
            self.align_combo.setCurrentIndex(align_idx)

        self.form.addRow("Texto:", self.text_edit)
        self.form.addRow("Tipografía y estilo:", font_row)
        self.form.addRow("Tamaño:", self.size_spin)
        self.form.addRow("Color:", self.color_btn)
        self.form.addRow("Alineación:", self.align_combo)

        if is_editing:
            self.chk_autofit = QCheckBox("Ajustar automáticamente al recuadro (evita desbordes)")
            self.chk_autofit.setChecked(True)
            self.form.addRow("", self.chk_autofit)

            hint = QLabel("Formato detectado del texto seleccionado (tipografía, tamaño, color y alineación).")
            hint.setStyleSheet(f"color: {muted_text(self)};")
            hint.setWordWrap(True)
            self.form.addRow("", hint)
        else:
            self.chk_autofit = None

        self.finish()

    def get_values(self) -> tuple[str, str, float, tuple[float, float, float], bool, int]:
        family = self.font_combo.currentData() or "helv"
        b = self.chk_bold.isChecked()
        it = self.chk_italic.isChecked()
        if family == "tiro":
            font_code = "tibi" if (b and it) else ("tibo" if b else ("tiit" if it else "tiro"))
        elif family == "cour":
            font_code = "cobi" if (b and it) else ("cobo" if b else ("coit" if it else "cour"))
        else:
            font_code = "hebi" if (b and it) else ("hebo" if b else ("heit" if it else "helv"))

        autofit = self.chk_autofit.isChecked() if self.chk_autofit else False
        align = self.align_combo.currentData() if self.align_combo else 0
        return (
            self.text_edit.toPlainText(),
            font_code,
            float(self.size_spin.value()),
            self.color_btn.rgb(),
            autofit,
            align,
        )

    def _validate(self) -> bool:
        if not self.is_editing and not self.text_edit.toPlainText().strip():
            raise ValueError("El texto no puede estar vacío.")
        return True


class FindRedactDialog(_BaseDialog):
    """Buscar una palabra o frase y censurarla permanentemente."""

    def __init__(self, default_phrase: str = "", parent=None,
                 total_pages: int | None = None, selected_pages: list[int] | None = None):
        super().__init__("Buscar y censurar texto", parent, accept_label="Censurar", destructive=True)
        self.phrase_edit = QLineEdit(default_phrase)
        self.phrase_edit.setPlaceholderText("ej: Confidencial, DNI, etc.")
        self.color_btn = _ColorButton(QColor(0, 0, 0))
        self.scope = PageScopeBox(total_pages=total_pages, selected_pages=selected_pages)
        self.scope.r_all.setChecked(True)

        self.form.addRow("Palabra / frase a censurar:", self.phrase_edit)
        self.form.addRow("Color del bloque:", self.color_btn)
        self.outer.addWidget(self.scope)
        self.finish()

    def phrase(self) -> str:
        return self.phrase_edit.text().strip()

    def fill_color(self) -> tuple[float, float, float]:
        return self.color_btn.rgb()

    def _validate(self) -> bool:
        if not self.phrase():
            raise ValueError("Ingresá la palabra o frase a censurar.")
        return True


class AddLinkDialog(_BaseDialog):
    """Diálogo para agregar un enlace hipervínculo o salto de página."""

    def __init__(self, total_pages: int = 1, parent=None):
        super().__init__("Insertar enlace", parent, accept_label="Insertar enlace")
        self.r_url = QRadioButton("Enlace a página web (URL)")
        self.r_page = QRadioButton("Saltar a página del documento")
        self.r_url.setChecked(True)

        self.url_edit = QLineEdit("https://")
        self.page_spin = QSpinBox()
        self.page_spin.setRange(1, max(1, total_pages))
        self.page_spin.setValue(1)
        self.page_spin.setEnabled(False)

        self.r_url.toggled.connect(lambda on: self.url_edit.setEnabled(on))
        self.r_page.toggled.connect(lambda on: self.page_spin.setEnabled(on))

        self.form.addRow(self.r_url)
        self.form.addRow("Dirección URL:", self.url_edit)
        self.form.addRow(self.r_page)
        self.form.addRow("Página de destino:", self.page_spin)
        self.finish()

    def is_url(self) -> bool:
        return self.r_url.isChecked()

    def uri(self) -> str:
        return self.url_edit.text().strip()

    def target_page(self) -> int:
        return self.page_spin.value() - 1

    def _validate(self) -> bool:
        if self.is_url() and not self.uri():
            raise ValueError("Ingresá una dirección URL válida.")
        return True



class OcrDialog(_BaseDialog):
    """Diálogo para configurar el reconocimiento de texto (OCR)."""

    def __init__(self, parent=None, total_pages: int | None = None, selected_pages: list[int] | None = None):
        super().__init__("Reconocimiento de texto (OCR)", parent, accept_label="Ejecutar OCR")
        from ..OCR import ocr
        self.lang_combo = QComboBox()
        langs = ocr.get_available_languages()
        for name, code in langs.items():
            self.lang_combo.addItem(name, code)
        spa_idx = self.lang_combo.findData("spa")
        if spa_idx >= 0:
            self.lang_combo.setCurrentIndex(spa_idx)

        self.dpi_combo = QComboBox()
        self.dpi_combo.addItem("Máxima precisión y nitidez (300 DPI)", 300)
        self.dpi_combo.addItem("Alta calidad (200 DPI)", 200)
        self.dpi_combo.addItem("Estándar (150 DPI)", 150)
        self.dpi_combo.setCurrentIndex(0)

        self.form.addRow("Idioma del documento:", self.lang_combo)
        self.form.addRow("Resolución de escaneo:", self.dpi_combo)

        self.chk_preprocess = QCheckBox("Mejorar escaneo antes de OCR (enderezar y limpiar fondo)")
        self.chk_preprocess.setChecked(True)
        self.chk_verify = QCheckBox("Revisar texto reconocido antes de aplicar")
        self.chk_verify.setChecked(False)
        self.outer.addWidget(self.chk_preprocess)
        self.outer.addWidget(self.chk_verify)

        self.scope = PageScopeBox(total_pages=total_pages, selected_pages=selected_pages)
        self.scope.r_all.setChecked(True)
        self.outer.addWidget(self.scope)
        self.finish()

    def language(self) -> str:
        return self.lang_combo.currentData()

    def dpi(self) -> int:
        return self.dpi_combo.currentData()

    def preprocess(self) -> bool:
        return self.chk_preprocess.isChecked()

    def verify_before_apply(self) -> bool:
        return self.chk_verify.isChecked()


class ConvertImagesDialog(_BaseDialog):
    """Diálogo para exportar páginas a imágenes PNG o JPG."""

    def __init__(self, parent=None, total_pages: int | None = None, selected_pages: list[int] | None = None):
        super().__init__("Exportar páginas a imágenes", parent, accept_label="Exportar imágenes")
        self.fmt_combo = QComboBox()
        self.fmt_combo.addItem("PNG (Sin pérdida / Máxima nitidez)", "png")
        self.fmt_combo.addItem("JPEG (Comprimido / Menor peso)", "jpg")

        self.dpi_combo = QComboBox()
        self.dpi_combo.addItem("Pantalla (150 DPI)", 150)
        self.dpi_combo.addItem("Impresión estándar (200 DPI)", 200)
        self.dpi_combo.addItem("Alta definición (300 DPI)", 300)
        self.dpi_combo.setCurrentIndex(1)

        self.folder_edit = QLineEdit()
        browse_btn = QPushButton("Examinar…")
        browse_btn.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.folder_edit)
        row.addWidget(browse_btn)

        self.form.addRow("Formato de imagen:", self.fmt_combo)
        self.form.addRow("Resolución:", self.dpi_combo)
        self.form.addRow("Carpeta de destino:", row)

        self.scope = PageScopeBox(total_pages=total_pages, selected_pages=selected_pages)
        self.scope.r_all.setChecked(True)
        self.outer.addWidget(self.scope)
        self.finish()

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Carpeta de destino")
        if d:
            self.folder_edit.setText(d)

    def format(self) -> str:
        return self.fmt_combo.currentData()

    def dpi(self) -> int:
        return self.dpi_combo.currentData()

    def folder(self) -> str:
        return self.folder_edit.text().strip()

    def _validate(self) -> bool:
        if not self.folder():
            raise ValueError("Elegí una carpeta de destino.")
        return True


class CompressPdfDialog(_BaseDialog):
    """Diálogo de compresión con perfiles claros y tamaño actual."""

    def __init__(self, current_doc_title: str = "", current_size_bytes: int = 0, parent=None):
        super().__init__(
            "Comprimir PDF",
            parent,
            accept_label="Comprimir",
            doc_context=f"Documento: {current_doc_title}" if current_doc_title else "",
        )
        self.setMinimumWidth(500)

        if current_size_bytes > 0:
            if current_size_bytes >= 1024 * 1024:
                size_str = f"{current_size_bytes / (1024 * 1024):.2f} MB"
            else:
                size_str = f"{current_size_bytes / 1024:.1f} KB"
            lbl_size = QLabel(f"Tamaño actual: <b>{size_str}</b>")
            self.form.addRow(lbl_size)

        grp_profiles = QGroupBox("Perfiles de compresión")
        grp_lay = QVBoxLayout(grp_profiles)
        grp_lay.setSpacing(6)

        self.btn_group = QButtonGroup(self)

        def _add_profile(title: str, desc: str | None, pid: int) -> QRadioButton:
            rb = QRadioButton(title)
            f = rb.font()
            f.setBold(True)
            rb.setFont(f)
            self.btn_group.addButton(rb, pid)
            grp_lay.addWidget(rb)
            if desc:
                lbl = QLabel(desc)
                lbl.setWordWrap(True)
                lbl.setContentsMargins(22, 0, 0, 4)
                lbl.setStyleSheet(f"color: {muted_text(self)};")
                lbl.mousePressEvent = lambda _e, target=rb: target.setChecked(True)
                grp_lay.addWidget(lbl)
            return rb

        self.rb_standard = _add_profile(
            "Equilibrado (Recomendado)",
            "Buen balance entre peso y nitidez (180 DPI, calidad 80%).",
            1,
        )
        self.rb_email = _add_profile(
            "Ligero para correo (< 5 MB)",
            "Compresión alta para enviar por email sin rebotar (130 DPI, calidad 65%).",
            2,
        )
        self.rb_high = _add_profile(
            "Alta nitidez / impresión",
            "Conserva el detalle de fotos, firmas y gráficos (300 DPI, calidad 92%).",
            3,
        )
        self.rb_custom = _add_profile("Personalizado", None, 4)

        self.rb_standard.setChecked(True)
        self.form.addRow(grp_profiles)

        # Panel de ajustes personalizados (se muestra si rb_custom está seleccionado)
        self.custom_box = QWidget()
        custom_lay = QFormLayout(self.custom_box)
        custom_lay.setContentsMargins(15, 0, 15, 0)

        self.custom_quality = QSlider(Qt.Horizontal)
        self.custom_quality.setRange(40, 95)
        self.custom_quality.setValue(80)
        self.custom_q_lbl = QLabel("80%")
        self.custom_quality.valueChanged.connect(lambda v: self.custom_q_lbl.setText(f"{v}%"))
        row_q = QHBoxLayout()
        row_q.addWidget(self.custom_quality)
        row_q.addWidget(self.custom_q_lbl)
        custom_lay.addRow("Calidad JPEG:", row_q)

        self.custom_dpi = QComboBox()
        self.custom_dpi.addItem("96 DPI (Web ligero)", 96)
        self.custom_dpi.addItem("130 DPI (Correo)", 130)
        self.custom_dpi.addItem("150 DPI (Estándar oficina)", 150)
        self.custom_dpi.addItem("180 DPI (Equilibrado)", 180)
        self.custom_dpi.addItem("200 DPI (Alta resolución)", 200)
        self.custom_dpi.addItem("300 DPI (Impresión / detalle)", 300)
        self.custom_dpi.setCurrentIndex(3)
        custom_lay.addRow("Resolución máx. imágenes:", self.custom_dpi)

        self.custom_box.setVisible(False)
        self.rb_custom.toggled.connect(self.custom_box.setVisible)
        self.form.addRow(self.custom_box)

        # Opciones adicionales de privacidad
        self.chk_sanitize = QCheckBox("Eliminar metadatos confidenciales (autor, fecha y software de creación)")
        self.chk_sanitize.setChecked(True)
        self.form.addRow("", self.chk_sanitize)

        self.finish()

    def get_settings(self) -> dict:
        if self.rb_email.isChecked():
            return {
                "profile": "email",
                "compress_images": True,
                "quality": 65,
                "max_dpi": 130,
                "sanitize": self.chk_sanitize.isChecked(),
                "max_dim": 1300,
            }
        elif self.rb_high.isChecked():
            return {
                "profile": "high",
                "compress_images": True,
                "quality": 92,
                "max_dpi": 300,
                "sanitize": self.chk_sanitize.isChecked(),
                "max_dim": 3000,
            }
        elif self.rb_custom.isChecked():
            dpi = self.custom_dpi.currentData()
            return {
                "profile": "custom",
                "compress_images": True,
                "quality": self.custom_quality.value(),
                "max_dpi": dpi,
                "sanitize": self.chk_sanitize.isChecked(),
                "max_dim": int(dpi * 10),
            }
        else:
            return {
                "profile": "standard",
                "compress_images": True,
                "quality": 80,
                "max_dpi": 180,
                "sanitize": self.chk_sanitize.isChecked(),
                "max_dim": 1800,
            }

    # Compatibilidad con métodos anteriores
    def compress_images(self) -> bool:
        return True

    def image_quality(self) -> int:
        return self.get_settings()["quality"]

    def sanitize(self) -> bool:
        return self.chk_sanitize.isChecked()


class AddNoteDialog(_BaseDialog):
    """Diálogo para ingresar una nota o comentario adhesivo."""

    def __init__(self, author="Usuario", parent=None):
        super().__init__("Agregar nota", parent, accept_label="Agregar nota")
        self.author_edit = QLineEdit(author)
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText("Escribí tu comentario…")
        self.text_edit.setFixedHeight(120)

        self.form.addRow("Autor / Nombre:", self.author_edit)
        self.form.addRow("Comentario:", self.text_edit)
        self.finish()

    def author(self) -> str:
        return self.author_edit.text().strip() or "Usuario"

    def content(self) -> str:
        return self.text_edit.toPlainText().strip()

    def _validate(self) -> bool:
        if not self.content():
            raise ValueError("El comentario no puede estar vacío.")
        return True


class FillFormsDialog(_BaseDialog):
    """Diálogo interactivo para inspeccionar y rellenar campos de formulario (AcroForms) (H21, H22, H50, O03)."""

    def __init__(self, fields: list[dict], parent=None):
        super().__init__("Completar campos de formulario", parent, accept_label="Guardar campos")
        self.setMinimumWidth(520)
        self.widgets_map: dict[str, tuple[str, QWidget]] = {}
        self.widgets_group: dict[str, list[tuple[str, QWidget]]] = {}
        self._syncing = False

        # O03: envolver el formulario en QScrollArea y limitar la altura máxima al alto disponible de pantalla.
        self.outer.removeItem(self.form)
        self._form_container = QWidget(self)
        self._form_container.setLayout(self.form)
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.NoFrame)
        self.scroll_area.setWidget(self._form_container)
        self.outer.addWidget(self.scroll_area, 1)

        if not fields:
            lbl_empty = QLabel("Este documento no contiene campos de formulario interactivos.")
            lbl_empty.setStyleSheet(f"color: {muted_text(self)}; font-style: italic;")
            self.form.addRow(lbl_empty)
        else:
            for f in fields:
                fname = f["name"]
                ftype = f["type"]
                label_txt = f.get("label") or fname
                val = f.get("value")
                is_sig = f.get("is_signature", False)
                is_ro = f.get("read_only", False)
                is_multi = bool(f.get("multi_select", False)) or isinstance(val, (list, tuple))
                choices = [str(c) for c in (f.get("choices") or [])]
                labels = f.get("choice_labels") or choices

                if is_sig:
                    lbl_sig = QLabel("Firma Digital Protegida (Solo lectura)")
                    lbl_sig.setStyleSheet("color: palette(link); font-weight: bold;")
                    self.form.addRow(f"{label_txt} (Pág {f['page']+1}):", lbl_sig)
                elif ftype == "CheckBox":
                    chk = QCheckBox("Marcado")
                    chk.setChecked(bool(val) and val not in ("Off", "No", False, 0))
                    if is_ro:
                        chk.setEnabled(False)
                    else:
                        self._register_widget(fname, "checkbox", chk)
                        chk.toggled.connect(lambda checked, n=fname, w=chk: self._sync_group(n, w, checked))
                    self.form.addRow(f"{label_txt} (Pág {f['page']+1}):", chk)
                elif ftype == "ListBox" and choices and is_multi:
                    lw = QListWidget()
                    lw.setSelectionMode(QAbstractItemView.MultiSelection)
                    lw.setMaximumHeight(min(120, max(54, len(choices) * 22)))
                    selected_set = {str(x) for x in val} if isinstance(val, (list, tuple)) else ({str(val)} if val else set())
                    for choice, label in zip(choices, labels):
                        item = QListWidgetItem(label)
                        item.setData(Qt.UserRole, choice)
                        lw.addItem(item)
                        if choice in selected_set:
                            item.setSelected(True)
                    if is_ro:
                        lw.setEnabled(False)
                    else:
                        self._register_widget(fname, "listbox_multi", lw)
                        lw.itemSelectionChanged.connect(
                            lambda n=fname, w=lw: self._sync_group(n, w, [it.data(Qt.UserRole) for it in w.selectedItems()])
                        )
                    self.form.addRow(f"{label_txt} (Pág {f['page']+1}):", lw)
                elif ftype in ("Choice", "ListBox", "ComboBox", "RadioButton") and choices:
                    combo = QComboBox()
                    combo.setEditable(ftype != "RadioButton" and bool(f.get("editable_choice", False)))
                    for choice, label in zip(choices, labels):
                        combo.addItem(label, choice)
                    cur_val = str(val[0]) if isinstance(val, (list, tuple)) and val else str(val or "")
                    if cur_val in choices:
                        combo.setCurrentIndex(combo.findData(cur_val))
                    elif combo.isEditable():
                        combo.setEditText(cur_val)
                    elif cur_val:
                        # Un valor existente fuera de /Opt no debe convertirse en la opción 0.
                        combo.addItem(cur_val, cur_val)
                        combo.setCurrentText(cur_val)
                    else:
                        combo.setCurrentIndex(-1)
                    if is_ro:
                        combo.setEnabled(False)
                    else:
                        self._register_widget(fname, "choice", combo)
                        combo.currentTextChanged.connect(
                            lambda txt, n=fname, w=combo: self._sync_group(n, w, self._choice_value(w))
                        )
                    self.form.addRow(f"{label_txt} (Pág {f['page']+1}):", combo)
                else:
                    line = QLineEdit(str(val or ""))
                    if f.get("unsupported_reason"):
                        line.setToolTip(f["unsupported_reason"])
                    if is_ro:
                        line.setReadOnly(True)
                    else:
                        self._register_widget(fname, "text", line)
                        line.textChanged.connect(
                            lambda txt, n=fname, w=line: self._sync_group(n, w, txt)
                        )
                    self.form.addRow(f"{label_txt} (Pág {f['page']+1}):", line)

        self.finish()
        self._max_dialog_height = self._compute_max_height()
        self.setMaximumHeight(self._max_dialog_height)

    def _compute_max_height(self) -> int:
        screen = self.screen() or QGuiApplication.primaryScreen()
        avail_h = screen.availableGeometry().height() if screen is not None else 800
        return max(360, min(680, int(avail_h * 0.82)))

    def sizeHint(self) -> QSize:
        base = super().sizeHint()
        content_h = self._form_container.sizeHint().height() + self.buttons.sizeHint().height() + 48
        max_h = getattr(self, "_max_dialog_height", self._compute_max_height())
        return QSize(max(520, base.width()), min(max_h, max(220, content_h)))

    def _register_widget(self, fname: str, kind: str, widget: QWidget) -> None:
        self.widgets_map[fname] = (kind, widget)
        self.widgets_group.setdefault(fname, []).append((kind, widget))

    @staticmethod
    def _choice_value(widget: QComboBox) -> str:
        if widget.currentIndex() >= 0 and widget.currentText() == widget.itemText(widget.currentIndex()):
            return widget.currentData()
        return widget.currentText()

    def _sync_group(self, fname: str, source_widget: QWidget, new_val: object) -> None:
        """Sincroniza todas las representaciones de un mismo campo lógico en el diálogo (H22)."""
        if self._syncing:
            return
        self._syncing = True
        try:
            for kind, w in self.widgets_group.get(fname, []):
                if w is source_widget:
                    continue
                if kind == "text" and isinstance(w, QLineEdit):
                    w.setText(str(new_val))
                elif kind == "checkbox" and isinstance(w, QCheckBox):
                    w.setChecked(bool(new_val))
                elif kind == "choice" and isinstance(w, QComboBox):
                    index = w.findData(new_val)
                    if index >= 0:
                        w.setCurrentIndex(index)
                    elif w.isEditable():
                        w.setEditText(str(new_val))
                elif kind == "listbox_multi" and isinstance(w, QListWidget):
                    sel = set(new_val) if isinstance(new_val, (list, tuple, set)) else {str(new_val)}
                    for i in range(w.count()):
                        it = w.item(i)
                        it.setSelected(it.data(Qt.UserRole) in sel)
        finally:
            self._syncing = False

    def values(self) -> dict[str, object]:
        result: dict[str, object] = {}
        for fname, group in self.widgets_group.items():
            if not group:
                continue
            ftype, widget = group[0]
            if ftype == "checkbox":
                result[fname] = widget.isChecked()
            elif ftype == "listbox_multi":
                result[fname] = [it.data(Qt.UserRole) for it in widget.selectedItems()]
            elif ftype == "choice":
                result[fname] = self._choice_value(widget)
            else:
                result[fname] = widget.text()
        return result


class ExpandTableDialog(_BaseDialog):
    """Diálogo para ampliar filas de tablas o grillas con desplazamiento hacia abajo."""

    def __init__(self, page: fitz.Page, page_num: int, default_y: float | None = None, parent=None):
        super().__init__("Ampliar fila de tabla", parent, accept_label="Ampliar fila")
        self.setMinimumWidth(480)
        self.page_num = page_num
        self.page_h = page.rect.height
        self.page_w = page.rect.width

        # Detectar tablas automáticamente con PyMuPDF
        self.tables_data = ops.detect_tables_on_page(page)

        # Encabezado explicativo conciso
        info_lbl = QLabel("Agregá altura a una fila desplazando hacia abajo el resto de la página.")
        info_lbl.setWordWrap(True)
        info_lbl.setStyleSheet(f"color: {muted_text(self)}; margin-bottom: 4px;")
        self.outer.insertWidget(0, info_lbl)

        # Selección de modo
        self.btn_group = QButtonGroup(self)
        self.r_auto = QRadioButton("Seleccionar una tabla detectada")
        self.r_manual = QRadioButton("Corte manual por posición vertical")
        self.btn_group.addButton(self.r_auto)
        self.btn_group.addButton(self.r_manual)

        self.combo_table = QComboBox()
        self.combo_row = QComboBox()
        self.lbl_row_info = QLabel()
        self.lbl_row_info.setStyleSheet(f"color: {muted_text(self)};")

        self.spin_y = QDoubleSpinBox()
        self.spin_y.setRange(1.0, max(1.0, self.page_h - 1.0))
        self.spin_y.setDecimals(1)
        self.spin_y.setSingleStep(5.0)
        self.spin_y.setSuffix(" pt")

        # Configurar datos iniciales
        if self.tables_data:
            self.r_auto.setChecked(True)
            for t in self.tables_data:
                self.combo_table.addItem(
                    f"Tabla {t['index'] + 1} ({t['col_count']} columnas × {t['row_count']} filas)",
                    t,
                )
            self.combo_table.currentIndexChanged.connect(self._on_table_changed)
            self.combo_row.currentIndexChanged.connect(self._on_row_changed)
            self._on_table_changed(0)
        else:
            self.r_auto.setEnabled(False)
            self.r_auto.setText("Tabla detectada (ninguna en esta página)")
            self.r_manual.setChecked(True)
            self.combo_table.setEnabled(False)
            self.combo_row.setEnabled(False)
            init_y = default_y if default_y is not None else self.page_h / 2
            self.spin_y.setValue(min(max(1.0, init_y), self.page_h - 1.0))

        if default_y is not None and not self.tables_data:
            self.spin_y.setValue(min(max(1.0, default_y), self.page_h - 1.0))

        self.r_auto.toggled.connect(self._on_mode_toggled)

        self.form.addRow(self.r_auto)
        self.form.addRow("Tabla:", self.combo_table)
        self.form.addRow("Fila a ampliar:", self.combo_row)
        self.form.addRow("", self.lbl_row_info)

        self.form.addRow(self.r_manual)
        self.form.addRow("Posición Y de corte:", self.spin_y)

        # Altura adicional
        self.spin_delta = QDoubleSpinBox()
        self.spin_delta.setRange(5.0, 600.0)
        self.spin_delta.setDecimals(1)
        self.spin_delta.setSingleStep(5.0)
        self.spin_delta.setValue(30.0)
        self.spin_delta.setSuffix(" pt")
        self.form.addRow("Espacio a añadir (altura):", self.spin_delta)

        # Opciones
        self.chk_borders = QCheckBox("Extender bordes verticales en el espacio nuevo")
        self.chk_borders.setChecked(True)
        self.chk_expand_page = QCheckBox("Ampliar alto total de la página")
        self.chk_expand_page.setChecked(True)

        self.outer.addWidget(self.chk_borders)
        self.outer.addWidget(self.chk_expand_page)

        self.finish()
        self._on_mode_toggled(self.r_auto.isChecked())

    def _on_table_changed(self, index: int):
        self.combo_row.clear()
        if 0 <= index < len(self.tables_data):
            t = self.tables_data[index]
            for r in t["rows"]:
                self.combo_row.addItem(
                    f"Fila {r['row_index'] + 1}: {r['preview']}",
                    r,
                )
            if t["rows"]:
                self._on_row_changed(0)

    def _on_row_changed(self, index: int):
        table_idx = self.combo_table.currentIndex()
        if 0 <= table_idx < len(self.tables_data):
            t = self.tables_data[table_idx]
            if 0 <= index < len(t["rows"]):
                r = t["rows"][index]
                self.spin_y.setValue(r["y_split"])
                y_mm = r["y_split"] * 25.4 / 72.0
                self.lbl_row_info.setText(f"Corte a {y_mm:.1f} mm desde el borde superior")

    def _on_mode_toggled(self, auto_checked: bool):
        has_tables = bool(self.tables_data)
        self.combo_table.setEnabled(auto_checked and has_tables)
        self.combo_row.setEnabled(auto_checked and has_tables)
        self.lbl_row_info.setEnabled(auto_checked and has_tables)
        self.spin_y.setEnabled(not auto_checked or not has_tables)

    def _validate(self) -> bool:
        if self.spin_delta.value() <= 0:
            raise ValueError("El incremento de altura debe ser mayor a 0 pt.")
        y = self.spin_y.value()
        if not (0 < y < self.page_h):
            raise ValueError(f"La coordenada Y ({y:.1f} pt) debe estar dentro de la página (0 a {self.page_h:.1f} pt).")
        return True

    def get_values(self) -> dict[str, object]:
        is_auto = self.r_auto.isChecked() and bool(self.tables_data)
        table_bbox = None
        column_xs = None
        if is_auto:
            t = self.tables_data[self.combo_table.currentIndex()]
            r = t["rows"][self.combo_row.currentIndex()]
            y_split = r["y_split"]
            table_bbox = t["bbox"]
            column_xs = t["column_xs"]
        else:
            y_split = self.spin_y.value()

        return {
            "page_num": self.page_num,
            "y_split": y_split,
            "delta_y": self.spin_delta.value(),
            "table_bbox": table_bbox,
            "column_xs": column_xs,
            "extend_borders": self.chk_borders.isChecked(),
            "expand_page": self.chk_expand_page.isChecked(),
        }


class OcrVerifyDialog(QDialog):
    """Permite revisar y corregir/copiar el texto reconocido por OCR antes de abrir la copia."""

    def __init__(self, report: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Verificar texto reconocido (OCR)")
        self.resize(680, 500)
        self._page_texts: dict[int, str] = {
            int(k): str(v) for k, v in (report.get("page_texts") or {}).items()
        }
        lay = QVBoxLayout(self)

        rec_pages = report.get("recognized") or []
        failed = report.get("failed") or []
        summary = f"Páginas reconocidas: {len(rec_pages)}"
        if failed:
            summary += f" · Sin texto reconocido: {', '.join(str(x.get('page')) for x in failed)}"
        lbl = QLabel(summary)
        lbl.setWordWrap(True)
        lay.addWidget(lbl)

        body = QHBoxLayout()
        self.page_list = QListWidget()
        self.page_list.setMaximumWidth(170)
        self.text_view = QTextEdit()
        self.text_view.setPlaceholderText("Texto reconocido en la página seleccionada…")
        body.addWidget(self.page_list)
        body.addWidget(self.text_view, 1)
        lay.addLayout(body, 1)

        for pno in rec_pages:
            item = QListWidgetItem(f"Página {pno}")
            item.setData(Qt.UserRole, int(pno))
            self.page_list.addItem(item)

        self._current_page: int | None = None
        self.page_list.currentItemChanged.connect(self._on_page_selected)
        if self.page_list.count() > 0:
            self.page_list.setCurrentRow(0)

        btns = QDialogButtonBox()
        btn_accept = btns.addButton("Aplicar documento OCR", QDialogButtonBox.AcceptRole)
        btn_cancel = btns.addButton("Descartar", QDialogButtonBox.RejectRole)
        btn_accept.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)
        lay.addWidget(btns)

    def _on_page_selected(self, current: QListWidgetItem | None, _previous):
        if self._current_page is not None:
            self._page_texts[self._current_page] = self.text_view.toPlainText()
        if current is None:
            self._current_page = None
            self.text_view.clear()
            return
        pno = int(current.data(Qt.UserRole))
        self._current_page = pno
        self.text_view.setPlainText(self._page_texts.get(pno, ""))


class RedactionAuditDialog(QDialog):
    """Muestra el resultado verificable de una auditoría post-censura y de metadatos."""

    def __init__(self, report: dict, on_strip_metadata=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Auditoría de censura y metadatos")
        self.resize(620, 440)
        self._on_strip_metadata = on_strip_metadata
        self._layout = QVBoxLayout(self)

        status_txt = (
            "Documento limpio según los criterios auditados."
            if report.get("clean")
            else "Se detectaron elementos a revisar antes de compartir."
        )
        self.lbl_status = QLabel(f"<b>{status_txt}</b><br>{report.get('summary', '')}")
        self.lbl_status.setWordWrap(True)
        self._layout.addWidget(self.lbl_status)

        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setPlainText(self._format_details(report))
        self._layout.addWidget(self.details, 1)

        row = QHBoxLayout()
        self.btn_strip = QPushButton("Limpiar metadatos ahora")
        self.btn_strip.setVisible(bool(on_strip_metadata and report.get("metadata_warnings")))
        self.btn_strip.clicked.connect(self._strip_clicked)
        row.addWidget(self.btn_strip)
        row.addStretch(1)
        btns = QDialogButtonBox()
        btns.addButton("Cerrar", QDialogButtonBox.RejectRole)
        btns.rejected.connect(self.reject)
        btns.accepted.connect(self.accept)
        row.addWidget(btns)
        self._layout.addLayout(row)

    @staticmethod
    def _format_details(report: dict) -> str:
        lines: list[str] = [f"Páginas inspeccionadas: {report.get('page_count', 0)}", ""]
        matches = report.get("remaining_matches") or []
        lines.append(f"Coincidencias restantes en páginas: {len(matches)}")
        for m in matches:
            lines.append(f"  - Pág. {m['page']} [{m['kind']}]: «{m['query']}» ({m['count']}x)")
        for label, key in (
            ("Metadatos (/Info y XMP)", "metadata_warnings"),
            ("Marcadores", "bookmark_warnings"),
            ("Anotaciones y formularios", "annotation_warnings"),
        ):
            items = report.get(key) or []
            lines.append("")
            lines.append(f"{label}: {len(items)}")
            for it in items:
                lines.append(f"  - {it}")
        atts = report.get("attachments") or []
        lines.append("")
        lines.append(f"Adjuntos embebidos: {len(atts)}")
        for name in atts:
            lines.append(f"  - {name}")
        return "\n".join(lines)

    def _strip_clicked(self):
        if callable(self._on_strip_metadata):
            updated = self._on_strip_metadata()
            if isinstance(updated, dict):
                self.details.setPlainText(self._format_details(updated))
                self.btn_strip.setVisible(bool(updated.get("metadata_warnings")))
                status_txt = (
                    "Documento limpio según los criterios auditados."
                    if updated.get("clean")
                    else "Se detectaron elementos a revisar antes de compartir."
                )
                self.lbl_status.setText(f"<b>{status_txt}</b><br>{updated.get('summary', '')}")


class ComparePdfDialog(QDialog):
    """Compara dos archivos PDF página por página y permite exportar el informe."""

    def __init__(self, current_path: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Comparar versiones de PDF")
        self.resize(740, 540)
        self._last_result: dict | None = None

        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.edit_a = QLineEdit(current_path)
        btn_a = QPushButton("Elegir…")
        btn_a.clicked.connect(lambda: self._pick_file(self.edit_a))
        row_a = QHBoxLayout()
        row_a.addWidget(self.edit_a, 1)
        row_a.addWidget(btn_a)
        form.addRow("Documento base (A):", row_a)

        self.edit_b = QLineEdit()
        btn_b = QPushButton("Elegir…")
        btn_b.clicked.connect(lambda: self._pick_file(self.edit_b))
        row_b = QHBoxLayout()
        row_b.addWidget(self.edit_b, 1)
        row_b.addWidget(btn_b)
        form.addRow("Documento a comparar (B):", row_b)

        self.chk_visual = QCheckBox("Incluir comparación visual por píxeles (72 DPI)")
        form.addRow("", self.chk_visual)
        lay.addLayout(form)

        actions_row = QHBoxLayout()
        self.btn_run = QPushButton("Comparar ahora")
        self.btn_run.clicked.connect(self._run_compare)
        self.btn_export = QPushButton("Exportar informe…")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self._export_report)
        actions_row.addWidget(self.btn_run)
        actions_row.addWidget(self.btn_export)
        actions_row.addStretch(1)
        lay.addLayout(actions_row)

        self.lbl_summary = QLabel("Seleccioná ambos archivos PDF para ver las diferencias.")
        self.lbl_summary.setWordWrap(True)
        lay.addWidget(self.lbl_summary)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        lay.addWidget(self.output, 1)

        btns = QDialogButtonBox()
        btns.addButton("Cerrar", QDialogButtonBox.RejectRole)
        btns.rejected.connect(self.reject)
        btns.accepted.connect(self.accept)
        lay.addWidget(btns)

    def _pick_file(self, target_edit: QLineEdit):
        start_dir = os.path.dirname(target_edit.text()) if target_edit.text() else ""
        path, _ = QFileDialog.getOpenFileName(self, "Seleccionar PDF", start_dir, "Documentos PDF (*.pdf)")
        if path:
            target_edit.setText(path)

    def _run_compare(self):
        from ..Documentos.compare import compare_pdfs, format_compare_report

        pa = self.edit_a.text().strip()
        pb = self.edit_b.text().strip()
        if not pa or not pb or not os.path.isfile(pa) or not os.path.isfile(pb):
            QMessageBox.warning(self, "Archivos requeridos", "Indicá dos archivos PDF existentes para comparar.")
            return
        self.btn_run.setEnabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = compare_pdfs(pa, pb, include_visual=self.chk_visual.isChecked())
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Error al comparar", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()
            self.btn_run.setEnabled(True)
        self._last_result = res
        self.btn_export.setEnabled(True)
        if res["are_equal"]:
            self.lbl_summary.setText("Los dos documentos tienen el mismo contenido textual y metadatos.")
        else:
            self.lbl_summary.setText(
                f"{res['modified_pages']} modificadas, {res['added_pages']} agregadas, "
                f"{res['removed_pages']} eliminadas ({res['identical_pages']} sin cambios)"
            )
        self.output.setPlainText(format_compare_report(res))

    def _export_report(self):
        if not self._last_result:
            return
        import json
        from ..Documentos.compare import format_compare_report

        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Exportar informe de comparación",
            "comparacion_pdf.txt",
            "Texto plano (*.txt);;JSON (*.json)",
        )
        if not path:
            return
        if path.lower().endswith(".json") or "JSON" in selected_filter:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self._last_result, fh, ensure_ascii=False, indent=2)
        else:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(format_compare_report(self._last_result))



