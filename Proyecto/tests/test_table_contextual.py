"""Regresiones de inserción, estilo, objetos PDF y barra contextual."""
import math
import time

import pymupdf as fitz
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from app.Documentos import operations as ops
from app.Documentos import table_edit


@pytest.fixture
def table_doc():
    doc = fitz.open()
    p = doc.new_page(width=500, height=600)
    purple = (.50, .39, .64)
    grid = (.82, .80, .87)
    p.draw_rect((50, 50, 450, 100), color=purple, fill=purple, width=.5)
    p.draw_rect((50, 100, 450, 200), color=grid, width=.5)
    p.draw_line((50, 150), (450, 150), color=grid, width=.5)
    p.draw_line((200, 100), (200, 200), color=grid, width=.5)
    p.insert_text((190, 80), "Curso", color=(1, 1, 1))
    p.insert_text((60, 125), "Inicio")
    p.insert_text((210, 125), "15/07/2026")
    p.insert_text((60, 175), "Fin")
    p.insert_text((210, 175), "18/12/2026")
    p.insert_text((60, 350), "Notas al pie")
    yield doc
    doc.close()


def _table(doc):
    tables = ops.detect_tables_on_page(doc[0])
    assert len(tables) == 1
    return tables[0]


def _pixel(page, x, y):
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=fitz.Rect(x, y, x + 1, y + 1), alpha=False)
    return pix.pixel(0, 0)


def test_insert_row_keeps_page_text_style_and_detects_repeated_edits(table_doc):
    original = table_doc[0].rect
    table_edit.edit_row(table_doc, 0, _table(table_doc), 1, insert="below", height=25)
    assert table_doc[0].rect == original
    assert _table(table_doc)["row_count"] == 4
    assert table_doc[0].get_text().count("Inicio") == 1
    assert table_doc[0].search_for("Fin")[0].y0 == pytest.approx(188.175, abs=.1)
    border = _pixel(table_doc[0], 200, 162)
    assert min(border) > 170  # conservar el gris claro, sin líneas negras
    table_edit.edit_row(table_doc, 0, _table(table_doc), 2, insert="below", height=20)
    assert _table(table_doc)["row_count"] == 5
    assert table_doc[0].get_text().count("Curso") == 1


def test_resize_merged_header_extends_purple_without_column_divider(table_doc):
    table_edit.edit_row(table_doc, 0, _table(table_doc), 0, height=75)
    pixel = _pixel(table_doc[0], 200, 110)
    assert pixel[0] == pytest.approx(128, abs=3)
    assert pixel[1] == pytest.approx(99, abs=3)
    assert _table(table_doc)["row_count"] == 3
    assert _table(table_doc)["rows"][0]["bbox"][3] == pytest.approx(125, abs=.2)


@pytest.mark.parametrize("column,before", [(0, False), (0, True), (1, False)])
def test_insert_column_keeps_merged_header_and_content(table_doc, column, before):
    page_xref = table_doc[0].xref
    table_edit.insert_column(table_doc, 0, _table(table_doc), column, before=before)
    result = _table(table_doc)
    assert result["col_count"] == 3
    assert result["bbox"][2] - result["bbox"][0] == pytest.approx(400, abs=1)
    assert sum(c is not None for c in result["rows"][0]["cells"]) == 1
    assert table_doc[0].xref == page_xref
    for word in ("Curso", "Inicio", "Fin", "15/07/2026", "Notas al pie"):
        assert table_doc[0].get_text().count(word) == 1


def test_resize_can_shrink_blank_space_but_never_crop_text(table_doc):
    table_edit.edit_row(table_doc, 0, _table(table_doc), 1, height=35)
    assert _table(table_doc)["rows"][1]["bbox"][3] == pytest.approx(135, abs=.2)
    assert table_doc[0].search_for("Inicio")
    with pytest.raises(ValueError, match="cortaría el texto"):
        table_edit.edit_row(table_doc, 0, _table(table_doc), 1, height=8)


def test_row_edit_preserves_page_identity_bookmark_annotations_and_widget(table_doc):
    p = table_doc[0]
    xref = p.xref
    note = p.add_text_annot((300, 400), "Conservar comentario")
    old_note_y = note.rect.y0
    highlight = p.add_highlight_annot(p.search_for("Notas al pie"))
    old_vertex = highlight.vertices[0][1]
    widget = fitz.Widget()
    widget.field_name = "firma"
    widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    widget.rect = fitz.Rect(60, 430, 180, 455)
    widget.field_value = "Nombre"
    p.add_widget(widget)
    p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(60, 330, 120, 350), "uri": "https://example.com"})
    table_doc.set_toc([[1, "Curso", 1]])
    table_edit.edit_row(table_doc, 0, _table(table_doc), 1, insert="below", height=25)
    p = table_doc[0]
    assert p.xref == xref
    assert table_doc.get_toc()[0][2] == 1
    annots = list(p.annots())
    assert annots[0].info["content"] == "Conservar comentario"
    assert annots[0].rect.y0 == pytest.approx(old_note_y + 25)
    assert annots[1].vertices[0][1] == pytest.approx(old_vertex + 25)
    assert p.get_links()[0]["from"].y0 == pytest.approx(355)
    field = next(p.widgets())
    assert field.field_value == "Nombre"
    assert field.rect.y0 == pytest.approx(455)


def test_no_room_does_not_change_document(table_doc):
    table_doc[0].insert_text((60, 590), "Pie final")
    before = table_doc.tobytes(no_new_id=True)
    with pytest.raises(ValueError, match="No hay espacio"):
        table_edit.edit_row(table_doc, 0, _table(table_doc), 1, insert="below", height=25)
    assert table_doc.tobytes(no_new_id=True) == before


def test_row_cannot_cut_text_beside_table(table_doc):
    table_doc[0].insert_text((455, 150), "Nota", fontsize=9)
    with pytest.raises(ValueError, match="cortaría texto"):
        table_edit.edit_row(table_doc, 0, _table(table_doc), 1, insert="below", height=20)


def test_saved_document_keeps_repeated_edits(table_doc):
    table_edit.edit_row(table_doc, 0, _table(table_doc), 1, insert="below", height=20)
    table_edit.insert_column(table_doc, 0, _table(table_doc), 0)
    with fitz.open(stream=table_doc.tobytes(garbage=3, deflate=True), filetype="pdf") as reopened:
        result = _table(reopened)
        assert result["col_count"] == 3
        assert result["row_count"] == 4
        assert reopened[0].get_text().count("Inicio") == 1


@pytest.mark.parametrize("height", [math.nan, math.inf, -1, 0])
def test_invalid_measure_is_rejected(table_doc, height):
    with pytest.raises(ValueError):
        table_edit.edit_row(table_doc, 0, _table(table_doc), 1, height=height)


def test_contextual_actions_apply_to_selected_cell_and_undo(qapp, table_doc):
    from app.Interfaz.main_window import MainWindow
    from app.Interfaz.viewer import TOOL_TABLE
    window = MainWindow()
    owned_doc = fitz.open(stream=table_doc.tobytes(), filetype="pdf")
    window._add_tab("", owned_doc)
    window.resize(1100, 900)
    window.show()
    window._set_active_tool(TOOL_TABLE)
    qapp.processEvents()
    tab = window.current_tab()
    view = tab.view
    pt = view._map_point(0, fitz.Point(110, 125)) + view._page_rects[0].topLeft()
    QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=QPoint(round(pt.x()), round(pt.y())))
    qapp.processEvents()
    assert view.table_toolbar.isVisible()
    assert view._table_selection[2]["row_index"] == 1
    view._table_action("row_below")
    assert _table(tab.doc)["row_count"] == 4
    rows = _table(tab.doc)["rows"]
    assert rows[2]["preview"] == "Fila 3"  # insertar exactamente debajo de Inicio
    assert "Fin" in rows[3]["preview"]
    view._table_action("undo")
    assert _table(tab.doc)["row_count"] == 3
    view._table_action("column_after")
    assert _table(tab.doc)["col_count"] == 3
    assert _table(tab.doc)["rows"][1]["cells"][1] is not None
    view.set_tool("select")
    assert not view.table_toolbar.isVisible()
    tab.close_document()
    window.deleteLater()


@pytest.mark.parametrize("row_index", [0, 1, 2])
def test_delete_row_closes_gap_and_removes_only_selected_content(table_doc, row_index):
    original_xref = table_doc[0].xref
    original_size = table_doc[0].rect
    words = ["Curso", "Inicio", "Fin"]
    table_edit.delete_row(table_doc, 0, _table(table_doc), row_index)
    assert table_doc[0].rect == original_size
    assert table_doc[0].xref == original_xref
    text = table_doc[0].get_text()
    assert words[row_index] not in text
    assert all(word in text for i, word in enumerate(words) if i != row_index)
    assert _table(table_doc)["row_count"] == 2
    assert table_doc[0].search_for("Notas al pie")[0].y0 == pytest.approx(288.175, abs=.2)


@pytest.mark.parametrize("column_index", [0, 1])
def test_delete_column_keeps_merged_heading_and_page_width(table_doc, column_index):
    size = table_doc[0].rect
    table_edit.delete_column(table_doc, 0, _table(table_doc), column_index)
    result = _table(table_doc)
    assert result["col_count"] == 1
    assert result["bbox"][2] - result["bbox"][0] == pytest.approx(400, abs=.2)
    text = table_doc[0].get_text()
    assert text.count("Curso") == 1
    assert ("Inicio" in text) is (column_index == 1)
    assert ("15/07/2026" in text) is (column_index == 0)
    assert table_doc[0].rect == size
    with pytest.raises(ValueError, match="al menos una columna"):
        table_edit.delete_column(table_doc, 0, result, 0)


def test_delete_inserted_row_and_column_restores_grid(table_doc):
    table_edit.edit_row(table_doc, 0, _table(table_doc), 1, insert="below", height=20)
    table_edit.insert_column(table_doc, 0, _table(table_doc), 0)
    table_edit.delete_column(table_doc, 0, _table(table_doc), 1)
    table_edit.delete_row(table_doc, 0, _table(table_doc), 2)
    result = _table(table_doc)
    assert (result["row_count"], result["col_count"]) == (3, 2)
    assert table_doc[0].get_text().count("Inicio") == 1


def test_last_remaining_cell_is_still_editable(table_doc):
    table_edit.delete_column(table_doc, 0, _table(table_doc), 0)
    table_edit.delete_row(table_doc, 0, _table(table_doc), 2)
    table_edit.delete_row(table_doc, 0, _table(table_doc), 1)
    result = _table(table_doc)
    assert (result["row_count"], result["col_count"]) == (1, 1)
    with pytest.raises(ValueError, match="al menos una fila"):
        table_edit.delete_row(table_doc, 0, result, 0)
    table_edit.edit_row(table_doc, 0, result, 0, insert="below", height=20)
    assert _table(table_doc)["row_count"] == 2


def test_delete_row_moves_notes_and_never_removes_neighbor_text(table_doc):
    page = table_doc[0]
    note = page.add_text_annot((300, 400), "Nota conservada")
    old_y = note.rect.y0
    table_edit.delete_row(table_doc, 0, _table(table_doc), 1)
    page = table_doc[0]
    assert next(page.annots()).rect.y0 == pytest.approx(old_y - 50)
    page.insert_text((455, 125), "Fuera", fontsize=8)
    before = page.get_text()
    with pytest.raises(ValueError, match="contenido junto"):
        table_edit.delete_row(table_doc, 0, _table(table_doc), 1)
    assert page.get_text() == before


def test_selection_shows_table_actions_without_switching_tools(qapp, table_doc):
    from app.Interfaz.doc_tab import DocTab
    from app.Interfaz.viewer import TOOL_SELECT
    doc = fitz.open(stream=table_doc.tobytes(), filetype="pdf")
    tab = DocTab("", doc)
    tab.resize(1000, 800)
    tab.show()
    qapp.processEvents()
    view = tab.view
    pt = view._map_point(0, fitz.Point(110, 125)) + view._page_rects[0].topLeft()
    QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=QPoint(round(pt.x()), round(pt.y())))
    assert view._tool == TOOL_SELECT
    assert view.table_toolbar.isVisible()
    assert view.table_toolbar.delete_row_action.isEnabled()
    tab.close_document()
    tab.deleteLater()


def test_delete_actions_support_undo_and_redo(qapp, table_doc):
    from app.Interfaz.main_window import MainWindow
    from app.Interfaz.viewer import TOOL_TABLE
    window = MainWindow()
    window._add_tab("", fitz.open(stream=table_doc.tobytes(), filetype="pdf"))
    tab = window.current_tab()
    window._set_active_tool(TOOL_TABLE)
    tab.view.select_table_cell(0, 0, 1, 0)
    tab.view._table_action("delete_row")
    assert "Inicio" not in tab.doc[0].get_text()
    tab.undo()
    assert "Inicio" in tab.doc[0].get_text()
    tab.redo()
    assert "Inicio" not in tab.doc[0].get_text()
    tab.undo()
    tab.view.select_table_cell(0, 0, 1, 0)
    tab.view._table_action("delete_column")
    assert "Inicio" not in tab.doc[0].get_text()
    tab.undo()
    assert "Inicio" in tab.doc[0].get_text()
    tab.close_document()
    window.deleteLater()


def test_compact_tools_keep_menus_visible_and_finder_reaches_commands(qapp, table_doc):
    from app.Interfaz.main_window import MainWindow
    from app.Interfaz.tools_panel import ToolFinder
    window = MainWindow()
    window._add_tab("", fitz.open(stream=table_doc.tobytes(), filetype="pdf"))
    window.resize(1250, 850)
    window.show()
    qapp.processEvents()
    panel = window.tools_panel
    button_height = max(panel.tools_flow.itemAt(i).sizeHint().height() for i in range(panel.tools_flow.count()))
    assert not hasattr(panel, "tabs")
    assert panel.height() <= 34 + 2 * button_height + 16
    assert all(panel.groups[name].actions() for name in ("Editar", "Tablas", "Anotar", "Páginas", "Documento"))
    panel.choose("Páginas")
    assert panel.current_group == "Páginas"
    window.resize(620, 850)
    qapp.processEvents()
    assert panel.height() <= 34 + 3 * button_height + 20
    for i in range(panel.tools_flow.count()):
        button = panel.tools_flow.itemAt(i).widget()
        assert button.geometry().right() <= panel.tools.width()
        assert button.geometry().bottom() <= panel.tools.height()
        assert button.isVisible()
    for i in range(panel.quick_flow.count()):
        item = panel.quick_flow.itemAt(i)
        if item.widget() and item.widget().isVisible():
            assert item.geometry().right() <= panel.quick.width()
            assert item.geometry().bottom() <= panel.quick.height()
    finder = ToolFinder([window.a_ocr, window.a_compress, window.a_tool_text], window)
    finder.search.setText("comprimir")
    assert finder.items.count() == 1
    finder._pick()
    assert finder.chosen_action is window.a_compress
    finder.deleteLater()
    window.hide()
    window.current_tab().close_document()
    window.deleteLater()


def test_many_consecutive_column_insertions_stay_fast_and_flat(table_doc):
    # 1. Tabla densa 10x3: 10 inserciones seguidas sin explosión exponencial de Form XObjects
    dense = fitz.open()
    page = dense.new_page(width=595, height=842)
    x0, y0, rows, cols, cw, rh = 30, 80, 10, 3, 175, 28
    for r in range(rows + 1):
        page.draw_line((x0, y0 + r * rh), (x0 + cols * cw, y0 + r * rh), color=(0, 0, 0), width=1)
    for c in range(cols + 1):
        page.draw_line((x0 + c * cw, y0), (x0 + c * cw, y0 + rows * rh), color=(0, 0, 0), width=1)
    for r in range(rows):
        for c in range(cols):
            page.insert_text((x0 + c * cw + 5, y0 + r * rh + 18), f"R{r}C{c}", fontsize=9)

    t0 = time.perf_counter()
    for step in range(10):
        tbl = ops.detect_tables_on_page(dense[0])[0]
        table_edit.insert_column(dense, 0, tbl, step % tbl["col_count"], before=(step % 2 == 1))
    elapsed = time.perf_counter() - t0

    assert elapsed < 5.0
    final_tbl = ops.detect_tables_on_page(dense[0])[0]
    assert final_tbl["col_count"] == 13
    assert final_tbl["row_count"] == 10
    assert len(dense[0].get_drawings(extended=True)) < 2000
    txt = dense[0].get_text()
    for r in range(rows):
        for c in range(cols):
            assert txt.count(f"R{r}C{c}") == 1
    dense.close()

    # 2. Tabla con encabezado combinado (table_doc): 8 inserciones + guardar/reabrir + 2 más
    for step in range(8):
        table_edit.insert_column(table_doc, 0, _table(table_doc), step % _table(table_doc)["col_count"], before=(step % 2 == 1))
    res = _table(table_doc)
    assert res["col_count"] == 10
    assert sum(c is not None for c in res["rows"][0]["cells"]) == 1
    for word in ("Curso", "Inicio", "Fin", "15/07/2026", "Notas al pie"):
        assert table_doc[0].get_text().count(word) == 1

    with fitz.open(stream=table_doc.tobytes(garbage=3, deflate=True), filetype="pdf") as reopened:
        for step in range(2):
            table_edit.insert_column(reopened, 0, _table(reopened), 0, before=(step == 1))
        assert _table(reopened)["col_count"] == 12
        assert len(reopened[0].get_drawings(extended=True)) < 2000


def test_mixed_repeated_table_edits_and_text_edit_preserve_structure(table_doc):
    table_edit.insert_column(table_doc, 0, _table(table_doc), 0, before=False)
    table_edit.edit_row(table_doc, 0, _table(table_doc), 1, insert="below", height=24)
    table_edit.edit_row(table_doc, 0, _table(table_doc), 1, height=40, expand_page=True)
    table_edit.delete_column(table_doc, 0, _table(table_doc), 1)
    table_edit.delete_row(table_doc, 0, _table(table_doc), 2)
    table_doc[0].insert_text((60, 420), "Extra")
    for step in range(4):
        table_edit.insert_column(table_doc, 0, _table(table_doc), step % _table(table_doc)["col_count"], before=(step % 2 == 0))

    res = _table(table_doc)
    assert res["col_count"] == 6
    assert res["row_count"] == 3
    assert len(table_doc[0].get_drawings(extended=True)) < 2500
    txt = table_doc[0].get_text()
    for word in ("Curso", "Extra", "Notas al pie"):
        assert txt.count(word) == 1


def _has_border_pixel(page, x, y, *, dx=1.0, dy=1.0):
    pix = page.get_pixmap(matrix=fitz.Matrix(3, 3), clip=fitz.Rect(x - dx, y - dy, x + dx, y + dy), alpha=False)
    for py in range(pix.height):
        for px_ in range(pix.width):
            if min(pix.pixel(px_, py)) < 245:
                return True
    return False


def _build_certificado_replica(*, unstroked_header=False, white_bg=False, filled_borders=False):
    doc = fitz.open()
    p = doc.new_page(width=595, height=842)
    purple = (0.49, 0.36, 0.60)
    grid = (0.83, 0.80, 0.85)
    navy = (0.12, 0.22, 0.42)
    if white_bg:
        p.draw_rect(p.rect, color=None, fill=(1, 1, 1))
    p.insert_text((170, 170), "Certificado del curso", fontsize=22, color=purple)

    xs1 = [36, 122, 297, 380, 558]
    ys1 = [228, 264, 285, 318, 351, 384]
    p.draw_rect((xs1[0], ys1[0], xs1[-1], ys1[1]), color=(None if unstroked_header else purple), fill=purple, width=0.5)
    p.insert_text((215, 250), "Persona en capacitacion", fontsize=12, color=(1, 1, 1))
    if filled_borders:
        bw = 0.75
        for y in ys1[1:]:
            p.draw_rect((xs1[0], y - bw / 2, xs1[-1], y + bw / 2), color=None, fill=grid)
        for x in xs1:
            p.draw_rect((x - bw / 2, ys1[1], x + bw / 2, ys1[-1]), color=None, fill=grid)
    else:
        for r in range(1, 5):
            for c in range(4):
                p.draw_rect((xs1[c], ys1[r], xs1[c + 1], ys1[r + 1]), color=grid, width=0.5)
    p.insert_text((42, 278), "Apellido", fontsize=10, color=purple)
    p.insert_text((128, 278), "Burgos", fontsize=10, color=navy)
    p.insert_text((303, 278), "Nombre", fontsize=10, color=purple)
    p.insert_text((386, 278), "Federico Agustin", fontsize=10, color=navy)
    p.insert_text((42, 298), "Fecha de", fontsize=10, color=purple)
    p.insert_text((42, 313), "nacimiento", fontsize=10, color=purple)

    xs2 = [36, 178, 558]
    ys2 = [411, 447, 468, 489, 510]
    p.draw_rect((xs2[0], ys2[0], xs2[-1], ys2[1]), color=(None if unstroked_header else purple), fill=purple, width=0.5)
    p.insert_text((275, 433), "Curso", fontsize=12, color=(1, 1, 1))
    for r in range(1, 4):
        for c in range(2):
            p.draw_rect((xs2[c], ys2[r], xs2[c + 1], ys2[r + 1]), color=grid, width=0.5)
    p.insert_text((42, 462), "Nombre del curso", fontsize=10, color=purple)
    p.insert_text((184, 462), "ADQUIRIR LOS HABITOS ADECUADOS EN MATERIA DE RGPD", fontsize=10, color=navy)

    xs3 = [36, 178, 558]
    ys3 = [533, 569, 590, 611, 632, 653]
    p.draw_rect((xs3[0], ys3[0], xs3[-1], ys3[1]), color=(None if unstroked_header else purple), fill=purple, width=0.5)
    p.insert_text((260, 555), "Resultados", fontsize=12, color=(1, 1, 1))
    for r in range(1, 5):
        for c in range(2):
            p.draw_rect((xs3[c], ys3[r], xs3[c + 1], ys3[r + 1]), color=grid, width=0.5)
    p.insert_text((42, 584), "Tiempo invertido", fontsize=10, color=purple)
    p.insert_text((184, 584), "16,3 minuto(s)", fontsize=10, color=navy)

    xs4 = [36, 297, 558]
    ys4 = [686, 722, 785]
    for c in range(2):
        p.draw_rect((xs4[c], ys4[0], xs4[c + 1], ys4[1]), color=navy, fill=purple, width=0.8)
        p.draw_rect((xs4[c], ys4[1], xs4[c + 1], ys4[2]), color=navy, width=0.8)
    p.insert_text((44, 708), "Firma de la persona en capacitacion", fontsize=11, color=(1, 1, 1))
    p.insert_text((325, 708), "Firma y sello de la compania", fontsize=11, color=(1, 1, 1))
    return doc


def test_certificado_structure_rows_and_columns():
    doc = _build_certificado_replica()
    tabs = ops.detect_tables_on_page(doc[0])
    assert len(tabs) == 4

    # 1. Insertar fila debajo del encabezado morado (fila 0) crea fila blanca con 4 columnas
    table_edit.edit_row(doc, 0, tabs[0], 0, insert="below")
    t0 = ops.detect_tables_on_page(doc[0])[0]
    assert t0["row_count"] == 6
    assert sum(c is not None for c in t0["rows"][1]["cells"]) == 4
    assert _pixel(doc[0], 200, (t0["rows"][1]["bbox"][1] + t0["rows"][1]["bbox"][3]) / 2) == (255, 255, 255)

    # 2. Insertar fila arriba de fila con texto de 2 líneas ("Fecha de nacimiento") conserva bordes arriba/abajo
    table_edit.edit_row(doc, 0, t0, 3, insert="above", height=22)
    t0 = ops.detect_tables_on_page(doc[0])[0]
    assert t0["row_count"] == 7
    r_ins = t0["rows"][3]["bbox"]
    assert _has_border_pixel(doc[0], 200, r_ins[1])
    assert _has_border_pixel(doc[0], 200, r_ins[3])
    assert doc[0].get_text().count("nacimiento") == 1

    # 3. Tabla asimétrica (Curso, 2 cols: 142pt y 380pt): insertar junto a col 1 no aplasta excesivamente col 0
    t1 = ops.detect_tables_on_page(doc[0])[1]
    orig_col0_w = t1["column_xs"][1] - t1["column_xs"][0]
    table_edit.insert_column(doc, 0, t1, 1, before=False)
    t1a = ops.detect_tables_on_page(doc[0])[1]
    assert t1a["col_count"] == 3
    new_col0_w = t1a["column_xs"][1] - t1a["column_xs"][0]
    assert new_col0_w > orig_col0_w * 0.72
    new_col_mid = (t1a["column_xs"][2] + t1a["column_xs"][3]) / 2
    for row in t1a["rows"]:
        assert _has_border_pixel(doc[0], new_col_mid, row["bbox"][1])
        assert _has_border_pixel(doc[0], new_col_mid, row["bbox"][3])

    # 4. Ediciones mixtas + guardar/reabrir conservan todo el texto y las 4 tablas
    t3 = ops.detect_tables_on_page(doc[0])[3]
    table_edit.insert_column(doc, 0, t3, 0, before=False)
    with fitz.open(stream=doc.tobytes(garbage=3, deflate=True), filetype="pdf") as reopened:
        final_tabs = ops.detect_tables_on_page(reopened[0])
        assert [(t["row_count"], t["col_count"]) for t in final_tabs] == [(7, 4), (4, 3), (5, 2), (2, 3)]
        txt = reopened[0].get_text()
        for phrase in ("Certificado del curso", "Burgos", "Federico Agustin", "ADQUIRIR", "16,3 minuto(s)", "Firma y sello"):
            assert txt.count(phrase) == 1
    doc.close()


def test_unstroked_header_and_filled_borders_and_page_background():
    doc = _build_certificado_replica(unstroked_header=True, white_bg=True, filled_borders=True)
    tabs = ops.detect_tables_on_page(doc[0])
    assert len(tabs) == 4
    assert tabs[0]["row_count"] == 5 and tabs[0]["col_count"] == 4

    # Insertar columna en tabla 0 con encabezado sin trazo no debe dejar franja blanca en el morado
    table_edit.insert_column(doc, 0, tabs[0], 0, before=False)
    t0 = ops.detect_tables_on_page(doc[0])[0]
    assert t0["col_count"] == 5
    new_x = (t0["column_xs"][1] + t0["column_xs"][2]) / 2
    hdr_bottom = t0["rows"][0]["bbox"][3]
    px_near_seam = _pixel(doc[0], new_x, hdr_bottom - 1.2)
    assert px_near_seam[0] < 160 and px_near_seam[2] > 120

    # Fondo blanco completo no bloquea edit_row ni delete_row tras insert_column
    table_edit.edit_row(doc, 0, t0, 1, insert="below", height=22)
    t0 = ops.detect_tables_on_page(doc[0])[0]
    assert t0["row_count"] == 6
    table_edit.delete_row(doc, 0, t0, 2)
    t0 = ops.detect_tables_on_page(doc[0])[0]
    assert t0["row_count"] == 5
    doc.close()


def test_column_insert_outer_vs_inner_borders_and_jitter():
    doc = fitz.open()
    p = doc.new_page(width=500, height=400)
    dark = (0.08, 0.12, 0.28)
    light = (0.82, 0.82, 0.86)
    xs = [50.0, 180.0, 310.0, 450.0]
    ys = [60.0, 110.0, 160.0, 210.0]
    p.draw_rect((xs[0], ys[0], xs[-1], ys[-1]), color=dark, width=2.0)
    for y in ys[1:-1]:
        p.draw_line((xs[0], y), (xs[-1], y), color=light, width=0.5)
    for x in xs[1:-1]:
        p.draw_line((x, ys[0]), (x, ys[-1]), color=light, width=0.5)
    # Jitter de 0.4 pt en celda de fila 1
    p.draw_line((xs[1] + 0.4, ys[1]), (xs[1] + 0.4, ys[2]), color=light, width=0.5)
    p.insert_text((60, 90), "A1")
    p.insert_text((190, 90), "B1")
    p.insert_text((320, 90), "C1")

    t = ops.detect_tables_on_page(p)[0]
    # Insertar antes de la primera columna: el nuevo divisor interior debe usar el estilo gris claro, no el borde exterior oscuro
    table_edit.insert_column(doc, 0, t, 0, before=True)
    ta = ops.detect_tables_on_page(doc[0])[0]
    assert ta["col_count"] == 4
    inner_div_x = ta["column_xs"][1]
    pix = doc[0].get_pixmap(matrix=fitz.Matrix(3, 3), clip=fitz.Rect(inner_div_x - 1, 130, inner_div_x + 1, 140), alpha=False)
    min_channel = min(min(pix.pixel(px_, py)) for py in range(pix.height) for px_ in range(pix.width))
    assert min_channel > 160  # divisor interior claro, sin línea gruesa oscura
    doc.close()


def test_table_row_insufficient_space_prompts_expand_page(qapp, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from app.Interfaz.main_window import MainWindow
    from app.Interfaz.viewer import TOOL_TABLE

    doc = fitz.open()
    p = doc.new_page(width=500, height=300)
    p.draw_rect((50, 180, 450, 285), color=(0.5, 0.5, 0.5), width=0.5)
    p.draw_line((50, 230), (450, 230), color=(0.5, 0.5, 0.5), width=0.5)
    p.draw_line((250, 180), (250, 285), color=(0.5, 0.5, 0.5), width=0.5)
    p.insert_text((60, 210), "Fila 1")
    p.insert_text((60, 260), "Fila 2")

    prompts = []
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: (prompts.append(a[1]), QMessageBox.Yes)[1]))

    window = MainWindow()
    window._add_tab("", doc)
    window._set_active_tool(TOOL_TABLE)
    tab = window.current_tab()
    tab.view.select_table_cell(0, 0, 1, 0)
    tab.view._table_action("row_below")

    assert len(prompts) == 1
    assert tab.doc[0].rect.height > 300
    assert _table(tab.doc)["row_count"] == 3
    tab.undo()
    assert tab.doc[0].rect.height == pytest.approx(300)
    assert _table(tab.doc)["row_count"] == 2
    tab.close_document()
    window.deleteLater()


def test_unslop_ui_accessibility_and_no_slop_regressions(qapp, tmp_path):
    import pathlib
    from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem
    from app.Interfaz.main_window import MainWindow
    from app.Interfaz.selection_popup import TextSelectionPopup
    from app.Interfaz.welcome import WelcomeWidget
    from app.Interfaz.dialogs import TextEditDialog

    sample = tmp_path / "sample.pdf"
    with fitz.open() as d:
        d.new_page()
        d.save(sample)

    # 1. WelcomeWidget: selección por teclado e itemActivated
    welcome = WelcomeWidget()
    opened = []
    welcome.openRecentRequested.connect(opened.append)
    welcome.recents_list.clear()
    item = QListWidgetItem("sample.pdf")
    item.setData(Qt.UserRole, str(sample))
    welcome.recents_list.addItem(item)
    assert welcome.recents_list.selectionMode() == QListWidget.SingleSelection
    welcome.recents_list.itemActivated.emit(item)
    assert opened == [str(sample)]
    welcome.deleteLater()

    # 2. Sin emoji chispa ni emojis decorativos en acciones, popup ni diálogo de texto
    popup = TextSelectionPopup()
    assert "📋" not in popup.btn_copy.text() and "🖍" not in popup.btn_hl.text()
    popup.deleteLater()

    dlg = TextEditDialog("Hola", is_editing=True)
    labels_txt = " ".join(lbl.text() for lbl in dlg.findChildren(QLabel))
    assert "✨" not in labels_txt
    dlg.deleteLater()

    win = MainWindow()
    for act in (win.a_find, win.a_tool_select, win.a_tool_highlight, win.a_private_mode, win.a_expand_table):
        assert not any(ch in act.text() for ch in ("🔍", "🔤", "🖍", "🛡️", "📐"))
    win.deleteLater()

    # 3. Chart de unslop-anything presente y sin menús claros fijos (#ffffff)
    root = pathlib.Path(__file__).resolve().parents[2]
    assert (root / ".unslop-anything" / "chart.md").exists()
    for rel in ("Proyecto/app/Interfaz/doc_tab.py", "Proyecto/app/Interfaz/viewer.py"):
        assert "#ffffff" not in (root / rel).read_text(encoding="utf-8")


def test_toolbar_insert_at_page_bottom_and_reopen(qapp, table_doc, no_dialogs, tmp_path):
    """Una fila al pie exige confirmación antes de desplazar la última tabla."""
    from PySide6.QtWidgets import QMessageBox
    from app.Interfaz.main_window import MainWindow
    from app.Interfaz.viewer import TOOL_TABLE

    page = table_doc[0]
    page.draw_rect((50, 470, 450, 580))
    page.draw_line((50, 510), (450, 510))
    page.draw_line((250, 470), (250, 580))
    page.insert_text((60, 495), "Firma A")
    page.insert_text((260, 495), "Firma B")

    def grid(doc):
        return [(t["row_count"], len(t["column_xs"]) - 1)
                for t in ops.detect_tables_on_page(doc[0])]

    calls, replies = no_dialogs
    window = MainWindow()
    window._add_tab("", fitz.open(stream=table_doc.tobytes(), filetype="pdf"))
    tab = window.current_tab()
    try:
        window._set_active_tool(TOOL_TABLE)
        tab.view.select_table_cell(0, 1, 1, 0)
        toolbar = tab.view.table_toolbar
        replies["question"].answer = QMessageBox.No
        toolbar.row_button.click()
        assert calls[-1][0] == "question"
        assert grid(tab.doc) == [(3, 2), (2, 2)]
        assert tab.doc[0].rect.height == 600
        replies["question"].answer = QMessageBox.Yes
        toolbar.row_button.click()
        assert grid(tab.doc) == [(3, 2), (3, 2)]
        toolbar.column_button.click()
        assert grid(tab.doc) == [(3, 2), (3, 3)]
        tab.undo()
        tab.undo()
        assert grid(tab.doc) == grid(table_doc)
        assert tab.doc[0].rect.height == 600
        tab.redo()
        tab.redo()
        output = tmp_path / "firmas.pdf"
        tab.doc.save(output)
        with fitz.open(output) as reopened:
            assert grid(reopened) == [(3, 2), (3, 3)]
            assert reopened[0].rect.height == pytest.approx(670, abs=1)
            assert sorted(reopened[0].get_text().split()) == sorted(table_doc[0].get_text().split())
    finally:
        tab.close_document()
        window.deleteLater()
