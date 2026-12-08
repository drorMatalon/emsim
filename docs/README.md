# emsim - REV_5

Antenna simulation environment based on openEMS.
You describe the antenna in `model.xml`; emsim builds it, simulates it, and saves the
S-parameters, far field and near field into the project folder.

## 1. Install

Follow [INSTALL.md](INSTALL.md): Python, openEMS, the Python packages, and a check run.

## 2. Use

Make a project folder holding a `model.xml` (start from [config_example/model.xml](config_example/model.xml))

Then run from the emsim folder:
```powershell
python emsim.py --root C:\path\to\project --view     # build the model and open viewer
python emsim.py --root C:\path\to\project            # Run whats needed
python emsim.py --root C:\path\to\project --force    # clear History, Sim, Outputs (model.xml kept), run everything
```

emsim remembers the last successful run abd performs only the requiered (Full sim, pre-proccessing, none) 

The project folder after a run:
```
project/
├── model.xml        your model
├── Outputs/         results: <project>.sNp, plots (.png), monitor data (.csv)
├── Sim/             raw openEMS data, one folder per port
└── History/         model_history.json (what ran last) and openems_<port>.log
```

## 3. model.xml rules

**Units:** length in mm, frequency in GHz, resistance in Ohm.
**Numbers** may be expressions: `1.6 + 20`, `-29.4/2 + 8.0`, `3.11/2` (only `+ - * / **` and `{parameters}`).
**Ranges** are `[low, high]`; a single value `v` means `[v, v]` (a flat side).
Unknown tags are errors, so a typo like `<mash>` is caught.

**Parameters** name a number once, so one edit moves every box that uses it:
```xml
<parameter>
    <symbol> L </symbol>
    <value> 27.9 </value>
</parameter>
<parameter>
    <symbol> inset </symbol>
    <value> {L} / 3 </value>
</parameter>

<y> [-{L}/2 + {inset}, {L}/2] </y>
```

| Tag | Holds | Rules |
|---|---|---|
| `<parameter>` (optional, any number) | `symbol`, `value` | symbol: letters, numbers and `_`, starts with a letter or `_`, defined once; used as `{symbol}` anywhere in the model; value: a number or expression, may use parameters defined above it; an undefined `{name}` is an error |
| `<box>` (1 or more) | `name`, `material`, `x`, `y`, `z` | material from `materials\materials.xml`; a dielectric needs size on all axes; `copper` must be flat; boxes may not overlap, except boxes of the same material, or a conductor in / on a dielectric (the conductor wins) |
| `<polygon>` (any number) | `name`, `material`, `axis`, `points`, and the `axis` range | `points` are the corners in the plane normal to `axis` (`[x, y]` for `z`, `[x, z]` for `y`, `[y, z]` for `x`); at least 3 corners, and the last repeats the first; the `axis` range is a single value for a flat sheet; same material and overlap rules as a box; every corner adds a mesh line, so keep corners few |
| `<port>` (1 or more) | `name`, `resistance`, `direction`, `excite` (yes), `x`, `y`, `z` | lumped port; `direction` is `x` / `y` / `z` and needs length along it; all ports share one resistance; each port with `excite` yes gets its own run (a column of S), a port with `no` is only terminated and records, its S column is NaN and no monitor may excite it (use it when symmetry gives that column from another run) |
| `<impedance>` (any number) | `name`, `resistance`, `reactance` (0), `frequency` (sweep center), `from`, `to`, `width` | lumped R + jX [Ohm] between two points `[x, y, z]` that differ on exactly one axis (the current direction); X > 0 becomes a series L, X < 0 a series C, both exact at `frequency` [GHz]; along x / y it is a flat sheet `width` wide, along z (e.g. down to ground) a `width` x `width` column; not exported to the gerbers |
| `<frequency>` | `start`, `stop`, `points` | sweep start to stop, both included |
| `<mesh>` (optional) | `cells_per_wavelength` (20), `air_margin` (0.25) | at least 10 cells per wavelength; air margin in wavelengths at `start` |
| `<monitors>` (optional) | the monitors below | |

A polygon, here a copper triangle on top of a 1.6 mm board:
```xml
<polygon>
    <name> flare </name>
    <material> copper </material>
    <axis> z </axis>
    <points> [[0, 0], [10, 0], [0, 20], [0, 0]] </points>
    <z> 1.6 </z>
</polygon>
```

An impedance, here a 100 Ohm resistor with 0.45 nH of lead inductance (j14 Ohm at 5 GHz) across a 1 mm gap
on top of a 1.6 mm board, current along y:
```xml
<impedance>
    <name> r_iso </name>
    <resistance> 100 </resistance>
    <reactance> 14 </reactance>
    <frequency> 5.0 </frequency>
    <from> [6.0, -0.5, 1.6] </from>
    <to> [6.0, 0.5, 1.6] </to>
    <width> 0.8 </width>
</impedance>
```

| Monitor | Holds | Gives |
|---|---|---|
| `<s_params>` | `port`, `port` | exactly 2 ports in S_ij order (first = i receiving, second = j excited): \|S_ij\| over frequency; the same port twice gives S_ii in dB + Smith chart. The S matrix of all ports is always saved |
| `<far_field>` | `name`, `port`, `frequency`, `resolution` [deg] | directivity polar cuts + CSV of E_theta, E_phi |
| `<near_field>` | `name`, `port`, `frequency`, `x`, `y`, `z`, `resolution` [mm] | \|E\| heatmaps + CSV of Ex, Ey, Ez |

Monitor rules: the port must exist, the frequency must be a sweep point, a near field is a plane
(exactly one constant axis) inside the air region, and the grid sizes are limited.
Fields are normalized to 1 W incident power at the excited port.

**Materials** (`materials\materials.xml`, shared by all projects): `PEC` (perfect conductor),
`copper` (lossy sheet, flat boxes only), `air`, `FR4` (er 4.4), `RO4350B` (er 3.66).
Add your own there; dielectrics are lossless for now.
