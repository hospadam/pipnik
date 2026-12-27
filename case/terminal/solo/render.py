"""Blender 5. Supply a portrait 320x480 Pipnik screenshot after --."""

import bpy as b
from pathlib import Path
from mathutils import Vector, Matrix
from math import radians, sin, cos
import sys

here = Path(__file__).parent
b.ops.wm.read_factory_settings(use_empty=True)
sc = b.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 24
sc.cycles.use_denoising = True
sc.render.resolution_x = 1050
sc.render.resolution_y = 1050
sc.world = b.data.worlds.new("studio")
sc.world.color = (0.58, 0.62, 0.68)
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"


def mat(name, color):
    m = b.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    shader = m.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = 0.56
    m.roughness = 0.55
    return m


cream = mat("Biscuit", (0.88, 0.73, 0.52))
coal = mat("Ink", (0.055, 0.063, 0.074))
key = mat("Tangerine", (0.99, 0.135, 0.016))
T = Matrix.Translation
R = Matrix.Rotation
# Right-handed placement using local -z for depth.
variant = sys.argv[-2]
tilt = {"upright": 0, "reclined": 30}.get(variant, 14)
pose = T((0, -30, 44)) @ R(radians(76), 4, "X") @ T((0, 81, 0))
axle = R(radians(90), 4, "Z") @ R(radians(90), 4, "X")
metal = mat("Steel", (0.32, 0.31, 0.28))
blue = mat("Midnight", (0.029, 0.053, 0.076))
if variant == "pool":
    cream = mat("Pool", (0.18, 0.58, 0.55))
    key = mat("Lemon", (0.99, 0.56, 0.025))
if variant == "night":
    cream = mat("Indigo", (0.068, 0.102, 0.225))
    key = mat("Lime", (0.68, 0.94, 0.07))
    blue = mat("Ivory", (0.88, 0.79, 0.61))


def part(name, m, matrix, flip=None):
    b.ops.wm.stl_import(filepath=str(here / "print" / (name + ".stl")))
    o = b.context.object
    if flip:
        o.data.transform(Matrix.Diagonal(flip))
        o.data.flip_normals()
    o.matrix_world = matrix
    o.data.materials.append(m)
    bevel = o.modifiers.new("Soft edges", "BEVEL")
    bevel.width = 0.15
    bevel.segments = 4
    bevel.use_clamp_overlap = True
    bevel.angle_limit = 0.65
    o.modifiers.new("Normals", "WEIGHTED_NORMAL")


part("01-front", cream, pose, (1, 1, -1, 1))
part("02-back", cream, pose @ T((0, 0, -32)), (1, -1, 1, 1))
part("03-dock", blue, Matrix.Identity(4))


def panel(w, h, y, z, m):
    b.ops.mesh.primitive_plane_add()
    o = b.context.object
    o.matrix_world = pose @ T((0, y, -z)) @ Matrix.Diagonal((w / 2, h / 2, 1, 1))
    o.data.materials.append(m)


panel(54.5, 83, 0, 1.6, mat("Glass", (0.004, 0.004, 0.008)))
screen = mat("Pip", (0.1, 0.1, 0.1))
screen.use_nodes = True
nodes = screen.node_tree.nodes
tex = nodes.new("ShaderNodeTexImage")
tex.image = b.data.images.load(sys.argv[-1])
em = nodes.new("ShaderNodeEmission")
em.inputs[1].default_value = 1.25
screen.node_tree.links.new(tex.outputs[0], em.inputs[0])
screen.node_tree.links.new(em.outputs[0], nodes["Material Output"].inputs[0])
panel(48.96, 73.44, 2.63, 1.57, screen)
lead = b.data.curves.new("USB cable", "CURVE")
lead.dimensions = "3D"
lead.bevel_depth = 3
lead.bevel_resolution = 5
curve = lead.splines.new("POLY")
path = (
    [(0, -20, 44)]
    + [
        (0, -7.1 + 17.6 * cos(radians(t)), 4.5 + 17.6 * (1 + sin(radians(t))))
        for t in range(166, 271, 2)
    ]
    + [(0, 55, 4.5), (0, 72, 3), (0, 220, 3)]
)
curve.points.add(len(path) - 1)
for pt, v in zip(curve.points, path):
    pt.co = (*v, 1)
cable = b.data.objects.new("Straight USB-C", lead)
sc.collection.objects.link(cable)
lead.materials.append(mat("Cable", (0.022, 0.022, 0.022)))
if variant != "underside":
    b.ops.mesh.primitive_plane_add(size=20000, location=(0, 0, -0.02))
    b.context.object.data.materials.append(mat("Desk", (0.49, 0.50, 0.46)))
else:
    b.ops.object.light_add(type="AREA", location=(50, -30, -200))
    b.context.object.data.energy = 900000
    b.context.object.data.size = 150
    b.context.object.rotation_euler = (radians(180), 0, 0)


def aim(o):
    o.rotation_euler = (
        (Vector((0, 0, 5 if variant == "underside" else 91)) - o.location)
        .to_track_quat("-Z", "Y")
        .to_euler()
    )


for xyz, power, size in [
    ((-130, -180, 320), 1250000, 175),
    ((120, 160, 245), 950000, 115),
]:
    b.ops.object.light_add(type="AREA", location=xyz)
    lamp = b.context.object
    lamp.data.energy = power
    lamp.data.shape = "DISK"
    lamp.data.size = size
    aim(lamp)
views = {
    "underside": (40, 100, -310),
    "rear": (-235, 410, 250),
    "profile": (460, -100, 224),
    "front": (0, -470, 204),
}
b.ops.object.camera_add(
    location=views.get(
        "profile" if variant in ("upright", "reclined") else variant, (245, -435, 240)
    )
)
sc.camera = b.context.object
sc.camera.data.lens = 76
sc.camera.data.clip_end = 20000
aim(sc.camera)
sc.render.filepath = str(here / (variant + ".png"))
b.ops.render.render(write_still=True)
