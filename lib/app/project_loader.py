# Reads a project for the GUI without running anything: validates model.xml, finds what a run would do,
# and checks the optional <gerber> section and the saved results.

# =========================================
# Imports
# =========================================

import xml.etree.ElementTree as ET

from lib.support.config_parser import ConfigError, config_parser, gerber_config_parser
from lib.support.defines import SUMMARY_FILE_NAME
from lib.support.project_handler import find_rerun_level, project_handler

# =========================================
# Classes and functions
# =========================================

def project_loader(root):
    """Load one project folder into a dict the window sets its buttons from: paths, params (None when model.xml breaks
    a rule), what a run would do, the gerber state and every error message. A missing folder or model.xml raises
    ProjectError, like the command line."""
    paths = project_handler(root)
    project = {
        "paths": paths,
        "params": None,
        "rerun_level": None,
        "rerun_reason": "",
        "gerber": "missing",
        "errors": [],
        "model_time": paths["model"].stat().st_mtime,
    }
    try:
        project["params"] = config_parser(paths["model"])
    except ConfigError as error:
        project["errors"].append(str(error))
        return project
    project["rerun_level"], project["rerun_reason"] = find_rerun_level(paths, project["params"])
    project["gerber"] = check_gerber(paths, project["params"], project["errors"])
    return project

def check_gerber(paths, params, errors):
    """The state of the optional <gerber> section: "missing", "invalid" (its errors are added to errors) or "ok".
    It is checked on every load, so a broken section shows up before Extract gerbers is pressed."""
    if ET.parse(paths["model"]).getroot().find("gerber") is None:
        return "missing"
    try:
        gerber_config_parser(paths["model"], params["shapes"])
    except ConfigError as error:
        errors.append(str(error))
        return "invalid"
    return "ok"

def find_results(paths):
    """List what View results can show: summary.json first (when there), then the plots in name order."""
    results = []
    summary_path = paths["outputs"] / SUMMARY_FILE_NAME
    if summary_path.is_file():
        results.append(summary_path)
    results += sorted(paths["outputs"].glob("*.png"))
    return results
