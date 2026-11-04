# Writes the model's metal layers as Gerber X2 files, the board outline, and a README with the production notes,
# all into Outputs/gerber. Coordinates stay in the model's mm; every layer is seen from the top (bottom not mirrored).

# =========================================
# Imports
# =========================================

import datetime

from lib.support.defines import GERBER_DIR_NAME, GERBER_OUTLINE_WIDTH, GERBER_README_NAME, GERBER_UNITS_PER_MM

# =========================================
# Entry
# =========================================

def gerber_generator(params, paths):
    """Write one Gerber file per <gerber> layer, the outline, and the README; returns the written file paths.
    params["gerber"] comes from gerber_config_parser, so every layer is already known to hold shapes."""
    gerber_dir = paths["outputs"] / GERBER_DIR_NAME
    gerber_dir.mkdir(exist_ok = True)
    layers = sorted(params["gerber"]["layers"], key = lambda layer: layer["z"], reverse = True)
    warn_about_unexported_metals(params, layers)
    saved_files = []
    layer_rows = []
    for index, layer in enumerate(layers):
        shapes = [shape for shape in params["shapes"] if is_shape_in_layer(shape, layer)]
        file_path = write_copper_layer(gerber_dir, paths, layer, shapes, get_copper_file_function(index, len(layers)))
        saved_files.append(file_path)
        layer_rows.append(f"| {layer['name']} | {layer['z']:g} | {layer['material']} | {len(shapes)} | {file_path.name} |")
    outline_path = write_outline_layer(gerber_dir, paths, params["gerber"]["outline"])
    readme_path = write_production_readme(gerber_dir, params, paths, layer_rows, outline_path.name)
    return saved_files + [outline_path, readme_path]

# =========================================
# Layers
# =========================================

def warn_about_unexported_metals(params, layers):
    """Print a warning for every metal shape that no layer picks up, so nothing is silently left out of the fab files."""
    for shape in params["shapes"]:
        if params["materials"][shape["material"]]["type"] not in ["pec", "metal"]:
            continue
        if not any(is_shape_in_layer(shape, layer) for layer in layers):
            print(f"{'Warning':<9}: metal shape '{shape['name']}' is in no gerber layer", flush = True)

def is_shape_in_layer(shape, layer):
    """A shape belongs to a layer when its material matches and it is flat at the layer's z."""
    return shape["material"] == layer["material"] and shape["z"] == [layer["z"], layer["z"]]

def get_copper_file_function(index, layer_count):
    """Build the X2 FileFunction attribute that tells the fab where the layer sits: L1 is the top, then Inr (inner)
    layers, and the last one is Bot."""
    if index == 0:
        side = "Top"
    elif index == layer_count - 1:
        side = "Bot"
    else:
        side = "Inr"
    return f"Copper,L{index + 1},{side}"

# =========================================
# Gerber writing
# =========================================

def write_copper_layer(gerber_dir, paths, layer, shapes, file_function):
    """Write one copper layer: every shape becomes a filled region (G36 ... G37), so no apertures are needed.
    Overlapping regions simply merge, since all of them are dark (positive) copper."""
    file_path = gerber_dir / f"{paths['root'].name}-{layer['name']}.gbr"
    lines = create_gerber_header(f"layer '{layer['name']}' at z = {layer['z']:g} mm", file_function)
    for shape in shapes:
        lines.append(f"G04 shape {shape['name']}*")
        lines.append("G36*")
        lines += create_contour(get_shape_corners(shape))
        lines.append("G37*")
    lines.append("M02*")
    file_path.write_text("\n".join(lines) + "\n", encoding = "ascii")
    return file_path

def write_outline_layer(gerber_dir, paths, outline):
    """Write the board outline as a closed rectangle drawn with a thin round aperture (the X2 Profile layer)."""
    file_path = gerber_dir / f"{paths['root'].name}-outline.gbr"
    lines = create_gerber_header("board outline", "Profile,NP")
    lines.append(f"%ADD10C,{GERBER_OUTLINE_WIDTH:.3f}*%")
    lines.append("D10*")
    lines += create_contour(get_rectangle_corners(outline))
    lines.append("M02*")
    file_path.write_text("\n".join(lines) + "\n", encoding = "ascii")
    return file_path

def create_gerber_header(title, file_function):
    """The lines every file starts with: units mm, 4.6 coordinate format (1 nm steps), the X2 file attributes,
    dark polarity and linear interpolation (G01), which regions need before G36."""
    header = [
        f"G04 emsim {title}*",
        "%TF.GenerationSoftware,emsim*%",
        f"%TF.FileFunction,{file_function}*%",
        "%TF.FilePolarity,Positive*%",
        "%FSLAX46Y46*%",
        "%MOMM*%",
        "%LPD*%",
        "G01*",
    ]
    return header

def get_shape_corners(shape):
    """Get the xy corners of a flat shape: the four corners of a box, or the corners of a polygon drawn in the xy plane."""
    if shape["shape"] == "box":
        return get_rectangle_corners(shape)
    return shape["points"]

def get_rectangle_corners(item):
    """Get the four xy corners of anything with an x and a y range: a box or the board outline."""
    x_low, x_high = item["x"]
    y_low, y_high = item["y"]
    return [[x_low, y_low], [x_high, y_low], [x_high, y_high], [x_low, y_high]]

def create_contour(corners):
    """Move to the first corner (D02), draw to every other corner (D01) and back to the first, since a Gerber contour
    must end where it starts. Coordinates are mm times 1e6 as integers (the 4.6 format), e.g. 1.75 -> X1750000."""
    lines = []
    for index, (x, y) in enumerate(corners + corners[:1]):
        operation = "D02" if index == 0 else "D01"
        lines.append(f"X{round(x * GERBER_UNITS_PER_MM)}Y{round(y * GERBER_UNITS_PER_MM)}{operation}*")
    return lines

# =========================================
# Production README
# =========================================

def write_production_readme(gerber_dir, params, paths, layer_rows, outline_file):
    """Write README.md for the fab: the description, the board and stackup from <notes>, and a table of the files."""
    notes = params["gerber"]["notes"]
    outline = params["gerber"]["outline"]
    width = outline["x"][1] - outline["x"][0]
    length = outline["y"][1] - outline["y"][0]
    lines = [
        f"# {paths['root'].name} - production files",
        "",
        notes["description"],
        "",
        "## Board",
        "",
        "| Item | Value |",
        "|---|---|",
        f"| Size | {width:g} x {length:g} mm |",
        f"| Substrate | {describe_substrate(params, notes['substrate'])} |",
        f"| Substrate thickness | {notes['substrate_thickness']:g} mm |",
        f"| Metal | {notes['metal']} |",
        f"| Metal thickness | {notes['metal_thickness']:g} mm |",
        "",
        "## Layers (top to bottom)",
        "",
        "| Layer | z [mm] | Material | Shapes | File |",
        "|---|---|---|---|---|",
    ]
    lines += layer_rows
    lines += [
        f"| outline | - | - | - | {outline_file} |",
        "",
        "## Notes",
        "",
        "- Gerber X2, units mm, format 4.6.",
        "- All layers are seen from the top; the bottom layer is not mirrored.",
        "- No drills or vias.",
        f"- Generated by emsim from model.xml on {datetime.date.today().isoformat()}.",
    ]
    file_path = gerber_dir / GERBER_README_NAME
    file_path.write_text("\n".join(lines) + "\n", encoding = "utf-8")
    return file_path

def describe_substrate(params, substrate):
    """Name the substrate with its epsilon_r, e.g. 'RO4350B (er 3.66)'; params only holds the materials the shapes
    use, so a substrate no shape uses is named alone."""
    material = params["materials"].get(substrate)
    if material is None:
        return substrate
    return f"{substrate} (er {material['epsilon_r']:g})"
