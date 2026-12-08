# Runs one headless emsim command at a time as a child process for the GUI: streams its output, follows the openEMS
# log for the progress, and reports how it ended.

# =========================================
# Imports
# =========================================

import math
import re
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, pyqtSignal

from lib.support.defines import EMSIM_DIR, EMSIM_SCRIPT_PATH, END_CRITERIA, EXIT_STOPPED, HISTORY_DIR_NAME
from lib.support.defines import LOG_ACTIVE_SECONDS, LOG_TAIL_BYTES, OPENEMS_LOG_NAME, PROGRESS_POLL_MS

# =========================================
# Classes and functions
# =========================================

class ProcessRunner(QObject):
    """Runs "emsim.py --root <project> --<action>" as a child process, the same command a human or an LLM types,
    so the GUI never runs openEMS itself: the window stays responsive and Stop is a clean kill."""

    output_received = pyqtSignal(str)
    progress_changed = pyqtSignal(str, float)
    finished = pyqtSignal(str, int)

    def __init__(self):
        """Create the process (stdout and stderr merged, like the terminal shows them) and the log polling timer."""
        super().__init__()
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.process.finished.connect(self.handle_finished)
        self.log_timer = QTimer(self)
        self.log_timer.setInterval(PROGRESS_POLL_MS)
        self.log_timer.timeout.connect(self.read_openems_progress)
        self.action = None
        self.history_dir = None
        self.start_time = 0.0
        self.stopped = False

    def start(self, root, action):
        """Start one action on the project. Python runs unbuffered (-u) so every print arrives as it happens,
        and in UTF-8 so the output decodes the same way on any Windows code page."""
        self.action = action
        self.history_dir = Path(root) / HISTORY_DIR_NAME
        self.start_time = time.time()
        self.stopped = False
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("PYTHONIOENCODING", "utf-8")
        self.process.setProcessEnvironment(environment)
        self.process.setWorkingDirectory(str(EMSIM_DIR))
        self.process.start(sys.executable, ["-u", str(EMSIM_SCRIPT_PATH), "--root", str(root), f"--{action}"])
        self.log_timer.start()

    def stop(self):
        """Kill the running action; openEMS runs inside that process, so it stops too. History is saved only after
        a step finishes, so the next run redoes whatever was cut short."""
        self.stopped = True
        self.process.kill()

    def is_running(self):
        """True from the moment an action starts until it has finished."""
        return self.process.state() != QProcess.ProcessState.NotRunning

    def read_output(self):
        """Pass the new output on as text, with Windows line ends turned into plain newlines."""
        text = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors = "replace")
        if text:
            self.output_received.emit(text.replace("\r\n", "\n").replace("\r", ""))

    def handle_finished(self, exit_code, exit_status):
        """Report the end of the action with its exit code, or EXIT_STOPPED when Stop killed it."""
        self.log_timer.stop()
        self.read_output()
        if self.stopped:
            exit_code = EXIT_STOPPED
        self.finished.emit(self.action, exit_code)

    def read_openems_progress(self):
        """Report every second that the action is alive, with its elapsed time. While openEMS runs, add its last
        timestep line: openEMS stops when the energy has fallen to END_CRITERIA, so energy_db / end_db is roughly the
        fraction done (it does not fall evenly). Otherwise the fraction is -1, which the window shows as a busy bar."""
        elapsed = int(time.time() - self.start_time)
        text = f"--{self.action} running, {elapsed // 60}:{elapsed % 60:02d} elapsed"
        log_path = find_active_log(self.history_dir)
        line = None
        if log_path is not None:
            line = read_last_timestep_line(log_path)
        step_match = None
        energy_match = None
        if line is not None:
            step_match = re.search(r"Timestep:\s*(\d+)", line)
            energy_match = re.search(r"\((-?[\d.]+)dB\)", line)
        if step_match is None or energy_match is None:
            self.progress_changed.emit(text, -1.0)
            return
        energy_db = float(energy_match.group(1))
        end_db = 10 * math.log10(END_CRITERIA)
        port_name = log_path.stem[len(OPENEMS_LOG_NAME) + 1:]
        text += f" | openEMS {port_name}: step {step_match.group(1)}, energy {energy_db:.1f} dB (stops at {end_db:.0f} dB)"
        self.progress_changed.emit(text, min(max(energy_db / end_db, 0.0), 1.0))

def find_active_log(history_dir):
    """The openEMS log being written now: the newest openems_<port>.log written in the last LOG_ACTIVE_SECONDS
    (openEMS adds a line every few seconds), or None when no simulation is running, e.g. during post-processing."""
    logs = []
    for log_path in history_dir.glob(f"{OPENEMS_LOG_NAME}_*.log"):
        if time.time() - log_path.stat().st_mtime < LOG_ACTIVE_SECONDS:
            logs.append(log_path)
    if not logs:
        return None
    return max(logs, key = lambda log_path: log_path.stat().st_mtime)

def read_last_timestep_line(log_path):
    """Read only the end of the log (it grows during the run) and return its last "Timestep:" line, or None."""
    with open(log_path, "rb") as log:
        log.seek(0, 2)
        log.seek(max(0, log.tell() - LOG_TAIL_BYTES))
        text = log.read().decode("utf-8", errors = "replace")
    lines = [line for line in text.splitlines() if "Timestep:" in line]
    if not lines:
        return None
    return lines[-1]
