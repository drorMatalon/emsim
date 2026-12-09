# Reads a user model.xml and the shared materials library, validates both, and returns one params dict.
# The rules themselves live in config_validator.py.

# =========================================
# Imports
# =========================================

import ast
import math
import operator
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from lib.common_functions import calculate_sweep_frequencies, create_points
from lib.support.config_validator import config_validator, validate_gerber
from lib.support.defines import AXES, DEFAULT_AIR_MARGIN, DEFAULT_CELLS_PER_WAVELENGTH, EXAMPLES_DIR, GHZ, MATERIALS_PATH

# =========================================
# Entry
# =========================================

class ConfigError(Exception):
    """Raised when model.xml or materials.xml is malformed or breaks a rule."""

def config_parser(model_path):
    """Read and validate a user model.xml together with the shared materials library. Once valid, the sweep and the
    monitor resolutions become explicit point lists, so later stages never rebuild them."""
    materials = read_materials(MATERIALS_PATH)
    model = read_model(model_path)
    errors = config_validator(model, materials)
    if errors:
        raise ConfigError(f"{model_path} has {len(errors)} errors:\n  " + "\n  ".join(errors))
    model["materials"] = select_used_materials(model["shapes"], materials)
    model["frequencies"] = calculate_sweep_frequencies(model.pop("frequency"))
    model["monitors"] = create_monitor_points(model["monitors"])
    return model

def gerber_config_parser(model_path, shapes):
    """Read and validate the optional <gerber> section; only --extract calls it, so a normal run never checks it.
    The shapes come from config_parser, since every layer must match flat shapes of the model."""
    materials = read_materials(MATERIALS_PATH)
    root = load_xml_root(model_path, "model")
    apply_parameters(root)
    gerber = read_gerber(root.find("gerber"))
    if gerber is None:
        raise ConfigError(f"{model_path}: --extract needs a <gerber> section")
    errors = validate_gerber(gerber, shapes, materials)
    if errors:
        raise ConfigError(f"{model_path} <gerber> has {len(errors)} errors:\n  " + "\n  ".join(errors))
    return gerber

# =========================================
# Reading
# =========================================

def read_materials(path):
    """Read the shared material library into a dict keyed by material name."""
    root = load_xml_root(path, "materials")
    check_tags(root, ["material"], "materials")
    materials = {}
    for element in root.findall("material"):
        material = read_material(element)
        if material["name"] in materials:
            raise ConfigError(f"materials.xml: material '{material['name']}' is defined twice")
        materials[material["name"]] = material
    return materials

def read_material(element):
    """Read one material; the values are optional here, the validator checks each type has what it needs."""
    name = get_text(element, "name", "material")
    where = f"material '{name}'"
    check_tags(element, ["name", "type", "sigma", "epsilon_r", "mu_r"], where)
    material = {"name": name, "type": get_text(element, "type", where)}
    for tag in ["sigma", "epsilon_r", "mu_r"]:
        if element.find(tag) is not None:
            material[tag] = get_value(element, tag, where)
    return material

def read_model(path):
    """Read model.xml into a dict of shapes, ports, impedances, frequency, mesh and monitors. The optional <gerber> is
    allowed but not read here; gerber_config_parser reads it only for --extract. The frequency is read first, since
    an impedance's reactance defaults to the sweep center."""
    root = load_xml_root(path, "model")
    check_tags(root, ["parameter", "box", "polygon", "port", "impedance", "frequency", "mesh", "monitors", "gerber"], "model")
    for tag in ("frequency", "mesh", "monitors", "gerber"):
        if len(root.findall(tag)) > 1:
            raise ConfigError(f"model: <{tag}> appears more than once")
    apply_parameters(root)
    frequency = read_frequency(root.find("frequency"))
    model = {
        "shapes": read_shapes(root),
        "ports": [read_port(element) for element in root.findall("port")],
        "impedances": [read_impedance(element, frequency) for element in root.findall("impedance")],
        "frequency": frequency,
        "mesh": read_mesh(root.find("mesh")),
        "monitors": read_monitors(root.find("monitors")),
    }
    return model

def apply_parameters(root):
    """Replace every {symbol} by its value, as text, in all the other tags, so the rest reads plain expressions.
    The value goes in brackets, so -{L}/2 stays right when L is an expression; a { left after that is a typo."""
    parameters = root.findall("parameter")
    symbols = [get_text(parameter, "symbol", "parameter") for parameter in parameters]
    for parameter, symbol in zip(parameters, symbols):
        check_tags(parameter, ["symbol", "value"], f"parameter '{symbol}'")
        if symbols.count(symbol) > 1:
            raise ConfigError(f"parameter '{symbol}': is defined more than once")
        value = get_text(parameter, "value", f"parameter '{symbol}'")
        for element in root.iter():
            if element.text and element.tag != "symbol":
                element.text = element.text.replace(f"{{{symbol}}}", f"({value})")
    for element in root.iter():
        if element.text and "{" in element.text:
            raise ConfigError(f"<{element.tag}> '{element.text.strip()}' uses a parameter that is not defined")

def read_shapes(root):
    """Read every box and polygon in file order. Every shape keeps its x / y / z bounding ranges, so the mesh,
    the size checks and the air region treat all shapes the same; only the geometry builder looks at the shape."""
    shapes = []
    for element in root:
        if element.tag == "box":
            shapes.append(read_box(element))
        elif element.tag == "polygon":
            shapes.append(read_polygon(element))
    return shapes

def read_box(element):
    """Read one box: a material filling an axis aligned x / y / z range."""
    name = get_text(element, "name", "box")
    where = f"box '{name}'"
    check_tags(element, ["name", "material", "x", "y", "z"], where)
    box = {"name": name, "material": get_text(element, "material", where), "shape": "box"}
    for axis in AXES:
        box[axis] = get_range(element, axis, where)
    return box

def read_polygon(element):
    """Read one polygon: corners in the plane normal to <axis>, extruded over that axis' range (a single value is a flat
    sheet). Corners are pairs of the other two axes in x, y, z order, e.g. [x, y] for axis z and [x, z] for axis y.
    The last corner must repeat the first, so the user closes the polygon; it is dropped since CSXCAD closes it itself."""
    name = get_text(element, "name", "polygon")
    where = f"polygon '{name}'"
    check_tags(element, ["name", "material", "axis", "points", "x", "y", "z"], where)
    axis = get_text(element, "axis", where)
    if axis not in AXES:
        raise ConfigError(f"{where}: axis '{axis}' must be x, y or z")
    plane_axes = [other for other in AXES if other != axis]
    for plane_axis in plane_axes:
        if element.find(plane_axis) is not None:
            raise ConfigError(f"{where}: <{plane_axis}> is set by the corners, give only <{axis}>")
    points = get_points(element, "points", where)
    if points[0] != points[-1]:
        raise ConfigError(f"{where}: the last corner must repeat the first one {points[0]}, so the polygon is closed")
    polygon = {
        "name": name,
        "material": get_text(element, "material", where),
        "shape": "polygon",
        "axis": axis,
        "points": points[:-1],
    }
    for index, plane_axis in enumerate(plane_axes):
        values = [point[index] for point in polygon["points"]]
        polygon[plane_axis] = [min(values), max(values)]
    polygon[axis] = get_range(element, axis, where)
    return polygon

def read_port(element):
    """Read one lumped port: its resistance, the axis the current flows along, its x / y / z range, and whether it
    gets its own run (<excite>, yes by default). A port with no only terminates and records, e.g. when symmetry
    gives its column of the S matrix from another port's run."""
    name = get_text(element, "name", "port")
    where = f"port '{name}'"
    check_tags(element, ["name", "resistance", "direction", "excite", "x", "y", "z"], where)
    port = {
        "name": name,
        "resistance": get_value(element, "resistance", where),
        "direction": get_text(element, "direction", where),
        "excite": True,
    }
    if element.find("excite") is not None:
        excite_text = get_text(element, "excite", where)
        if excite_text not in ["yes", "no"]:
            raise ConfigError(f"{where}: <excite> must be yes or no, got '{excite_text}'")
        port["excite"] = excite_text == "yes"
    for axis in AXES:
        port[axis] = get_range(element, axis, where)
    return port

def read_impedance(element, frequency):
    """Read one lumped impedance R + jX connected between two points. The reactance holds at <frequency> [GHz],
    the sweep center when not given, since a fixed jX at every frequency is not a physical part.
    The element becomes an x / y / z box like a port, so the mesh and the checks treat both the same."""
    name = get_text(element, "name", "impedance")
    where = f"impedance '{name}'"
    check_tags(element, ["name", "resistance", "reactance", "frequency", "from", "to", "width"], where)
    impedance = {
        "name": name,
        "resistance": get_value(element, "resistance", where),
        "reactance": 0.0,
        "frequency": (frequency["start"] + frequency["stop"]) / 2,
        "width": get_value(element, "width", where),
    }
    if element.find("reactance") is not None:
        impedance["reactance"] = get_value(element, "reactance", where)
    if element.find("frequency") is not None:
        impedance["frequency"] = get_value(element, "frequency", where) * GHZ
    start = get_point(element, "from", where)
    stop = get_point(element, "to", where)
    impedance["direction"] = find_impedance_direction(start, stop, where)
    impedance.update(create_impedance_box(start, stop, impedance["direction"], impedance["width"]))
    return impedance

def find_impedance_direction(start, stop, where):
    """The two end points must differ on exactly one axis; that axis is the direction the current flows along."""
    changed_axes = []
    for index, axis in enumerate(AXES):
        if start[index] != stop[index]:
            changed_axes.append(axis)
    if len(changed_axes) != 1:
        raise ConfigError(f"{where}: <from> {start} and <to> {stop} must differ on exactly one axis "
                          f"(the current direction), they differ on {len(changed_axes)}")
    return changed_axes[0]

def create_impedance_box(start, stop, direction, width):
    """Build the element's x / y / z ranges: from one end point to the other along the direction, width wide across it.
    A horizontal element (x or y) is a flat sheet on its z plane, like a part on the board; a vertical one (z, e.g.
    from a line down to ground) is a width x width column."""
    box = {}
    for index, axis in enumerate(AXES):
        if axis == direction:
            box[axis] = [min(start[index], stop[index]), max(start[index], stop[index])]
        elif axis == "z":
            box[axis] = [start[index], start[index]]
        else:
            box[axis] = [start[index] - width / 2, start[index] + width / 2]
    return box

def read_frequency(element):
    """Read the sweep band, converting GHz to Hz since openEMS works in Hz."""
    if element is None:
        raise ConfigError("model: missing <frequency>")
    check_tags(element, ["start", "stop", "points"], "frequency")
    points = get_value(element, "points", "frequency")
    if points != int(points):
        raise ConfigError(f"frequency: points must be an integer, got {points:g}")
    frequency = {
        "start": get_value(element, "start", "frequency") * GHZ,
        "stop": get_value(element, "stop", "frequency") * GHZ,
        "points": int(points),
    }
    return frequency

def read_mesh(element):
    """Read the mesh knobs; the section and each knob are optional and fall back to the defaults."""
    mesh = {
        "cells_per_wavelength": DEFAULT_CELLS_PER_WAVELENGTH,
        "air_margin": DEFAULT_AIR_MARGIN,
    }
    if element is None:
        return mesh
    check_tags(element, list(mesh), "mesh")
    for tag in mesh:
        if element.find(tag) is not None:
            mesh[tag] = get_value(element, tag, "mesh")
    return mesh

def read_monitors(element):
    """Read the far field, near field and S-parameter plot monitors; the S matrix itself is always saved, monitors or not."""
    monitors = {"far_field": [], "near_field": [], "s_params": []}
    if element is None:
        return monitors
    check_tags(element, ["far_field", "near_field", "s_params"], "monitors")
    for far_field_element in element.findall("far_field"):
        monitors["far_field"].append(read_far_field_monitor(far_field_element))
    for near_field_element in element.findall("near_field"):
        monitors["near_field"].append(read_near_field_monitor(near_field_element))
    for s_params_element in element.findall("s_params"):
        monitors["s_params"].append(read_s_params_monitor(s_params_element))
    return monitors

def read_far_field_monitor(element):
    """Read a far field monitor: excited port, one frequency, and one angle step for both theta and phi."""
    name = get_text(element, "name", "far_field")
    where = f"far_field '{name}'"
    check_tags(element, ["name", "port", "frequency", "resolution"], where)
    far_field = {
        "name": name,
        "port": get_text(element, "port", where),
        "frequency": get_value(element, "frequency", where) * GHZ,
        "resolution": get_value(element, "resolution", where),
    }
    return far_field

def read_near_field_monitor(element):
    """Read a near field monitor: excited port, one frequency, and a grid where each axis is a value or a range."""
    name = get_text(element, "name", "near_field")
    where = f"near_field '{name}'"
    check_tags(element, ["name", "port", "frequency", "x", "y", "z", "resolution"], where)
    near_field = {
        "name": name,
        "port": get_text(element, "port", where),
        "frequency": get_value(element, "frequency", where) * GHZ,
        "resolution": get_value(element, "resolution", where),
    }
    for axis in AXES:
        near_field[axis] = get_range(element, axis, where)
    return near_field

def read_s_params_monitor(element):
    """Read an S-parameter monitor: exactly two <port> tags, in S_ij order, the first receiving (i) and the second
    excited (j); the same port twice gives the reflection S_ii."""
    check_tags(element, ["port"], "s_params")
    port_elements = element.findall("port")
    if len(port_elements) != 2:
        raise ConfigError(f"s_params: needs exactly 2 <port> tags (i then j of S_ij), got {len(port_elements)}")
    port_names = []
    for port_element in port_elements:
        if port_element.text is None or not port_element.text.strip():
            raise ConfigError("s_params: empty <port>")
        port_names.append(port_element.text.strip())
    s_params = {
        "port_i": port_names[0],
        "port_j": port_names[1],
    }
    return s_params

def read_gerber(element):
    """Read the optional gerber export: the copper layers, the board outline and the production notes.
    Returns None when the model has no <gerber>."""
    if element is None:
        return None
    check_tags(element, ["layer", "outlines", "notes"], "gerber")
    for tag in ("outlines", "notes"):
        if len(element.findall(tag)) != 1:
            raise ConfigError(f"gerber: needs exactly one <{tag}>")
    gerber = {
        "layers": [read_gerber_layer(layer_element) for layer_element in element.findall("layer")],
        "outline": read_gerber_outline(element.find("outlines")),
        "notes": read_gerber_notes(element.find("notes")),
    }
    return gerber

def read_gerber_layer(element):
    """Read one gerber layer: a name, a material, and the single z of the plane its flat shapes lie on."""
    name = get_text(element, "name", "gerber layer")
    where = f"gerber layer '{name}'"
    check_tags(element, ["name", "z", "material"], where)
    z_low, z_high = get_range(element, "z", where)
    if z_low != z_high:
        raise ConfigError(f"{where}: z must be a single value (the layer is a plane), got [{z_low:g}, {z_high:g}]")
    layer = {
        "name": name,
        "z": z_low,
        "material": get_text(element, "material", where),
    }
    return layer

def read_gerber_outline(element):
    """Read the board outline: an x and a y range, drawn as a rectangle."""
    check_tags(element, ["x", "y"], "gerber outlines")
    outline = {
        "x": get_range(element, "x", "gerber outlines"),
        "y": get_range(element, "y", "gerber outlines"),
    }
    return outline

def read_gerber_notes(element):
    """Read the production notes for the README; every tag is required, since the fab needs all of them."""
    where = "gerber notes"
    check_tags(element, ["substrate", "substrate_thickness", "metal", "metal_thickness", "description"], where)
    notes = {
        "substrate": get_text(element, "substrate", where),
        "substrate_thickness": get_value(element, "substrate_thickness", where),
        "metal": get_text(element, "metal", where),
        "metal_thickness": get_value(element, "metal_thickness", where),
        "description": get_text(element, "description", where),
    }
    return notes

def select_used_materials(shapes, materials):
    """Keep only the materials the model's shapes actually use."""
    used_materials = {}
    for shape in shapes:
        used_materials[shape["material"]] = materials[shape["material"]]
    return used_materials

# =========================================
# Monitor points
# =========================================

def create_monitor_points(monitors):
    """Turn each far field resolution into theta / phi angles and each near field resolution into an x / y / z grid;
    the s_params monitors have no points and stay as they are."""
    far_fields = []
    for far_field in monitors["far_field"]:
        far_fields.append(create_far_field_angles(far_field))
    near_fields = []
    for near_field in monitors["near_field"]:
        near_fields.append(create_near_field_grid(near_field))
    return {"far_field": far_fields, "near_field": near_fields, "s_params": monitors["s_params"]}

def create_far_field_angles(far_field):
    """Replace the angle resolution by theta 0..180 and phi 0..360; phi stops before 360, the same direction as 0."""
    phi = create_points(0, 360, far_field["resolution"])
    if math.isclose(phi[-1], 360):
        phi.pop()
    far_field_angles = {
        "name": far_field["name"],
        "port": far_field["port"],
        "frequency": far_field["frequency"],
        "theta": create_points(0, 180, far_field["resolution"]),
        "phi": phi,
    }
    return far_field_angles

def create_near_field_grid(near_field):
    """Replace the grid resolution by x / y / z point lists; the constant axis becomes a single point."""
    near_field_grid = {
        "name": near_field["name"],
        "port": near_field["port"],
        "frequency": near_field["frequency"],
    }
    for axis in AXES:
        low, high = near_field[axis]
        near_field_grid[axis] = create_points(low, high, near_field["resolution"])
    return near_field_grid

# =========================================
# XML values
# =========================================

def load_xml_root(path, root_tag):
    """Parse an XML file and check its root tag. An empty file (a new project) points the user to the examples."""
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as error:
        is_empty = isinstance(error, ET.ParseError) and not Path(path).read_text(errors = "ignore").strip()
        if is_empty:
            raise ConfigError(f"{path} is empty: copy into it one of the examples from {EXAMPLES_DIR}")
        raise ConfigError(f"{path}: cannot read XML ({error})")
    if root.tag != root_tag:
        raise ConfigError(f"{path}: root tag must be <{root_tag}>, got <{root.tag}>")
    return root

def check_tags(element, allowed_tags, where):
    """Raise on any child tag that is not allowed, so typos like <mash> are not silently ignored."""
    for child in element:
        if child.tag not in allowed_tags:
            raise ConfigError(f"{where}: unknown tag <{child.tag}>, allowed: {', '.join(sorted(allowed_tags))}")

def get_text(element, tag, where):
    """Get the stripped text of a child tag that must appear exactly once."""
    children = element.findall(tag)
    if len(children) > 1:
        raise ConfigError(f"{where}: <{tag}> appears more than once")
    if not children or children[0].text is None or not children[0].text.strip():
        raise ConfigError(f"{where}: missing <{tag}>")
    return children[0].text.strip()

def get_value(element, tag, where):
    """Get a child tag as a number; the text may be an expression like 1.6 + 0.035."""
    return evaluate_expression(get_text(element, tag, where), f"{where} <{tag}>")

def get_range(element, tag, where):
    """Get a child tag as [low, high]; a single value v is read as the range [v, v]."""
    text = get_text(element, tag, where)
    where = f"{where} <{tag}>"
    if not (text.startswith("[") and text.endswith("]")):
        value = evaluate_expression(text, where)
        return [value, value]
    parts = text[1:-1].split(",")
    if len(parts) != 2:
        raise ConfigError(f"{where}: a range must be [low, high], got {text}")
    return [evaluate_expression(parts[0], where), evaluate_expression(parts[1], where)]

def get_point(element, tag, where):
    """Get a child tag as one point written [x, y, z]; each value may be an expression."""
    text = get_text(element, tag, where)
    where = f"{where} <{tag}>"
    if not (text.startswith("[") and text.endswith("]")):
        raise ConfigError(f"{where}: a point must be [x, y, z], got {text}")
    parts = text[1:-1].split(",")
    if len(parts) != 3:
        raise ConfigError(f"{where}: a point must be [x, y, z], got {text}")
    point = []
    for part in parts:
        point.append(evaluate_expression(part, where))
    return point

def get_points(element, tag, where):
    """Get a child tag as a list of corners written [[a1, b1], [a2, b2], ...]; each value may be an expression."""
    text = get_text(element, tag, where)
    where = f"{where} <{tag}>"
    if not (text.startswith("[[") and text.endswith("]]")):
        raise ConfigError(f"{where}: corners must be [[a1, b1], [a2, b2], ...], got {text}")
    points = []
    for pair in re.findall(r"\[([^\[\]]*)\]", text):
        parts = pair.split(",")
        if len(parts) != 2:
            raise ConfigError(f"{where}: each corner must be [a, b], got [{pair.strip()}]")
        points.append([evaluate_expression(parts[0], where), evaluate_expression(parts[1], where)])
    return points

def evaluate_expression(text, where):
    """Evaluate plain arithmetic like '1.6 + 0.035' by walking its syntax tree; unlike eval() it cannot run code."""
    try:
        tree = ast.parse(text.strip(), mode = "eval")
        return calculate_node(tree.body, text, where)
    except SyntaxError:
        raise ConfigError(f"{where}: '{text.strip()}' is not a valid number or expression")
    except (ZeroDivisionError, OverflowError) as error:
        raise ConfigError(f"{where}: '{text.strip()}' cannot be calculated ({error})")

def calculate_node(node, text, where):
    """Calculate one node of the tree; only numbers, + - * / ** and a sign in front are allowed."""
    operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
    }
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in operators:
        left = calculate_node(node.left, text, where)
        right = calculate_node(node.right, text, where)
        return operators[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = calculate_node(node.operand, text, where)
        return -value if isinstance(node.op, ast.USub) else value
    raise ConfigError(f"{where}: '{text.strip()}' may contain only numbers, + - * / ** "
                      f"and parameters written as {{symbol}} (with braces)")
