# Builds the openEMS geometry (CSX) from the parsed params: one property per material, then its shapes,
# then one lumped element per impedance.

# =========================================
# Imports
# =========================================

import math

from CSXCAD import ContinuousStructure

from lib.support.defines import CONDUCTOR_PRIORITY, DIELECTRIC_PRIORITY, IMPEDANCE_PRIORITY, LUMPED_SERIES_TYPE
from lib.support.defines import METAL_SHEET_THICKNESS

# =========================================
# Classes and functions
# =========================================

def geometry_builder(params):
    """Create the CSX structure holding every material, shape and impedance of the model."""
    csx = ContinuousStructure()
    properties = create_material_properties(csx, params["materials"])
    for shape in params["shapes"]:
        add_shape(properties, shape, params["materials"])
    for impedance in params["impedances"]:
        add_impedance(csx, impedance)
    return csx

def add_impedance(csx, impedance):
    """Add one impedance as an openEMS lumped element on its box, acting along its direction. openEMS spreads the value
    over the cells the box covers, so the total is exact whatever the mesh. caps = True puts a thin PEC plate on both
    ends, so the element touches the copper it connects; its priority is above the conductors, so it wins where they meet."""
    lumped_values = calculate_lumped_values(impedance)
    element = csx.AddLumpedElement(impedance["name"], ny = impedance["direction"], caps = True, **lumped_values)
    start = [impedance["x"][0], impedance["y"][0], impedance["z"][0]]
    stop = [impedance["x"][1], impedance["y"][1], impedance["z"][1]]
    element.AddBox(start, stop, priority = IMPEDANCE_PRIORITY)

def calculate_lumped_values(impedance):
    """Turn R + jX at the reference frequency into openEMS values. A plain R is the default element type; a reactance
    becomes a series L (X > 0, L = X / w) or C (X < 0, C = -1 / (w X)) with R, exact at that frequency only."""
    resistance = impedance["resistance"]
    reactance = impedance["reactance"]
    angular_frequency = 2 * math.pi * impedance["frequency"]
    if reactance == 0:
        return {"R": resistance}
    if reactance > 0:
        return {"R": resistance, "L": reactance / angular_frequency, "LEtype": LUMPED_SERIES_TYPE}
    return {"R": resistance, "C": -1 / (angular_frequency * reactance), "LEtype": LUMPED_SERIES_TYPE}

def create_material_properties(csx, materials):
    """Create one CSX property per used material; the property type decides how openEMS treats the material.
    A pec is a perfect conductor, a metal is a lossy sheet of fixed thickness, a dielectric has epsilon_r and mu_r."""
    properties = {}
    for name, material in materials.items():
        if material["type"] == "pec":
            properties[name] = csx.AddMetal(name)
        elif material["type"] == "metal":
            properties[name] = csx.AddConductingSheet(name, conductivity = material["sigma"],
                                                      thickness = METAL_SHEET_THICKNESS)
        else:
            properties[name] = csx.AddMaterial(name, epsilon = material["epsilon_r"], mue = material["mu_r"])
    return properties

def add_shape(properties, shape, materials):
    """Add one shape to its material's property; conductors get the higher priority, so they win inside a dielectric."""
    if materials[shape["material"]]["type"] == "dielectric":
        priority = DIELECTRIC_PRIORITY
    else:
        priority = CONDUCTOR_PRIORITY
    material_property = properties[shape["material"]]
    if shape["shape"] == "box":
        start = [shape["x"][0], shape["y"][0], shape["z"][0]]
        stop = [shape["x"][1], shape["y"][1], shape["z"][1]]
        material_property.AddBox(start, stop, priority = priority)
    else:
        add_polygon(material_property, shape, priority)

def add_polygon(material_property, polygon, priority):
    """Add a polygon as a flat sheet (AddPolygon) when its axis range is one value, else extruded over it (AddLinPoly).
    CSXCAD reads the corners in the cyclic order after the axis: (y, z) for x, (z, x) for y, (x, y) for z,
    so for axis y the user's (x, z) corners are swapped."""
    axis = polygon["axis"]
    first_values = [point[0] for point in polygon["points"]]
    second_values = [point[1] for point in polygon["points"]]
    if axis == "y":
        corners = [second_values, first_values]
    else:
        corners = [first_values, second_values]
    low, high = polygon[axis]
    if low == high:
        material_property.AddPolygon(corners, axis, low, priority = priority)
    else:
        material_property.AddLinPoly(corners, axis, low, high - low, priority = priority)
