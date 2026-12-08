# The emsim GUI window: a project path line on top, the action buttons on the left, and on the right the console
# (run output, as in the terminal) and the results. Every action runs the headless command line as a child process.

# =========================================
# Imports
# =========================================

import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QFileSystemWatcher, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPixmap, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox
from PyQt6.QtWidgets import QPlainTextEdit, QProgressBar, QPushButton, QTabWidget, QVBoxLayout, QWidget

from lib.app.process_runner import ProcessRunner
from lib.app.project_loader import find_results, project_loader
from lib.app.results_view import ResultsView
from lib.app.style import GREEN, MUTED, ORANGE, RED, STYLE_SHEET, TEXT
from lib.support.defines import COMMAND_COLOR, DONE_COLOR, EMSIM_DIR, ERROR_COLOR, EXIT_OK, EXIT_STOPPED, GHZ
from lib.support.defines import RECENT_PROJECTS_COUNT, RECENT_PROJECTS_PATH
from lib.support.project_handler import ProjectError, clear_generated_dirs

# =========================================
# Entry
# =========================================

GERBER_TOOLTIPS = {
    "ok": "Write the <gerber> layers and production README into Outputs/gerber",
    "missing": "model.xml has no <gerber> section",
    "invalid": "the <gerber> section has errors, see the console",
}

RERUN_COLORS = {
    "simulate": ORANGE,
    "post_process": TEXT,
    "up_to_date": GREEN,
}

LOGO_PATH = EMSIM_DIR / "docs" / "logo.png"
LOGO_HEIGHT = 64
NOTEPAD_PLUS_PLUS_PATHS = [Path(r"C:\Program Files\Notepad++\notepad++.exe"),
                           Path(r"C:\Program Files (x86)\Notepad++\notepad++.exe")]
MODEL_SAVE_DELAY_MS = 300

def main_window(root = None):
    """Open the emsim window, with the project at root loaded when given; returns the exit code once it is closed.
    The Fusion style draws every widget the same way on any Windows theme, so the style sheet looks as designed."""
    application = QApplication(sys.argv)
    application.setStyle("Fusion")
    application.setStyleSheet(STYLE_SHEET)
    window = MainWindow()
    window.show()
    if root is not None:
        window.load_project(root)
    return application.exec()

# =========================================
# Window
# =========================================

class MainWindow(QMainWindow):
    """The window and its actions. The project is loaded again before every action, and whenever model.xml is saved,
    so an edit to model.xml is always what runs; model.xml itself is edited in an outside editor (Edit model)."""

    def __init__(self):
        """Build the path line, the side panel and the screen, then connect the runner that runs the actions and the
        watcher that notices when model.xml is saved."""
        super().__init__()
        self.setWindowTitle("emsim")
        self.resize(1400, 850)
        self.project = None
        self.runner = ProcessRunner()
        self.runner.output_received.connect(self.write_console)
        self.runner.progress_changed.connect(self.show_progress)
        self.runner.finished.connect(self.handle_finished)
        self.model_watcher = QFileSystemWatcher(self)
        self.model_watcher.fileChanged.connect(self.handle_model_saved)
        self.model_save_timer = QTimer(self)
        self.model_save_timer.setSingleShot(True)
        self.model_save_timer.setInterval(MODEL_SAVE_DELAY_MS)
        self.model_save_timer.timeout.connect(self.reload_saved_model)
        layout = QVBoxLayout()
        layout.setContentsMargins(14, 12, 14, 8)
        layout.setSpacing(10)
        layout.addLayout(self.create_path_line())
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self.create_side_panel())
        body.addWidget(self.create_screen(), stretch = 1)
        layout.addLayout(body, stretch = 1)
        layout.addLayout(self.create_bottom_bar())
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self.show_project_info()
        self.update_buttons()

    def create_path_line(self):
        """The project path (typed, pasted or picked from the recent projects) with the Load button on its right."""
        self.path_box = QComboBox()
        self.path_box.setEditable(True)
        self.path_box.addItems(read_recent_projects())
        self.path_box.setEditText("")
        self.path_box.lineEdit().setPlaceholderText("Project folder holding model.xml (empty: pick a folder)")
        self.path_box.lineEdit().returnPressed.connect(self.load_from_path_line)
        self.load_button = QPushButton("Load project")
        self.load_button.clicked.connect(self.load_from_path_line)
        path_line = QHBoxLayout()
        path_line.addWidget(QLabel("Project"))
        path_line.addWidget(self.path_box, stretch = 1)
        path_line.addWidget(self.load_button)
        return path_line

    def create_bottom_bar(self):
        """The bottom bar: the progress of the running action on the left (visible on any tab), and the emsim logo in
        the bottom right corner, scaled down smoothly from the full size image in docs/. A missing logo file only
        leaves the corner empty."""
        self.progress_label = QLabel()
        self.progress_label.setStyleSheet(f"color: {MUTED};")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedWidth(260)
        logo_label = QLabel()
        logo = QPixmap(str(LOGO_PATH))
        if not logo.isNull():
            logo_label.setPixmap(logo.scaledToHeight(LOGO_HEIGHT, Qt.TransformationMode.SmoothTransformation))
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(16)
        bottom_bar.addWidget(self.progress_label, stretch = 1)
        bottom_bar.addWidget(self.progress_bar)
        bottom_bar.addWidget(logo_label)
        self.hide_progress()
        return bottom_bar

    def create_side_panel(self):
        """The project info card on top, then the action buttons, in the order they are usually pressed.
        Run sim is the main action (dark), Stop turns red while it can be pressed."""
        self.info_label = QLabel()
        self.info_label.setObjectName("info")
        self.info_label.setWordWrap(True)
        self.info_label.setTextFormat(Qt.TextFormat.RichText)
        self.edit_button = QPushButton("Edit model")
        self.edit_button.setToolTip("Open model.xml in VS Code, Notepad++ or Notepad (the first one found)")
        self.edit_button.clicked.connect(self.edit_model)
        self.view_button = QPushButton("View geometry")
        self.view_button.setToolTip("Build the model and open it in AppCSXCAD")
        self.view_button.clicked.connect(self.view_geometry)
        self.run_button = QPushButton("Run sim")
        self.run_button.setObjectName("primary")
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
        self.stop_button.setObjectName("danger")
        self.stop_button.setToolTip("Kill the running action")
        self.stop_button.clicked.connect(self.runner.stop)
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.info_label)
        layout.addSpacing(10)
        for button in [self.edit_button, self.view_button, self.run_button, self.extract_button, self.results_button,
                       self.clear_button, self.stop_button]:
            button.setMinimumHeight(38)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            layout.addWidget(button)
        layout.addStretch(1)
        side_panel = QWidget()
        side_panel.setFixedWidth(250)
        side_panel.setLayout(layout)
        return side_panel

    def create_screen(self):
        """The Console tab (run output and messages, as in the terminal) and the Results tab."""
        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setFont(QFont("Consolas", 10))
        console_layout = QVBoxLayout()
        console_layout.addWidget(self.console)
        self.console_tab = QWidget()
        self.console_tab.setLayout(console_layout)
        self.results_view = ResultsView()
        self.tabs = QTabWidget()
        self.tabs.addTab(self.console_tab, "Console")
        self.tabs.addTab(self.results_view, "Results")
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
        self.watch_model()
        self.show_project_info()
        self.update_buttons()
        return self.project is not None

    def watch_model(self):
        """Watch the loaded model.xml only. It is set again on every read, since an editor that saves by replacing
        the file drops the watch."""
        watched_files = self.model_watcher.files()
        if watched_files:
            self.model_watcher.removePaths(watched_files)
        if self.project is not None:
            self.model_watcher.addPath(str(self.project["paths"]["model"]))

    def handle_model_saved(self, path):
        """model.xml was saved: wait MODEL_SAVE_DELAY_MS before reading it, since one save can fire several signals
        and the editor may still be writing; every new signal restarts the wait."""
        self.model_save_timer.start()

    def reload_saved_model(self):
        """Read the saved model.xml, so the info card and any model errors show right away, before Run is pressed."""
        if self.project is not None:
            self.refresh_project()

    def write_project_errors(self):
        """Print the model and gerber errors of the loaded project in red, or that the model is fine."""
        for error in self.project["errors"]:
            self.write_console(f"{error}\n", ERROR_COLOR)
        if self.project["params"] is not None:
            self.write_console(f"model.xml OK, next run: {self.project['rerun_level']} "
                               f"({self.project['rerun_reason']})\n")

    def remember_project(self, root):
        """Put the project first in the recent list (history.txt, kept between sessions) and show its full path in the
        path line."""
        recent_projects = read_recent_projects()
        if str(root) in recent_projects:
            recent_projects.remove(str(root))
        recent_projects = [str(root)] + recent_projects[:RECENT_PROJECTS_COUNT - 1]
        try:
            RECENT_PROJECTS_PATH.write_text("\n".join(recent_projects) + "\n", encoding = "utf-8")
        except OSError as error:
            self.write_console(f"Warning: cannot save the recent projects to {RECENT_PROJECTS_PATH} ({error}); "
                               f"the project is loaded, it is only not remembered\n", ERROR_COLOR)
        self.path_box.clear()
        self.path_box.addItems(recent_projects)
        self.path_box.setEditText(str(root))

    def show_project_info(self):
        """Write the project's name (as a title), model size and what Run sim would do into the side panel card;
        the next run is colored: orange for a simulation, blue for post-processing only, green when up to date."""
        if self.project is None:
            self.info_label.setText(f"<span style='color: {MUTED};'>No project loaded</span>")
            return
        params = self.project["params"]
        title = f"<div style='font-size: 13pt; font-weight: 600;'>{self.project['paths']['root'].name}</div>"
        if params is None:
            self.info_label.setText(f"{title}<p style='color: {RED};'>model.xml has errors, see the console</p>")
            return
        frequencies = params["frequencies"]
        monitors = params["monitors"]
        lines = [
            f"{len(params['shapes'])} shapes, {len(params['ports'])} ports",
            f"{len(params['impedances'])} impedances",
            f"{frequencies[0] / GHZ:g}-{frequencies[-1] / GHZ:g} GHz ({len(frequencies)} points)",
            f"{len(monitors['s_params'])} s_params, {len(monitors['far_field'])} far field, "
            f"{len(monitors['near_field'])} near field",
        ]
        rerun_color = RERUN_COLORS[self.project["rerun_level"]]
        status = (f"<p><span style='color: {rerun_color}; font-weight: 600;'>Next run: {self.project['rerun_level']}"
                  f"</span><br><span style='color: {MUTED};'>{self.project['rerun_reason']}</span></p>")
        self.info_label.setText(f"{title}<p style='color: {MUTED};'>{'<br>'.join(lines)}</p>{status}")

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
        self.edit_button.setEnabled(loaded)
        self.results_button.setEnabled(loaded and not running)
        self.clear_button.setEnabled(loaded and not running)
        self.stop_button.setEnabled(running)

    # =========================================
    # Actions
    # =========================================

    def edit_model(self):
        """Open model.xml in an outside editor, which stays open on its own; it works even when the model has errors,
        since that is when it is needed most. Saving it reloads the project here (see reload_saved_model).
        CREATE_NO_WINDOW keeps VS Code's code.cmd from flashing a console window."""
        editor = find_editor()
        model_path = self.project["paths"]["model"]
        self.write_console(f"Editing {model_path} in {Path(editor).stem}\n", COMMAND_COLOR)
        subprocess.Popen([editor, str(model_path)], creationflags = subprocess.CREATE_NO_WINDOW)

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

# =========================================
# Recent projects and editor
# =========================================

def read_recent_projects():
    """The recent project folders from history.txt (one per line, newest first), skipping folders that no longer
    exist. An empty list when history.txt is missing (before the first load) or cannot be read, so the GUI always
    opens; UTF-8 keeps any path, e.g. with Hebrew letters, readable."""
    try:
        lines = RECENT_PROJECTS_PATH.read_text(encoding = "utf-8", errors = "replace").splitlines()
    except OSError:
        return []
    recent_projects = []
    for line in lines:
        if line.strip() and Path(line.strip()).is_dir():
            recent_projects.append(line.strip())
    return recent_projects

def find_editor():
    """The first editor found on this PC: VS Code (its code command on PATH), then Notepad++ (its usual install
    folders), then Notepad, which every Windows has, so there is always one."""
    vs_code = shutil.which("code")
    if vs_code is not None:
        return vs_code
    for notepad_plus_plus in NOTEPAD_PLUS_PLUS_PATHS:
        if notepad_plus_plus.is_file():
            return str(notepad_plus_plus)
    return "notepad.exe"
