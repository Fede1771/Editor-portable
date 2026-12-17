<h1 align="center">Editor PDF Portable</h1>

<p align="center">
  Editor de documentos PDF para Windows 10/11 x64 con procesamiento 100% local, edición vectorial de tablas, OCR offline y distribución portable sin permisos de administrador.
</p>

<p align="center">
  <img src="Proyecto/data/app_icon.png" alt="Icono de Editor PDF Portable" width="96"/>
</p>

<p align="center">
  <a href="https://github.com/Fede1771/Editor-portable/releases/latest"><img src="https://img.shields.io/badge/versi%C3%B3n-2.1.7-blue" alt="Versión 2.1.7"></a>
  <img src="https://img.shields.io/badge/plataforma-Windows%20x64-0078D6" alt="Windows x64">
  <img src="https://img.shields.io/badge/privacidad-100%25%20local-success" alt="Procesamiento 100% local">
  <img src="https://img.shields.io/badge/pruebas-262%20passed%20%7C%200%20skipped-success" alt="262 pruebas aprobadas">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-AGPL--3.0--only-blue" alt="Licencia AGPL-3.0-only"></a>
</p>

## Tabla de contenidos
---

- [Descripción y contexto](#descripción-y-contexto)
- [Guía de usuario](#guía-de-usuario)
- [Guía de instalación](#guía-de-instalación)
- [Cómo contribuir](#cómo-contribuir)
- [Autor/es](#autores)
- [Información adicional](#información-adicional)
- [Licencia](#licencia)

## Descripción y contexto
---

**Editor PDF Portable** permite abrir, leer, editar texto in situ, modificar tablas vectoriales (insertar/eliminar filas y columnas, ajustar alturas en mm), combinar múltiples PDFs e imágenes, aplicar OCR en español/inglés, censurar contenido, completar formularios, comprimir y firmar o imprimir documentos en Windows sin subir archivos a la nube ni requerir instalación previa.

### Novedades de la versión 2.1.7

- Nuevo icono original de hoja y lápiz coral sobre tinta azul, con SVG editable y archivo ICO multirresolución.
- **Edición vectorial de tablas más robusta:** composición plana de Form XObjects (profundidad 1) que evita bloqueos al insertar múltiples columnas seguidas, soporte para encabezados con relleno sin trazo y bordes finos rellenos (HTML a PDF), fusión de regiones contiguas, tolerancia sub-punto y ampliación confirmable de página cuando falta espacio al pie.
- **Interfaz nativa y accesibilidad:** lista de recientes navegable por teclado, menús contextuales y alertas de seguridad adaptados a modo claro y oscuro de Windows, anillos de foco consistentes y limpieza de emojis decorativos.

Descargá el paquete portable oficial desde [el último release en GitHub](https://github.com/Fede1771/Editor-portable/releases/latest) o en descarga directa: [EditorPDFPortable.zip](https://github.com/Fede1771/Editor-portable/releases/latest/download/EditorPDFPortable.zip).

## Guía de usuario
---

1. Descargá y extraé [`EditorPDFPortable.zip`](https://github.com/Fede1771/Editor-portable/releases/latest/download/EditorPDFPortable.zip) en cualquier carpeta o unidad USB (conservá la subcarpeta `_internal/` junto a `EditorPDFPortable.exe`).
2. Ejecutá `EditorPDFPortable.exe` (o `Abrir_EditorPortable.bat` desde el código fuente). No requiere permisos de administrador.
3. Arrastrá un PDF a la ventana o abrí archivos desde **Archivo** (`Ctrl + O`). Usá las dos franjas compactas superiores para navegar, hacer zoom, editar texto, manipular tablas o ejecutar herramientas desde el buscador `Ctrl + K`.

### Atajos principales

| Atajo | Acción |
| --- | --- |
| `Ctrl + O` | Abrir documento PDF |
| `Ctrl + Shift + N` | Combinar múltiples PDFs e imágenes |
| `Ctrl + K` | Buscador rápido de herramientas (`ToolFinder`) |
| `Ctrl + F` | Búsqueda de texto en el documento |
| `Ctrl + S` / `Ctrl + Shift + S` | Guardar / Guardar como |
| `Ctrl + P` | Imprimir mediante diálogo nativo de Windows |
| `Ctrl + Z` / `Ctrl + Y` | Deshacer / Rehacer operación |

Para aislar las preferencias en un archivo INI local en lugar del Registro de Windows, definí `$env:EDITORPDF_SETTINGS_DIR` antes de iniciar el ejecutable.

## Guía de instalación
---

### Requisitos previos

- **Sistema operativo:** Windows 10 o Windows 11 de 64 bits.
- **Para compilar desde fuente:** Python `3.12+` (probado en `3.14.11`), entorno virtual en `Proyecto/.venv` y dependencias fijadas en `Proyecto/requirements/requirements.lock`.

### Arquitectura del proyecto

```text
Editor portable/
├── Proyecto/
│   ├── app/              Módulos de interfaz Qt, visor, tablas, seguridad, OCR, impresión y optimizador
│   ├── data/             Iconos (app_icon.svg/.png/.ico), splash y datos tessdata
│   ├── docs/             Arquitectura e inventario de licencias de terceros
│   ├── requirements/     Dependencias exactas (requirements.lock y requirements-dev.txt)
│   ├── scripts/          Compilación PyInstaller (build_portable.py y .spec)
│   ├── tests/            Suite pytest (262 pruebas unitarias, integración y capturas Qt)
│   └── main.py           Punto de entrada y modo --self-test
├── docs/releases/        Notas de versión (2.1.6, 2.1.7)
├── LICENSES/             Textos de licencias de terceros
├── .unslop-anything/     Contexto nativo Qt y registro de visitas
├── DESIGN.md / PRODUCT.md Criterios visuales nativos y alcance offline
└── review-quality.ps1    Ejecución reproducible de las 262 pruebas con evidencia Qt
```

### Compilación, ejecución y pruebas

```powershell
# Preparar entorno virtual e instalar dependencias fijadas
python -m venv Proyecto\.venv
.\Proyecto\.venv\Scripts\python.exe -m pip install -r Proyecto\requirements\requirements.lock

# Ejecutar desde código fuente
.\Proyecto\.venv\Scripts\python.exe Proyecto\main.py

# Suite completa de pruebas y evidencia Qt offscreen (262 passed, 0 skipped)
.\review-quality.ps1

# Compilar ejecutable portable y ZIP en Programa/
.\Proyecto\.venv\Scripts\python.exe Proyecto\scripts\build_portable.py

# Autoprueba del binario empaquetado (sin UI)
Start-Process -FilePath '.\Programa\EditorPDFPortable\EditorPDFPortable.exe' -ArgumentList '--self-test', 'Proyecto\build\verificacion-release' -Wait -WindowStyle Hidden
```

### Dependencias

| Recurso | Uso en el proyecto | Licencia |
| --- | --- | --- |
| **PySide6 / Qt 6** | Interfaz nativa de escritorio y motor de impresión | LGPL-3.0 |
| **PyMuPDF / MuPDF** | Renderizado, edición vectorial, redacción e inspección PDF | AGPL-3.0 |
| **pypdf** | Manipulación auxiliar de objetos y streams PDF | BSD-3-Clause |
| **Tesseract OCR / tessdata** | Reconocimiento óptico de caracteres offline | Apache-2.0 |
| **PyInstaller** | Empaquetado autónomo Windows x64 | GPL-2.0 (con excepción bootloader) |

El detalle completo de versiones y hashes figura en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Cómo contribuir
---

1. Consultá [PRODUCT.md](PRODUCT.md), [DESIGN.md](DESIGN.md) y [AGENTS.md](AGENTS.md) para respetar la paleta nativa Qt (`QPalette`), los contratos de barra y el manejo seguro de URLs/archivos.
2. Reportá errores en [Issues](https://github.com/Fede1771/Editor-portable/issues) adjuntando un **PDF sintético o anonimizado**, nunca documentos personales o confidenciales.
3. Antes de enviar un pull request, verificá que `.\review-quality.ps1` apruebe el 100 % de las pruebas sin omitidas.

## Autor/es
---

- **Federico Burgos** — [@Fede1771](https://github.com/Fede1771)

## Información adicional
---

- [Notas de la versión 2.1.7](docs/releases/2.1.7.md)
- [Estructura detallada del proyecto](Proyecto/docs/ESTRUCTURA.md)
- [Registro de auditoría y seguridad](Proyecto/docs/auditoria/CORRECCIONES_AUDITORIA.md)
- [Sistema de diseño (`DESIGN.md`)](DESIGN.md) · [Producto (`PRODUCT.md`)](PRODUCT.md)

## Licencia
---

Este proyecto se distribuye bajo **GNU Affero General Public License v3.0 (`AGPL-3.0-only`)**. Consultá [LICENSE](LICENSE), [COPYRIGHT](COPYRIGHT) y [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Abrir, editar o guardar un PDF con la aplicación no somete tus documentos a esta licencia.
