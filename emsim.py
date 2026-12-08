# emsim entry point: with no action it opens the GUI (with --root loaded); an action runs headless in the terminal.
# Usage: python emsim.py [--root <project_dir> [--view | --run | --force | --extract]]

# =========================================
# Imports
# =========================================

import argparse
import sys
import traceback
from pathlib import Path

from lib.common_functions import print_title
from lib.extract.gerber_generator import gerber_generator
from lib.proccessing.post_processor import post_processor
from lib.sim.sim_engine import sim_engine, view_model
from lib.support.config_parser import ConfigError, config_parser, gerber_config_parser
from lib.support.defines import EXIT_MODEL_ERROR, EXIT_OK, EXIT_RUN_FAILED, GHZ
from lib.support.project_handler import ProjectError, clear_generated_dirs, find_rerun_level, project_handler, save_history

# =========================================
# Command line
# =========================================

ACTIONS = ["view", "run", "force", "extract"]

USAGE_EXAMPLES = """examples:
  python emsim.py                        open the GUI
  python emsim.py --root P               open the GUI with project P loaded
  python emsim.py --root P --view        build the model and open it in AppCSXCAD
  python emsim.py --root P --run         run what changed since the last run (simulate + post-process, post only, or nothing)
  python emsim.py --root P --force       clear History, Sim and Outputs (model.xml kept), then run everything
  python emsim.py --root P --extract     write the <gerber> layers and production README into Outputs/gerber

exit codes (headless): 0 ok, 1 project or model error, 2 wrong arguments, 3 run failed"""

def parse_arguments():
    """Read the command line: the project folder, and at most one action. Every action needs --root."""
    parser = argparse.ArgumentParser(description = "Antenna simulation with openEMS", epilog = USAGE_EXAMPLES,
                                     formatter_class = argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", help = "project folder holding model.xml; alone it opens the GUI with it loaded")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--view", action = "store_true", help = "only build the model and open it in AppCSXCAD")
    actions.add_argument("--run", action = "store_true", help = "run what changed since the last run")
    actions.add_argument("--force", action = "store_true",
                         help = "clear History, Sim and Outputs (model.xml is kept), then run everything")
    actions.add_argument("--extract", action = "store_true",
                         help = "only write the <gerber> layers and production README into Outputs/gerber, no simulation")
    arguments = parser.parse_args()
    if get_action(arguments) is not None and arguments.root is None:
        parser.error("--view, --run, --force and --extract need --root")
    return arguments

def get_action(arguments):
    """The one action asked for on the command line, or None when there is none (then the GUI opens)."""
    for action in ACTIONS:
        if getattr(arguments, action):
            return action
    return None

def open_gui(root):
    """Open the GUI, with root loaded when given. PySide6 is imported only here, so headless runs do not need it."""
    try:
        from lib.app.main_window import main_window
    except ModuleNotFoundError as error:
        if not error.name.startswith("PySide6"):
            raise
        print("Error: the GUI needs PySide6 (python -m pip install PySide6).")
        print("Headless use: python emsim.py --root <project> --run | --force | --view | --extract")
        return EXIT_MODEL_ERROR
    return main_window(root)

# =========================================
# Headless actions
# =========================================

def run_headless(root, action):
    """Run one action in the terminal and return its exit code: a project or model error is a short message,
    anything else that breaks during the run prints its full traceback, since that is a bug to look into."""
    try:
        run_action(root, action)
    except (ProjectError, ConfigError, FileNotFoundError) as error:
        print(f"Error: {error}")
        return EXIT_MODEL_ERROR
    except Exception:
        traceback.print_exc()
        return EXIT_RUN_FAILED
    return EXIT_OK

def run_action(root, action):
    """Check the project, parse its model, then view it, extract its gerbers, or run it (forced or as needed)."""
    print_title(f"emsim: {Path(root).resolve().name}")
    paths = project_handler(root)
    params = config_parser(paths["model"])
    if action == "view":
        view_model(params, paths)
    elif action == "extract":
        run_extraction(params, paths)
    else:
        run_project(params, paths, action == "force")

def run_extraction(params, paths):
    """Read and validate the model's <gerber> section, then write the gerber files and the production README."""
    params["gerber"] = gerber_config_parser(paths["model"], params["shapes"])
    print_title("Gerber extraction")
    saved_files = gerber_generator(params, paths)
    print_title("Done")
    print_saved_files(saved_files)

def run_project(params, paths, force):
    """Run what is needed: the simulations and the post-processing, or only the post-processing, or nothing.
    History is saved twice, after the simulations and after the post-processing, so a crash in post-processing
    does not force a new simulation."""
    rerun_level, rerun_reason = select_rerun_level(paths, params, force)
    print_model_summary(params, rerun_level, rerun_reason)
    if force:
        clear_generated_dirs(paths)
        print(f"{'Cleared':<9}: History, Sim, Outputs", flush = True)
    if rerun_level == "up_to_date":
        return
    if rerun_level == "simulate":
        run_simulations(params, paths)
        save_history(paths, params, "simulated")
        print(f"{'History':<9}: simulation saved", flush = True)
    print_title("Post-processing")
    saved_files = post_processor(params, paths)
    save_history(paths, params, "post_processed")
    print_title("Done, history saved")
    print_saved_files(saved_files)

def select_rerun_level(paths, params, force):
    """Decide what runs and why: everything when forced (e.g. after a broken run), otherwise what History says changed."""
    if force:
        return "simulate", "forced by --force"
    return find_rerun_level(paths, params)

def print_model_summary(params, rerun_level, rerun_reason):
    """Print what was parsed and what will run, one line each."""
    frequencies = params["frequencies"]
    monitors = params["monitors"]
    print(f"{'Model':<9}: {len(params['shapes'])} shapes, {len(params['ports'])} ports, "
          f"{len(params['impedances'])} impedances, "
          f"{frequencies[0] / GHZ:g}-{frequencies[-1] / GHZ:g} GHz ({len(frequencies)} points)")
    print(f"{'Monitors':<9}: {len(monitors['s_params'])} s_params, {len(monitors['far_field'])} far field, "
          f"{len(monitors['near_field'])} near field")
    excited_count = len([port for port in params["ports"] if port["excite"]])
    print(f"{'Excited':<9}: {excited_count} of {len(params['ports'])} ports (one run each)")
    print(f"{'Rerun':<9}: {rerun_level} ({rerun_reason})", flush = True)

def run_simulations(params, paths):
    """Run one simulation per excited port, each under its own title; ports with <excite> no are only terminated."""
    excited_ports = [port for port in params["ports"] if port["excite"]]
    for index, port in enumerate(excited_ports):
        print_title(f"Simulation: port {port['name']} ({index + 1}/{len(excited_ports)})")
        sim_engine(params, paths, port["name"])

def print_saved_files(saved_files):
    """List every file written by the run, with its full path."""
    print("Saved files:")
    for file_path in saved_files:
        print(f"  {file_path}")

# =========================================
# Main
# =========================================

if __name__ == "__main__":
    arguments = parse_arguments()
    action = get_action(arguments)
    if action is None:
        sys.exit(open_gui(arguments.root))
    sys.exit(run_headless(arguments.root, action))
