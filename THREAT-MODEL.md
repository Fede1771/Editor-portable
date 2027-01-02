# Threat model: Editor PDF Portable
<!-- threat-model-format: 1 -->

## System
Aplicación de escritorio Windows para editar, censurar, combinar, comprimir, hacer OCR e imprimir documentos PDF localmente sin subir archivos a servicios externos (`Proyecto/app/`, Python + PySide6/Qt + PyMuPDF). Se distribuye como paquete portable compilado. Las carpetas `Programa/` (artefacto compilado) y `Proyecto/tests/` no forman parte del código fuente editable evaluado en producción.

## Principals
- P1 Autor de un PDF o archivo adjunto no confiable: origen externo que fabrica un PDF con contenido activo, estructuras malformadas, adjuntos peligrosos, enlaces phishing, metadatos manipulados o bombas de descompresión/recursión. Controls: estructura binaria del PDF, flujos de contenido, diccionarios de acciones, formularios/XFA, nombres y bytes de adjuntos, URLs embebidas. Trusted for: nada.
- P2 Usuario local de Windows: persona que abre documentos sensibles, aplica censuras, extrae adjuntos, usa el modo privado o ejecuta comandos CLI. Controls: selección de archivos, patrones/términos de censura, rutas de salida y opciones de interfaz/CLI. Trusted for: operación normal en su propio perfil de usuario; el editor debe protegerlo de pérdidas silenciosas, rastros residuales y ejecución accidental.
- P3 Aplicaciones externas de Windows: visor asociado al abrir adjuntos (`os.startfile`), navegador (`QDesktopServices.openUrl`), subsistema de impresión y binarios de Tesseract/OCR. Controls: interpretación del archivo/URL despachado. Trusted for: abrir únicamente rutas/URLs previamente sanitizadas, marcadas y confirmadas.

## Assets
- A1 Confidencialidad de documentos sensibles: contenido censurado, metadatos `/Info` y XMP, anotaciones, valores de formularios, archivos temporales y portapapeles. Un fallo de redacción o limpieza deja datos expuestos tras "censurar" o cerrar el modo privado.
- A2 Integridad de archivos del usuario: el PDF original y los archivos locales del usuario no deben corromperse, sobrescribirse silenciosamente ni sufrir escapes de ruta (*Path Traversal*).
- A3 Seguridad de ejecución en el equipo Windows: el usuario no debe ejecutar código arbitrario ni abrir binarios/scripts embebidos al inspeccionar un PDF hostil o sus enlaces.

## Wanted
- W1 *Path Traversal*, colisiones destructivas, bypass de `DANGEROUS_EXTENSIONS`, pérdida de marca MOTW (`:Zone.Identifier`) o apertura insegura de adjuntos/URLs (`os.startfile`, `QDesktopServices.openUrl`). Where: S2, S1. Why: ejecución de archivos maliciosos o sobrescritura fuera de la carpeta elegida.
- W2 Bypass del escáner/limpiador de contenido activo (`/JavaScript`, `/Launch`, `/OpenAction`, `/AA`, `/GoToR`, XFA) o bucles/consumo excesivo al parsear diccionarios PDF. Where: S1, S2. Why: evasión de protecciones o denegación de servicio local.
- W3 Fuga de datos censurados o metadatos residuales (redacción incompleta, silenciamiento de errores en auditoría, temporales sin borrado seguro o fuga del portapapeles en modo privado). Where: S3, S4. Why: compromiso directo de la promesa principal del producto.
- W4 Inyección de argumentos, rutas inseguras o ReDoS en patrones CLI/OCR/auditoría. Where: S3, S5. Why: fallo o bloqueo al procesar documentos por lotes o comandos automatizados.

## Not wanted
- N1 Atacantes que ya poseen privilegios de administrador o ejecución local en la cuenta del usuario. Reason: fuera de la frontera de confianza de una app de escritorio monousuario. Source: `PRODUCT.md`.
- N2 Artefactos compilados en `Programa/**` y pruebas en `Proyecto/tests/**`. Reason: `Programa/` es salida compilada y `tests/` no se distribuye como runtime. Source: `README.md`.
- N3 Fidelidad visual del diálogo nativo de impresión de Windows o lectores de pantalla no verificables en modo headless. Reason: limitación conocida documentada. Source: `DESIGN.md`.

## Validation
- V1 Todo hallazgo debe identificar el vector de entrada (`P1`–`P2`), el archivo:línea exacto, el control ausente o evadible y un impacto reproducible con PDF sintético en directorio temporal.
- V2 Pruebas automatizadas: desde `Proyecto/`, ejecutar `.\.venv\Scripts\pytest.exe` (sin usar documentos personales ni imprimir en hardware real).

## Surfaces
### S1 Ingesta, parseo, edición, conversión y guardado de PDFs
- paths: `Proyecto/app/Documentos/document_io.py`, `Proyecto/app/Documentos/pdf_objects.py`, `Proyecto/app/Documentos/content_ops.py`, `Proyecto/app/Documentos/operations.py`, `Proyecto/app/Documentos/optimizer.py`, `Proyecto/app/Documentos/forms.py`, `Proyecto/app/Documentos/table_edit.py`, `Proyecto/app/Documentos/annotations.py`, `Proyecto/app/Documentos/compare.py`, `Proyecto/app/Documentos/conversion.py`, `Proyecto/app/Documentos/creation.py`, `Proyecto/app/Documentos/render_utils.py`
- reached by: P1, P2
- input: bytes/rutas PDF, parámetros de conversión, formularios y edición.
- invariants:
  - I1 El guardado usa respaldo temporal atómico para evitar pérdida de datos ante fallo. Enforced: `Proyecto/app/Documentos/document_io.py` `save_pdf`, `Proyecto/app/Documentos/conversion.py` `_atomic_write_target`.
- sinks: `fitz.open`, copia/reemplazo de archivos en disco, renderizado de imágenes.

### S2 Adjuntos embebidos, contenido activo y enlaces
- paths: `Proyecto/app/Documentos/attachments.py`, `Proyecto/app/Seguridad/security.py`, `Proyecto/app/Seguridad/security_ui.py`
- reached by: P1, P2, P3
- input: nombres y bytes de adjuntos (catálogo y anotaciones), diccionarios `/A`, `/AA`, `/OpenAction`, `/XFA`, URLs.
- invariants:
  - I1 Los nombres locales se sanitizan contra traversal, ADS (`:`), caracteres reservados y dispositivos Windows (`CON`, `NUL`, `COM*`). Enforced: `Proyecto/app/Documentos/attachments.py` `safe_local_name`, `contained_path`.
  - I2 Los adjuntos se clasifican por extensión canónica y se marcan con `ZoneId>=3` (MOTW) al extraerse en NTFS. Enforced: `Proyecto/app/Documentos/attachments.py` `classify_attachment`, `write_mark_of_the_web`.
  - I3 El recorrido del árbol de acciones está acotado (10.000 pasos) y `QDesktopServices.openUrl` revalida esquema/host permitido (`http`/`https`). Enforced: `Proyecto/app/Seguridad/security.py` `_action_types`, `ALLOWED_BROWSER_SCHEMES`; `Proyecto/app/Seguridad/security_ui.py`.
- sinks: `os.startfile`, `QDesktopServices.openUrl`, escritura de archivos extraídos y flujos `:Zone.Identifier`.

### S3 Censura y auditoría post-censura
- paths: `Proyecto/app/Seguridad/redaction_audit.py`, `Proyecto/app/Documentos/content_ops.py`
- reached by: P1, P2
- input: PDF censurado, lista de términos y expresiones regulares de búsqueda.
- invariants:
  - I1 La auditoría reabre el PDF final desde disco/bytes y revisa texto, anotaciones, widgets y metadatos `/Info`. Enforced: `Proyecto/app/Seguridad/redaction_audit.py` `audit_redacted_pdf`, `strip_sensitive_metadata`.
- sinks: `re.compile` sobre patrones suministrados y manejo de excepciones durante inspección de anotaciones/metadatos (debe evitar fallos silenciosos que oculten rastros residuales).

### S4 Modo privado, temporales, portapapeles y configuración
- paths: `Proyecto/app/Seguridad/privacy.py`, `Proyecto/app/Infraestructura/settings_store.py`, `Proyecto/app/Infraestructura/logging_setup.py`, `Proyecto/app/Infraestructura/diagnostics.py`, `Proyecto/app/Infraestructura/background.py`
- reached by: P2
- input: archivos temporales por PID, contenido del portapapeles, preferencias portables y logs.
- invariants:
  - I1 Los temporales creados en modo privado llevan marca de propietario y se limpian de forma segura junto con el portapapeles propio. Enforced: `Proyecto/app/Seguridad/privacy.py` `_mark_owned`, `secure_wipe_file`, `secure_wipe_dir`, `clear_app_clipboard_if_owned`.
- sinks: creación/borrado de archivos en directorio temporal, escritura de logs/diagnósticos (sin volcar texto sensible del PDF).

### S5 OCR, impresión, CLI y empaquetado
- paths: `Proyecto/app/OCR/ocr.py`, `Proyecto/app/Documentos/printing.py`, `Proyecto/app/Infraestructura/cli.py`, `Proyecto/scripts/**`, `.github/workflows/release.yml`
- reached by: P1, P2, P3
- input: páginas escaneadas, argumentos CLI, directorios de entrada/salida y rutas `tessdata`.
- invariants:
  - I1 El OCR opera solo sobre datos locales sin conexiones externas y resuelve `tessdata` desde ubicaciones controladas. Enforced: `Proyecto/app/OCR/ocr.py` `_resolve_tessdata_dir`.
- sinks: escritura de salidas CLI por lote, despacho de impresión y compilación/release en CI.

## Global invariants
- G1 Ningún flujo de la aplicación realiza conexiones de red salientes para enviar contenido de documentos del usuario. Enforced: `PRODUCT.md` y revisión de `Proyecto/app/**`.
- G2 Todo archivo extraído o temporal no confiable se nombra y contiene dentro de su carpeta destino permitida (`contained_path` / `_temp_root`). Enforced: `Proyecto/app/Documentos/attachments.py`, `Proyecto/app/Seguridad/privacy.py`.
