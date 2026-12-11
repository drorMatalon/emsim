# The GUI's Results tab: a list of what the last run saved (summary.json and the PNG plots), and the selected one.

# =========================================
# Imports
# =========================================

import json

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPlainTextEdit, QSizePolicy, QStackedWidget, QWidget

from lib.app.far_field_view import create_far_field_canvas
from lib.support.defines import SUMMARY_FILE_NAME

# =========================================
# Classes and functions
# =========================================

class ResultsView(QWidget):
    """Shows the saved results: plots are the PNG files post-processing wrote, except far field monitors, drawn live
    from their CSV so the 3D pattern can be rotated; the summary is summary.json written as plain lines."""

    def __init__(self):
        """Build the file list on the left, and on the right an image, a far field view or the summary text,
        whichever is selected."""
        super().__init__()
        self.result_paths = []
        self.pixmap = None
        self.far_field_canvas = None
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
        """Show the selected file: the summary as text, a far field monitor as a live view, any other plot as an
        image scaled to the screen."""
        if row < 0 or row >= len(self.result_paths):
            return
        result_path = self.result_paths[row]
        if result_path.suffix == ".json":
            summary = json.loads(result_path.read_text(encoding = "utf-8"))
            self.summary_text.setPlainText(create_summary_text(summary))
            self.screen.setCurrentWidget(self.summary_text)
            return
        far_field_monitor = find_far_field_monitor(result_path)
        if far_field_monitor is not None:
            self.show_far_field(result_path.with_suffix(".csv"), far_field_monitor)
            return
        self.pixmap = QPixmap(str(result_path))
        self.screen.setCurrentWidget(self.image_label)
        self.scale_image()

    def show_far_field(self, csv_path, far_field_monitor):
        """Draw the far field monitor in a new canvas, replacing the one of the previously selected monitor."""
        if self.far_field_canvas is not None:
            self.screen.removeWidget(self.far_field_canvas)
            self.far_field_canvas.deleteLater()
        self.far_field_canvas = create_far_field_canvas(csv_path, far_field_monitor)
        self.screen.addWidget(self.far_field_canvas)
        self.screen.setCurrentWidget(self.far_field_canvas)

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

def find_far_field_monitor(result_path):
    """The summary.json entry of the far field monitor this plot belongs to, or None for any other plot, or when
    summary.json or the monitor's CSV is missing (then the PNG is shown as before)."""
    summary_path = result_path.parent / SUMMARY_FILE_NAME
    if not summary_path.is_file() or not result_path.with_suffix(".csv").is_file():
        return None
    summary = json.loads(summary_path.read_text(encoding = "utf-8"))
    for far_field_monitor in summary.get("far_field", []):
        if far_field_monitor["name"] == result_path.stem:
            return far_field_monitor
    return None

def create_summary_text(summary):
    """Write summary.json as plain lines, one per monitor: its kind, then each field as "key value"."""
    lines = []
    for kind, monitors in summary.items():
        for monitor in monitors:
            fields = [f"{key} {value}" for key, value in monitor.items()]
            lines.append(f"{kind:<11}: {', '.join(fields)}")
    return "\n".join(lines)
