# emsim - code flow (headless)

Internal notes: the project layout, then what calls what for each headless action. The GUI is left out; it only
runs these same commands as a child process (`python -u emsim.py --root P --<action>`).

## 1. Project tree

```
emsim/
├── emsim.py                  entry: arguments -> GUI or one headless action -> exit code
├── lib/
│   ├── common_functions.py   shared helpers: sweep points, bounding box, air region, print_title
│   ├── support/              everything before the physics
│   │   ├── defines.py        paths, constants, units, limits
│   │   ├── project_handler.py  project folders, History (what ran last), rerun decision
│   │   ├── config_parser.py  model.xml + materials.xml -> params dict
│   │   └── config_validator.py all model rules, every error at once
│   ├── sim/                  building and running openEMS
│   │   ├── __init__.py       registers the openEMS DLL folder before any CSXCAD import
│   │   ├── geometry_builder.py materials, shapes, impedances -> CSX
│   │   ├── mesh_builder.py   mesh lines on every edge, smoothed to the default cell size
│   │   └── sim_engine.py     ports, excitation, NF2FF box, near field dumps, FDTD run, viewer
│   ├── proccessing/          raw openEMS results -> Outputs/
│   │   ├── post_processor.py entry: S matrix, then every monitor
│   │   ├── s_parameters.py   S matrix from the port waves
│   │   ├── far_field.py      NF2FF -> E_theta, E_phi, directivity
│   │   ├── near_field.py     HDF5 dump -> E on the monitor grid (bilinear, numpy)
│   │   ├── metrics.py        resonance band, far field peak, beamwidth
│   │   ├── plots.py          PNG plots
│   │   └── outputs_writer.py Touchstone, CSV, summary.json
│   ├── extract/
│   │   └── gerber_generator.py <gerber> -> Gerber X2 layers, outline, production README
│   └── app/                  GUI (not covered here)
├── materials/materials.xml   shared material library
├── openEMS/                  openEMS install (not in git)
├── tools/build_delivery.py   builds the portable delivery folder
└── docs/                     README, MODEL_GUIDE, CODE_FLOW, config_example/, requirements.txt
```

A project folder (input `model.xml`, everything else written by emsim):
```
project/
├── model.xml      the user's model
├── History/       model_history.json (params of the last run + stage), openems_<port>.log
├── Sim/           <port>/ raw openEMS data per excited port, view.xml
└── Outputs/       <project>.sNp, *.png, *.csv, summary.json, gerber/
```

## 2. Entry (all actions)

```
emsim.py  __main__
├── parse_arguments()               --root + one of --view / --run / --force / --extract
├── get_action()                    the action; None -> open_gui() (not covered)
└── run_headless(root, action)      errors -> exit code: model error 1, crash 3, ok 0
    └── run_action(root, action)
        ├── print_title()                   "# emsim: <project>"
        ├── project_handler(root) -> paths                    support/project_handler
        │   ├── validate_project_root()     folder + model.xml exist, else ProjectError
        │   ├── create_project_paths()      root, model, history, sim, outputs
        │   └── create_missing_dirs()       mkdir History, Sim, Outputs
        ├── config_parser(model.xml) -> params                support/config_parser
        │   ├── read_materials()            materials.xml -> dict by name
        │   ├── read_model()                model.xml -> dict
        │   │   ├── load_xml_root()         parse XML
        │   │   ├── check_tags()            unknown tag -> ConfigError
        │   │   ├── apply_parameters()      {symbol} -> (value) in every tag
        │   │   ├── read_frequency()        start, stop, points (GHz -> Hz)
        │   │   ├── read_shapes()           read_box() / read_polygon()
        │   │   ├── read_port()             per <port>
        │   │   ├── read_impedance()        per <impedance>: direction + box
        │   │   ├── read_mesh()             cells per wavelength, air margin
        │   │   └── read_monitors()         s_params, far_field, near_field
        │   │   (numbers: get_value() -> evaluate_expression() -> calculate_node())
        │   ├── config_validator()          all rules, all errors -> ConfigError
        │   ├── select_used_materials()     only the materials the shapes use
        │   ├── calculate_sweep_frequencies()   the sweep points (Hz)
        │   └── create_monitor_points()     far field angles, near field grids
        └── by action:
            ├── view          -> view_model()        [s. 4]
            ├── extract       -> run_extraction()    [s. 5]
            └── run / force   -> run_project()       [s. 3]
```

The `params` dict every later step uses: `shapes`, `ports`, `impedances`, `frequencies` (Hz list), `mesh`,
`monitors` (`s_params`, `far_field` with angles, `near_field` with grids), `materials` (used ones only).

## 3. --run / --force

```
run_project(params, paths, force)                                  emsim.py
├── select_rerun_level()
│   ├── force -> "simulate"
│   └── find_rerun_level(paths, params)                            support/project_handler
│       ├── load_history()              History/model_history.json, or None
│       ├── get_simulation_inputs()     what the FDTD run depends on
│       └── compare -> simulate / post_process / up_to_date
├── print_model_summary()               Model, Monitors, Excited, Rerun lines
├── clear_generated_dirs()              --force only: empty History, Sim, Outputs
├── up_to_date -> return
├── simulate only:
│   ├── run_simulations()               one run per excited port
│   │   └── sim_engine(params, paths, port)                        sim/sim_engine
│   │       ├── create_simulation(params, port)
│   │       │   ├── geometry_builder(params) -> csx                sim/geometry_builder
│   │       │   │   ├── create_material_properties()  AddMetal() / AddConductingSheet()
│   │       │   │   │                                 / AddMaterial()
│   │       │   │   ├── add_shape()                   AddBox(), or add_polygon():
│   │       │   │   │                                 AddPolygon() / AddLinPoly()
│   │       │   │   └── add_impedance()               calculate_lumped_values() -> AddLumpedElement()
│   │       │   ├── mesh_builder(csx, params)                      sim/mesh_builder
│   │       │   │   ├── calculate_default_cell_size() shortest wavelength / cells per wavelength
│   │       │   │   ├── calculate_air_region()        bounding box + air margin
│   │       │   │   └── per axis: get_edge_lines() + create_dielectric_lines()
│   │       │   │                 + create_boundary_lines() -> AddLine()
│   │       │   │                 -> SmoothMeshLines() -> snap_to_required_lines()
│   │       │   ├── create_fdtd()                     Gaussian pulse, PML on 6 faces
│   │       │   ├── add_ports()                       AddLumpedPort(), only this one excited
│   │       │   ├── add_far_field_box()               CreateNF2FFBox()
│   │       │   └── add_near_field_dumps()            AddDump() per near field plane
│   │       └── run_with_log()                        fdtd.Run() -> Sim/<port>, log -> History
│   └── save_history(paths, params, "simulated")
├── post_processor(params, paths) -> saved files                  proccessing/post_processor
│   ├── create_simulation(params, first port)   setup only, to read the results
│   ├── run_s_param_matrix()                    always
│   │   ├── s_parameters()                      CalcPort() per run, S_ij = b_i / a_j
│   │   └── write_touchstone()                  Outputs/<project>.sNp
│   ├── per s_params monitor: run_s_param_monitor()
│   │   ├── i == j: run_reflection_monitor()    calculate_s_db(), calculate_reflection_band(),
│   │   │                                       plot_reflection()
│   │   └── i != j: run_transmission_monitor()  calculate_s_db(), plot_transmission()
│   ├── per far_field monitor: run_far_field_monitor()
│   │   ├── calculate_field_scale()             CalcPort() -> sqrt(1 W / P_inc)
│   │   ├── far_field()                         CalcNF2FF() -> E_theta, E_phi, directivity
│   │   ├── write_far_field_csv(), plot_far_field()
│   │   └── print_far_field_summary()           find_far_field_peak(), calculate_beamwidth()
│   ├── per near_field monitor: run_near_field_monitor()
│   │   ├── calculate_field_scale()
│   │   ├── near_field()                        read_near_field_dump()
│   │   │                                       -> interpolate_to_monitor_grid()
│   │   │                                       -> interpolate_plane(): two np.interp() passes
│   │   └── write_near_field_csv(), plot_near_field()
│   └── write_summary_json()                    monitor names, ports, frequencies
├── save_history(paths, params, "post_processed")
└── print_saved_files()
```

History is saved twice on purpose: a crash in post-processing leaves stage "simulated", so the next `--run`
only post-processes instead of simulating again.

## 4. --view

```
view_model(params, paths)                                          sim/sim_engine
├── create_simulation(params, first port)       the setup of section 3, not run
├── csx.Write2XML()                             Sim/view.xml
└── subprocess.Popen(AppCSXCAD.exe view.xml)    opens the viewer, returns at once
```

## 5. --extract

```
run_extraction(params, paths)                                      emsim.py
├── gerber_config_parser(model.xml, shapes)                        support/config_parser
│   ├── read_materials(), load_xml_root(), apply_parameters()
│   ├── read_gerber()                           missing <gerber> -> ConfigError
│   └── validate_gerber()                       errors -> ConfigError
├── gerber_generator(params, paths)                                extract/gerber_generator
│   ├── layers sorted top to bottom (by z)
│   ├── warn_about_unexported_metals()          metal shapes in no layer
│   ├── per layer: is_shape_in_layer() -> write_copper_layer()   <project>-<layer>.gbr
│   ├── write_outline_layer()                   <project>-outline.gbr
│   └── write_production_readme()               README.md (all in Outputs/gerber)
└── print_saved_files()
```
