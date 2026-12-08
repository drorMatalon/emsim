# Calculates the S matrix over the sweep from the port voltages and currents openEMS recorded in each Sim/<port> run.

# =========================================
# Imports
# =========================================

import numpy as np

# =========================================
# Classes and functions
# =========================================

def s_parameters(ports, params, paths):
    """Build the S matrix (row = receiving port, column = excited port, last axis = frequency).
    The run with port j excited gives column j: S_ij = b_i / a_j, the wave leaving port i over the wave entering port j.
    A port with <excite> no has no run, so its column stays NaN."""
    frequencies = np.array(params["frequencies"])
    port_count = len(ports)
    s_matrix = np.full((port_count, port_count, len(frequencies)), np.nan, dtype = complex)
    for column, excited_port in enumerate(params["ports"]):
        if not excited_port["excite"]:
            continue
        sim_path = paths["sim"] / excited_port["name"]
        calculate_port_waves(ports, sim_path, frequencies)
        incident_wave = ports[column].uf_inc
        for row, port in enumerate(ports):
            s_matrix[row, column] = port.uf_ref / incident_wave
    return s_matrix

def calculate_port_waves(ports, sim_path, frequencies):
    """Read every port's recorded voltage and current from one run and split them into incident and reflected waves.
    CalcPort does a DFT of the time signals at the sweep frequencies and fills port.uf_inc / port.uf_ref."""
    for port in ports:
        port.CalcPort(str(sim_path), frequencies)

def calculate_s_db(s_matrix, params, port_i, port_j):
    """|S_ij| in dB over the sweep: the wave leaving port_i when port_j is excited. With port_i = port_j it is the
    reflection S_ii, whose minimum is the resonance notch."""
    port_names = [port["name"] for port in params["ports"]]
    i = port_names.index(port_i)
    j = port_names.index(port_j)
    return 20 * np.log10(np.abs(s_matrix[i, j]))
