# Dependencias y avisos de terceros

Revisión: **4 de diciembre de 2026**. Licencia del código propio:
**AGPL-3.0-only**, con texto completo en [LICENSE](LICENSE) y atribución en
[COPYRIGHT](COPYRIGHT). Las dependencias conservan sus propias licencias.

## Criterio de licencia

El editor importa PyMuPDF directamente y lo distribuye como motor PDF. Sus
metadatos instalados declaran la opción GNU AGPLv3 o licencia comercial de
Artifex. Este proyecto adopta la vía abierta AGPLv3, sin presumir una licencia
comercial. Elegir MIT para el editor no eliminaría las obligaciones de PyMuPDF.

PySide6 y Shiboken ofrecen LGPLv3/GPLv3 o licencia comercial. La ruta de este
proyecto es la licencia abierta aplicable a cada componente; se conservan los
textos LGPLv3 y GPLv3 y los avisos recibidos. Las condiciones comerciales de Qt
incluidas como aviso original no implican que este proyecto haya comprado una
licencia comercial. Los componentes Qt de terceros mantienen sus condiciones.

## Inventario del entorno fijado

Se revisaron todos los paquetes de `Proyecto/requirements/requirements.lock`
contra los metadatos de las mismas versiones instaladas. La tabla incluye
herramientas de desarrollo y dependencias transitivas: no todos estos paquetes
se importan directamente ni necesariamente se incluyen en el portable.

| Paquete | Versión | Licencia declarada o condición observada |
| --- | --- | --- |
| altgraph | 0.17.5 | MIT |
| colorama | 0.4.6 | BSD-3-Clause |
| fire | 0.7.1 | Apache-2.0 |
| flatbuffers | 25.12.19 | Apache 2.0 |
| fonttools | 4.67.0 | MIT |
| iniconfig | 2.3.1 | MIT |
| lxml | 6.1.3 | BSD-3-Clause |
| networkx | 3.7 | BSD-3-Clause |
| numpy | 2.5.4 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| onnxruntime | 1.31.0 | MIT License |
| opencv-python-headless | 5.0.0.93 | Apache 2.0 |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pefile | 2024.8.26 | MIT |
| pluggy | 1.7.0 | MIT |
| protobuf | 7.36.2 | 3-Clause BSD License |
| psutil | 7.2.2 | BSD-3-Clause |
| Pygments | 2.21.0 | BSD-2-Clause |
| pyinstaller | 6.22.3 | GPL-2.0-or-later con excepción de empaquetado; algunos archivos Apache-2.0 |
| pyinstaller-hooks-contrib | 2026.8 | GPL-2.0-or-later (hooks de compilación); Apache-2.0 (runtime hooks) |
| pymupdf | 2.0 | AGPL-3.0 (opción abierta; también existe licencia comercial) |
| pymupdf_layout | 2.0 | Paquete vacío de transición; implementación en PyMuPDF 2.0 |
| pymupdf4llm | 2.0 | Paquete vacío de transición; implementación en PyMuPDF 2.0 |
| pypdf | 6.21.2 | BSD-3-Clause |
| PySide6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| PySide6_Addons | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| PySide6_Essentials | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| PySide6_Pdf | 6.12.0.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| PySide6_WebEngine | 6.12.0.140 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| pytest | 9.1.1 | MIT |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause |
| pywin32 | 312 | PSF |
| PyYAML | 6.0.3 | MIT |
| setuptools | 84.2.0 | MIT |
| shiboken6 | 6.12.0 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| tabulate | 0.10.0 | MIT |
| termcolor | 3.3.0 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |

Los paquetes `pymupdf_layout` y `pymupdf4llm` **2.0** se describen en sus propios
metadatos como paquetes vacíos para facilitar migraciones. Su implementación
está en PyMuPDF 2.0; no se les asignó una licencia independiente inventada.

PyInstaller permite distribuir el resultado bajo la licencia del proyecto,
sujeto a las licencias de las dependencias, mediante su excepción de
empaquetado. Los hooks de compilación y los runtime hooks tienen condiciones
diferentes, conservadas en sus avisos originales.

## Runtime y OCR

- **CPython:** licencia PSF y avisos de sus componentes incluidos en
  `LICENSES/third-party/CPython/LICENSE.txt`.
- **Tesseract y datos de entrenamiento:** Apache-2.0. Se incluye el texto del
  repositorio oficial `tessdata_fast`. Los modelos locales son `eng.traineddata`
  y `spa.traineddata`; sus SHA-256 figuran en el inventario. No se verificó la
  revisión exacta de origen de esos dos archivos; no se atribuye una versión
  concreta sin evidencia.
- **Bibliotecas nativas y subcomponentes:** conservan sus avisos específicos.
  Los textos de NumPy, OpenCV, ONNX Runtime, fuentes y otros componentes se
  preservan donde estaban disponibles en los paquetes inspeccionados.
- **Lucide Icons (`Proyecto/data/icons/`):** iconografía vectorial SVG bajo
  licencia **ISC** (y MIT heredada para iconos derivados de Feather),
  conservada en `LICENSES/ISC-lucide.txt`.

## Textos y evidencia

Los avisos originales disponibles se copian sin modificar en
[`LICENSES/`](LICENSES/). El inventario de versiones, rutas relativas y hashes
está en [Proyecto/docs/licencias/inventario.json](Proyecto/docs/licencias/inventario.json).
Se incluye también Apache-2.0 para FlatBuffers, cuyos metadatos instalados
declaran esa licencia pero no incluyen un archivo de licencia separado.

Esta revisión cubre el código y entorno indicados; no certifica de forma
exhaustiva cada DLL, plugin, fuente o modelo de un ejecutable ya publicado.
Las versiones futuras y los cambios de dependencias requieren revisar sus
propios avisos y condiciones.

## Distribuir una versión nueva

1. Conservar `LICENSE`, `COPYRIGHT`, este archivo y `LICENSES/` junto al portable.
   El empaquetador del proyecto copia esos archivos antes de generar el ZIP.
2. Publicar el código fuente correspondiente a ese binario, sus instrucciones
   de compilación y las fuentes/avisos de componentes que exijan sus licencias.
   Identificar el commit o tag exacto y facilitar las fuentes correspondientes
   desde el mismo lugar de descarga; un enlace genérico a la rama principal
   no identifica por sí solo el código de una versión concreta.
3. Mantener las bibliotecas Qt sustituibles y respetar las condiciones de
   LGPLv3, sin imponer restricciones adicionales que las contradigan.
4. Verificar el contenido real del paquete y sus avisos antes de publicarlo.

Agregar estos archivos al repositorio no modifica los ZIP de releases anteriores.

## Fuentes oficiales consultadas

- [PyMuPDF: licencias](https://pymupdf.io/licensing).
- [Qt for Python: licencias](https://doc.qt.io/qtforpython-6/licenses.html).
- [Qt: obligaciones LGPL/GPL](https://www.qt.io/development/open-source-lgpl-obligations).
- [PyInstaller: licencia y excepción](https://pyinstaller.org/en/stable/license.html).
- [Tesseract](https://github.com/tesseract-ocr/tesseract) y
  [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast).
- [OSI: GNU AGPLv3](https://opensource.org/license/agpl-3.0).
- [SPDX: texto AGPL-3.0-only](https://github.com/spdx/license-list-data/blob/main/text/AGPL-3.0-only.txt).
