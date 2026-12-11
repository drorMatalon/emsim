# Plots the post-processing results into Outputs/ as PNG files: S_ii (dB + Smith chart), S_ij (dB), far field cuts,
# near field vector maps.

# =========================================
# Imports
# =========================================

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.axes_grid1 import make_axes_locatable

from lib.proccessing.far_field import get_far_field_cut
from lib.proccessing.s_parameters import calculate_s_db
from lib.support.defines import AXES, FAR_FIELD_CUT_PHIS, GHZ, MATCH_LEVEL_DB, NEAR_FIELD_ARROWS_PER_SIDE

LABEL_BOX = {"boxstyle": "round", "facecolor": "white", "edgecolor": "black"}

# =========================================
# Classes and functions
# =========================================

def plot_reflection(s_matrix, params, port_name, paths):
    """Plot S_ii of one port twice: |S_ii| in dB over frequency, and on a Smith chart (shows which way to match).
    The minimum, the resonance notch, is marked on both, and the MATCH_LEVEL_DB match level too."""
    port_index = [port["name"] for port in params["ports"]].index(port_name)
    frequencies_ghz = np.array(params["frequencies"]) / GHZ
    reflection = s_matrix[port_index, port_index]
    reflection_db = calculate_s_db(s_matrix, params, port_name, port_name)
    resistance = params["ports"][port_index]["resistance"]
    figure, (db_axes, smith_axes) = plt.subplots(1, 2, figsize = (12, 5))
    draw_reflection_db(db_axes, frequencies_ghz, reflection_db, port_index)
    draw_reflection_smith(smith_axes, frequencies_ghz, reflection, reflection_db, resistance)
    figure.suptitle(f"Reflection at port {port_name}")
    return save_figure(figure, paths["outputs"] / f"s_params_{port_name}_{port_name}.png")

def draw_reflection_db(axes, frequencies_ghz, reflection_db, port_index):
    """Draw |S_ii| in dB over frequency with the notch marked and a dashed line at the MATCH_LEVEL_DB match level."""
    notch_index = np.argmin(reflection_db)
    axes.plot(frequencies_ghz, reflection_db, marker = ".")
    axes.plot(frequencies_ghz[notch_index], reflection_db[notch_index], "rv", markersize = 8)
    axes.annotate(f"{frequencies_ghz[notch_index]:.3g} GHz, {reflection_db[notch_index]:.1f} dB",
                  (frequencies_ghz[notch_index], reflection_db[notch_index]), textcoords = "offset points",
                  xytext = (10, -4), bbox = LABEL_BOX)
    axes.axhline(MATCH_LEVEL_DB, color = "black", linestyle = "--", linewidth = 0.8)
    axes.set_xlabel("Frequency [GHz]")
    axes.set_ylabel(f"|S{port_index + 1}{port_index + 1}| [dB]")
    axes.grid(True)

def draw_reflection_smith(axes, frequencies_ghz, reflection, reflection_db, resistance):
    """Draw S_ii on a Smith chart with the dashed match level circle (|S_ii| = MATCH_LEVEL_DB), the sweep start
    (circle) and stop (square), and the notch with its impedance, each label in a white box."""
    notch_index = np.argmin(reflection_db)
    draw_smith_grid(axes)
    match_radius = 10 ** (MATCH_LEVEL_DB / 20)
    circle_angles = np.linspace(0, 2 * np.pi, 200)
    axes.plot(match_radius * np.cos(circle_angles), match_radius * np.sin(circle_angles), color = "black",
              linestyle = "--", linewidth = 0.8)
    axes.plot(reflection.real, reflection.imag)
    mark_smith_point(axes, reflection[0], "o", f"start {frequencies_ghz[0]:g} GHz")
    mark_smith_point(axes, reflection[-1], "s", f"stop {frequencies_ghz[-1]:g} GHz")
    notch_impedance = resistance * (1 + reflection[notch_index]) / (1 - reflection[notch_index])
    axes.plot(reflection.real[notch_index], reflection.imag[notch_index], "rv", markersize = 8)
    axes.annotate(f"{frequencies_ghz[notch_index]:.3g} GHz\nZ = {notch_impedance.real:.1f} {notch_impedance.imag:+.1f}j Ohm",
                  (reflection.real[notch_index], reflection.imag[notch_index]), textcoords = "offset points",
                  xytext = (0, -14), ha = "center", va = "top", bbox = LABEL_BOX)

def mark_smith_point(axes, point, marker, label):
    """Mark one sweep point on the Smith chart with a big black marker and its label in a white box. The label is
    pushed outward, away from the chart center, where the notch label sits, so the two rarely cover each other."""
    axes.plot(point.real, point.imag, marker, color = "black", markersize = 8)
    direction = point / max(abs(point), 1e-6)
    horizontal_alignment = "left" if point.real >= 0 else "right"
    vertical_alignment = "bottom" if point.imag >= 0 else "top"
    axes.annotate(label, (point.real, point.imag), textcoords = "offset points",
                  xytext = (12 * direction.real, 12 * direction.imag), ha = horizontal_alignment,
                  va = vertical_alignment, bbox = LABEL_BOX)

def plot_transmission(s_matrix, params, port_i, port_j, paths):
    """Plot |S_ij| in dB over frequency, the wave reaching port_i when port_j is excited. Both the peak (insertion
    loss of a through path) and the dip (best isolation of a blocked path) are marked, so one plot fits both uses."""
    port_names = [port["name"] for port in params["ports"]]
    i = port_names.index(port_i)
    j = port_names.index(port_j)
    frequencies_ghz = np.array(params["frequencies"]) / GHZ
    transmission_db = calculate_s_db(s_matrix, params, port_i, port_j)
    peak_index = np.argmax(transmission_db)
    dip_index = np.argmin(transmission_db)
    figure, axes = plt.subplots(figsize = (7, 5))
    axes.plot(frequencies_ghz, transmission_db, marker = ".")
    axes.plot(frequencies_ghz[peak_index], transmission_db[peak_index], "r^")
    axes.annotate(f"{frequencies_ghz[peak_index]:.3g} GHz, {transmission_db[peak_index]:.2f} dB",
                  (frequencies_ghz[peak_index], transmission_db[peak_index]), textcoords = "offset points", xytext = (8, 4))
    axes.plot(frequencies_ghz[dip_index], transmission_db[dip_index], "rv")
    axes.annotate(f"{frequencies_ghz[dip_index]:.3g} GHz, {transmission_db[dip_index]:.2f} dB",
                  (frequencies_ghz[dip_index], transmission_db[dip_index]), textcoords = "offset points", xytext = (8, -4))
    axes.set_xlabel("Frequency [GHz]")
    axes.set_ylabel(f"|S{i + 1}{j + 1}| [dB]")
    axes.grid(True)
    figure.suptitle(f"Transmission from port {port_j} to port {port_i}")
    return save_figure(figure, paths["outputs"] / f"s_params_{port_i}_{port_j}.png")

def draw_smith_grid(axes):
    """Draw a Smith chart grid: lines of constant normalized resistance r and reactance x, each mapped to the
    reflection plane by gamma = (z - 1) / (z + 1). Upper half is inductive, lower half capacitive, center is matched."""
    sweep = np.tan(np.linspace(-np.pi / 2 + 1e-3, np.pi / 2 - 1e-3, 400))
    positive_sweep = sweep[sweep >= 0]
    for resistance in [0, 0.2, 0.5, 1, 2, 5]:
        gamma = (resistance + 1j * sweep - 1) / (resistance + 1j * sweep + 1)
        axes.plot(gamma.real, gamma.imag, color = "lightgray", linewidth = 0.8)
    for reactance in [-5, -2, -1, -0.5, -0.2, 0.2, 0.5, 1, 2, 5]:
        gamma = (positive_sweep + 1j * reactance - 1) / (positive_sweep + 1j * reactance + 1)
        axes.plot(gamma.real, gamma.imag, color = "lightgray", linewidth = 0.8)
    axes.plot([-1, 1], [0, 0], color = "lightgray", linewidth = 0.8)
    axes.set_aspect("equal")
    axes.set_xlim(-1.05, 1.05)
    axes.set_ylim(-1.05, 1.05)
    axes.axis("off")

def plot_far_field(far_field_result, far_field_monitor, paths):
    """Save the two polar cuts of the directivity as a PNG. The 3D pattern is left out: a still image of it shows
    one fixed view, so the GUI draws it live from the far field CSV instead."""
    peak = np.max(far_field_result["directivity_dbi"])
    figure, axes_pair = plt.subplots(1, 2, subplot_kw = {"projection": "polar"}, figsize = (12, 5))
    figure.subplots_adjust(wspace = 0.6)
    draw_far_field_cuts(axes_pair, far_field_result)
    figure.suptitle(f"{far_field_monitor['name']}: directivity [dBi] at {far_field_monitor['frequency'] / GHZ:g} GHz, "
                    f"max {peak:.1f} dBi", y = 1.04)
    return save_figure(figure, paths["outputs"] / f"{far_field_monitor['name']}.png")

def draw_far_field_cuts(axes_pair, far_field_result):
    """Draw the directivity in dBi as two polar cuts, phi = 0 (xz plane) and phi = 90 (yz plane), with theta = 0
    (the +z axis) on top; the radius spans 40 dB under the peak, lower values sit at the center."""
    peak = np.max(far_field_result["directivity_dbi"])
    for axes, cut_phi in zip(axes_pair, FAR_FIELD_CUT_PHIS):
        angles, cut = get_far_field_cut(far_field_result, cut_phi)
        axes.plot(np.deg2rad(angles), np.maximum(cut, peak - 40))
        axes.set_theta_zero_location("N")
        axes.set_theta_direction(-1)
        axes.set_rlim(peak - 40, peak + 1)
        axes.set_title(f"phi = {cut_phi} deg", pad = 15)
        mark_cut_axes(axes, cut_phi)

def mark_cut_axes(axes, cut_phi):
    """Add the model axes to the degree labels of a polar cut, so the user can match the cut to the design: +z on
    top (theta = 0), and the cut's horizontal axis, x for phi = 0 or y for phi = 90, on the right."""
    horizontal_axis = {0: "x", 90: "y"}[cut_phi]
    axis_marks = {0: "+z", 90: f"+{horizontal_axis}", 180: "-z", 270: f"-{horizontal_axis}"}
    angles = list(range(0, 360, 45))
    labels = []
    for angle in angles:
        if angle in axis_marks:
            labels.append(f"{angle}° ({axis_marks[angle]})")
        else:
            labels.append(f"{angle}°")
    _, label_texts = axes.set_thetagrids(angles, labels)
    for angle, label_text in zip(angles, label_texts):
        if angle == 90:
            label_text.set_horizontalalignment("left")
        if angle == 270:
            label_text.set_horizontalalignment("right")

def draw_far_field_3d(figure, axes, far_field_result):
    """Draw the directivity as a 3D surface: each direction (theta, phi) is pushed out from the origin by its dBi,
    from 0 at 40 dB under the peak to 1 at the peak, and colored by dBi. phi = 360 is added to close the seam.
    The surface is drawn from about 30 x 30 of the grid points (rcount / ccount), so it rotates smoothly in the GUI."""
    peak = np.max(far_field_result["directivity_dbi"])
    theta = np.deg2rad(far_field_result["theta"])
    phi = np.deg2rad(np.append(far_field_result["phi"], 360))
    directivity = np.maximum(far_field_result["directivity_dbi"], peak - 40)
    directivity = np.concatenate([directivity, directivity[:, :1]], axis = 1)
    theta_grid, phi_grid = np.meshgrid(theta, phi, indexing = "ij")
    radius = (directivity - (peak - 40)) / 40
    x = radius * np.sin(theta_grid) * np.cos(phi_grid)
    y = radius * np.sin(theta_grid) * np.sin(phi_grid)
    z = radius * np.cos(theta_grid)
    axes.plot_surface(x, y, z, facecolors = plt.cm.viridis(radius), edgecolor = "none", shade = False,
                      rcount = 30, ccount = 30)
    color_scale = plt.cm.ScalarMappable(cmap = "viridis", norm = plt.Normalize(peak - 40, peak))
    figure.colorbar(color_scale, ax = axes, shrink = 0.6, pad = 0.1, label = "[dBi]")
    axes.set_xlabel("x")
    axes.set_ylabel("y")
    axes.set_zlabel("z")
    axes.set_xlim(-1, 1)
    axes.set_ylim(-1, 1)
    axes.set_zlim(-1, 1)
    axes.set_xticklabels([])
    axes.set_yticklabels([])
    axes.set_zticklabels([])
    axes.set_box_aspect([1, 1, 1])
    axes.set_title("3D pattern", pad = 15)

def plot_near_field(near_field_result, near_field_monitor, paths):
    """Plot the E field lying in the plane (Ex and Ey for a z plane) as one vector map: its magnitude as a heatmap in
    dBV/m, 40 dB deep, and its direction as arrows of one length on a coarse grid. Arrows scaled by the field would
    vanish everywhere but near the peak, so the heatmap carries the strength and the arrows only the direction."""
    plane_axes = [axis for axis in AXES if len(near_field_result[axis]) > 1]
    first_coordinates = np.array(near_field_result[plane_axes[0]])
    second_coordinates = np.array(near_field_result[plane_axes[1]])
    first_field = np.squeeze(near_field_result["e_field"][AXES.index(plane_axes[0])])
    second_field = np.squeeze(near_field_result["e_field"][AXES.index(plane_axes[1])])
    magnitude_db = 10 * np.log10(np.abs(first_field) ** 2 + np.abs(second_field) ** 2)
    color_max = np.max(magnitude_db)
    figure, axes = plt.subplots(figsize = (7.5, 6))
    image = axes.pcolormesh(first_coordinates, second_coordinates, magnitude_db.T, shading = "auto",
                            vmin = color_max - 40, vmax = color_max)
    phase = draw_field_arrows(axes, first_coordinates, second_coordinates, first_field, second_field)
    axes.set_xlabel(f"{plane_axes[0]} [mm]")
    axes.set_ylabel(f"{plane_axes[1]} [mm]")
    axes.set_aspect("equal")
    axes.set_title(f"{near_field_monitor['name']}: {near_field_monitor['frequency'] / GHZ:g} GHz, E in the "
                   f"{''.join(plane_axes)} plane\narrows at phase {np.rad2deg(phase):.0f} deg")
    color_axes = make_axes_locatable(axes).append_axes("right", size = "4%", pad = 0.1)
    figure.colorbar(image, cax = color_axes, label = "|E| [dBV/m]")
    return save_figure(figure, paths["outputs"] / f"{near_field_monitor['name']}.png")

def draw_field_arrows(axes, first_coordinates, second_coordinates, first_field, second_field):
    """Draw the field direction as white arrows of one length, on about NEAR_FIELD_ARROWS_PER_SIDE points per side.
    The field is complex (a phasor), so the arrows show the real field Re(E e^(j phase)) at the phase where it is
    strongest over the plane; returns that phase in radians."""
    phase = find_strongest_phase(first_field, second_field)
    longest_side = max(first_coordinates[-1] - first_coordinates[0], second_coordinates[-1] - second_coordinates[0])
    arrow_spacing = longest_side / NEAR_FIELD_ARROWS_PER_SIDE
    first_indices = select_arrow_indices(first_coordinates, arrow_spacing)
    second_indices = select_arrow_indices(second_coordinates, arrow_spacing)
    first_real = np.real(first_field * np.exp(1j * phase))[np.ix_(first_indices, second_indices)]
    second_real = np.real(second_field * np.exp(1j * phase))[np.ix_(first_indices, second_indices)]
    length = np.sqrt(first_real ** 2 + second_real ** 2)
    length[length == 0] = 1
    first_grid, second_grid = np.meshgrid(first_coordinates[first_indices], second_coordinates[second_indices],
                                          indexing = "ij")
    axes.quiver(first_grid, second_grid, first_real / length, second_real / length, color = "white", pivot = "middle",
                angles = "xy", scale_units = "xy", scale = 1 / (0.7 * arrow_spacing), width = 0.004)
    return phase

def select_arrow_indices(coordinates, arrow_spacing):
    """Pick the grid indices of the arrows along one side, about arrow_spacing mm apart and spread evenly from the
    first point to the last, so the arrows cover the map edge to edge with the same spacing on both sides."""
    arrow_count = int(round((coordinates[-1] - coordinates[0]) / arrow_spacing)) + 1
    arrow_count = min(len(coordinates), arrow_count)
    return np.unique(np.round(np.linspace(0, len(coordinates) - 1, arrow_count)).astype(int))

def find_strongest_phase(first_field, second_field):
    """The phase at which the real field Re(E e^(j phase)) carries the most power over the plane, searched in 5 deg
    steps over 0-180 deg (phase + 180 deg is the same field reversed). It shows the field at its clearest moment."""
    best_phase = 0
    best_power = -1
    for phase in np.deg2rad(np.arange(0, 180, 5)):
        rotation = np.exp(1j * phase)
        power = np.sum(np.real(first_field * rotation) ** 2 + np.real(second_field * rotation) ** 2)
        if power > best_power:
            best_phase = phase
            best_power = power
    return best_phase

def save_figure(figure, file_path):
    """Save a figure as PNG and close it, so many monitors do not keep figures open; returns the file path."""
    figure.savefig(file_path, dpi = 150, bbox_inches = "tight")
    plt.close(figure)
    return file_path
