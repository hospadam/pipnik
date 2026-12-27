# /// script
# requires-python = ">=3.11"
# dependencies = ["manifold3d>=3.3", "trimesh>=4", "numpy", "scipy"]
# ///
"""Mini terminal. Millimetres. Board origin at PCB centre, y up, z into the housing."""

from pathlib import Path
from math import sin, cos, radians, sqrt
import trimesh
from manifold3d import Manifold as M

OUT = Path(__file__).parent / "print"
OUT.mkdir(exist_ok=True)


def box(w, h, a, b, x=0, y=0):
    return M.cube((w, h, b - a), True).translate((x, y, (a + b) / 2))


def pin(x, y, r, a, b):
    return M.cylinder(b - a, r, quality=48).translate((x, y, a))


def rounded(w, h, r, a, b, x=0, y=0):
    return M.batch_hull(
        [
            pin(x + i * (w / 2 - r), y + j * (h / 2 - r), r, a, b)
            for i in (-1, 1)
            for j in (-1, 1)
        ]
    )


def save(name, m):
    raw = m.to_mesh()
    t = trimesh.Trimesh(raw.vert_properties[:, :3], raw.tri_verts)
    assert t.is_volume and t.body_count == 1, name
    t.apply_translation([0, 0, -t.bounds[0, 2]])
    t.export(OUT / (name + ".stl"))
    print(name, t.extents.round(2), round(t.volume / 1000), "ml")


# ES3C35P drawing. The visible aperture starts 10.9 mm below the board top.
cy = 50.75 - 10.9 - 74.44 / 2
window = rounded(51.6, 76.2, 1.4, -1, 4, 0, cy)


# All load-bearing parts print on their broadest surface.


def loft(w, h, r, x, y, levels):
    return M.batch_hull(
        [rounded(w - 2 * d, h - 2 * d, r - d, a, b, x, y) for a, b, d in levels]
    )


def shell(a, b):
    layers = (
        [(0, 0.05, 3.6), (2, 2.05, 1.6), (4, 4.05, 0.45), (6, 12.3, 0), (12.9, 13, 0.7)]
        if a == 0
        else [
            (13, 13.1, 0.7),
            (13.7, 25, 0),
            (28, 28.1, 0.6),
            (30, 30.1, 1.8),
            (31.95, 32, 3.8),
        ]
    )
    return loft(78, 140, 17, 0, -11, layers)


face = shell(0, 13) - loft(72, 134, 14, 0, -11, [(1.6, 1.65, 2.6), (5, 15, 0)]) - window
# Outer ledge of the lens seats against the face, with 4.2 mm to front of PCB.
for x in (-23.95, 23.95):
    for y in (-47.25, 47.25):
        face += pin(x, y, 3.05, 1.4, 5.8)
        face += pin(x, y, 1.28, 5.6, 10.6)
        face += M.cylinder(0.6, 1.28, 0.78, quality=48).translate((x, y, 10.6))
# Slim back, service holes only. USB exits through the bottom..
back = shell(13, 32) - loft(72, 134, 14, 0, -11, [(12, 26, 0), (29.55, 29.6, 3)])
for x in (-13.7, 13.7):
    back -= pin(x, -47.49, 3, 28, 34)
for x in range(-20, 21, 5):
    back -= rounded(2.6, 10, 1.25, 28, 34, x, 46)

# Stand-offs stop just behind the PCB. Pins face into clearance bores.
for x in (-23.95, 23.95):
    for y in (-47.25, 47.25):
        back += pin(x, y, 2.85, 7.75, 30)
        back -= pin(x, y, 1.65, 7, 13)
# Open slot from the USB socket to the bottom edge, across both halves.
slot = box(23, 38, 3.2, 20, 0, -72)
face -= slot
back -= slot
# Side cooling fins on the rear shell.
for i in range(6):
    back -= (
        rounded(10, 2, 0.95, -42, 42, 0, 31 - 4 * i)
        .rotate((0, 90, 0))
        .translate((0, 0, 22))
    )


# Round ventilation ports.
for j in range(5):
    for i in range(12 - (j % 2)):
        x = -8 + i * 2.95 + (j % 2) * 1.475
        if j in (0, 4) and i in (0, 11):
            continue
        face -= pin(x, -60 + 2.55 * (j - 2), 0.92, -1, 3)

# Recessed cat medallion, integral to the shell.
face -= pin(-21, -62, 10, -1, 0.6) - pin(-21, -62, 8.7, -2, 1)
rows = [
    "100000001",
    "110000011",
    "111111111",
    "111111111",
    "110111011",
    "110111011",
    "111111111",
    "011111110",
]
for row, line in enumerate(rows):
    for col, v in enumerate(line):
        if v == "1":
            face -= box(1.24, 1.04, -1, 0.6, -21 + (col - 4) * 1.2, -62 + 3.5 - row)


face -= rounded(64, 89, 8, -1, 0.6, 0, cy) - rounded(61, 86, 6.5, -2, 1, 0, cy)
# Inlaid five-row logotype and three diagonal racing stripes.
glyphs = {
    "P": [6, 5, 6, 4, 4],
    "I": [7, 2, 2, 2, 7],
    "N": [17, 25, 21, 19, 17],
    "K": [5, 5, 6, 5, 5],
}
xpos = -26
for ch in "PIPNIK":
    width = 5 if ch == "N" else 3
    for row, bits in enumerate(glyphs[ch]):
        for j in range(width):
            if bits & (1 << (width - 1 - j)):
                face -= box(0.87, 0.87, -1, 0.6, xpos + 0.85 * j, 53.5 - 0.85 * row)
    xpos += 0.85 * (width + 1)
for i in range(3):
    face -= M.batch_hull(
        [
            box(3.6, 0.2, -1, 0.6, 12 + i * 5, 49.8),
            box(3.6, 0.2, -1, 0.6, 14 + i * 5, 53.6),
        ]
    )


# The dock is a pair of open-ended channels on a single, flat plinth.
# Keep the wide end of both channels open for insertion with the cable attached.
def desk(m):
    return (
        m.mirror((0, 0, 1))
        .translate((0, 81, 0))
        .rotate((76, 0, 0))
        .translate((0, -30, 44))
    )


def sides(m):
    return m + m.mirror((1, 0, 0))


# Front and rear rails plus an outer web. A rounded entrance eases insertion.
def rail(z, top):
    cross = M.batch_hull(
        [
            box(11.5, top + 135, z, z + 5.2, 37.25, (top - 135) / 2),
            rounded(11.5, 14, 5.65, z, z + 5.2, 37.25, top),
        ]
    )
    return cross


web = box(3.65, 106, -2, 34, 41.175, -82)
# The side web has a sloping top from the short toe to the longer spine.
web += M.batch_hull(
    [box(3.65, 10, -2, 34, 41.175, -34), box(3.65, 10, 29, 34, 41.175, 9)]
)
channel = rail(-5.5, -31) + rail(32.3, 13) + web
# Both ledges engage the flat portion of the bottom, away from the USB opening.
channel += box(28, 9, -2, 34, 29, -85.5)
# Support the ledge down to the sole.
channel += box(28, 45, -5.5, 34, 29, -111)
sample = desk(channel) ^ box(14, 55, 50, 61, 37, -9)
# Slots run up both cheeks. Their short spans bridge across the printer layers.
for depth, high in [(6, -32), (16, -20), (26, -8)]:
    slot = rounded(5.5, high + 69, 2.7, 35, 48, 0, (high - 69) / 2)
    channel -= slot.rotate((0, 90, 0)).translate((0, 0, depth))
base = loft(102, 108, 17, 0, 0, [(0, 0.1, 2), (2, 8, 0), (11.9, 12, 3)])
# Hide the elbow behind the front sill and the back wall. Keep the bottom
# accessible so only the device plug passes through, regardless of host plug size.
sill = box(33, 50, -5.5, -1, 0, -106.4) + box(33, 50, 29, 34, 0, -106.4)
dock = base + (desk(sides(channel) + sill) ^ box(120, 120, 4, 155))
feed = rounded(26, 24, 3, -1, 13, 0, -24)
groove = box(12, 76, -1, 9, 0, 22)
dock -= feed + groove
# Verify the opening with a straight plug, including the downward strain relief.
plug = box(18, 32, 4.2, 16, 0, -66.75) + pin(0, 0, 3, 0, 14).rotate(
    (90, 0, 0)
).translate((0, -82.75, 10))
board = box(54.5, 101.5, 5.8, 7.4) + box(54.5, 83, 1.6, 5.8)
for x in (-23.95, 23.95):
    for y in (-47.25, 47.25):
        board -= pin(x, y, 1.65, 5, 8)


def clear(a, b):
    overlap = a ^ b
    assert overlap.volume() < 0.001, (overlap.volume(), overlap.bounding_box())


clear(face, back)
for part in [face, back]:
    clear(part, board + plug)
    for lift in (0, 1, 10, 40, 85, 105):
        clear(dock, desk(part.translate((0, lift, 0))))
clear(dock, desk(plug))
# A 6 mm flexible lead curves from the end of the strain relief into the sole.
theta = radians(14)
y0 = -30 - 15.75 * sin(theta) + 10 * cos(theta)
z0 = 44 - 15.75 * cos(theta) - 10 * sin(theta)
radius = (z0 - 4.5) / (1 + sin(theta))
yc = y0 + radius * cos(theta)
points = [
    (0, yc + radius * cos(radians(t)), 4.5 + radius * (1 + sin(radians(t))))
    for t in range(166, 271, 4)
] + [(0, 65, 4.5)]
balls = [M.sphere(3.15, 24).translate(pt) for pt in points]
for a, b in zip(balls, balls[1:]):
    clear(dock, M.batch_hull([a, b]))
# Test threading the plug vertically through the sole before assembly.
clear(dock, box(18, 11.8, -1, 80, 0, -23))
print("Cable bend radius", round(radius, 1))
save("test-rail", sample)
save("01-front", face)
save("02-back", back.rotate((180, 0, 0)))
save("03-dock", dock)
save("test-seat", face ^ box(60, 106, -1, 12))
save("test-socket", (back ^ box(10, 10, 6, 32, 23.95, 47.25)).rotate((180, 0, 0)))
