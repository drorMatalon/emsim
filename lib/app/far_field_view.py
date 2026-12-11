# The Results tab's live far field view: the two polar cuts and a 3D pattern the mouse can rotate, drawn from the
# far field CSV of the last run with the same functions that write the PNG.

# =========================================
# Imports
# =========================================

import csv

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from lib.proccessing.plots import draw_far_field_3d, draw_far_field_cuts

# =========================================
# Classes and functions
# =========================================

def create_far_field_canvas(csv_path, far_field_monitor):
    """Draw one far field monitor into a Qt canvas: the polar cuts on top and a bigger 3D pattern under them.
    far_field_monitor is its summary.json entry (name, port, frequency_ghz)."""
    far_field_result = read_far_field_csv(csv_path)
    peak = np.max(far_field_result["directivity_dbi"])
    figure = Figure()
    grid = figure.add_gridspec(2, 2, height_ratios = [1, 2], wspace = 0.7, hspace = 0.2, left = 0.02, right = 0.98,
                               top = 0.88, bottom = 0.02)
    cut_axes = [figure.add_subplot(grid[0, 0], projection = "polar"), figure.add_subplot(grid[0, 1], projection = "polar")]
    draw_far_field_cuts(cut_axes, far_field_result)
    draw_far_field_3d(figure, figure.add_subplot(grid[1, :], projection = "3d"), far_field_result)
    figure.suptitle(f"{far_field_monitor['name']}: directivity [dBi] at {far_field_monitor['frequency_ghz']:g} GHz, "
                    f"max {peak:.1f} dBi", y = 0.99)
    return FigureCanvasQTAgg(figure)

def read_far_field_csv(csv_path):
    """Read a far field CSV back into the theta / phi grid of directivity. The rows run theta by theta, and phi
    inside each theta, the order write_far_field_csv uses, so the column of values reshapes straight into the grid."""
    theta = []
    phi = []
    directivity = []
    with open(csv_path, newline = "") as file:
        for row in csv.DictReader(file):
            row_theta = float(row["theta_deg"])
            row_phi = float(row["phi_deg"])
            if row_theta not in theta:
                theta.append(row_theta)
            if row_phi not in phi:
                phi.append(row_phi)
            directivity.append(float(row["directivity_dbi"]))
    return {
        "theta": theta,
        "phi": phi,
        "directivity_dbi": np.array(directivity).reshape(len(theta), len(phi)),
    }
