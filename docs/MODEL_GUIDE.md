# emsim model guide - model.xml

How to describe an antenna in `model.xml`. Start from one of the examples in [config_example/](config_example/).
How to run it: [README.md](README.md).

**Units:** length in mm, frequency in GHz, resistance in Ohm.
**Numbers** may be expressions: `1.6 + 20`, `-29.4/2 + 8.0`, `3.11/2` (only `+ - * / **` and `{parameters}`).
**Ranges** are `[low, high]`; a single value `v` means `[v, v]` (a flat side).
Unknown tags are errors, so a typo like `<mash>` is caught.

## 1. Parameters

Parameters name a number once, so one edit moves every box that uses it:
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

## 2. Tags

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

## 3. Monitors

| Monitor | Holds | Gives |
|---|---|---|
| `<s_params>` | `port`, `port` | exactly 2 ports in S_ij order (first = i receiving, second = j excited): \|S_ij\| over frequency; the same port twice gives S_ii in dB + Smith chart. The S matrix of all ports is always saved |
| `<far_field>` | `name`, `port`, `frequency`, `resolution` [deg] | directivity polar cuts (+ a rotatable 3D pattern in the GUI) + CSV of E_theta, E_phi |
| `<near_field>` | `name`, `port`, `frequency`, `x`, `y`, `z`, `resolution` [mm] | \|E\| vector map (heatmap + direction arrows) + CSV of Ex, Ey, Ez |

Monitor rules: the port must exist, the frequency must be a sweep point, a near field is a plane
(exactly one constant axis) inside the air region, and the grid sizes are limited.
Fields are normalized to 1 W incident power at the excited port.

An S parameters monitor, here S11 (return loss + Smith chart) and S21 (port p2 receiving, p1 excited):
```xml
<monitors>
    <s_params>
        <port> p1 </port>
        <port> p1 </port>
    </s_params>
    <s_params>
        <port> p2 </port>
        <port> p1 </port>
    </s_params>
</monitors>
```

A far field monitor, here the pattern at 3 GHz with p1 excited, on a 2 degree grid:
```xml
<far_field>
    <name> ff_3 </name>
    <port> p1 </port>
    <frequency> 3 </frequency>
    <resolution> 2 </resolution>
</far_field>
```

A near field monitor, here a z plane 1 mm above the top copper of a `{sub_h}` thick board, 90 x 185 mm,
at 6 GHz with p1 excited, on a 1 mm grid:
```xml
<near_field>
    <name> nf_6 </name>
    <port> p1 </port>
    <frequency> 6 </frequency>
    <x> [-45, 45] </x>
    <y> [-5, 180] </y>
    <z> {sub_h} + 1 </z>
    <resolution> 1 </resolution>
</near_field>
```
All monitors go inside one `<monitors>` block.

## 4. Gerber export

`<gerber>` writes one Gerber X2 file per copper layer, the board outline, and a production README into
`Outputs\gerber\` as `<project>-<layer>.gbr`, `<project>-outline.gbr` and `README.md`.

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

## 5. Materials

`materials\materials.xml`, shared by all projects: `PEC` (perfect conductor), `copper` (lossy sheet, flat boxes
only), `air`, `FR4` (er 4.4), `RO4350B` (er 3.66).
Add your own there; dielectrics are lossless for now. For a resistor, use an `<impedance>`.
