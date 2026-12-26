"""Acceso centralizado a las preferencias persistentes de la aplicación.

Prioridad de almacenamiento:
1. Variable de entorno ``EDITORPDF_SETTINGS_DIR`` (aislamiento en tests o scripts).
2. Modo portátil automático si existe ``portable.txt`` junto al ejecutable o en la
   raíz del proyecto: usa ``<carpeta>/EditorPDFData/settings.ini`` sin tocar el Registro.
3. Almacén estándar ``QSettings(SETTINGS_ORG, SETTINGS_APP)``.
"""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSettings, QStandardPaths

SETTINGS_ORG = "EditorPDFPortable"
SETTINGS_APP = "Settings"


def _portable_anchor_candidates() -> list[str]:
    candidates: list[str] = []
    if getattr(sys, "frozen", False):
        candidates.append(os.path.dirname(os.path.abspath(sys.executable)))
    app_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    candidates.append(app_dir)
    candidates.append(os.path.dirname(app_dir))
    return list(dict.fromkeys(candidates))


def portable_data_dir() -> str | None:
    """Devuelve la carpeta portátil local si existe `portable.txt`, o None en caso contrario."""
    if os.environ.get("EDITORPDF_SETTINGS_DIR"):
        return None
    for base in _portable_anchor_candidates():
        if os.path.isfile(os.path.join(base, "portable.txt")):
            data_dir = os.path.join(base, "EditorPDFData")
            os.makedirs(data_dir, exist_ok=True)
            return data_dir
    return None


def is_portable_mode() -> bool:
    """Indica si la aplicación está operando en modo portátil con archivo INI local."""
    return portable_data_dir() is not None


def settings_dir() -> str:
    """Carpeta de datos locales para registros y otros archivos auxiliares."""
    override = os.environ.get("EDITORPDF_SETTINGS_DIR")
    if override:
        return override
    portable_dir = portable_data_dir()
    if portable_dir:
        return portable_dir
    return QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)


def app_settings() -> QSettings:
    """Devuelve el almacén de preferencias activo."""
    override = os.environ.get("EDITORPDF_SETTINGS_DIR")
    if override:
        os.makedirs(override, exist_ok=True)
        return QSettings(os.path.join(override, "settings.ini"), QSettings.IniFormat)
    portable_dir = portable_data_dir()
    if portable_dir:
        return QSettings(os.path.join(portable_dir, "settings.ini"), QSettings.IniFormat)
    return QSettings(SETTINGS_ORG, SETTINGS_APP)
