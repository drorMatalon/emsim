# emsim - REV_10
Developed by Dror Matalon

Antenna simulation environment based on openEMS.
You describe the antenna in `model.xml`; emsim builds it, simulates it, and saves the
S-parameters, far field and near field into the project folder.

## 1. Install

Follow [INSTALL.md](INSTALL.md): Python, openEMS, the Python packages, and a check run.

## 2. Use

Make a project folder holding a `model.xml` (start from one of [config_example/](config_example/)).

**GUI interface**:
```powershell
python emsim.py                                # open the GUI, then Load a project
python emsim.py --root C:\path\to\project      # open the GUI with the project loaded
```
- **Path line** (top): type or paste the project folder and press Load (empty path: pick a folder).
  The last 10 projects are in the drop-down, kept in the registry under `HKCU\Software\emsim\emsim`.
- **Left**: the project info (model size, what the next run will do), then the buttons:

| Button | Does |
|---|---|
| Edit model | opens model.xml in VS Code, Notepad++ or Notepad (the first one found); works even when the model has errors |
| View geometry | `--view`: opens the model in AppCSXCAD |
| Run sim | `--run`; when the results are up to date it asks, and Yes runs `--force` |
| Extract gerbers | `--extract`; refused, with the reason in the console, when model.xml has no valid `<gerber>` |
| View results | summary + plots in the Results tab; refused, with the reason in the console, before any run |
| Clear | empties History, Sim and Outputs (model.xml kept) without running; asks first |
| Stop | kills the running action; the next run redoes what was cut short |

- **Right**: the Console (the run output, as in the terminal; errors in red) and Results (summary.json + the
  PNG plots).
- **Bottom**: while an action runs, the elapsed time, plus the openEMS step and energy during a simulation;
  the logo in the corner.

model.xml is edited outside the GUI (Edit model). Saving it refreshes the project card at once, model errors
included, and it is read again before every action, so the latest edit is what runs.
Every button runs the same headless command below as a child process, so the GUI and the terminal give the
same results.

**CLI interface**:
```powershell
python emsim.py --root C:\path\to\project --view      # build the model and open AppCSXCAD
python emsim.py --root C:\path\to\project --run       # run what's needed
python emsim.py --root C:\path\to\project --force     # clear History, Sim, Outputs (model.xml kept), run everything
python emsim.py --root C:\path\to\project --extract   # gerber layers + production README into Outputs\gerber
```
Exit codes: 0 ok, 1 project or model error, 2 wrong arguments, 3 run failed.

emsim remembers the last successful run and does only what is needed: the full simulation, only the
post-processing (e.g. only a monitor changed), or nothing.

The project folder after a run:
```
project/
├── model.xml        your model
├── Outputs/         results: <project>.sNp, plots (.png), monitor data (.csv), summary.json, gerber/
├── Sim/             raw openEMS data, one folder per excited port
└── History/         model_history.json (what ran last) and openems_<port>.log
```
`summary.json` lists the monitors that were saved: name, port(s) and frequency.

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
| `<mesh>` (optional) | `cells_per_wavelength` (20), `air_margin` (0.25) | at least 8 cells per wavelength (at the highest frequency, in the densest dielectric); air margin in wavelengths at `start` |
| `<monitors>` (optional) | the monitors below | |
| `<gerber>` (optional) | `layer` (1 or more), `outlines`, `notes` | read only by `--extract` / Extract gerbers, see below |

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

**Gerber export** (`<gerber>`): one Gerber X2 file per copper layer, the board outline, and a production
README, written into `Outputs\gerber\` as `<project>-<layer>.gbr`, `<project>-outline.gbr` and `README.md`.

| Tag | Holds | Rules |
|---|---|---|
| `<layer>` (1 or more) | `name`, `z`, `material` | `z` is a single value (the layer plane), one layer per z; the material is a metal or PEC, and at least one flat shape of it lies at that z; a metal shape in no layer gives a warning |
| `<outlines>` (exactly 1) | `x`, `y` | the board rectangle, `[low, high]` on each axis |
| `<notes>` (exactly 1) | `substrate`, `substrate_thickness`, `metal`, `metal_thickness`, `description` | written into the production README; the substrate is a dielectric and the metal a metal or PEC from materials.xml; thicknesses in mm, > 0 |

```xml
<gerber>
    <layer>
        <name> top </name>
        <z> 1.6 </z>
        <material> copper </material>
    </layer>
    <outlines>
        <x> [-40, 40] </x>
        <y> [0, 175] </y>
    </outlines>
    <notes>
        <substrate> FR4 </substrate>
        <substrate_thickness> 1.6 </substrate_thickness>
        <metal> copper </metal>
        <metal_thickness> 0.035 </metal_thickness>
        <description> Antipodal Vivaldi, 3-6 GHz. </description>
    </notes>
</gerber>
```

**Materials** (`materials\materials.xml`, shared by all projects): `PEC` (perfect conductor),
`copper` (lossy sheet, flat boxes only), `air`, `FR4` (er 4.4), `RO4350B` (er 3.66).
Add your own there; dielectrics are lossless for now. For a resistor, use an `<impedance>`.

## 4. Code map

```
emsim.py                     entry: no action -> GUI, an action -> headless run
lib/app/                     GUI: main_window (layout, buttons), process_runner (runs emsim.py as a child),
                             project_loader (load + status, no Qt), results_view (summary + PNG plots)
lib/support/                 config_parser + config_validator (model.xml), project_handler (folders, History), defines
lib/sim/                     geometry_builder, mesh_builder, sim_engine (openEMS setup and run)
lib/proccessing/             post_processor, s_parameters, far_field, near_field, metrics, plots, outputs_writer
lib/extract/                 gerber_generator
```

Headless `--run` / `--force`:
```
parse_arguments          one action, needs --root
project_handler          check root, create History / Sim / Outputs
config_parser            model.xml + materials.xml -> validated params
select_rerun_level       History vs params -> simulate / post_process / up_to_date
clear_generated_dirs     --force only
sim_engine               per excited port: geometry, mesh, ports, FDTD run -> Sim/<port>
save_history             stage "simulated"
post_processor           S matrix, monitors -> Outputs/ (sNp, png, csv, summary.json)
save_history             stage "post_processed"
```

GUI button (e.g. Run sim):
```
refresh_project          project_loader: read model.xml again -> params, next run, gerber state
start_action             ProcessRunner: python -u emsim.py --root P --run (or --force after confirm)
read_output              child output -> Console
read_openems_progress    every second: elapsed time; while openEMS writes History/openems_<port>.log, its step and energy
handle_finished          exit code -> Finished / Failed / Stopped, reload, show Results
```

GUI Clear (runs in the GUI itself, no child process):
```
clear_project            confirm -> clear_generated_dirs (History, Sim, Outputs) -> read_project -> next run: simulate
```
