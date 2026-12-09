# How the solver works - a light tour

EMSIM realys on **openEMS** as a maxwells equation solver using a time domain solver approach (FDTD - Finite Difference Time Domain).

## 1. FDTD overview

The space is filled with a 3-D grid of small cells and excited with a gaussian voltage pulse at each port.
It evolving the fields in each time step following maxwells equations and measures these fields in different points alongside recording the voltage and current at the ports.
The time recieved signals are used for S parameters analysis using Fourier transform.
**One run gives the whole band.**

## 2. Maxwell, the only physics

Only the two curl equations are needed:

```
dH/dt = -(1/mu)  * curl E             
dE/dt =  (1/eps) * curl H  - (sigma/eps) * E
```

The curls are calvulated approximatly with discreate derievetives.

```
dE/dt[x] = (E[x+dt] - E[x]) / dt
```


## 3. The Yee cell

openEMS uses the Yee grid where the E components sit on the cell edges and the H components on the face centers.
Each E is surrounded by the H values it needs for its curl, and the other way round.


## 4. The mesh

- **~20 cells per wavelength** (at least 8) at the top frequency inside the densest dielectric.
- **A line on every edge**, so the geometry is exact, plus at least 4 cells across a substrate.
- **Finer at metal edges** (default / 3), where the current crowds and the field peaks.
- **Smooth growth**: each cell at most 1.4x its neighbour.

The smallest cell sets the time step of the whole run, so fine detail costs time.

## 5. Boundaries and materials

- **PML** (Perfectly Matched Layer): an artificial lossy layer at the grid's edge, matched to the air so the
  outgoing wave enters it without reflecting and fades away inside it.
- **Air + PML:** 0.25 wavelength of air around the antenna, then 8 absorbing cells, so it looks like open space.
- **pec:** E along it forced to 0. **metal:** a thin lossy sheet (35 um). **dielectric:** eps_r, mu_r, lossless.

## 6. Run and results

- One Gaussian pulse at the excited port, the other ports are 50 Ohm loads. The run stops at -30 dB energy.
- **S-parameters:** port V and I -> DFT -> S_ij = b_i / a_j.
- **Far field:** fields on a box around the antenna -> NF2FF transform.
- **Near field:** E on the monitor plane, interpolated onto the monitor grid.
- All fields are normalized to 1 W into the excited port.
