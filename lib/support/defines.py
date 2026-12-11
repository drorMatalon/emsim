# Important defines shared by all modules: paths, constants, units, limits, geometry and mesh settings, GUI.

# =========================================
# Imports
# =========================================

from pathlib import Path

# =========================================
# Paths
# =========================================

EMSIM_DIR = Path(__file__).resolve().parents[2]
EMSIM_SCRIPT_PATH = EMSIM_DIR / "emsim.py"
MATERIALS_PATH = EMSIM_DIR / "materials" / "materials.xml"
OPENEMS_DIR = EMSIM_DIR / "openEMS"
VIEWER_PATH = OPENEMS_DIR / "AppCSXCAD.exe"
RECENT_PROJECTS_PATH = EMSIM_DIR / "history.txt"
EXAMPLES_DIR = EMSIM_DIR / "docs" / "config_example"

MODEL_FILE_NAME = "model.xml"
HISTORY_DIR_NAME = "History"
SIM_DIR_NAME = "Sim"
OUTPUTS_DIR_NAME = "Outputs"
HISTORY_FILE_NAME = "model_history.json"
VIEW_FILE_NAME = "view.xml"
OPENEMS_LOG_NAME = "openems"
NEAR_FIELD_DUMP_NAME = "near_field_plane"
SUMMARY_FILE_NAME = "summary.json"

# =========================================
# Physical constants
# =========================================

LIGHT_SPEED = 299792458.0

# =========================================
# Units
# =========================================

GHZ = 1e9
MHZ = 1e6
MM = 1e-3
AXES = ("x", "y", "z")

# =========================================
# Model limits
# =========================================

MAX_MODEL_SIZE_WAVELENGTHS = 10
MIN_CELLS_PER_WAVELENGTH = 8
MAX_FAR_FIELD_POINTS = 100000
MAX_NEAR_FIELD_POINTS = 100000

# =========================================
# Mesh defaults
# =========================================

DEFAULT_CELLS_PER_WAVELENGTH = 20
DEFAULT_AIR_MARGIN = 0.25

# =========================================
# Geometry
# =========================================

METAL_SHEET_THICKNESS = 35e-6
CONDUCTOR_PRIORITY = 10
DIELECTRIC_PRIORITY = 0
IMPEDANCE_PRIORITY = 20
LUMPED_SERIES_TYPE = 1

# =========================================
# Mesh
# =========================================

MIN_CELLS_PER_DIELECTRIC = 4
MESH_GRADING_RATIO = 1.4
PML_CELLS = 8
MESH_SNAP_TOLERANCE = 1e-6
FINER_MESH_FACTOR = 3

# =========================================
# Simulation
# =========================================

MAX_TIMESTEPS = 200000
END_CRITERIA = 1e-3

# =========================================
# Post-processing
# =========================================

INCIDENT_POWER = 1.0
FAR_FIELD_CUT_PHIS = [0, 90]
BEAMWIDTH_LEVEL_DB = -3.0
REFLECTION_BANDWIDTH_LEVEL_DB = -3.0
MATCH_LEVEL_DB = -10.0
NEAR_FIELD_ARROWS_PER_SIDE = 20

# =========================================
# Gerber extraction
# =========================================

GERBER_DIR_NAME = "gerber"
GERBER_README_NAME = "README.md"
GERBER_UNITS_PER_MM = 1e6
GERBER_OUTLINE_WIDTH = 0.1

# =========================================
# Command line and GUI
# =========================================

EXIT_OK = 0
EXIT_MODEL_ERROR = 1
EXIT_RUN_FAILED = 3
EXIT_STOPPED = -1
RECENT_PROJECTS_COUNT = 5
PROGRESS_POLL_MS = 1000
LOG_ACTIVE_SECONDS = 10
LOG_TAIL_BYTES = 4096
ERROR_COLOR = "#c62828"
COMMAND_COLOR = "#6b6b6b"
DONE_COLOR = "#2e7d32"
