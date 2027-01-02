<h1 align="center">Editor PDF Portable</h1>

<p align="center">
  Editor de documentos PDF para Windows 10/11 x64 con procesamiento 100 % local, edición vectorial de tablas, OCR offline y distribución portable sin permisos de administrador.
</p>

<p align="center">
  <img src="Proyecto/data/app_icon.png" alt="Icono de Editor PDF Portable" width="96"/>
</p>

<p align="center">
  <a href="https://github.com/Fede1771/Editor-portable/releases/latest"><img src="https://img.shields.io/badge/versi%C3%B3n-2.2.6-blue" alt="Versión 2.2.6"></a>
  <img src="https://img.shields.io/badge/plataforma-Windows%20x64-0078D6" alt="Windows x64">
  <img src="https://img.shields.io/badge/privacidad-100%25%20local-success" alt="Procesamiento 100% local">
  <img src="https://img.shields.io/badge/pruebas-288%20passed%20%7C%200%20skipped-success" alt="288 pruebas aprobadas">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-AGPL--3.0--only-blue" alt="Licencia AGPL-3.0-only"></a>
</p>

## Tabla de contenidos
---

- [Descripción y contexto](#descripción-y-contexto)
  - [Novedades de la versión 2.2.0](#novedades-de-la-versión-220)
  - [Comparativa frente a otros softwares](#comparativa-frente-a-otros-softwares)
- [Guía de usuario](#guía-de-usuario)
  - [Inicio rápido](#inicio-rápido)
  - [Interfaz de barra compacta](#interfaz-de-barra-compacta)
  - [Edición vectorial de tablas](#edición-vectorial-de-tablas)
  - [Guía por tareas](#guía-por-tareas)
  - [Atajos de teclado](#atajos-de-teclado)
  - [Limitaciones técnicas](#limitaciones-técnicas)
  - [Privacidad, almacenamiento y preguntas frecuentes](#privacidad-almacenamiento-y-preguntas-frecuentes)
- [Guía de instalación](#guía-de-instalación)
  - [Requisitos previos](#requisitos-previos)
  - [Arquitectura del proyecto](#arquitectura-del-proyecto)
  - [Desarrollo, pruebas y compilación](#desarrollo-pruebas-y-compilación)
  - [Dependencias](#dependencias)
- [Cómo contribuir](#cómo-contribuir)
- [Autor/es](#autores)
- [Información adicional](#información-adicional)
- [Licencia](#licencia)

## Descripción y contexto
---

**Editor PDF Portable** permite abrir, leer, editar texto in situ, modificar tablas vectoriales (insertar/eliminar filas y columnas, ajustar alturas en milímetros), combinar múltiples PDFs e imágenes, aplicar OCR local en español e inglés, censurar contenido, completar formularios AcroForms, comprimir e imprimir documentos en Windows sin subir archivos a la nube ni requerir instalación.

Descargá el paquete oficial desde [el último release en GitHub](https://github.com/Fede1771/Editor-portable/releases/latest) o mediante enlace directo: [`EditorPDFPortable.zip`](https://github.com/Fede1771/Editor-portable/releases/latest/download/EditorPDFPortable.zip) ([verificación SHA-256](https://github.com/Fede1771/Editor-portable/releases/latest/download/EditorPDFPortable.zip.sha256)).

### Novedades de la versión 2.2.0

- **Iconografía Lucide Icons:** 49 iconos vectoriales SVG (`Proyecto/data/icons/`) tintados dinámicamente con la paleta activa de Windows (`QPalette`).
- **Modo portátil automático (`portable.txt`):** guarda preferencias en `EditorPDFData\settings.ini` junto al ejecutable sin modificar el Registro de Windows.
- **Auditoría post-censura y comparador de PDFs:** verificación de texto residual, metadatos, adjuntos y anotaciones (`Auditar censura y metadatos…`) junto con comparación página por página (`Comparar con otro PDF…`).
- **OCR preprocesado, firmas y CLI headless:** *deskew* y limpieza OpenCV antes de Tesseract con verificación previa editable, detección de firmas digitales con guardado incremental selectivo y subcomandos `cli` (`info`, `audit`, `compare`, `combine`, `compress`, `ocr`, `extract-text`) sin cargar Qt.

### Comparativa frente a otros softwares

| Característica | Editor PDF Portable | Adobe Acrobat / Foxit | PDF-XChange Editor | LibreOffice Draw | iLovePDF / Smallpdf |
| --- | --- | --- | --- | --- | --- |
| **Privacidad y conexión** | **100 % local**, sin cuentas ni nube | Local; suele promover cuenta, telemetría y nube | Local (sin cuenta obligatoria) | 100 % local | En la nube (sube los archivos a servidores externos) |
| **Instalación y permisos (UAC)** | **Portable sin UAC** (ZIP / USB) | Instalador pesado (requiere admin) | Instalador estándar o portable oficial | Suite completa pesada (o PortableApps) | Sin instalación (requiere navegador e internet) |
| **Edición de texto in situ** | Directa con blindaje geométrico y vectores intactos | Completa (de pago) | Completa (funciones avanzadas bajo licencia) | Importa como dibujo (puede alterar fuentes y diseño) | Básica en navegador (limitada gratis) |
| **Edición vectorial de tablas** | **Nativa** (filas/columnas, alto en mm, sin rasterizar) | Limitada o rígida (de pago) | Edición de objetos, sin redimensionado dedicado de grillas | Reconversión de líneas y cajas sueltas | No disponible |
| **Combinar PDFs e imágenes** | Nativo y sin límites, con marcadores | Completo (de pago) | Disponible (funciones Pro con licencia) | Manual página por página | Cuotas diarias y límite de tamaño gratis |
| **OCR offline (`spa` / `eng`)** | Incluido offline (Tesseract `spa`/`eng`) | Incluido en planes pagos | Básico gratis; motor mejorado de pago | No incluido | En la nube y limitado en plan gratis |
| **Censura real de contenido** | Incluida (`R`) y búsqueda de patrones | Incluida en versiones Pro | Licencia Pro (marca de agua en gratis) | Solo borrado manual de objetos | Limitada / de pago |
| **Costo y licencia** | Gratis y abierto (`AGPL-3.0-only`) | Suscripción paga | *Freemium* (funciones Pro con marca de agua) | Gratis y abierto (`MPL-2.0`) | *Freemium* con suscripción mensual |

> [!NOTE]
> La comparativa resume el enfoque típico de cada herramienta en Windows; las prestaciones exactas pueden variar según edición, versión o plan contratado.

## Guía de usuario
---

### Inicio rápido

1. Descargá y extraé [`EditorPDFPortable.zip`](https://github.com/Fede1771/Editor-portable/releases/latest/download/EditorPDFPortable.zip) en cualquier carpeta o unidad USB, conservando la subcarpeta `_internal/` junto a `EditorPDFPortable.exe`.
2. Ejecutá `EditorPDFPortable.exe` (o `Abrir_EditorPortable.bat` desde el código fuente). No requiere permisos de administrador.
3. Arrastrá un PDF a la ventana o abrí archivos desde **Archivo** (`Ctrl + O`). Usá el buscador rápido `Ctrl + K` para llegar directo a cualquier herramienta.

### Interfaz de barra compacta

Para maximizar el área útil de lectura, la ventana reemplaza las cintas altas con pestañas por dos franjas horizontales compactas y un panel lateral colapsable con iconografía vectorial SVG:

```text
+---------------------------------------------------------------------------------------------------+
| [Archivo v] [Guardar] [<] [>] [ 1 / 15 ] [-] [ 100% v ] [+] [Ancho] [Pagina] [Herramientas]       | <- Navegacion y zoom
+---------------------------------------------------------------------------------------------------+
| [Seleccionar] [Editar texto] [Censurar] [Imagen] [Mano] [Tablas v] [Anotar v] [Paginas v] [Doc v] | <- Herramientas frecuentes
+---------------------------------------------------------------------------------------------------+
```

- **Franja superior (navegación y zoom):** menú **Archivo**, botón **Guardar** (`Ctrl + S`), salto de página directo, selector de zoom numérico y botones de ajuste instantáneo **Ancho** (`Ctrl + 1`) y **Página** (`Ctrl + 2`), más el buscador **Herramientas** (`Ctrl + K`), que normaliza mayúsculas y acentos.
- **Franja inferior (herramientas frecuentes):** accesos directos a **Seleccionar** (`V`), **Editar texto** (`T`), **Censurar** (`R`), **Imagen** (`I`), **Mano** (`H`) y **Tablas** (`B`), junto con menús agrupados (**Tablas**, **Anotar**, **Páginas**, **Documento**).
- **Panel lateral vectorial SVG:** pestañas colapsables de **Páginas**, **Marcadores**, **Anotaciones** y **Adjuntos** con renderizado nítido en pantallas estándar y HiDPI.
- **Diseño adaptable (`FlowLayout`):** los controles se reacomodan según el ancho disponible y pasan botones secundarios a modo de solo icono en ventanas angostas.

### Edición vectorial de tablas

El motor `app/Documentos/table_edit.py` modifica grillas vectoriales existentes sin rasterizar la página a imagen ni alterar la identidad del objeto `Page`. Utiliza composición vectorial plana de profundidad 1, fusión de regiones contiguas y detección de encabezados rellenos sin trazo y bordes finos rellenos (típicos de HTML a PDF).

```mermaid
flowchart LR
    A[1. Abrir PDF con tabla vectorial] --> B[2. Seleccionar celda con V o B]
    B --> C[3. Identificar fila y columna]
    C --> D[4. Insertar o eliminar fila o columna]
    D --> E[5. Ajustar alto en mm con vista previa]
    E --> F[6. Aplicar cambios]
    F --> G[7. Deshacer o Rehacer]
    G --> H[8. Guardar documento]
```

1. **Seleccionar una celda:** hacé clic sobre cualquier celda con **Seleccionar** (`V`) o **Tablas** (`B`). La barra contextual mostrará el identificador exacto (por ejemplo, `Tabla 1 · Fila 2 · Columna 3`).
2. **Insertar o eliminar filas y columnas:** las filas nuevas heredan bordes, relleno y estructura de la fila adyacente; las columnas nuevas redistribuyen el ancho proporcionalmente respetando encabezados combinados horizontalmente. Al eliminar una fila, el contenido inferior sube para cerrar el espacio.
3. **Ajustar altura con vista previa en vivo:** ingresá el valor en **Alto (mm)** para previsualizar el resultado antes de confirmar, o arrastrá el borde inferior de la fila con el cursor vertical (`↕`).
4. **Confirmar, deshacer y guardar:** presioná **Aplicar** para consolidar el cambio vectorial (si falta espacio al pie, solicitará confirmación para ampliar la página), `Ctrl + Z` / `Ctrl + Y` para deshacer o rehacer desde el historial de la pestaña, y `Ctrl + S` para guardar.

> [!NOTE]
> Para estirar una página completa o realizar un corte por coordenada vertical `Y` arbitraria en puntos, usá **Tablas → Ampliación avanzada…**.

### Guía por tareas

| Área | Capacidades principales |
| --- | --- |
| **Lectura y navegación** | Apertura predeterminada en ajuste a página (`FIT_PAGE`), vista continua, simple o doble enfrentada, zoom con `Ctrl + 1`, `Ctrl + 2` y `Ctrl + rueda`, miniaturas SVG, rotación visual de 90°, búsqueda con resaltado (`Ctrl + F`) y preservación exacta de la posición de lectura al editar o deshacer. |
| **Edición de texto in situ** | Motor `app/Documentos/content_ops.py` con blindaje geométrico que delimita el área de redacción (`redact_rect`) frente a renglones vecinos para evitar recortar letras adyacentes, preservación total de vectores (`PDF_REDACT_LINE_ART_NONE`), muestreo automático de tipografía y fondo sin estampar marcos negros espurios, creación de cuadros nuevos y barra flotante al seleccionar texto (Copiar `Ctrl + C`, Editar, Resaltar `Shift + H`, Subrayar `Shift + U`, Tachar `Shift + S`). |
| **Organización de páginas** | Arrastrar y soltar miniaturas para reordenar, rotar permanentemente, duplicar, extraer páginas seleccionadas, insertar páginas en blanco y agregar numeración automática, encabezados, pies de página o marcas de agua. |
| **Anotaciones y formularios** | Resaltado, subrayado, tachado, lápiz libre (`P`), notas adhesivas, completado de formularios interactivos AcroForms (texto, casillas, opciones, listas) y aplanado definitivo dentro del contenido gráfico. |
| **OCR offline** | Digitalización local de documentos escaneados o imágenes a PDF buscable en español (`spa`) e inglés (`eng`) usando los modelos empaquetados en `Proyecto/data/tessdata/`, sin conexión externa. |
| **Censura y Sesión Privada** | Selección manual con **Censurar** (`R`) y detección automática de patrones (números de documento, correos o términos). Revisá la copia guardada, adjuntos, anotaciones y metadatos antes de compartirla. El modo **Sesión Privada** evita registrar recientes y aísla temporales de la sesión. |
| **Compresión inteligente** | Perfiles preconfigurados (`Ctrl + Shift + C`) con reescalado de DPI y compresión JPEG de mapas de bits manteniendo nítidos los textos vectoriales y líneas. |
| **Combinar, exportar y adjuntos** | Combinador nativo (`Ctrl + Shift + N`) para unir PDFs e imágenes (`.png`, `.jpg`, `.jpeg`, `.bmp`, `.tiff`, `.webp`) con reordenamiento, marcadores automáticos y ajuste de página (original, A4 o Carta); exportación de páginas a PNG/JPEG con rango y DPI configurables; gestor de adjuntos embebidos (`Ctrl + Shift + A`). |
| **Impresión nativa** | Diálogo nativo de Windows mediante `QtPrintSupport` (`QPrinter`, `Ctrl + P`) con selección de impresora local o de red, rangos o páginas seleccionadas, incluyendo ediciones en curso. |

### Atajos de teclado

| Atajo | Acción |
| --- | --- |
| `Ctrl + O` | Abrir documento PDF |
| `Ctrl + Shift + N` | Combinar múltiples PDFs e imágenes |
| `Ctrl + K` | Buscador rápido de herramientas (`ToolFinder`) |
| `Ctrl + F` | Buscar texto en el documento |
| `Ctrl + S` / `Ctrl + Shift + S` | Guardar / Guardar como copia nueva |
| `Ctrl + P` | Imprimir mediante diálogo nativo |
| `Ctrl + Z` / `Ctrl + Y` | Deshacer / Rehacer operación |
| `V` / `T` / `B` / `R` | Seleccionar / Editar texto / Tablas / Censurar |
| `Ctrl + 1` / `Ctrl + 2` | Ajustar al ancho / Ajustar a página completa |
| `Esc` | Cerrar barra contextual de tablas o cancelar selección |

<details>
<summary>Ver tabla completa de los 28 atajos verificados</summary>

| Atajo | Acción | Contexto |
| --- | --- | --- |
| `Ctrl + O` | Abrir documento PDF | Global |
| `Ctrl + Shift + N` | Combinar archivos (PDFs e imágenes) en un único documento | Global |
| `Ctrl + S` | Guardar cambios en el documento actual | Global |
| `Ctrl + Shift + S` | Guardar como copia nueva | Global |
| `Ctrl + W` | Cerrar la pestaña actual | Global |
| `Ctrl + P` | Imprimir documento mediante diálogo nativo | Global |
| `Ctrl + F` | Buscar texto en el documento | Visor |
| `Ctrl + K` | Abrir el buscador de herramientas por nombre | Global |
| `Ctrl + C` | Copiar el texto seleccionado al portapapeles | Selección |
| `Ctrl + Z` | Deshacer la última acción | Historial |
| `Ctrl + Y` | Rehacer la última acción deshecha | Historial |
| `V` | Activar herramienta de selección y puntero | Herramientas |
| `T` | Activar herramienta de edición de texto | Herramientas |
| `B` | Activar herramienta de edición de tablas | Herramientas |
| `R` | Activar herramienta de censura permanente | Herramientas |
| `I` | Insertar imagen en la página | Herramientas |
| `H` | Activar herramienta de desplazamiento (Mano) | Herramientas |
| `P` | Activar herramienta de dibujo libre (Lápiz) | Herramientas |
| `L` | Insertar enlace web o salto interno | Herramientas |
| `Shift + H` | Resaltar texto o área | Anotaciones |
| `Shift + U` | Subrayar texto | Anotaciones |
| `Shift + K` | Tachar texto | Anotaciones |
| `Ctrl + 1` | Ajustar vista al ancho de la página | Visualización |
| `Ctrl + 2` | Ajustar vista a la página completa | Visualización |
| `Ctrl + +` / `Ctrl + -` | Aumentar / Reducir nivel de zoom | Visualización |
| `Ctrl + Shift + C` | Comprimir y optimizar tamaño del PDF | Documento |
| `Ctrl + Shift + A` | Administrador de archivos adjuntos embebidos | Documento |
| `Esc` | Cerrar barra contextual de tablas o cancelar selección | Interacción |

</details>

### Limitaciones técnicas

1. **Tablas con geometría vectorial detectable:** la detección usa trazos vectoriales (`strategy="lines_strict"`). Los escaneos o tablas incrustadas como imagen requieren vectorización previa; aplicar OCR vuelve buscable el texto, pero no reconstruye bordes vectoriales editables.
2. **Orientación y recorte de página:** la barra contextual de tablas opera sobre páginas con rotación `0°` y `cropbox_position == (0, 0)` para evitar desplazamientos desalineados.
3. **Celdas combinadas verticalmente:** si una fila está atravesada por una celda combinada verticalmente, se bloquea su eliminación o redimensionado para no romper la integridad del bloque.
4. **Protección de contenido lateral:** cuando ampliar o quitar una fila cortaría bloques de texto o gráficos ubicados a los costados de la tabla, la operación se bloquea con un aviso explícito.
5. **Tamaño físico de página vs. espacio al pie:** por defecto las operaciones contextuales conservan el tamaño físico de la página y rechazan ampliaciones sin margen inferior suficiente; para expandir la página completa usá la confirmación al pie o *Ampliación avanzada*.
6. **Redistribución de columnas:** al agregar o quitar columnas, las celdas restantes se escalan horizontalmente dentro del ancho original de la tabla (no es un motor de reflujo semántico de párrafos extensos).
7. **Elementos interactivos en columnas:** si existen notas, enlaces o campos de formulario dentro de la tabla que no puedan reubicarse con precisión geométrica, la redistribución se bloquea preventivamente.
8. **Edición vs. censura:** eliminar una fila o columna es una operación de maquetación. Para remover datos confidenciales usá **Censurar** (`R`) y revisá la copia guardada.

### Privacidad, almacenamiento y preguntas frecuentes

- **Procesamiento local:** las operaciones PDF, combinación y OCR se ejecutan íntegramente en tu equipo. Solo abrir enlaces web externos o imprimir en una impresora de red delega esa acción en servicios del sistema.
- **Modo portátil automático (`portable.txt`):** el paquete distribuido incluye `portable.txt` junto a `EditorPDFPortable.exe` para guardar las preferencias automáticamente en `EditorPDFData\settings.ini` sin tocar el Registro de Windows. También podés definir `EDITORPDF_SETTINGS_DIR` desde PowerShell:
  ```powershell
  $env:EDITORPDF_SETTINGS_DIR = Join-Path (Get-Location) 'preferencias'
  .\Programa\EditorPDFPortable\EditorPDFPortable.exe
  ```
- **Herramientas agregadas:** auditoría post-censura y de metadatos (`Auditar censura y metadatos…`), preprocesado automático de escaneos (*deskew* y limpieza de fondo) y verificación previa de OCR, comparación versión a versión (`Comparar con otro PDF…`), detección de firmas digitales con guardado incremental selectivo y CLI headless por lotes (`EditorPDFPortable.exe cli --help` o `python Proyecto/main.py cli --help`).
- **Temporales de trabajo:** el gestor limpia automáticamente los archivos temporales al cerrar la aplicación o al recuperar residuos tras un cierre inesperado.

<details>
<summary>Preguntas frecuentes (FAQ)</summary>

**¿Por qué Windows SmartScreen muestra una advertencia al abrir el portable por primera vez?**
Un ejecutable sin firma digital o con poca reputación inicial en Windows puede activar SmartScreen. Verificá que provenga de los [releases oficiales de este repositorio](https://github.com/Fede1771/Editor-portable/releases) y compará el archivo `.sha256` incluido en la publicación.

**¿El programa deja archivos en la computadora o modifica el Registro de Windows?**
No instala servicios ni archivos en carpetas del sistema. Además, el paquete distribuido incluye `portable.txt` para guardar las preferencias localmente en `EditorPDFData\settings.ini` sin tocar el Registro de Windows (también podés usar `$env:EDITORPDF_SETTINGS_DIR`), y algunas tareas (como OCR o adjuntos) crean temporales aislados que se limpian al salir.

**¿Cómo sé si la tabla de mi PDF es editable con la herramienta vectorial?**
Hacé clic en una celda con `V` o `B`: si la grilla vectorial es detectable, se abrirá la barra contextual. Poder seleccionar texto en un documento escaneado con OCR no implica que existan líneas vectoriales editables.

**¿Necesito permisos de administrador para usar el editor?**
No. Está pensado para equipos de trabajo o entornos corporativos sin elevación de privilegios (UAC).

</details>

## Guía de instalación
---

### Requisitos previos

- **Sistema operativo:** Windows 10 o Windows 11 de 64 bits.
- **Para desarrollo y compilación:** Python `3.12+` (recomendado y probado en CPython `3.14` x64), entorno virtual en `Proyecto\.venv` y versiones fijadas en `Proyecto\requirements\requirements.lock`.

### Arquitectura del proyecto

```mermaid
graph TD
    UI["Interfaz de Usuario (PySide6 / Qt 6)"] --> Main["Ventana Principal y ToolsPanel"]
    Main --> Viewer["Visor de Páginas (PdfView)"]
    Viewer --> Popups["Barras Contextuales (TableToolbar / TextSelectionPopup)"]
    Viewer --> Ops["Operaciones de Documento (operations.py)"]
    Viewer --> TableEngine["Motor Vectorial de Tablas (table_edit.py)"]
    Ops & TableEngine --> CoreMuPDF["PyMuPDF 2.0 (Artifex MuPDF)"]
    Main --> LocalOCR["OCR Offline (tessdata spa/eng)"]
    Main --> Combiner["Combinador Nativo (creation.py)"]
    Main --> PrintSubsystem["Soporte de Impresión (QtPrintSupport)"]
```

```text
Editor portable/
├── Proyecto/
│   ├── app/              Módulos Qt, visor, tablas, seguridad, OCR, impresión y optimizador
│   ├── data/             Iconos (app_icon.svg/.png/.ico, icons/*.svg), splash y datos tessdata
│   ├── docs/             Arquitectura, historial de auditoría y licencias de terceros
│   ├── requirements/     requirements.txt, requirements-dev.txt y requirements.lock
│   ├── scripts/          Compilación PyInstaller (build_portable.py y .spec)
│   ├── tests/            Suite pytest (288 pruebas unitarias, integración y capturas Qt)
│   └── main.py           Punto de entrada, modo --self-test y CLI headless
├── docs/releases/        Notas de versión (2.1.6, 2.1.7, 2.2.0, 2.2.1, 2.2.2, 2.2.3, 2.2.4, 2.2.5, 2.2.6)
├── LICENSES/             Textos de licencias de terceros
├── .unslop-anything/     Contexto nativo Qt y registro de verificación visual
├── THREAT-MODEL.md       Modelo de amenazas y fronteras de confianza
├── DESIGN.md / PRODUCT.md Criterios visuales nativos y alcance offline
└── review-quality.ps1    Ejecución reproducible de las 272 pruebas con evidencia Qt
```

### Desarrollo, pruebas y compilación

```powershell
# 1. Crear entorno virtual e instalar versiones exactas del lock
python -m venv Proyecto\.venv
.\Proyecto\.venv\Scripts\python.exe -m pip install -r Proyecto\requirements\requirements.lock
# (Opcional) Rangos de desarrollo: -r Proyecto\requirements\requirements-dev.txt

# 2. Ejecutar desde el código fuente (o .\Proyecto\run.bat)
.\Proyecto\.venv\Scripts\python.exe Proyecto\main.py

# 3. Suite completa de pruebas con evidencia Qt offscreen (272 passed, 0 skipped)
.\review-quality.ps1
# Ejecución directa de pytest: .\Proyecto\.venv\Scripts\python.exe -m pytest Proyecto\tests -q

# 4. Compilar carpeta portable y ZIP en Programa/
# Flags opcionales: --dist-dir <ruta>  --work-dir <ruta>  --no-zip
.\Proyecto\.venv\Scripts\python.exe Proyecto\scripts\build_portable.py

# 5. Autoprueba del ejecutable compilado (sin abrir UI)
$check = Start-Process -FilePath '.\Programa\EditorPDFPortable\EditorPDFPortable.exe' -ArgumentList '--self-test', 'Proyecto\build\verificacion-release' -Wait -PassThru -WindowStyle Hidden
$check.ExitCode
Get-Content Proyecto\build\verificacion-release\self_test_result.json
```

El reporte `self_test_result.json` debe devolver `"ok": true` en las cuatro comprobaciones integradas: `independent_process`, `images`, `encrypted_compression` y `ocr`.

<details>
<summary>Solución de problemas durante la compilación</summary>

- **Archivos bloqueados (`PermissionError` o `Acceso denegado`):** guardá tus documentos y cerrá la instancia que esté ejecutando `EditorPDFPortable.exe`. Si quedó algún proceso residual de pruebas, verificá su ruta y PID antes de cerrarlo (evitá terminar todos los procesos por nombre si tenés sesiones abiertas con cambios sin guardar).
- **Directorio temporal restringido:** configurá un temporal local dentro del proyecto antes de compilar:
  ```powershell
  New-Item -ItemType Directory -Force Proyecto\build\test-temp | Out-Null
  $env:TEMP = Join-Path (Get-Location) 'Proyecto\build\test-temp'
  $env:TMP = $env:TEMP
  ```

</details>

### Dependencias

| Recurso | Uso en el proyecto | Licencia |
| --- | --- | --- |
| **Python / CPython 3.14 x64** | Runtime principal y coordinación modular | PSF-2.0 |
| **PySide6 / Qt 6** (`QtWidgets`, `QtSvg`, `QtPrintSupport`) | Interfaz nativa HiDPI, iconos vectoriales e impresión Windows | LGPL-3.0 |
| **PyMuPDF 2.0 / MuPDF** | Renderizado, edición vectorial, redacción e inspección PDF | AGPL-3.0 |
| **pypdf** | Inspección auxiliar de objetos, formularios y streams PDF | BSD-3-Clause |
| **Tesseract OCR / `tessdata`** | Reconocimiento óptico local (`spa` / `eng`) | Apache-2.0 |
| **Lucide Icons** | Iconografía vectorial SVG de barra, paneles y menús | ISC |
| **PyInstaller** | Empaquetado autónomo `onedir` para Windows x64 | GPL-2.0 (con excepción bootloader) |
| **pytest** | Suite automatizada de 272 pruebas unitarias, integración y Qt | MIT |

La definición de rangos y versiones exactas vive en [`Proyecto/requirements/requirements.txt`](Proyecto/requirements/requirements.txt), [`Proyecto/requirements/requirements-dev.txt`](Proyecto/requirements/requirements-dev.txt) y [`Proyecto/requirements/requirements.lock`](Proyecto/requirements/requirements.lock). El detalle de versiones y avisos legales figura en [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

<details>
<summary>Dependencias transitivas fijadas en requirements.lock</summary>

El código de `app/` importa directamente **PySide6**, **PyMuPDF** y **pypdf**. El archivo `requirements.lock` fija además dependencias transitivas de Qt, PyMuPDF, PyInstaller y pytest que están instaladas en el entorno sin activar navegadores web ni servicios externos de IA en la interfaz:

- **Ecosistema Qt / PySide6:** `PySide6_Essentials`, `PySide6_Addons`, `shiboken6`, `PySide6_Pdf` y `PySide6_WebEngine` (el visor del editor usa PyMuPDF y no embebe navegador web).
- **Ecosistema PyMuPDF y procesamiento:** `pymupdf_layout`, `pymupdf4llm`, `NumPy`, `onnxruntime`, `opencv-python-headless`, `NetworkX`, `PyYAML`, `tabulate`, `FlatBuffers`, `protobuf`, `fonttools`, `lxml`.
- **Empaquetado, CLI auxiliar y pruebas:** `altgraph`, `pefile`, `pyinstaller-hooks-contrib`, `pywin32-ctypes`, `packaging`, `setuptools`, `iniconfig`, `pluggy`, `Pygments`, `colorama`, `fire`, `termcolor`, `typing_extensions`.

</details>

## Cómo contribuir
---

1. Consultá [PRODUCT.md](PRODUCT.md), [DESIGN.md](DESIGN.md) y [AGENTS.md](AGENTS.md) para respetar la paleta nativa Qt (`QPalette`), los contratos de barra y el manejo seguro de rutas.
2. Reportá errores en [Issues](https://github.com/Fede1771/Editor-portable/issues) adjuntando un **PDF sintético o anonimizado**, nunca documentos personales o confidenciales.
3. Antes de enviar un pull request, ejecutá `.\review-quality.ps1` y verificá que apruebe el 100 % de las pruebas sin casos omitidos.

## Autor/es
---

- **Federico Burgos** — [@Fede1771](https://github.com/Fede1771)

## Información adicional
---

- [Notas de la versión 2.2.6](docs/releases/2.2.6.md)
- [Notas de la versión 2.2.5](docs/releases/2.2.5.md)
- [Notas de la versión 2.2.4](docs/releases/2.2.4.md)
- [Notas de la versión 2.2.3](docs/releases/2.2.3.md)
- [Notas de la versión 2.2.1](docs/releases/2.2.1.md)
- [Notas de la versión 2.2.0](docs/releases/2.2.0.md)
- [Estructura detallada del proyecto](Proyecto/docs/ESTRUCTURA.md)
- [Modelo de amenazas (`THREAT-MODEL.md`)](THREAT-MODEL.md)
- [Registro técnico de auditoría y seguridad](Proyecto/docs/auditoria/CORRECCIONES_AUDITORIA.md)
- [Sistema de diseño (`DESIGN.md`)](DESIGN.md) · [Alcance del producto (`PRODUCT.md`)](PRODUCT.md)
- [Repositorio en GitHub](https://github.com/Fede1771/Editor-portable) · [Canal de reportes e Issues](https://github.com/Fede1771/Editor-portable/issues)

## Licencia
---

**Editor PDF Portable** se distribuye bajo **GNU Affero General Public License v3.0 (`AGPL-3.0-only`)**, en coherencia con la integración directa del motor **PyMuPDF / MuPDF**.

- Podés usar, estudiar, modificar y redistribuir el software respetando los avisos y facilitando el código fuente correspondiente (incluyendo acceso en red a versiones modificadas).
- El programa se entrega **sin garantía**, en los términos de [LICENSE](LICENSE).
- **Tus PDF siguen siendo tuyos:** abrir, editar o guardar un documento no somete tu archivo a la licencia AGPL.
- Qt/PySide6, pypdf, Python, Tesseract y Lucide Icons (`LICENSES/ISC-lucide.txt`) conservan sus licencias originales detalladas en [COPYRIGHT](COPYRIGHT) y [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
