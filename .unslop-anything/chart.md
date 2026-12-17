# Chart

Stack: Python 3.12 + PySide6 (Qt 6) + PyMuPDF
Platforms: Windows desktop (portable executable and Python source)
Visits: on

## Top tasks
1. Open, read, search, and navigate PDF documents (Welcome screen -> document tab).
2. Edit PDF content directly (inline text editing, table row/column insertion/resize/deletion, annotations, forms, page organization).
3. Compress, combine, sanitize, and print PDFs offline with zero cloud telemetry.

## Users and context
Insurance, legal, and corporate office users on Windows desktops working offline with sensitive documents (claims, policies, certificates, forms) who need predictable native controls, keyboard shortcuts, and undoable edits.

## Brand
- Color: Native OS Qt palette (`palette(window)`, `palette(base)`, `palette(highlight)`, `palette(window-text)`). No forced purple/indigo/blue-to-pink brand theme.
- Type: System default UI font (`QApplication` native font); monospace (`Consolas, monospace`) only for raw URLs in `SafeLinkDialog`.
- Keep: Dual-strip compact `ToolsPanel` (no ribbon tabs), native OS light/dark palette adaptation, Spanish (Rioplatense) UI voice, `BtnMain` ("Archivo") menu, and Ctrl+K `ToolFinder`.
- Style: none (native Windows / Qt palette fit)

## Accepted
- `TableToolbar` and `TextSelectionPopup` rounded floating overlays (6-7px radius, 1px `palette(mid)` border) — intentionally compact contextual bars anchored to the selected cell or text span.
- `Qt.PlainText` strictly on untrusted PDF URL/warning labels (`SafeLinkDialog`) and HTML escaping on `SecurityBanner` — required security hardening.

## Off limits
- `ToolsPanel` compact zoom/navigation/rotation action glyphs (`＋`, `－`, `◀`, `▶`, `⟲`, `⟳`) — keyed by `ToolsPanel.button` to render crisp SVG icons and fixed-size compact buttons.
- `MainWindow` toolbar contract tested by `test_ui_refinement_user_request.py` (`BtnMain`, `Panel lateral`, `Ancho`, `Página`, `Ctrl+K`, sidebar minimum width <= 190).

## Revisión reproducible

[Integración del 17 de diciembre](visits/2026-12-17-quality.md) · `./review-quality.ps1`.
