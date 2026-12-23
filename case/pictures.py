"""Draws the pictures in README.md with Blender. You only need this after changing the case or the screens.

    /Applications/Blender.app/Contents/MacOS/Blender -b -P case/pictures.py              all of them
    /Applications/Blender.app/Contents/MacOS/Blender -b -P case/pictures.py -- nose cloud   just these
    /Applications/Blender.app/Contents/MacOS/Blender -b -P case/pictures.py -- page      the rocket in web/page

It takes the parts that rocket.py exported to build/, and the screens from the meter's own code
(scripts/preview.py, which has to have been run once).
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'guide')
PAGE = os.path.join(HERE, '..', 'web', 'page')
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'scripts')]
import preview  # noqa: E402
import rocket as R  # noqa: E402

demo = preview.demo
WHITE, RED, DARK, BOARD, CABLE = 'ECEAE5', 'D2302E', '333845', '20304E', '4A4F5C'
COLORS = dict(hull=WHITE, cloud=WHITE, clip=DARK, tray=WHITE, nose=RED, fin_left=RED, fin_right=RED, fin_rear=RED, bell=DARK, panel=DARK,
              meter=BOARD, test_piece=WHITE)
FINS = ('fin_left', 'fin_right', 'fin_rear')
BODY = ('hull', *FINS)
SHIP = (*BODY, 'nose', 'panel', 'clip', 'meter')
PAPER, NIGHT, BLUE, ORANGE = 'B7C2DA', '10142C', '1F5BFF', 'FF7A1F'
# Where the lamps are, seen from the camera, with how strong they are, how large, and their colour.
STUDIO = (((-300, -350, 420), 1.5e6, 220, 'FFFFFF'), ((380, -200, 200), 0.5e6, 260, 'FFFFFF'))
SUNSET = (((-280, -420, 260), 0.42e6, 260, 'D5DCFF'), ((330, 30, 30), 2.1e6, 160, 'FF9A66'), ((-260, 240, 240), 0.8e6, 200, '8F86FF'))
PLUG_Y, PLUG_Z = R.GLASS + R.TO_BACK + 1.7, 26.0         # middle and lower end of the plug in the meter's model


# ---------------------------------------------------------------- materials and shapes
def linear(color):
    def one(v):
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return tuple(one(int(color[i:i + 2], 16) / 255) for i in (0, 2, 4)) + (1,)


def plastic(color, shine=0.45):
    m = bpy.data.materials.new('plastic')
    m.use_nodes = True
    look = m.node_tree.nodes['Principled BSDF']
    look.inputs['Base Color'].default_value = linear(color)
    look.inputs['Roughness'].default_value = shine
    return m


def light(color, strength):
    m = bpy.data.materials.new('light')
    m.use_nodes = True
    n = m.node_tree.nodes
    glow = n.new('ShaderNodeEmission')
    glow.inputs['Color'].default_value = linear(color)
    glow.inputs['Strength'].default_value = strength
    m.node_tree.links.new(glow.outputs[0], n['Material Output'].inputs['Surface'])
    return m


def lit_from_inside(color, strength):
    """White plastic that glows, the most in the middle."""
    m = plastic(WHITE)
    n, link = m.node_tree.nodes, m.node_tree.links.new
    where, flat, far, falls = (n.new('ShaderNode' + k) for k in ('TexCoord', 'VectorMath', 'VectorMath', 'MapRange'))
    flat.operation, flat.inputs[1].default_value, far.operation = 'MULTIPLY', (1, 1, 0.6), 'LENGTH'
    link(where.outputs['Object'], flat.inputs[0])
    link(flat.outputs[0], far.inputs[0])
    link(far.outputs['Value'], falls.inputs['Value'])
    for name, v in {'From Min': 14, 'From Max': 34, 'To Min': strength, 'To Max': strength * 0.18}.items():
        falls.inputs[name].default_value = v
    link(falls.outputs[0], n['Principled BSDF'].inputs['Emission Strength'])
    n['Principled BSDF'].inputs['Emission Color'].default_value = linear(color)
    return m


def picture(lines, strength=1.0):
    """What the meter shows after these messages, as a material."""
    w, h, rows = preview.shots(0, lines + [preview.SHOT])[-1]
    pixels = np.ones((h, w, 4), np.float32)
    pixels[..., :3] = np.frombuffer(b''.join(rows), np.uint8).reshape(h, w, 3)[::-1] / 255
    image = bpy.data.images.new('screen', w, h)
    image.pixels.foreach_set(pixels.ravel())
    m = light(WHITE, strength)
    texture = m.node_tree.nodes.new('ShaderNodeTexImage')
    texture.image, texture.interpolation = image, 'Closest'
    m.node_tree.links.new(texture.outputs[0], m.node_tree.nodes['Emission'].inputs['Color'])
    return m


def scene_of(name):
    """A made-up situation for the screen."""
    return demo.scenes(preview.NOW)[name]


class Stage:
    """The objects of one picture."""

    def __init__(self):
        self.things = []

    def put(self, thing, material, at=Matrix()):
        thing.data.materials.clear()
        thing.data.materials.append(material)
        thing.matrix_world = at @ thing.matrix_world
        self.things.append(thing)
        return thing

    def parts(self, names, up=0.0, turn=0.0, move=(0, 0, 0), material=None):
        at = Matrix.Translation(Vector(move) + Vector((0, 0, up))) @ Matrix.Rotation(math.radians(turn), 4, 'Z')
        for name in names:
            self.put(part(name), material or plastic(COLORS[name], 0.25 if name == 'meter' else 0.45), at)

    def flat(self, points, faces, material, up=0.0, uv=None):
        mesh = bpy.data.meshes.new('flat')
        mesh.from_pydata(points, [], faces)
        if uv:
            layer = mesh.uv_layers.new()
            for loop, at in zip(layer.data, uv):
                loop.uv = at
        thing = bpy.data.objects.new('flat', mesh)
        bpy.context.collection.objects.link(thing)
        return self.put(thing, material, Matrix.Translation((0, 0, up)))

    def screen(self, material, up=0.0):
        w, low, high = R.LIT
        y = R.GLASS - 0.03
        self.flat([(-w / 2, y, low), (w / 2, y, low), (w / 2, y, high), (-w / 2, y, high)], [(0, 1, 2, 3)], material, up, [(0, 0), (1, 0), (1, 1), (0, 1)])

    def front_lights(self, color, strength, pip=True, up=0.0):
        """The hidden lights in the front of the hull."""
        y, shine = R.FACE - 0.04, light(color, strength)
        for s in (-1, 1):
            for z in R.SPOTS:
                self.flat([(s * R.SPOT_X + R.SPOT_R * math.cos(a), y, z + R.SPOT_R * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 28)[:-1]],
                          [tuple(range(27))], shine, up)
        if pip:
            right = [(x, y, z) for x, z in R.CHEEK + R.EAR]
            self.flat(right + [(-x, y, z) for x, y, z in right[:0:-1]], [tuple(range(2 * len(right) - 1))], shine, up)
            for s in (-1, 1):
                self.flat([(s * R.EYES['x'] + 0.6 * math.cos(a), y - 0.03, R.EYES['z'] + 0.75 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 20)[:-1]],
                          [tuple(range(19))], plastic('6A6A70'), up)

    def tube(self, points, radius, material):
        """A smooth tube through these points."""
        curve = bpy.data.curves.new('tube', 'CURVE')
        curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.use_fill_caps, curve.resolution_u = '3D', radius, 6, True, 16
        line = curve.splines.new('BEZIER')
        line.bezier_points.add(len(points) - 1)
        for p, at in zip(line.bezier_points, points):
            p.co, p.handle_left_type, p.handle_right_type = at, 'AUTO', 'AUTO'
        thing = bpy.data.objects.new('tube', curve)
        bpy.context.collection.objects.link(thing)
        self.put(thing, material)

    def arrow(self, *points, thick=1.0):
        material = light(BLUE, 1)
        points = [Vector(p) for p in points]
        way = (points[-1] - points[-2]).normalized()
        self.tube([*points[:-1], points[-1] - way * thick * 2], thick, material)
        bpy.ops.mesh.primitive_cone_add(vertices=40, radius1=thick * 2.6, radius2=0, depth=thick * 5)
        head = bpy.context.object
        head.matrix_world = Matrix.Translation(points[-1]) @ way.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        self.put(head, material)

    def turning(self, z, radius, start, stop, thick=1.0):
        """An arrow round the middle, from one angle to another. Clockwise seen from above goes down."""
        self.arrow(*[(radius * math.cos(math.radians(a)), radius * math.sin(math.radians(a)), z) for a in np.linspace(start, stop, 12)], thick=thick)

    def plug(self, x, y, z):
        """A USB-C plug pointing up: its body starts at this place."""
        def block(w, d, low, high, color):
            bpy.ops.mesh.primitive_cube_add(size=1)
            b = bpy.context.object
            b.matrix_world = Matrix.Translation((x, y, z + (low + high) / 2)) @ Matrix.Diagonal((w, d, high - low, 1))
            bevel = b.modifiers.new('round', 'BEVEL')
            bevel.width, bevel.segments = 0.16, 5
            self.put(b, plastic(color, 0.4))
        block(12.4, 7.4, 0, 16, CABLE)
        block(8.3, 2.4, 16, 22.5, 'B9BEC8')

    def clear(self):
        for thing in self.things:
            bpy.data.objects.remove(thing)


originals = {}


def part(name):
    if name not in originals:
        bpy.ops.wm.stl_import(filepath=os.path.join(HERE, 'build', name + '.stl'))
        original = bpy.context.selected_objects[0]
        if name == 'meter':       # without the plug, which is only there for the checks
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.separate(type='LOOSE')
            bpy.ops.object.mode_set(mode='OBJECT')
            pieces = list(bpy.context.selected_objects)
            plug = min(pieces, key=lambda o: min(v.co.z for v in o.data.vertices))
            pieces.remove(plug)
            bpy.data.objects.remove(plug)
            bpy.ops.object.select_all(action='DESELECT')
            for p in pieces:
                p.select_set(True)
            bpy.context.view_layer.objects.active = original = pieces[0]
            bpy.ops.object.join()
        bpy.context.view_layer.objects.active = original
        bpy.ops.object.shade_auto_smooth(angle=math.radians(25))
        original.hide_render = True
        originals[name] = original
    copy = originals[name].copy()
    copy.data = copy.data.copy()
    copy.hide_render = False
    bpy.context.collection.objects.link(copy)
    return copy


# ---------------------------------------------------------------- the camera
def prepare():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    gpu = bpy.context.preferences.addons['cycles'].preferences
    gpu.compute_device_type = 'METAL'
    gpu.get_devices()
    for d in gpu.devices:
        d.use = True
    scene.cycles.device, scene.cycles.use_denoising = 'GPU', True
    scene.view_settings.view_transform = 'Standard'
    scene.render.image_settings.file_format, scene.render.image_settings.quality = 'JPEG', 88
    # The camera sees the plain colour behind the parts; what falls on them is weaker.
    scene.world = bpy.data.worlds.new('world')
    scene.world.use_nodes = True
    n, link = scene.world.node_tree.nodes, scene.world.node_tree.links.new
    seen, ray, either = n.new('ShaderNodeBackground'), n.new('ShaderNodeLightPath'), n.new('ShaderNodeMixShader')
    seen.name = 'Seen'
    link(ray.outputs['Is Camera Ray'], either.inputs[0])
    link(n['Background'].outputs[0], either.inputs[1])
    link(seen.outputs[0], either.inputs[2])
    link(either.outputs[0], n['World Output'].inputs['Surface'])
    camera = bpy.data.cameras.new('camera')
    camera.type, camera.clip_end = 'ORTHO', 5000
    scene.camera = bpy.data.objects.new('camera', camera)
    scene.collection.objects.link(scene.camera)


def shoot(name, at, wide, side=-25, above=16, size=(960, 760), paper=PAPER, ambient=0.6, lamps=1.0, samples=40, path=None, lights=STUDIO):
    """`side` and `above` say where the camera is, in degrees; `wide` is how much fits in from left to right."""
    scene = bpy.context.scene
    a, b = math.radians(side), math.radians(above)
    way = Vector((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)))
    scene.camera.location = Vector(at) + way * 600
    scene.camera.rotation_euler = (-way).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.ortho_scale = wide * max(1, size[1] / size[0])
    background = scene.world.node_tree.nodes['Background'].inputs
    background[0].default_value, background[1].default_value = linear(paper), ambient
    scene.world.node_tree.nodes['Seen'].inputs[0].default_value = linear(paper)
    hung = []
    for spot, energy, across, color in lights:
        bulb = bpy.data.lights.new('lamp', 'AREA')
        bulb.energy, bulb.size, bulb.color = energy * lamps, across, linear(color)[:3]
        lamp = bpy.data.objects.new('lamp', bulb)
        lamp.location = Matrix.Rotation(a, 4, 'Z') @ Vector((*spot[:2], spot[2] if above > -10 else -spot[2]))
        lamp.rotation_euler = (Vector((0, 0, 50)) - lamp.location).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(lamp)
        hung.append(lamp)
    scene.cycles.samples = samples
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = path or os.path.join(OUT, name + '.jpg')
    bpy.ops.render.render(write_still=True)
    for lamp in hung:
        bpy.data.objects.remove(lamp)


# ---------------------------------------------------------------- the pictures
def fins(s):
    s.parts(['hull', 'fin_right', 'fin_rear'])
    s.parts(['fin_left'], move=(-17, 0, R.DROP))
    s.arrow((-60, R.FIN_Y, 101), (-38, R.FIN_Y, 101))
    s.arrow((-62, R.FIN_Y, 74), (-62, R.FIN_Y, 58))
    return dict(at=(-12, 0, 62), wide=122, side=-14, above=14)


def frame(s):
    s.parts(['panel'])
    s.parts(['meter'], move=(0, 31, 0))
    s.arrow((0, 14, 93), (0, -6, 93), thick=0.68)
    return dict(at=(0, 4, 69), wide=78, side=119, above=18, size=(960, 760))


def cable(s):
    s.parts(['cloud'])
    s.parts(['bell'], up=16)
    s.parts(BODY, up=40)
    s.tube([(4, 74, 2), (2, 48, 2.6), (0, 26, 3), (0, 6, 9), (0, PLUG_Y + 1, 24), (0, PLUG_Y, 60), (0, PLUG_Y, 142)], 1.7, plastic(CABLE))
    s.plug(0, PLUG_Y, 141)
    s.arrow((17, PLUG_Y, 142), (17, PLUG_Y, 162))
    return dict(at=(0, 12, 80), wide=176, side=62, above=13, size=(960, 960))


def clip(s):
    s.parts(['meter', 'panel'])
    s.parts(['clip'], move=(0, 28, 0))
    s.arrow((0, 25, 91), (0, 1, 91), thick=0.7)
    return dict(at=(0, 10, 69), wide=75, side=126, above=19, size=(960, 900))


def lower(s):
    s.parts(BODY)
    s.parts(['panel', 'meter', 'clip'], up=46)
    s.screen(picture(scene_of('parked')), up=46)
    s.tube([(0, PLUG_Y, 40), (0, PLUG_Y, 78)], 1.7, plastic(CABLE))
    s.plug(0, PLUG_Y, 73.8)
    s.arrow((25, 0, 146), (25, 0, 122))
    return dict(at=(0, 0, 84), wide=150, side=-24, above=18, size=(960, 860))


def nose(s):
    s.parts([*BODY, 'panel', 'clip', 'meter'])
    s.screen(picture(scene_of('parked')))
    s.parts(['nose'], up=22, turn=R.TWIST)
    s.turning(118, 30, -40, -140)
    return dict(at=(0, 0, 91), wide=160, side=-14, above=20, size=(960, 860))


def cloud(s):
    s.parts(['cloud', 'bell'])
    s.parts(SHIP, up=24, turn=R.TWIST)
    turned = Matrix.Rotation(math.radians(R.TWIST), 4, 'Z')
    s.screen(picture(scene_of('parked')), up=24)
    s.things[-1].matrix_world = turned @ s.things[-1].matrix_world
    s.turning(44, 41, -30, -130)
    s.tube([(4, 74, 2), (2, 48, 2.6), (0, 26, 3), (0, 6, 9), (0, 0, 20)], 1.7, plastic(CABLE))
    return dict(at=(0, 4, 74), wide=162, side=-18, above=20, size=(960, 960))


def coins(s):
    lift = 34
    s.parts([*SHIP, 'bell', 'cloud'], up=lift)
    s.screen(picture(scene_of('parked')), up=lift)
    s.parts(['tray'])
    for side in (-1, 1):
        for i in range(3):
            bpy.ops.mesh.primitive_cylinder_add(vertices=90, radius=10.6, depth=1.85)
            s.put(bpy.context.object, plastic('C3C6CC', 0.28), Matrix.Translation((side * R.COINS['x'], R.COINS['y'], R.COINS['floor'] + 1 + i * 1.95)))
    s.tube([(4, 74, lift + 2), (2, 48, lift + 2.6), (0, 26, lift + 3), (0, 6, lift + 9), (0, 0, lift + 20)], 1.7, plastic(CABLE))
    s.arrow((-40, -14, 34), (-40, -14, 12))
    s.arrow((40, -14, 34), (40, -14, 12))
    return dict(at=(0, 0, 66), wide=176, side=-16, above=26, size=(960, 960))


def button(s):
    whole(s, scene_of('parked'))
    s.arrow((-62, R.FIN_Y, 47), (-37, R.FIN_Y, 47))
    s.arrow((62, R.FIN_Y, 47), (37, R.FIN_Y, 47))
    return dict(at=(0, 0, 61), wide=176, side=0, above=8)


def test(s):
    s.parts(['test_piece'])
    s.parts(['meter', 'panel', 'clip'], up=12)
    s.screen(picture(scene_of('parked')), up=12)
    s.arrow((-22, -10, 96), (-22, -10, 78), thick=0.7)
    return dict(at=(0, -8, 72), wide=94, side=-35, above=18, size=(960, 760))


def whole(s, lines, glow=None, strength=1.0):
    """The finished rocket. `glow` is the colour of its light."""
    screen = picture(lines)
    s.parts([*SHIP, 'bell'])
    s.parts(['cloud'], material=lit_from_inside(glow, strength) if glow else None)
    s.screen(screen)
    s.tube([(9, 90, 1.8), (4, 60, 1.8), (0, 34, 2.2), (0, 20, 3)], 1.7, plastic(CABLE))
    if glow:
        s.front_lights(glow, 1.4 * strength)


def trio(s):
    """What the light says: nothing is running, agents are working, one needs you."""
    for x, name, glow, strength in ((-92, 'parked', None, 1), (0, 'pair', ORANGE, 1), (92, 'ask', BLUE, 1.3)):
        before = len(s.things)
        whole(s, scene_of(name), glow, strength)
        if glow:
            lamp = bpy.data.lights.new('below', 'POINT')
            lamp.energy, lamp.color, lamp.shadow_soft_size = 9000 * strength, linear(glow)[:3], 12
            thing = bpy.data.objects.new('below', lamp)
            bpy.context.collection.objects.link(thing)
            thing.location = (0, -44, 12)
            s.things.append(thing)
        for thing in s.things[before:]:
            thing.matrix_world = Matrix.Translation((x, 0, 0)) @ thing.matrix_world
    s.flat([(-900, -900, -0.05), (900, -900, -0.05), (900, 900, -0.05), (-900, 900, -0.05)], [(0, 1, 2, 3)], plastic('2A2F4E', 0.35))
    return dict(at=(0, 0, 58), wide=290, side=0, above=9, size=(2000, 1040), paper=NIGHT, ambient=0.9, lamps=0.5, samples=96)


# ---------------------------------------------------------------- the rocket in the web page
def page():
    """In three layers. The first has holes for the screen and the side fins, as the page has a screen of its own to show there, and
    squeezes the fins. Those are the second one. The third is what a white light in the cloud adds, for the page to give a colour."""
    side_fins, look = ('fin_left', 'fin_right'), bpy.context.scene.render
    wide, high, middle = 76, 134, 59.6
    for name in ('rocket', 'fins', 'glow'):
        s, lit = Stage(), name == 'glow'
        s.parts([p for p in SHIP if p not in side_fins] + ['bell'])
        s.parts(['cloud'], material=lit_from_inside('FFFFFF', 1) if lit else None)
        others = list(s.things)
        s.parts(side_fins)
        s.screen(plastic('000000'))
        *fins, screen = s.things[len(others):]
        if lit:
            s.front_lights('FFFFFF', 1.4)
        for thing in others:
            thing.visible_camera = name != 'fins'
        for thing in fins:
            thing.is_holdout = name == 'rocket'
        screen.is_holdout = name == 'rocket'
        screen.visible_camera = name != 'fins'
        look.film_transparent = not lit
        look.image_settings.file_format, look.image_settings.color_mode, look.image_settings.quality = 'WEBP', 'RGB' if lit else 'RGBA', 90
        shoot(name, at=(0, 0, middle), wide=wide, side=0, above=9, size=(wide * 10, high * 10), paper='000000' if lit else '4A4684',
              ambient=0 if lit else 0.8, lights=() if lit else SUNSET, samples=160, path=os.path.join(PAGE, name + '.webp'))
        s.clear()
    # Where the page has to put its screen, in percent of the picture.
    b, (w, low, top) = math.radians(9), R.LIT
    up = lambda z: 50 - (math.sin(b) * R.GLASS + math.cos(b) * (z - middle)) / high * 100
    print('left %.3f%%, top %.3f%%, width %.3f%%, height %.3f%%' % (50 - w / wide * 50, up(top), w / wide * 100, up(low) - up(top)))


def one_part(name, **view):
    def draw(s):
        s.parts([name])
        return dict(dict(side=-30, above=24, size=(480, 400), samples=32), **view)
    return draw


PICTURES = dict(
    trio=trio, fins=fins, frame=frame, cable=cable, clip=clip, lower=lower, nose=nose, cloud=cloud, coins=coins, button=button, test=test,
    part_hull=one_part('hull', at=(0, 0, 66), wide=94), part_cloud=one_part('cloud', at=(0, 0, 19), wide=82),
    part_clip=one_part('clip', at=(0, -2, 68), wide=50, side=155), part_tray=one_part('tray', at=(0, 2, 2), wide=70, above=40),
    part_nose=one_part('nose', at=(0, 0, 108), wide=60), part_fin_left=one_part('fin_left', at=(-23, 0, 57), wide=98, side=180, above=6),
    part_fin_right=one_part('fin_right', at=(24, 0, 57), wide=98, side=180, above=6), part_fin_rear=one_part('fin_rear', at=(0, 25, 57), wide=98, side=-90, above=6),
    part_bell=one_part('bell', at=(0, 0, 29), wide=60), part_panel=one_part('panel', at=(0, -14, 69), wide=62, side=-20, above=10))


def main():
    wanted = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else list(PICTURES)
    os.makedirs(OUT, exist_ok=True)
    prepare()
    for name in wanted:
        if name == 'page':
            page()
            continue
        stage = Stage()
        shoot(name.replace('_', '-'), **PICTURES[name](stage))
        stage.clear()


main()
