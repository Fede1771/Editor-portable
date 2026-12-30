"""Componentes Qt del módulo de seguridad (importados de forma diferida desde security.py)."""
from __future__ import annotations

import html

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QCursor, QDesktopServices, QPalette
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel,
    QPushButton, QSizePolicy, QVBoxLayout,
)

from ..Interfaz.visual_style import muted_text
from .security import ALLOWED_BROWSER_SCHEMES, _visible_literal, check_url_safety


class SecurityBanner(QFrame):
    """Barra superior discreta que alerta si el documento contiene scripts o acciones automáticas."""

    sanitizeRequested = Signal()

    def _is_dark(self) -> bool:
        return self.palette().color(QPalette.Window).lightness() < 128

    def _warn_style(self) -> str:
        if self._is_dark():
            return """
                QFrame { background-color: #3a2e0b; border-bottom: 1px solid #6b5314; padding: 4px 12px; }
                QLabel { color: #f8e3a3; font-size: 9pt; }
                QPushButton#btn_sanitize { background-color: #b78103; color: #ffffff; border: 1px solid transparent; border-radius: 4px; padding: 4px 10px; font-weight: bold; font-size: 8.5pt; }
                QPushButton#btn_sanitize:hover { background-color: #9c6d02; }
                QPushButton#btn_sanitize:focus, QPushButton#btn_close:focus { border: 1px solid palette(highlight); }
                QPushButton#btn_close { background: transparent; border: 1px solid transparent; border-radius: 4px; color: #f8e3a3; font-size: 10pt; font-weight: bold; padding: 2px 6px; }
                QPushButton#btn_close:hover { background-color: rgba(255, 255, 255, 25); }
            """
        return """
            QFrame { background-color: #fff3cd; border-bottom: 1px solid #ffeeba; padding: 4px 12px; }
            QLabel { color: #664d03; font-size: 9pt; }
            QPushButton#btn_sanitize { background-color: #b78103; color: #ffffff; border: 1px solid transparent; border-radius: 4px; padding: 4px 10px; font-weight: bold; font-size: 8.5pt; }
            QPushButton#btn_sanitize:hover { background-color: #996c02; }
            QPushButton#btn_sanitize:focus, QPushButton#btn_close:focus { border: 1px solid palette(highlight); }
            QPushButton#btn_close { background: transparent; border: 1px solid transparent; border-radius: 4px; color: #664d03; font-size: 10pt; font-weight: bold; padding: 2px 6px; }
            QPushButton#btn_close:hover { background-color: rgba(0, 0, 0, 15); }
        """

    def _clean_style(self) -> str:
        if self._is_dark():
            return """
                QFrame { background-color: #143620; border-bottom: 1px solid #245c38; padding: 4px 12px; }
                QLabel { color: #b7ebc6; font-size: 9pt; }
                QPushButton#btn_close { background: transparent; border: 1px solid transparent; border-radius: 4px; color: #b7ebc6; font-size: 10pt; font-weight: bold; padding: 2px 6px; }
            """
        return """
            QFrame { background-color: #d4edda; border-bottom: 1px solid #c3e6cb; padding: 4px 12px; }
            QLabel { color: #155724; font-size: 9pt; }
            QPushButton#btn_close { background: transparent; border: 1px solid transparent; border-radius: 4px; color: #155724; font-size: 10pt; font-weight: bold; padding: 2px 6px; }
        """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_cleaned = False
        self.setStyleSheet(self._warn_style())

        from ..Interfaz.icons import lucide_icon

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(10)

        self.icon_lbl = QLabel()
        warn_ic = lucide_icon("triangle-exclamation-point", 16)
        if not warn_ic.isNull():
            self.icon_lbl.setPixmap(warn_ic.pixmap(16, 16))
        else:
            self.icon_lbl.setText("!")
        layout.addWidget(self.icon_lbl)

        self.msg_lbl = QLabel("")
        self.msg_lbl.setTextFormat(Qt.RichText)
        self.msg_lbl.setWordWrap(True)
        self.msg_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.msg_lbl, 1)

        self.btn_sanitize = QPushButton("Desactivar y limpiar scripts")
        self.btn_sanitize.setObjectName("btn_sanitize")
        self.btn_sanitize.setCursor(QCursor(Qt.PointingHandCursor))
        self.btn_sanitize.clicked.connect(self.sanitizeRequested.emit)
        layout.addWidget(self.btn_sanitize)

        self.btn_close = QPushButton()
        self.btn_close.setObjectName("btn_close")
        close_ic = lucide_icon("x", 16)
        if not close_ic.isNull():
            self.btn_close.setIcon(close_ic)
        else:
            self.btn_close.setText("×")
        self.btn_close.setAccessibleName("Cerrar aviso de seguridad")
        self.btn_close.setToolTip("Ocultar aviso de seguridad")
        self.btn_close.setCursor(QCursor(Qt.PointingHandCursor))
        self.btn_close.clicked.connect(self.hide)
        layout.addWidget(self.btn_close)

        self.hide()

    def refresh_theme(self):
        from ..Interfaz.icons import lucide_icon
        self.setStyleSheet(self._clean_style() if self._is_cleaned else self._warn_style())
        close_ic = lucide_icon("x", 16)
        if not close_ic.isNull():
            self.btn_close.setIcon(close_ic)
        if not self._is_cleaned:
            warn_ic = lucide_icon("triangle-exclamation-point", 16)
            if not warn_ic.isNull():
                self.icon_lbl.setPixmap(warn_ic.pixmap(16, 16))

    def show_threats(self, sec_info: dict):
        details = sec_info.get("threat_details", [])
        if not details:
            self.hide()
            return
        from ..Interfaz.icons import lucide_icon
        self._is_cleaned = False
        self.setStyleSheet(self._warn_style())
        warn_ic = lucide_icon("triangle-exclamation-point", 16)
        if not warn_ic.isNull():
            self.icon_lbl.setPixmap(warn_ic.pixmap(16, 16))
        else:
            self.icon_lbl.setText("!")
        self.btn_sanitize.show()
        escaped_summary = ", ".join(html.escape(_visible_literal(str(d))) for d in details)
        self.msg_lbl.setText(
            f"Este PDF contiene acciones automáticas o scripts bloqueados ({escaped_summary})."
        )
        self.msg_lbl.setToolTip("No se ejecutan scripts dentro del visor.")
        self.show()

    def show_cleaned(self):
        self._is_cleaned = True
        self.setStyleSheet(self._clean_style())
        self.icon_lbl.setText("Listo")
        self.msg_lbl.setText("Se quitaron los scripts y acciones automáticas detectados.")
        self.btn_sanitize.hide()
        self.show()


class SafeLinkDialog(QDialog):
    """Diálogo de protección anti-phishing al hacer clic en un enlace externo."""

    def __init__(self, url: str, text: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Confirmar enlace externo")
        self.resize(500, 240)
        self.url = url
        self.safety = check_url_safety(url, text)
        self.warning_labels: list[QLabel] = []
        dark = self.palette().color(QPalette.Window).lightness() < 128

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(20, 20, 20, 20)

        header_lbl = QLabel("Destino del enlace seleccionado en el documento:")
        header_lbl.setTextFormat(Qt.PlainText)
        header_lbl.setStyleSheet("font-size: 10pt; font-weight: bold;")
        layout.addWidget(header_lbl)

        # Tarjeta con la URL (H44: PlainText estricto)
        url_frame = QFrame()
        url_frame.setStyleSheet("""
            QFrame {
                background-color: palette(base);
                border: 1px solid palette(mid);
                border-radius: 6px;
                padding: 8px 12px;
            }
            QLabel {
                font-family: Consolas, monospace;
                font-size: 9.5pt;
                color: palette(link);
            }
        """)
        uf_layout = QVBoxLayout(url_frame)
        uf_layout.setContentsMargins(4, 4, 4, 4)
        self.lbl_dest = QLabel(_visible_literal(url))
        self.lbl_dest.setTextFormat(Qt.PlainText)
        self.lbl_dest.setWordWrap(True)
        self.lbl_dest.setTextInteractionFlags(Qt.TextSelectableByMouse)
        uf_layout.addWidget(self.lbl_dest)
        layout.addWidget(url_frame)

        # Advertencias si no es seguro o nota de alcance heurístico (H43, H44)
        if not self.safety["is_safe"]:
            warn_bg = "#3e1717" if dark else "#fde8e8"
            warn_bd = "#7f2d2d" if dark else "#f8b4b4"
            warn_fg = "#f8b4b4" if dark else "#9b1c1c"
            warn_frame = QFrame()
            warn_frame.setStyleSheet(f"""
                QFrame {{
                    background-color: {warn_bg};
                    border: 1px solid {warn_bd};
                    border-radius: 6px;
                    padding: 8px;
                }}
                QLabel {{
                    color: {warn_fg};
                    font-size: 9pt;
                }}
            """)
            wf_layout = QVBoxLayout(warn_frame)
            wf_layout.setContentsMargins(4, 4, 4, 4)
            for w in self.safety["warnings"]:
                w_lbl = QLabel(f"Advertencia: {_visible_literal(w)}")
                w_lbl.setTextFormat(Qt.PlainText)
                w_lbl.setWordWrap(True)
                wf_layout.addWidget(w_lbl)
                self.warning_labels.append(w_lbl)
            layout.addWidget(warn_frame)
        else:
            note_lbl = QLabel("Sin señales sospechosas locales. Verificá que reconozcas el dominio antes de abrir.")
            note_lbl.setTextFormat(Qt.PlainText)
            note_lbl.setWordWrap(True)
            note_lbl.setStyleSheet(f"color: {muted_text(self)}; font-size: 8.5pt;")
            layout.addWidget(note_lbl)

        # Botones
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        btn_copy = QPushButton("Copiar enlace")
        btn_copy.setCursor(QCursor(Qt.PointingHandCursor))
        btn_copy.clicked.connect(self._copy_url)
        btn_layout.addWidget(btn_copy)

        btn_layout.addStretch()

        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(btn_cancel)

        self.btn_open = QPushButton("Abrir en navegador")
        self.btn_open.setCursor(QCursor(Qt.PointingHandCursor))
        self.btn_open.setEnabled(bool(self.safety["can_open"]))
        if not self.safety["can_open"]:
            self.btn_open.setStyleSheet("padding: 6px 14px;")
        elif not self.safety["is_safe"]:
            self.btn_open.setStyleSheet("background-color: #c62828; color: #ffffff; border: 1px solid #c62828; border-radius: 4px; font-weight: bold; padding: 6px 14px;")
        else:
            self.btn_open.setStyleSheet("background-color: palette(highlight); color: palette(highlighted-text); border: 1px solid palette(highlight); border-radius: 4px; font-weight: bold; padding: 6px 14px;")
        self.btn_open.clicked.connect(self._open_url)
        btn_layout.addWidget(self.btn_open)

        layout.addLayout(btn_layout)

    def _copy_url(self):
        from .privacy import copy_to_clipboard
        copy_to_clipboard(self.url)
        self.accept()

    def _open_url(self):
        # H42: revalidación estricta de esquema y host antes de despachar a QDesktopServices
        recheck = check_url_safety(self.url)
        if not recheck["can_open"]:
            return
        qurl = QUrl(self.url.strip(), QUrl.StrictMode)
        if not qurl.isValid() or qurl.scheme().lower() not in ALLOWED_BROWSER_SCHEMES or not qurl.host():
            return
        QDesktopServices.openUrl(qurl)
        self.accept()
