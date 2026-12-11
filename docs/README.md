# emsim - REV_15
Developed by Dror Matalon, based on [openEMS](https://openems.de) (open source FDTD solver)

Copyright (C) 2026 Dror Matalon. Licensed under the GNU GPL v3, see [LICENSE](../LICENSE).

Antenna simulation environment. You describe the antenna in `model.xml` (see [MODEL_GUIDE.md](MODEL_GUIDE.md));
emsim builds it, simulates it, and saves the S-parameters, far field and near field into the project folder.

## 1. Start

Nothing to install: Python, its packages and openEMS are inside the delivery.
1. Before unzipping: right click the zip > Properties > tick Unblock > OK.
2. Unzip to a short path, e.g. `C:\emsim` (long paths can break openEMS).
3. Make a project: an empty folder holding a `model.xml`, e.g. a copy of one of [config_example/](config_example/).
4. Double-click `emsim.bat` and load the project folder.

From the repo, `py emsim.py` takes the same arguments as `emsim.bat`. To build a delivery:
`py tools\build_delivery.py` (needs openEMS in `emsim\openEMS`, and internet for the embeddable Python and the
packages in [requirements.txt](requirements.txt)).

## 2. GUI interface

```powershell
emsim.bat                                # open the GUI, then Load a project
emsim.bat --root C:\path\to\project      # open the GUI with the project loaded
```
- **Path line** (top): type or paste the project folder and press Load (empty path: pick a folder).
  The last 5 projects are in the drop-down, kept in `history.txt` next to `emsim.py` (one folder per line, newest
  first, updated on every load; folders that no longer exist are skipped).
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
| Docs | shows the Docs tab; works with no project loaded |

- **Right**: three tabs:
  - **Console**: the run output, as in the terminal; errors in red.
  - **Results**: summary.json and the PNG plots. A far field monitor is drawn live from its CSV instead: the polar
    cuts and a 3D pattern you can rotate with the mouse.
  - **Docs**: this README, the model guide and the solver physics; the last line opens the model examples folder.
- **Bottom**: while an action runs, the elapsed time, plus the openEMS step and energy during a simulation;
  the logo in the corner.

model.xml is edited outside the GUI (Edit model). Press Load to read your edit and see its errors; it is also read
again before every action, so the latest saved edit is what runs.
Every button runs the same headless command below as a child process, so the GUI and the terminal give the
same results.

## 3. CLI interface

```powershell
emsim.bat --root C:\path\to\project --view      # build the model and open AppCSXCAD
emsim.bat --root C:\path\to\project --run       # run what's needed
emsim.bat --root C:\path\to\project --force     # clear History, Sim, Outputs (model.xml kept), run everything
emsim.bat --root C:\path\to\project --extract   # gerber layers + production README into Outputs\gerber
```
Exit codes: 0 ok, 1 project or model error, 2 wrong arguments, 3 run failed.

emsim remembers the last successful run and does only what is needed: the full simulation, only the
post-processing (e.g. only a monitor changed), or nothing.

The project folder after a run:
```
project/
â”œâ”€â”€ model.xml        your model
â”œâ”€â”€ Outputs/         results: <project>.sNp, plots (.png), monitor data (.csv), summary.json, gerber/
â”œâ”€â”€ Sim/             raw openEMS data, one folder per excited port
â””â”€â”€ History/         model_history.json (what ran last) and openems_<port>.log
```
`summary.json` lists the monitors that were saved: name, port(s) and frequency.
