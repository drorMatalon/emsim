# The GUI's Results tab: a list of what the last run saved (summary.json and the PNG plots), and the selected one.

# =========================================
# Imports
# =========================================

import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPlainTextEdit, QSizePolicy, QStackedWidget, QWidget

# =========================================
# Classes and functions
# =========================================

class ResultsView(QWidget):
    """Shows the saved results as they are: plots are the PNG files post-processing wrote, so no plotting code
    lives in the GUI; the summary is summary.json written as plain lines."""

    def __init__(self):
        """Build the file list on the left, and on the right an image or the summary text, whichever is selected."""
        super().__init__()
        self.result_paths = []
        self.pixmap = None
        self.file_list = QListWidget()
        self.file_list.setFixedWidth(200)
        self.file_list.currentRowChanged.connect(self.show_result)
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.summary_text = QPlainTextEdit()
        self.summary_text.setReadOnly(True)
        self.summary_text.setFont(QFont("Consolas", 10))
        self.screen = QStackedWidget()
        self.screen.addWidget(self.image_label)
        self.screen.addWidget(self.summary_text)
        layout = QHBoxLayout(self)
        layout.addWidget(self.file_list)
        layout.addWidget(self.screen)

    def show_results(self, result_paths):
        """Fill the list with the given files (summary.json first, then the plots) and show the first one."""
        self.result_paths = result_paths
        self.file_list.clear()
        for result_path in result_paths:
            self.file_list.addItem(result_path.stem)
        if result_paths:
            self.file_list.setCurrentRow(0)
        else:
            self.pixmap = None
            self.image_label.setText("No results yet")
            self.screen.setCurrentWidget(self.image_label)

    def show_result(self, row):
        """Show the selected file: the summary as text, a plot as an image scaled to the screen."""
        if row < 0 or row >= len(self.result_paths):
            return
        result_path = self.result_paths[row]
        if result_path.suffix == ".json":
            summary = json.loads(result_path.read_text(encoding = "utf-8"))
            self.summary_text.setPlainText(create_summary_text(summary))
            self.screen.setCurrentWidget(self.summary_text)
            return
        self.pixmap = QPixmap(str(result_path))
        self.screen.setCurrentWidget(self.image_label)
        self.scale_image()

    def scale_image(self):
        """Fit the plot into the screen, keeping its aspect ratio, so it is never cut and never stretched."""
        if self.pixmap is None:
            return
        self.image_label.setPixmap(self.pixmap.scaled(self.image_label.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        """Rescale the plot whenever the window size changes."""
        super().resizeEvent(event)
        self.scale_image()

def create_summary_text(summary):
    """Write summary.json as plain lines, one block per monitor: its name, then one "key : value" line per number."""
    lines = []
    for section, monitor_summaries in summary.items():
        for monitor_summary in monitor_summaries:
            lines.append(f"{section}: {monitor_summary['name']}")
            for key, value in monitor_summary.items():
                if key != "name":
                    lines.append(f"    {key:<16}: {format_summary_value(value)}")
            lines.append("")
    return "\n".join(lines)

def format_summary_value(value):
    """Write one summary value short: numbers to 4 digits, None as "none", and a group (beamwidth per cut) on one line."""
    if value is None:
        return "none"
    if isinstance(value, dict):
        return ", ".join(f"{key} {format_summary_value(item)}" for key, item in value.items())
    if isinstance(value, float):
        return f"{value:.4g}"
    return str(value)
