# The emsim GUI window: a project path line on top, the action buttons on the left, and on the right the console
# (run output, as in the terminal) and the results. Every action runs the headless command line as a child process.

# =========================================
# Imports
# =========================================

import sys
from pathlib import Path

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox
from PyQt6.QtWidgets import QPlainTextEdit, QProgressBar, QPushButton, QTabWidget, QVBoxLayout, QWidget

from lib.app.process_runner import ProcessRunner
from lib.app.project_loader import find_results, project_loader
from lib.app.results_view import ResultsView
from lib.support.defines import COMMAND_COLOR, DONE_COLOR, ERROR_COLOR, EXIT_OK, EXIT_STOPPED, GHZ
from lib.support.defines import RECENT_PROJECTS_COUNT
from lib.support.project_handler import ProjectError, clear_generated_dirs

# =========================================
# Entry
# =========================================

GERBER_TOOLTIPS = {
    "ok": "Write the <gerber> layers and production README into Outputs/gerber",
    "missing": "model.xml has no <gerber> section",
    "invalid": "the <gerber> section has errors, see the console",
}

def main_window(root = None):
    """Open the emsim window, with the project at root loaded when given; returns the exit code once it is closed."""
    application = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    if root is not None:
        window.load_project(root)
    return application.exec()

# =========================================
# Window
# =========================================

class MainWindow(QMainWindow):
    """The window and its actions. The project is loaded again before every action, so an edit to model.xml since
    the last load is always what runs; model.xml itself is never edited here."""

    def __init__(self):
        """Build the path line, the side panel and the screen, then connect the runner that runs the actions."""
        super().__init__()
        self.setWindowTitle("emsim")
        self.resize(1400, 850)
        self.project = None
        self.settings = QSettings("emsim", "emsim")
        self.runner = ProcessRunner()
        self.runner.output_received.connect(self.write_console)
        self.runner.progress_changed.connect(self.show_progress)
        self.runner.finished.connect(self.handle_finished)
        layout = QVBoxLayout()
        layout.addLayout(self.create_path_line())
        body = QHBoxLayout()
        body.addWidget(self.create_side_panel())
        body.addWidget(self.create_screen(), stretch = 1)
        layout.addLayout(body, stretch = 1)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.show_project_info()
        self.update_buttons()

    def create_path_line(self):
        """The project path (typed, pasted or picked from the recent projects) with the Load button on its right."""
        self.path_box = QComboBox()
        self.path_box.setEditable(True)
        self.path_box.addItems(self.settings.value("recent_projects", [], type = list))
        self.path_box.setEditText("")
        self.path_box.lineEdit().setPlaceholderText("Project folder holding model.xml (empty: pick a folder)")
        self.path_box.lineEdit().returnPressed.connect(self.load_from_path_line)
        self.load_button = QPushButton("Load project")
        self.load_button.clicked.connect(self.load_from_path_line)
        path_line = QHBoxLayout()
        path_line.addWidget(QLabel("Project:"))
        path_line.addWidget(self.path_box, stretch = 1)
        path_line.addWidget(self.load_button)
        return path_line

    def create_side_panel(self):
        """The project info on top, then the action buttons, in the order they are usually pressed."""
        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        self.info_label.setFont(QFont("Consolas", 9))
        self.view_button = QPushButton("View geometry")
        self.view_button.setToolTip("Build the model and open it in AppCSXCAD")
        self.view_button.clicked.connect(self.view_geometry)
        self.run_button = QPushButton("Run sim")
        self.run_button.setToolTip("Run what changed since the last run (see Next run above)")
        self.run_button.clicked.connect(self.run_simulation)
        self.extract_button = QPushButton("Extract gerbers")
        self.extract_button.clicked.connect(self.extract_gerbers)
        self.results_button = QPushButton("View results")
        self.results_button.setToolTip("Show the summary and the plots in Outputs/")
        self.results_button.clicked.connect(self.view_results)
        self.clear_button = QPushButton("Clear")
        self.clear_button.setToolTip("Empty History, Sim and Outputs (model.xml is kept), without running")
        self.clear_button.clicked.connect(self.clear_project)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setToolTip("Kill the running action")
        self.stop_button.clicked.connect(self.runner.stop)
        layout = QVBoxLayout()
        layout.addWidget(self.info_label)
        layout.addSpacing(12)
        for button in [self.view_button, self.run_button, self.extract_button, self.results_button, self.clear_button,
                       self.stop_button]:
            button.setMinimumHeight(34)
            layout.addWidget(button)
        layout.addStretch(1)
        side_panel = QWidget()
        side_panel.setFixedWidth(230)
        side_panel.setLayout(layout)
        return side_panel

    def create_screen(self):
        """The Console tab (run output and messages, plus the openEMS progress under it) and the Results tab."""
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setFont(QFont("Consolas", 10))
        self.progress_label = QLabel()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        progress_row = QHBoxLayout()
        progress_row.addWidget(self.progress_label, stretch = 1)
        progress_row.addWidget(self.progress_bar)
        console_layout = QVBoxLayout()
        console_layout.addWidget(self.console, stretch = 1)
        console_layout.addLayout(progress_row)
        self.console_tab = QWidget()
        self.console_tab.setLayout(console_layout)
        self.results_view = ResultsView()
        self.tabs = QTabWidget()
        self.tabs.addTab(self.console_tab, "Console")
        self.tabs.addTab(self.results_view, "Results")
        self.hide_progress()
        return self.tabs

    # =========================================
    # Project loading
    # =========================================

    def load_from_path_line(self):
        """Load the project in the path line; with the line empty, ask for the folder first."""
        root = self.path_box.currentText().strip()
        if not root:
            root = QFileDialog.getExistingDirectory(self, "Select the project folder")
        if root:
            self.load_project(root)

    def load_project(self, root):
        """Read the project from scratch (model.xml may have been edited), show its info, results and any errors."""
        self.write_console(f"Loading {Path(root).resolve()}\n", COMMAND_COLOR)
        if not self.read_project(root):
            return
        self.remember_project(self.project["paths"]["root"])
        self.write_project_errors()
        self.results_view.show_results(find_results(self.project["paths"]))

    def refresh_project(self):
        """Read the project again before an action and tell when model.xml changed since the last read;
        returns True when the model is valid, so the action may run."""
        last_model_time = self.project["model_time"]
        if not self.read_project(self.project["paths"]["root"]):
            return False
        if self.project["model_time"] != last_model_time:
            self.write_console("model.xml changed since the last load, reloaded\n", COMMAND_COLOR)
            self.write_project_errors()
        return self.project["params"] is not None

    def read_project(self, root):
        """Run the project loader and update the info and the buttons; a missing folder or model.xml clears the
        project. Returns True when the project folder could be read."""
        try:
            self.project = project_loader(root)
        except ProjectError as error:
            self.project = None
            self.write_console(f"Error: {error}\n", ERROR_COLOR)
        self.show_project_info()
        self.update_buttons()
        return self.project is not None

    def write_project_errors(self):
        """Print the model and gerber errors of the loaded project in red, or that the model is fine."""
        for error in self.project["errors"]:
            self.write_console(f"{error}\n", ERROR_COLOR)
        if self.project["params"] is not None:
            self.write_console(f"model.xml OK, next run: {self.project['rerun_level']} "
                               f"({self.project['rerun_reason']})\n")

    def remember_project(self, root):
        """Put the project first in the recent list (kept between sessions) and show its full path in the path line."""
        recent_projects = self.settings.value("recent_projects", [], type = list)
        if str(root) in recent_projects:
            recent_projects.remove(str(root))
        recent_projects = [str(root)] + recent_projects[:RECENT_PROJECTS_COUNT - 1]
        self.settings.setValue("recent_projects", recent_projects)
        self.path_box.clear()
        self.path_box.addItems(recent_projects)
        self.path_box.setEditText(str(root))

    def show_project_info(self):
        """Write the project's name, model size and what Run sim would do into the side panel."""
        if self.project is None:
            self.info_label.setText("No project loaded")
            return
        params = self.project["params"]
        lines = [self.project["paths"]["root"].name, ""]
        if params is None:
            lines.append("model.xml has errors, see the console")
        else:
            frequencies = params["frequencies"]
            monitors = params["monitors"]
            lines += [
                f"{len(params['shapes'])} shapes, {len(params['ports'])} ports",
                f"{len(params['impedances'])} impedances",
                f"{frequencies[0] / GHZ:g}-{frequencies[-1] / GHZ:g} GHz ({len(frequencies)} points)",
                f"{len(monitors['s_params'])} s_params, {len(monitors['far_field'])} far field, "
                f"{len(monitors['near_field'])} near field",
                "",
                f"Next run: {self.project['rerun_level']}",
                f"({self.project['rerun_reason']})",
            ]
        self.info_label.setText("\n".join(lines))

    def update_buttons(self):
        """Enable only what makes sense now: nothing but Stop while an action runs, and the actions once a project is
        loaded. View, Run and Extract also need a valid model. View results and Extract gerbers stay enabled when
        there is nothing to show or no <gerber> section: pressing them then explains why in the console."""
        running = self.runner.is_running()
        loaded = self.project is not None
        valid = loaded and self.project["params"] is not None
        gerber = "missing"
        if loaded:
            gerber = self.project["gerber"]
        self.path_box.setEnabled(not running)
        self.load_button.setEnabled(not running)
        self.view_button.setEnabled(valid and not running)
        self.run_button.setEnabled(valid and not running)
        self.extract_button.setEnabled(valid and not running)
        self.extract_button.setToolTip(GERBER_TOOLTIPS[gerber])
        self.results_button.setEnabled(loaded and not running)
        self.clear_button.setEnabled(loaded and not running)
        self.stop_button.setEnabled(running)

    # =========================================
    # Actions
    # =========================================

    def view_geometry(self):
        """Open the model in AppCSXCAD (an outside window, it stays open on its own)."""
        if self.refresh_project():
            self.start_action("view")

    def run_simulation(self):
        """Run what changed since the last run; when nothing did, ask before simulating everything again (--force)."""
        if not self.refresh_project():
            return
        action = "run"
        if self.project["rerun_level"] == "up_to_date":
            answer = QMessageBox.question(self, "Run sim", "The results are up to date.\n\nSimulate everything again? "
                                          "This clears History, Sim and Outputs (model.xml is kept).")
            if answer != QMessageBox.StandardButton.Yes:
                return
            action = "force"
        self.start_action(action)

    def extract_gerbers(self):
        """Write the gerber files; the <gerber> section is checked again first, since model.xml may have changed.
        Without a valid section the extraction is refused, with the reason in the console."""
        if not self.refresh_project():
            return
        if self.project["gerber"] == "missing":
            self.write_console("Error: model.xml has no <gerber> section, so there is nothing to extract. "
                               "Add <gerber> with its layers, outlines and notes (see the README), then Extract again.\n",
                               ERROR_COLOR)
            self.tabs.setCurrentWidget(self.console_tab)
            return
        if self.project["gerber"] == "invalid":
            self.write_console("Error: the <gerber> section has errors, fix them in model.xml first:\n", ERROR_COLOR)
            self.write_project_errors()
            self.tabs.setCurrentWidget(self.console_tab)
            return
        self.start_action("extract")

    def clear_project(self):
        """Empty History, Sim and Outputs after a confirmation, like --force does before its run, but without running:
        in the GUI clearing and running are separate steps. It takes a moment, so it runs here, not as a child process.
        A file held open by another program (e.g. a plot in a viewer) stops it with the reason in the console."""
        answer = QMessageBox.question(self, "Clear", "Delete everything in History, Sim and Outputs?\n\n"
                                      "model.xml is kept; the next Run sim simulates everything again.")
        if answer != QMessageBox.StandardButton.Yes:
            return
        root = self.project["paths"]["root"]
        self.tabs.setCurrentWidget(self.console_tab)
        try:
            clear_generated_dirs(self.project["paths"])
            self.write_console("Cleared History, Sim and Outputs (model.xml kept)\n", DONE_COLOR)
        except ProjectError as error:
            self.write_console(f"Error: {error}\n", ERROR_COLOR)
        self.read_project(root)
        if self.project is not None:
            self.results_view.show_results(find_results(self.project["paths"]))

    def view_results(self):
        """Show the saved summary and plots in the Results tab. With nothing saved yet the request is refused, with
        the reason in the console; results from before a model.xml change are shown, with a warning."""
        result_paths = find_results(self.project["paths"])
        if not result_paths:
            self.write_console("Error: no results yet, Outputs/ is empty. Press Run sim first.\n", ERROR_COLOR)
            self.tabs.setCurrentWidget(self.console_tab)
            return
        if self.project["params"] is not None and self.project["rerun_level"] != "up_to_date":
            self.write_console(f"Warning: these results are older than model.xml ({self.project['rerun_reason']}), "
                               f"press Run sim to update them.\n", ERROR_COLOR)
        self.results_view.show_results(result_paths)
        self.tabs.setCurrentWidget(self.results_view)

    def start_action(self, action):
        """Print the command, as it would be typed in a terminal, then run it and show its output in the console.
        The progress row shows from the start, so a long silent step never looks like a frozen window."""
        root = self.project["paths"]["root"]
        self.tabs.setCurrentWidget(self.console_tab)
        self.write_console(f"\n> python emsim.py --root {root} --{action}\n", COMMAND_COLOR)
        self.runner.start(root, action)
        self.show_progress(f"--{action} running, 0:00 elapsed", -1.0)
        self.update_buttons()

    def handle_finished(self, action, exit_code):
        """Print how the action ended, read the project again (its status changed), and show the results after a
        successful run."""
        self.hide_progress()
        if exit_code == EXIT_STOPPED:
            self.write_console("Stopped\n", ERROR_COLOR)
        elif exit_code == EXIT_OK:
            self.write_console("Finished\n", DONE_COLOR)
        else:
            self.write_console(f"Failed (exit code {exit_code})\n", ERROR_COLOR)
        self.read_project(self.project["paths"]["root"])
        if exit_code == EXIT_OK and action in ["run", "force"] and self.project is not None:
            self.view_results()

    def closeEvent(self, event):
        """Closing the window during a run asks first, and stops the run when confirmed."""
        if not self.runner.is_running():
            event.accept()
            return
        answer = QMessageBox.question(self, "Close emsim", "An action is still running. Stop it and close?")
        if answer != QMessageBox.StandardButton.Yes:
            event.ignore()
            return
        self.runner.stop()
        self.runner.process.waitForFinished(3000)
        event.accept()

    # =========================================
    # Console
    # =========================================

    def write_console(self, text, color = None):
        """Add text at the end of the console, in color when given, and keep the end in view."""
        text_format = QTextCharFormat()
        if color is not None:
            text_format.setForeground(QColor(color))
        cursor = self.console.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text, text_format)
        self.console.setTextCursor(cursor)
        self.console.ensureCursorVisible()

    def show_progress(self, text, fraction):
        """Show the elapsed time (and the openEMS timestep line during a simulation) under the console, with the
        openEMS progress bar, or a moving busy bar when there is no fraction (fraction < 0), e.g. in post-processing."""
        self.progress_label.setText(text)
        if fraction < 0:
            self.progress_bar.setRange(0, 0)
        else:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(int(fraction * 100))
        self.progress_label.show()
        self.progress_bar.show()

    def hide_progress(self):
        """Hide the progress row when no action is running."""
        self.progress_label.hide()
        self.progress_bar.hide()
