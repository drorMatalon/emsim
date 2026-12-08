# Turns the raw openEMS results into the S matrix and the monitor results, saved and plotted into Outputs/.

# =========================================
# Imports
# =========================================

import numpy as np

from lib.proccessing.far_field import far_field
from lib.proccessing.metrics import calculate_beamwidth, calculate_reflection_band, find_far_field_peak
from lib.proccessing.near_field import near_field
from lib.proccessing.outputs_writer import write_far_field_csv, write_near_field_csv, write_summary_json, write_touchstone
from lib.proccessing.plots import plot_far_field, plot_near_field, plot_reflection, plot_transmission
from lib.proccessing.s_parameters import calculate_s_db, s_parameters
from lib.sim.sim_engine import create_simulation
from lib.support.defines import BEAMWIDTH_LEVEL_DB, FAR_FIELD_CUT_PHIS, GHZ, INCIDENT_POWER, MHZ
from lib.support.defines import REFLECTION_BANDWIDTH_LEVEL_DB

# =========================================
# Classes and functions
# =========================================

def post_processor(params, paths):
    """Save the S matrix of all ports (always), then calculate, save and plot every monitor, printing one summary
    line each; the same summary numbers are saved as summary.json. Returns the saved file paths. The setup is rebuilt
    without running, since openEMS reads the result files through its port and nf2ff objects."""
    setup = create_simulation(params, params["ports"][0]["name"])
    saved_files, s_matrix = run_s_param_matrix(setup, params, paths)
    summary = {"s_params": [], "far_field": [], "near_field": []}
    for s_params_monitor in params["monitors"]["s_params"]:
        monitor_files, monitor_summary = run_s_param_monitor(setup, params, s_params_monitor, paths, s_matrix)
        saved_files += monitor_files
        summary["s_params"].append(monitor_summary)
    for far_field_monitor in params["monitors"]["far_field"]:
        monitor_files, monitor_summary = run_far_field_monitor(setup, params, far_field_monitor, paths)
        saved_files += monitor_files
        summary["far_field"].append(monitor_summary)
    for plane_index, near_field_monitor in enumerate(params["monitors"]["near_field"]):
        monitor_files, monitor_summary = run_near_field_monitor(setup, params, near_field_monitor, plane_index, paths)
        saved_files += monitor_files
        summary["near_field"].append(monitor_summary)
    saved_files.append(write_summary_json(summary, paths))
    return saved_files

def run_s_param_matrix(setup, params, paths):
    """Calculate the S matrix of all ports and save it as Touchstone; returns the saved file and the matrix."""
    s_matrix = s_parameters(setup["ports"], params, paths)
    saved_files = [write_touchstone(s_matrix, params, paths)]
    print(f"{'S matrix':<9}: {saved_files[0].name}", flush = True)
    return saved_files, s_matrix

def run_s_param_monitor(setup, params, s_params_monitor, paths, s_matrix):
    """Plot one S_ij monitor and print its summary: the same port twice is a reflection (resonance and bandwidth),
    two ports are a transmission (peak and dip). Returns the saved files and the summary numbers, like the other monitors."""
    port_i = s_params_monitor["port_i"]
    port_j = s_params_monitor["port_j"]
    if port_i == port_j:
        return run_reflection_monitor(s_matrix, params, port_i, paths)
    return run_transmission_monitor(s_matrix, params, port_i, port_j, paths)

def run_reflection_monitor(s_matrix, params, port_name, paths):
    """Print the resonance and bandwidth of one port's S_ii and plot it in dB and on a Smith chart.
    A band edge outside the sweep is None in the summary."""
    reflection_db = calculate_s_db(s_matrix, params, port_name, port_name)
    band = calculate_reflection_band(reflection_db, params["frequencies"])
    print_reflection_summary(band, params, port_name)
    saved_files = [plot_reflection(s_matrix, params, port_name, paths)]
    reflection_summary = {
        "name": get_s_name(params, port_name, port_name),
        "port": port_name,
        "resonance_ghz": band["frequency"] / GHZ,
        "resonance_db": band["reflection_db"],
        "band_low_ghz": None if band["low"] is None else band["low"] / GHZ,
        "band_high_ghz": None if band["high"] is None else band["high"] / GHZ,
    }
    return saved_files, reflection_summary

def run_transmission_monitor(s_matrix, params, port_i, port_j, paths):
    """Print where |S_ij| peaks and dips over the sweep (insertion loss of a through path, isolation of a blocked
    one) and plot it in dB."""
    frequencies = params["frequencies"]
    transmission_db = calculate_s_db(s_matrix, params, port_i, port_j)
    peak_index = int(np.argmax(transmission_db))
    dip_index = int(np.argmin(transmission_db))
    s_name = get_s_name(params, port_i, port_j)
    print(f"{port_j + '->' + port_i:<9}: {s_name} peak {transmission_db[peak_index]:.2f} dB at "
          f"{frequencies[peak_index] / GHZ:.3f} GHz, dip {transmission_db[dip_index]:.2f} dB at "
          f"{frequencies[dip_index] / GHZ:.3f} GHz", flush = True)
    saved_files = [plot_transmission(s_matrix, params, port_i, port_j, paths)]
    transmission_summary = {
        "name": s_name,
        "port_i": port_i,
        "port_j": port_j,
        "peak_db": transmission_db[peak_index],
        "peak_ghz": frequencies[peak_index] / GHZ,
        "dip_db": transmission_db[dip_index],
        "dip_ghz": frequencies[dip_index] / GHZ,
    }
    return saved_files, transmission_summary

def get_s_name(params, port_i, port_j):
    """Name S_ij by the ports' 1-based positions in the model, like the Touchstone file orders them (S21, S11...)."""
    port_names = [port["name"] for port in params["ports"]]
    return f"S{port_names.index(port_i) + 1}{port_names.index(port_j) + 1}"

def print_reflection_summary(band, params, port_name):
    """Print the resonance of one port, then its band under REFLECTION_BANDWIDTH_LEVEL_DB, or why there is none."""
    s_name = get_s_name(params, port_name, port_name)
    print(f"{port_name:<9}: {s_name} resonance {band['frequency'] / GHZ:.3f} GHz, {band['reflection_db']:.1f} dB")
    level_text = f"{REFLECTION_BANDWIDTH_LEVEL_DB:g} dB band"
    if band["reflection_db"] >= REFLECTION_BANDWIDTH_LEVEL_DB:
        band_text = f"none, {s_name} never gets under {REFLECTION_BANDWIDTH_LEVEL_DB:g} dB"
    elif band["low"] is None or band["high"] is None:
        band_text = "reaches the sweep edge, widen the sweep to measure it"
    else:
        band_text = (f"{band['low'] / GHZ:.3f}-{band['high'] / GHZ:.3f} GHz "
                     f"({(band['high'] - band['low']) / MHZ:.0f} MHz)")
    print(f"{'':<11}{level_text}: {band_text}", flush = True)

def run_far_field_monitor(setup, params, far_field_monitor, paths):
    """Calculate one far field monitor normalized to INCIDENT_POWER, save it as CSV and polar cuts, print its peak.
    The NF2FF transform can take a minute on a large model, so a line is printed first to show it is working."""
    print(f"{far_field_monitor['name']:<9}: calculating far field at {far_field_monitor['frequency'] / GHZ:g} GHz ...",
          flush = True)
    field_scale = calculate_field_scale(setup["ports"], params, far_field_monitor, paths)
    far_field_result = far_field(setup["nf2ff"], params, far_field_monitor, field_scale, paths)
    saved_files = [
        write_far_field_csv(far_field_result, far_field_monitor, paths),
        plot_far_field(far_field_result, far_field_monitor, paths),
    ]
    far_field_summary = calculate_far_field_summary(far_field_result, far_field_monitor)
    print_far_field_summary(far_field_summary)
    return saved_files, far_field_summary

def calculate_far_field_summary(far_field_result, far_field_monitor):
    """The far field numbers worth a glance: the max directivity, its direction, and the beamwidth of the same cuts
    the plot shows (None when a cut never drops BEAMWIDTH_LEVEL_DB under its peak, e.g. a nearly omni cut)."""
    peak = find_far_field_peak(far_field_result)
    beamwidths = {}
    for cut_phi in FAR_FIELD_CUT_PHIS:
        beamwidths[f"phi_{cut_phi}"] = calculate_beamwidth(far_field_result, cut_phi)
    far_field_summary = {
        "name": far_field_monitor["name"],
        "port": far_field_monitor["port"],
        "frequency_ghz": far_field_monitor["frequency"] / GHZ,
        "directivity_dbi": peak["directivity_dbi"],
        "theta_deg": peak["theta"],
        "phi_deg": peak["phi"],
        "beamwidth_deg": beamwidths,
    }
    return far_field_summary

def print_far_field_summary(far_field_summary):
    """Print the max directivity and its direction, then the beamwidth of the same cuts the plot shows."""
    print(f"{far_field_summary['name']:<9}: max directivity {far_field_summary['directivity_dbi']:.1f} dBi "
          f"at theta {far_field_summary['theta_deg']:g} deg, phi {far_field_summary['phi_deg']:g} deg")
    beamwidth_texts = []
    for cut_phi in FAR_FIELD_CUT_PHIS:
        beamwidth = far_field_summary["beamwidth_deg"][f"phi_{cut_phi}"]
        if beamwidth is None:
            beamwidth_texts.append(f"none (phi = {cut_phi})")
        else:
            beamwidth_texts.append(f"{beamwidth:.0f} deg (phi = {cut_phi})")
    print(f"{'':<11}{BEAMWIDTH_LEVEL_DB:g} dB beamwidth: {', '.join(beamwidth_texts)}", flush = True)

def run_near_field_monitor(setup, params, near_field_monitor, plane_index, paths):
    """Calculate one near field monitor normalized to INCIDENT_POWER, save it as CSV and heatmaps, print its max |E|."""
    field_scale = calculate_field_scale(setup["ports"], params, near_field_monitor, paths)
    near_field_result = near_field(near_field_monitor, plane_index, field_scale, paths)
    saved_files = [
        write_near_field_csv(near_field_result, near_field_monitor, paths),
        plot_near_field(near_field_result, near_field_monitor, paths),
    ]
    e_abs = np.sqrt(np.sum(np.abs(near_field_result["e_field"]) ** 2, axis = 0))
    max_e_dbv_m = 20 * np.log10(np.max(e_abs))
    print(f"{near_field_monitor['name']:<9}: max |E| {max_e_dbv_m:.1f} dBV/m", flush = True)
    near_field_summary = {
        "name": near_field_monitor["name"],
        "port": near_field_monitor["port"],
        "frequency_ghz": near_field_monitor["frequency"] / GHZ,
        "max_e_dbv_m": max_e_dbv_m,
    }
    return saved_files, near_field_summary

def calculate_field_scale(ports, params, monitor, paths):
    """The factor that normalizes a monitor's fields to INCIDENT_POWER entering its excited port at its frequency.
    openEMS fields follow the raw Gaussian pulse; fields grow with the square root of power, so scale = sqrt(P_wanted / P_inc)."""
    port_index = [port["name"] for port in params["ports"]].index(monitor["port"])
    port = ports[port_index]
    port.CalcPort(str(paths["sim"] / monitor["port"]), [monitor["frequency"]])
    return np.sqrt(INCIDENT_POWER / port.P_inc[0])
