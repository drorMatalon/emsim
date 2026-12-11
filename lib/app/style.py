# The GUI look in one place: a light, standard theme in white, grey and black; red and green only carry meaning.

# =========================================
# Colors
# =========================================

BACKGROUND = "#f3f3f3"
PANEL = "#ffffff"
BORDER = "#d0d0d0"
TEXT = "#1f1f1f"
MUTED = "#6b6b6b"
DARK = "#262626"
DARK_HOVER = "#3d3d3d"
HOVER = "#e8e8e8"
SELECTED = "#d9d9d9"
RED = "#c62828"
GREEN = "#2e7d32"
ORANGE = "#c25e00"

# =========================================
# Style sheet
# =========================================

STYLE_SHEET = f"""
QWidget {{
    background: {BACKGROUND};
    color: {TEXT};
    font-family: "Segoe UI";
    font-size: 10pt;
}}
QLabel {{
    background: transparent;
}}
QToolTip {{
    background: {PANEL};
    color: {TEXT};
    border: 1px solid {BORDER};
    padding: 4px;
}}

QComboBox {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 10px;
}}
QComboBox:focus {{
    border-color: {DARK};
}}
QComboBox QAbstractItemView {{
    background: {PANEL};
    border: 1px solid {BORDER};
    selection-background-color: {SELECTED};
    selection-color: {TEXT};
}}

QPushButton {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 8px 14px;
}}
QPushButton:hover {{
    background: {HOVER};
    border-color: #a8a8a8;
}}
QPushButton:pressed {{
    background: {SELECTED};
}}
QPushButton:disabled {{
    background: {BACKGROUND};
    color: #a8a8a8;
    border-color: #e0e0e0;
}}
QPushButton#primary {{
    background: {DARK};
    border: none;
    color: white;
    font-weight: 600;
}}
QPushButton#primary:hover {{
    background: {DARK_HOVER};
}}
QPushButton#primary:disabled {{
    background: #bdbdbd;
    color: #f3f3f3;
}}
QPushButton#danger:enabled {{
    background: {RED};
    border: none;
    color: white;
    font-weight: 600;
}}

QLabel#info {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 12px;
}}

QTabWidget::pane {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {MUTED};
    padding: 8px 20px;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{
    color: {TEXT};
    border-bottom: 2px solid {DARK};
}}
QTabBar::tab:hover {{
    color: {TEXT};
}}

QPlainTextEdit, QListWidget, QTextBrowser {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px;
    selection-background-color: {SELECTED};
    selection-color: {TEXT};
}}
QListWidget::item {{
    padding: 6px;
    border-radius: 4px;
}}
QListWidget::item:hover {{
    background: {HOVER};
}}
QListWidget::item:selected {{
    background: {SELECTED};
    color: {TEXT};
}}

QProgressBar {{
    background: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 6px;
    max-height: 12px;
}}
QProgressBar::chunk {{
    border-radius: 5px;
    background: {DARK_HOVER};
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
}}
QScrollBar::handle:vertical {{
    background: #c4c4c4;
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0px;
}}
"""
