"""Shared visual finish, using the active Qt palette rather than a forced theme."""
from PySide6.QtGui import QPalette, QColor


def muted_text(widget):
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
        QMenu {{ padding: 5px; border: 1px solid palette(mid); border-radius: 6px; background: palette(window); color: palette(window-text); }}
        QMenu::item {{ padding: 7px 28px 7px 12px; border-radius: 4px; color: palette(window-text); }}
        QMenu::item:selected {{ background: {soft}; color: palette(text); }}
        QMenu::separator {{ height: 1px; background: palette(mid); margin: 5px 8px; }}
        QPushButton:focus, QToolButton:focus, QListWidget:focus {{ outline: none; border: 1px solid palette(highlight); }}
        QPushButton#WelcomeOpen {{ background: palette(highlight); color: palette(highlighted-text);
            border: 1px solid palette(highlight); border-radius: 6px; padding: 6px 14px; font-weight: 600; }}
        QPushButton#WelcomeCombine {{ background: palette(button); color: palette(button-text);
            border: 1px solid palette(mid); border-radius: 6px; padding: 6px 14px; }}
        QPushButton#WelcomeOpen:focus, QPushButton#WelcomeCombine:focus {{ border: 2px solid palette(highlight); }}
        QPushButton#WelcomeCombine:hover {{ background: palette(alternate-base); }}
    """)
