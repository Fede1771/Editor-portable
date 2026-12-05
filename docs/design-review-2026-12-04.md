# Revisión de diseño · 4 de diciembre de 2026

Pulido de Qt con el sistema de paletas nativo. `app/visual_style.py`
centraliza pestañas, menús, estado y acciones de bienvenida. La selección de
herramienta usa un borde de acento y se incorporan iconos SVG para edición,
selección, imagen, censura, mano, búsqueda y zoom. La zona de arrastre tiene
un único borde, evitando que su selector alcance los QLabel internos. Los
barra de búsqueda también sigue la paleta y usa iconos nativos con nombres accesibles. Los
textos secundarios se derivan de la paleta para conservar contraste en oscuro
y claro; nombres y rutas recientes tienen su valor completo en el tooltip.

Referencias aplicadas: Jakub (`better-ui`, `better-layout`,
`better-typography`) y principios generales de UI/UX Pro Max, adaptados a Qt.
No se afirma compatibilidad específica de Pro Max con Qt.

Verificación: `Proyecto/.venv/Scripts/python.exe -m pytest -q` (252 pruebas),
más ocho capturas Qt con PDF sintético, preferencias aisladas, Segoe UI real,
paletas clara/oscura y tamaños 1200x800 / 850x620. Estas capturas offscreen no
validan por sí solas lector de pantalla ni otros DPI reales.

Fuentes: [Jakub](https://github.com/jakubkrehel/skills), [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill), [Hallmark](https://github.com/Nutlope/hallmark).
