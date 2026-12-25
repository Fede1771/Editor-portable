"""Shared visual finish and design tokens, using the active Qt palette."""
from PySide6.QtGui import QColor, QPalette

RADIUS_SM = 4
RADIUS_MD = 6


def is_dark_palette(widget) -> bool:
    return widget.palette().color(QPalette.Window).lightness() < 128


def muted_text(widget) -> str:
    """Readable secondary text in both native light and dark palettes."""
    palette = widget.palette()
    foreground = palette.color(QPalette.WindowText)
    background = palette.color(QPalette.Window)
    return QColor(*(round(f * 0.72 + b * 0.28) for f, b in zip(
        foreground.getRgb()[:3], background.getRgb()[:3]))).name()


def apply_editor_style(window):
    window.setObjectName("EditorWindow")
    palette = window.palette()
    accent = palette.color(QPalette.Highlight)
    tint = accent.name()
    soft = f"rgba({accent.red()}, {accent.green()}, {accent.blue()}, 28)"
    dark = is_dark_palette(window)
    muted = muted_text(window)
    danger_bg = "#b3261e" if not dark else "#d9534f"
    danger_hover = "#8c1d18" if not dark else "#c9302c"
    danger_fg = "#ffffff" if not dark else "#1a0605"

    window.setStyleSheet(f"""
        QMainWindow#EditorWindow {{ background: palette(window); }}
        QStatusBar {{ border-top: 1px solid palette(mid); padding: 3px 8px; color: palette(window-text); }}
        QStatusBar::item {{ border: none; }}
        QTabWidget::pane {{ border: none; }}
        QTabBar::tab {{ padding: 7px 14px; border: none; border-bottom: 2px solid transparent;
                         background: palette(window); color: palette(window-text); min-width: 80px; }}
        QTabBar::tab:selected {{ background: palette(base); border-bottom-color: {tint}; }}
        QTabBar::tab:hover:!selected {{ background: palette(alternate-base); }}
        QTabBar::tab:focus {{ border-bottom-color: {tint}; }}
        QMenu {{ padding: 5px; border: 1px solid palette(mid); border-radius: {RADIUS_MD}px;
                 background: palette(window); color: palette(window-text); }}
        QMenu::item {{ padding: 7px 28px 7px 12px; border-radius: {RADIUS_SM}px; color: palette(window-text); }}
        QMenu::item:selected {{ background: {soft}; color: palette(text); }}
        QMenu::separator {{ height: 1px; background: palette(mid); margin: 5px 8px; }}
        QPushButton:focus, QToolButton:focus, QListWidget:focus {{ outline: none; border: 1px solid palette(highlight); }}

        /* Destructive action button */
        QPushButton[destructive="true"] {{
            background: {danger_bg};
            color: {danger_fg};
            border: 1px solid {danger_bg};
            border-radius: {RADIUS_MD}px;
            padding: 5px 14px;
            font-weight: 600;
        }}
        QPushButton[destructive="true"]:hover {{ background: {danger_hover}; border-color: {danger_hover}; }}
        QPushButton[destructive="true"]:focus {{ border: 2px solid palette(highlight); }}

        /* ToolsPanel */
        QWidget#ToolsPanel {{ background: palette(window); border-bottom: 1px solid palette(mid); }}
        QWidget#ToolsPanel QToolButton {{
            padding: 4px 8px;
            border: 1px solid transparent;
            border-radius: {RADIUS_SM}px;
            min-height: 20px;
        }}
        QWidget#ToolsPanel QToolButton:hover {{ background: palette(midlight); }}
        QWidget#ToolsPanel QToolButton:checked {{
            background: {soft};
            color: palette(window-text);
            border-color: palette(highlight);
        }}
        QWidget#ToolsPanel QToolButton:disabled {{ color: palette(disabled, window-text); }}
        QWidget#ToolsPanel QToolButton:focus {{ border-color: palette(highlight); }}
        QWidget#ToolsPanel QToolButton::menu-indicator {{ subcontrol-position: right center; right: 3px; }}
        QWidget#ToolsPanel QToolButton::menu-button {{ background: transparent; border: none; width: 14px; }}
        QWidget#ToolsPanel QToolButton[hasMenu="true"] {{ padding-right: 16px; }}
        QWidget#ToolsPanel QToolButton#BtnMain {{
            padding: 3px 20px 3px 8px;
            font-weight: 600;
            border: 1px solid palette(mid);
            background: palette(button);
        }}
        QWidget#ToolsPanel QToolButton#BtnMain:hover {{ background: palette(midlight); }}
        QWidget#ToolsPanel QToolButton#BtnMain::menu-indicator {{ subcontrol-position: right center; right: 6px; }}
        QWidget#ToolsPanel QSpinBox {{
            padding: 1px 2px;
            border: 1px solid palette(mid);
            border-radius: {RADIUS_SM}px;
            background: palette(base);
            color: palette(text);
        }}
        QWidget#ToolsPanel QSpinBox::up-button, QWidget#ToolsPanel QSpinBox::down-button {{
            subcontrol-origin: border;
            width: 0px;
            height: 0px;
            border: none;
        }}
        QWidget#ToolsPanel QSpinBox:focus {{ border: 1px solid palette(highlight); }}
        QWidget#ToolsPanel QSpinBox:disabled {{
            color: palette(disabled, text);
            background: palette(window);
            border-color: palette(midlight);
        }}
        QWidget#ToolsPanel QComboBox {{
            padding: 2px 6px;
            border: 1px solid palette(mid);
            border-radius: {RADIUS_SM}px;
            background: palette(base);
            color: palette(text);
        }}
        QWidget#ToolsPanel QComboBox:focus {{ border: 1px solid palette(highlight); }}
        QLabel#PageTotal {{ color: palette(window-text); padding: 0 4px; }}

        /* Welcome screen */
        QScrollArea#WelcomeScroll {{ background: transparent; border: none; }}
        QFrame#WelcomeDropZone {{
            border: 1px dashed palette(mid);
            border-radius: {RADIUS_MD}px;
            background: palette(base);
        }}
        QFrame#WelcomeDropZone[dragActive="true"] {{
            border: 2px dashed palette(highlight);
            background: {soft};
        }}
        QPushButton#WelcomeOpen {{
            background: palette(highlight);
            color: palette(highlighted-text);
            border: 1px solid palette(highlight);
            border-radius: {RADIUS_MD}px;
            padding: 6px 14px;
            font-weight: 600;
        }}
        QPushButton#WelcomeCombine {{
            background: palette(button);
            color: palette(button-text);
            border: 1px solid palette(mid);
            border-radius: {RADIUS_MD}px;
            padding: 6px 14px;
        }}
        QPushButton#WelcomeOpen:focus, QPushButton#WelcomeCombine:focus {{ border: 2px solid palette(highlight); }}
        QPushButton#WelcomeCombine:hover {{ background: palette(alternate-base); }}
        QPushButton#WelcomeClearRecents {{
            border: 1px solid transparent;
            border-radius: {RADIUS_SM}px;
            color: {muted};
            padding: 4px 8px;
            background: transparent;
        }}
        QPushButton#WelcomeClearRecents:hover {{ background: palette(midlight); color: palette(window-text); }}
        QPushButton#WelcomeClearRecents:focus {{ border: 1px solid palette(highlight); color: palette(window-text); }}
        QListWidget#WelcomeRecents {{
            border: 1px solid palette(mid);
            border-radius: {RADIUS_MD}px;
            background: palette(base);
        }}
        QListWidget#WelcomeRecents:focus {{ border: 1px solid palette(highlight); }}
        QListWidget#WelcomeRecents::item:hover {{ background: palette(alternate-base); }}
        QListWidget#WelcomeRecents::item:selected {{ background: {soft}; color: palette(text); }}

        /* Sidebar West tabs */
        QTabWidget#SideTabs QTabBar::tab {{
            min-width: 32px;
            max-width: 38px;
            padding: 10px 4px;
        }}

        /* Floating overlays */
        QFrame#FloatingSearchBar {{
            background-color: palette(window);
            border: 1px solid palette(mid);
            border-radius: {RADIUS_MD}px;
            padding: 2px 4px;
        }}
        QFrame#FloatingSearchBar QLineEdit {{
            background: transparent;
            border: none;
            color: palette(text);
            padding: 3px 6px;
            min-width: 170px;
        }}
        QFrame#FloatingSearchBar QLineEdit:focus {{ border-bottom: 1px solid palette(highlight); }}
        QFrame#FloatingSearchBar QLabel {{ color: palette(window-text); padding: 0 4px; }}
        QFrame#FloatingSearchBar QToolButton {{
            background: transparent;
            border: none;
            border-radius: {RADIUS_SM}px;
            color: palette(button-text);
            padding: 3px 6px;
        }}
        QFrame#FloatingSearchBar QToolButton:hover {{ background: palette(midlight); }}
        QFrame#FloatingSearchBar QToolButton:focus {{ border: 1px solid palette(highlight); }}
        QFrame#FloatingSearchBar QToolButton:pressed {{
            background: palette(highlight);
            color: palette(highlighted-text);
        }}

        QFrame#TextSelectionPopup {{
            background-color: palette(window);
            border: 1px solid palette(mid);
            border-radius: {RADIUS_MD}px;
        }}
        QFrame#TextSelectionPopup QPushButton {{
            background: transparent;
            border: 1px solid transparent;
            border-radius: {RADIUS_SM}px;
            color: palette(window-text);
            padding: 6px 9px;
        }}
        QFrame#TextSelectionPopup QPushButton:hover {{ background-color: palette(midlight); }}
        QFrame#TextSelectionPopup QPushButton:focus {{ border: 1px solid palette(highlight); }}
        QFrame#TextSelectionPopup QPushButton:pressed {{
            background-color: palette(highlight);
            color: palette(highlighted-text);
        }}

        QFrame#TableToolbar {{
            background: palette(window);
            border: 1px solid palette(mid);
            border-radius: {RADIUS_MD}px;
        }}
        QFrame#TableToolbar QToolButton, QFrame#TableToolbar QPushButton {{
            padding: 5px 8px;
            border: 1px solid transparent;
            border-radius: {RADIUS_SM}px;
        }}
        QFrame#TableToolbar QToolButton:hover, QFrame#TableToolbar QPushButton:hover {{ background: palette(midlight); }}
        QFrame#TableToolbar QToolButton:focus, QFrame#TableToolbar QPushButton:focus {{ border: 1px solid palette(highlight); }}
        QFrame#TableToolbar QToolButton::menu-button {{ background: transparent; border: none; width: 14px; }}
        QFrame#TableToolbar QDoubleSpinBox {{
            padding: 3px;
            min-height: 22px;
            border: 1px solid palette(mid);
            border-radius: {RADIUS_SM}px;
        }}
        QFrame#TableToolbar QDoubleSpinBox:focus {{ border: 1px solid palette(highlight); }}
    """)
