# Builds the FDTD mesh inside the CSX grid: lines on every edge and polygon corner, finer lines around metal edges,
# a few forced lines in thin dielectrics, then smoothing.

# =========================================
# Imports
# =========================================

import math

from lib.common_functions import calculate_air_region
from lib.support.defines import AXES, FINER_MESH_FACTOR, LIGHT_SPEED, MESH_GRADING_RATIO, MESH_SNAP_TOLERANCE
from lib.support.defines import MIN_CELLS_PER_DIELECTRIC, MM, PML_CELLS

# =========================================
# Classes and functions
# =========================================

def mesh_builder(csx, params):
    """Fill the CSX grid with mesh lines in mm: lines on every edge, then smoothed so no cell exceeds the default size."""
    default_cell_size = calculate_default_cell_size(params)
    air_region = calculate_air_region(params["shapes"], params["mesh"]["air_margin"], params["frequencies"][0])
    grid = csx.GetGrid()
    grid.SetDeltaUnit(MM)
    for axis in AXES:
        lines = get_edge_lines(params, axis)
        lines += create_metal_edge_lines(params, axis, default_cell_size, lines)
        lines += create_dielectric_lines(params, axis, default_cell_size)
        lines += create_boundary_lines(air_region, axis, default_cell_size)
        lines = sorted(set(lines))
        grid.AddLine(axis, lines)
        grid.SmoothMeshLines(axis, default_cell_size, MESH_GRADING_RATIO)
        snap_to_required_lines(grid, axis, lines)
    return csx

def calculate_default_cell_size(params):
    """The cell size in mm away from any edge: the shortest wavelength (highest frequency, densest material) over
    cells_per_wavelength. Near edges and in thin dielectrics the cells get smaller; no cell is ever bigger."""
    highest_refractive_index = 1.0
    for material in params["materials"].values():
        if material["type"] == "dielectric":
            refractive_index = math.sqrt(material["epsilon_r"] * material["mu_r"])
            highest_refractive_index = max(highest_refractive_index, refractive_index)
    shortest_wavelength = LIGHT_SPEED / params["frequencies"][-1] / highest_refractive_index / MM
    return shortest_wavelength / params["mesh"]["cells_per_wavelength"]

def get_edge_lines(params, axis):
    """Put a mesh line on both edges of every shape, port, impedance and near field plane, and on every polygon corner,
    so FDTD sees each object's exact size. openEMS records a near field on the nearest mesh lines, so without them the
    plane would move (21.6 mm became 22.0)."""
    lines = []
    for item in params["shapes"] + params["ports"] + params["impedances"]:
        lines += item[axis]
    for shape in params["shapes"]:
        if shape["shape"] == "polygon" and shape["axis"] != axis:
            plane_axes = [other for other in AXES if other != shape["axis"]]
            corner_index = plane_axes.index(axis)
            lines += [point[corner_index] for point in shape["points"]]
    for near_field in params["monitors"]["near_field"]:
        lines += [near_field[axis][0], near_field[axis][-1]]
    return lines

def create_metal_edge_lines(params, axis, default_cell_size, edge_lines):
    """A line one fine cell away on both sides of every metal edge, where the field peaks. A line too close to
    another line is skipped, since the smallest cell sets the time step of the whole run."""
    fine_cell_size = default_cell_size / FINER_MESH_FACTOR
    lines = []
    for edge in find_metal_edges(params, axis):
        for line in [edge - fine_cell_size, edge + fine_cell_size]:
            if is_far_from_other_lines(line, edge, edge_lines + lines, fine_cell_size):
                lines.append(line)
    return lines

def is_far_from_other_lines(line, own_edge, existing_lines, min_distance):
    """True when the line is at least min_distance from every existing line except its own edge."""
    for existing_line in existing_lines:
        if existing_line == own_edge:
            continue
        if abs(line - existing_line) < min_distance:
            return False
    return True

def find_metal_edges(params, axis):
    """The edges of every metal and PEC shape along axis: both ends of a box, every corner of a polygon on its plane
    axes. A flat sheet has no edge along its own thin axis, so it adds none there."""
    edges = []
    for shape in params["shapes"]:
        if params["materials"][shape["material"]]["type"] not in ["metal", "pec"]:
            continue
        low, high = shape[axis]
        if low == high:
            continue
        if shape["shape"] == "polygon" and shape["axis"] != axis:
            plane_axes = [other for other in AXES if other != shape["axis"]]
            corner_index = plane_axes.index(axis)
            edges += [point[corner_index] for point in shape["points"]]
        else:
            edges += [low, high]
    return edges

def create_dielectric_lines(params, axis, default_cell_size):
    """Force at least MIN_CELLS_PER_DIELECTRIC cells across a thin dielectric (like a substrate thickness),
    since smoothing alone would put just one cell there and miss the field inside it."""
    lines = []
    for shape in params["shapes"]:
        if params["materials"][shape["material"]]["type"] != "dielectric":
            continue
        low, high = shape[axis]
        if high - low < MIN_CELLS_PER_DIELECTRIC * default_cell_size:
            cell_size = (high - low) / MIN_CELLS_PER_DIELECTRIC
            for index in range(MIN_CELLS_PER_DIELECTRIC + 1):
                lines.append(low + index * cell_size)
    return lines

def create_boundary_lines(air_region, axis, default_cell_size):
    """Place the outer mesh lines PML_CELLS cells beyond the air region, since openEMS builds the PML in the outermost cells."""
    low, high = air_region[axis]
    pml_size = PML_CELLS * default_cell_size
    return [low - pml_size, high + pml_size]

def snap_to_required_lines(grid, axis, required_lines):
    """SmoothMeshLines rebuilds all lines with float errors (1.6 comes back as 1.6000000000000085), and openEMS drops
    a zero thickness sheet that is off its line by even that much; so every line near a required one is put back on it."""
    snapped_lines = []
    for line in grid.GetLines(axis):
        for required_line in required_lines:
            if abs(line - required_line) < MESH_SNAP_TOLERANCE:
                line = required_line
                break
        snapped_lines.append(line)
    grid.SetLines(axis, snapped_lines)
