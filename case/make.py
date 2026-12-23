# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy>=2,<3", "trimesh>=5,<6", "shapely>=2,<3", "manifold3d>=4,<5", "networkx", "scipy", "rtree"]
# ///
"""Checks the parts that rocket.py exported to build/, and turns them into the files to print.

    uv run case/make.py             check everything; if all is well, write print/
    uv run case/make.py --check     only check

It puts the rocket together in the computer the way you do at the desk: every part goes in along its way, step
by step, and must not touch anything it should not. Then it looks at each part the way it is printed, for
overhangs that would need support and for walls too thin for a 0.4 mm nozzle. Fusion is not needed for this.
"""
import concurrent.futures
import itertools
import math
import os
import sys
import zipfile

import manifold3d as m3
import numpy as np
import trimesh
from shapely import Polygon, maximum_inscribed_circle
from shapely.ops import unary_union

import rocket as R

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD, PRINT = os.path.join(HERE, 'build'), os.path.join(HERE, 'print')
FINS = {'fin_left': (-1, 0), 'fin_right': (1, 0), 'fin_rear': (0, 1)}       # and the side they are pushed in from
PRINTED = ['hull', 'cloud', 'clip', 'tray', 'nose', *FINS, 'bell', 'panel']
SPRINGS = ('clip_short', 'clip', 'clip_long')
FLAT = {'panel': 'x', 'fin_left': 'x', 'fin_right': 'x', 'fin_rear': 'y', **dict.fromkeys(SPRINGS, '-x')}      # printed lying down
# One plate for each colour: where the middle of each part goes, on a bed of 180 x 180 mm or more.
PLATES = {
    '0-screen': {'panel': (42, 90), 'clip_short': (75, 90), 'clip': (106, 90), 'clip_long': (137, 90)},
    '0-lock-test': {'neck_sample': (63, 64), 'nose_sample': (117, 64),
                    'tube_sample': (63, 117), 'collar_sample': (117, 117)},
    '0-test-piece': {'test_piece': (90, 90)},
    '1-white': {'cloud': (62, 62), 'tray': (128, 62), 'hull': (52, 122)},
    '2-red': {'nose': (44, 75), 'fin_left': (84, 75), 'fin_right': (114, 75), 'fin_rear': (78, 129)},
    '3-dark': {'bell': (51, 90), 'panel': (94, 90), 'clip': (132, 90)},
}
TOUCH = 0.02            # mm3 of overlap that is only rounding
wrong = []


def say(ok, text):
    print(('  ok     ' if ok else '  WRONG  ') + text)
    if not ok:
        wrong.append(text)


def mesh(name):
    t = trimesh.load(os.path.join(BUILD, name + '.stl'))
    t.merge_vertices()
    return t


def solid(t):
    return m3.Manifold(m3.Mesh(np.asarray(t.vertices, np.float32), np.asarray(t.faces, np.uint32)))


def block(x, y, z):
    return m3.Manifold.cube((x[1] - x[0], y[1] - y[0], z[1] - z[0])).translate((x[0], y[0], z[0]))


def overlap(a, *others):
    return max((a ^ b).volume() for b in others)


def up(m, z):
    return m.translate((0, 0, z))


def turn(m, angle, z=0.0):
    return m.rotate((0, 0, angle)).translate((0, 0, z))


def on_the_way(name, steps, *others, limit=TOUCH):
    """Every position in `steps` has to be free of the others."""
    worst, where = max(((overlap(m, *others), at) for at, m in steps), key=lambda q: q[0])
    say(worst <= limit, name if worst <= limit else f'{name}: {worst:.2f} mm3 in the way at {where:.1f} mm')


def span(a, b, step):
    return np.linspace(a, b, int(round(abs(b - a) / step)) + 1)


# ---------------------------------------------------------------- does it go together?
def together(M):
    print('Put together')
    for a, b in itertools.combinations(M, 2):
        if {a, b} in ({'hull', 'panel'}, {'meter', 'clip'}):
            continue  # meter() checks every contact against a local mask
        elif a == 'hull' and b in FINS:
            continue  # checked against the two small crush ribs below
        elif overlap(M[a], M[b]) > TOUCH:
            say(False, f'{a} and {b} overlap by {overlap(M[a], M[b]):.2f} mm3')


def fins(M):
    print('1. Fins')
    for name, (x, y) in FINS.items():
        f = M[name]
        # Only the two ribs at the foot of the upper slot can yield.
        middle = 0 if y else R.FIN_Y
        r = R.behind(R.TOP[0], bool(y))
        pads = []
        for side in (-1, 1):
            w = sorted(middle + side * k for k in (R.SLOT_W / 2 - R.GRIP - 0.01, R.SLOT_W / 2))
            length = sorted((x or y) * k for k in (r + 0.2, r + 1.4))
            xy = (w, length) if y else (length, w)
            pads.append(block(*xy, (R.TOP[0] - 0.1, R.TOP[0] + 0.6)))
        held = M['hull'] ^ f
        say(all(0.008 < overlap(held, pad) < 0.04 for pad in pads), f'{name} grips on both sides')
        on_the_way(f'{name} goes in above the grips',
                   [(k, f.translate((x * k, y * k, R.DROP + 0.12))) for k in span(14, 0, 0.5)], M['hull'])
        on_the_way(f'{name} slides down past the grips', [(k, up(f, k)) for k in span(R.DROP + 0.1, 0, 0.1)],
                   M['hull'] - pads[0] - pads[1])
        say(overlap(f.translate((x * 0.5, y * 0.5, 0)), M['hull']) > 0.1, f'{name} cannot be pulled out')
        say(overlap(up(f, 0.5), M['nose']) > 0.1, f'{name} cannot slide up under the nose')


def button(M):
    # Below its leaf spring the left fin turns about the middle of that spring.
    x, z = -(R.fin_edge(66) - 0.8), 66
    low = M['fin_left'] ^ block((-60, 0), (-30, 10), (0, z))

    def squeezed(degrees):
        return low.translate((-x, 0, -z)).rotate((0, -degrees, 0)).translate((x, 0, z))
    others = [M[n] for n in ('hull', 'cloud', 'bell')]
    most = max((a for a in np.arange(0, 12, 0.25) if overlap(squeezed(a), *others) <= TOUCH), default=0)
    end = (squeezed(most) ^ block((-20, 0), (-9, -4), (54, 61))).bounding_box()[3]
    say(end + R.BUTTON[0] > 0.8, f'squeezing the left fin pushes BOOT in by up to {end + R.BUTTON[0]:.1f} mm (a click takes about 0.3)')
    say(overlap(M['fin_left'], M['meter']) == 0 and 0.1 < R.TIP - R.BUTTON[0] < 0.5, f'and leaves it alone otherwise, {R.TIP - R.BUTTON[0]:.2f} mm away')


def meter(M):
    print('2. Captive screen and H spring')
    frame, board, spring = M['panel'], M['meter'], M['clip']
    on_the_way('the board drops into the carrier from behind',
               [(k, board.translate((0, k, 0))) for k in span(18, 0, 0.25)], frame)
    for delta in ((0.2, 0, 0), (-0.2, 0, 0), (0, 0, 0.22), (0, 0, -0.1)):
        say(overlap(board.translate(delta), frame) > 0.001, f'board meets its stop within {delta} mm')
    # The flat lands bear on both long edges of the glass, outside the lit area.
    for side in (-1, 1):
        land = block(sorted((side * 9.15, side * 9.55)), (R.GLASS - 0.05, R.GLASS + 0.05), (55, 82))
        say(overlap(land, board) > 0.5 and overlap(land, frame) > 0.5, f'glass edge {side} seats on a continuous land')
    width, low, high = R.LIT
    pixels = block((-width / 2, width / 2), (-18, R.GLASS), (low + 2.6, high - 2.6))
    pixels += block((-width / 2 + 2.6, width / 2 - 2.6), (-18, R.GLASS), (low, high))
    say(overlap(pixels, frame) == 0, 'window clears the active width and height')

    # Pressing the crossbar spreads just the ends of the two latches. Check
    # the path with those ends open and then check retention with them closed.
    open_frame = frame
    for side in (-1, 1):
        end = block(sorted((side * 10, side * 12)), (-1.5, 3), (R.LATCH_LOW, R.LATCH_HIGH))
        latch = frame ^ end
        open_frame = (open_frame - end) + latch.translate((side * 0.85, 0, 0))
        say(overlap(spring.translate((0, 0.4, 0)), latch) > 0.5, f'ear {side} locks behind the bridge')
    on_the_way('the spring can enter with the latches spread',
               [(k, spring.translate((0, k, 0))) for k in span(12, 0, 0.2)], open_frame)
    for name, offset in zip(SPRINGS, (-0.6, 0, 0.6)):
        part = solid(mesh(name))
        contacts = (part ^ board).decompose()
        # The free arms extend into the post envelope only. Installed, the
        # tips move back by this much. No solid pressure on USB or components.
        ok = len(contacts) == 4 and overlap(part, frame) <= TOUCH
        for sign in (-1, 1):
            for x, z in R.POSTS:
                region = block((sign * x - 1.3, sign * x + 1.3),
                               (R.GLASS + R.POST_BACK - R.PRELOAD - offset - 0.01, R.GLASS + R.POST_BACK + 0.01),
                               (z - 1.25, z + 1.25))
                ok &= any(abs(c.volume() - 6 * (R.PRELOAD + offset)) < 0.02 and
                          (c - region).volume() < 0.001 for c in contacts)
        say(ok, f'{name} loads only the four post faces, nominal travel {R.PRELOAD + offset:.1f} mm')

    # The only intended interference with the hull is on four short tapered ribs.
    slide = M['hull']
    stand = solid(mesh('test_piece'))
    for side in (-1, 1):
        for z in R.TRACK_PADS:
            grip = block(sorted((side * 11.7, side * 12.35)), (R.TRACK_BACK - 0.2, R.TRACK_BACK + 0.15), (z - 0.9, z + 1.4))
            say(all(0.03 < overlap(frame ^ grip, p) < 0.1 for p in (slide, stand)),
                f'slide grip {side} at {z} mm bears on the flange in both hull and test piece')
            slide -= grip
            stand -= grip
    for name in ('panel', 'clip', 'meter'):
        on_the_way(f'loaded {name} clears the tracks and fins',
                   [(k, up(M[name], k)) for k in span(57, 0, 0.5)], slide, stand, *(M[f] for f in FINS))
    for delta in ((0.25, 0, 0), (-0.25, 0, 0), (0, 0.25, 0), (0, -0.25, 0), (0, 0, -0.25), (0, 0, 0.25)):
        say(overlap(frame.translate(delta), slide, M['nose']) > TOUCH, f'frame is captured within {delta} mm')


def flexed(male, female, radius, seam, snap):
    """Test each catch in isolation and return the joint with the tips pushed in.

    Only the rounded tips may contact the collar during travel. Move those tips
    radially by the designed stroke plus 0.04 mm for mesh and angular error.
    This bounds the required displacement, not the force or life of the spring.
    """
    angles, height, root, thickness = snap
    stroke = R.RISE - ((R.CAP if snap == R.HIGH_SNAP else R.COLLAR) - radius)
    z = seam + height
    strain = 1.5 * thickness * stroke / (height - root) ** 2
    say(0.25 < stroke < 0.45 and strain < 0.015,
        f'{len(angles)} catches, {stroke:.2f} mm travel, {strain:.1%} estimated cantilever strain')
    for angle in angles:
        region = turn(block((radius - 0.1, radius + 1), (-1.5, 1.5), (z - 1.2, z + 1.2)), angle)
        tip = male ^ region
        say(overlap(tip, female) < 0.001 and overlap(turn(tip, -6), female) > 0.12,
            f'catch at {angle}° seats and resists reversing')
        pressed = turn(turn(tip, -angle).translate((-stroke - 0.04, 0, 0)), angle)
        male = (male - region) + pressed
    return male


def nose(M):
    print('3. Nose')
    n, h = M['nose'], M['hull']
    rest = [flexed(h, n, R.NECK, R.JOINT, R.HIGH_SNAP), M['panel'], M['clip'], *(M[k] for k in FINS)]
    on_the_way('nose slides on with catches depressed', [(k, turn(n, R.TWIST, k)) for k in span(8, 0, 0.25)], *rest)
    on_the_way('nose turns to the seats', [(a, turn(n, a)) for a in span(R.TWIST, 0, 1)], *rest)
    say(all(overlap(turn(n, a), h) <= TOUCH for a in (0, 90, 180, 270)), 'all four nose orientations latch')
    say(overlap(turn(n, -R.STOP - 2), rest[0]) > 0.2, 'nose has a hard stop')
    say(overlap(turn(n, 0, 0.3), rest[0]) > TOUCH, 'lugs keep the nose on even with catches depressed')


def cloud(M):
    print('4. Bell and cloud')
    c, rest = M['cloud'], [M[k] for k in ('hull', 'meter', 'clip', *FINS)]
    on_the_way('the bell goes over the tube', [(k, up(M['bell'], k)) for k in span(20, 0, 1)], c)
    c = flexed(c, M['hull'], R.TUBE, R.WAIST, R.LOW_SNAP)
    on_the_way('cloud slides on with catches depressed', [(k, turn(c, -R.TWIST, -k)) for k in span(8, 0, 0.25)], *rest)
    on_the_way('cloud turns to the seats', [(a, turn(c, a)) for a in span(-R.TWIST, 0, 1)], *rest, M['bell'])
    say(overlap(turn(c, R.STOP + 2), M['hull']) > 0.2, 'cloud has a hard stop')
    say(overlap(up(c, -0.3), M['hull']) > TOUCH, 'lugs keep the cloud on even with catches depressed')
    ways = [a for a in range(0, 360, 5) if overlap(turn(c, a - R.TWIST, -2.5), M['hull']) <= TOUCH]
    say(all(min(a, 360 - a) <= 5 for a in ways) and 0 in ways, 'it only goes on the right way round')


def tray(M):
    print('5. Coin tray')
    way = [overlap(up(M['tray'], -k), M['cloud']) for k in span(3, 0, 0.2)]
    say(0.1 < max(way) < 2 and way[-1] <= TOUCH, 'it clicks into the cloud')
    for start in R.TONGUES:
        catch = M['tray'] ^ turn(block((R.TRAY - 0.3, R.TRAY + 1), (-1.6, 1.6), (0, 2)), start + 14)
        say(overlap(up(catch, -0.7), M['cloud']) > 0.3, f'tray catch at {start + 14}° engages the lip')
    coins = [m3.Manifold.cylinder(6, 11, 11, 90).translate((s * R.COINS['x'], R.COINS['y'], R.COINS['floor'] + 0.01)) for s in (-1, 1)]
    say(overlap(coins[0] + coins[1], M['cloud'], M['tray']) <= TOUCH, 'with two stacks of coins, up to 22 mm wide and 6 mm high')
    plug = M['meter'] ^ block((-20, 20), (-20, 20), (20, 48))
    say(overlap(coins[0] + coins[1], plug) == 0, 'the coins stay clear of the plug')


def plugs(M):
    """The widest plug for each thickness, 24 mm long from the end of the socket.

    It is threaded before the meter is in, so it also has to go all the way up from below: through the cloud,
    the bell and the hull, past the fins and out at the top."""
    way = [M[k] for k in ('hull', 'cloud', 'bell', *FINS)]
    y, z = R.GLASS + R.TO_BACK + 1.7, R.BOARD_Z - 1.4
    fits = {}
    for thick in (6, 7, 8, 9):
        for wide in np.arange(18, 8.9, -0.5):
            flat = m3.CrossSection.square((wide - 4, thick - 4), True).offset(2, m3.JoinType.Round, 2, 48)
            if overlap(flat.extrude(150).translate((0, y, -20)), *way) <= TOUCH and overlap(flat.extrude(24).translate((0, y, z - 24)), M['clip'], M['panel']) <= TOUCH:
                fits[thick] = wide
                break
    print('  room for a plug of ' + ', '.join(f'{w:g} x {t}' for t, w in fits.items()) + ' mm, 24 mm long')
    say(fits.get(7, 0) >= 12.5, 'an ordinary USB-C plug fits, and goes all the way up from below')
    cable = m3.Manifold.cylinder(40, 2.75, 2.75, 60).rotate((-90, 0, 0)).translate((0, 20, 4.4))
    say(overlap(cable, M['cloud'], M['tray']) <= TOUCH and overlap(block((-2.75, 2.75), (20, 60), (-5, 4.4)), M['cloud']) <= TOUCH,
        'a cable up to 5.5 mm thick goes into the gap at the back from below, and has room above the tray')


# ---------------------------------------------------------------- can it be printed?
# Full-size sections of the production meshes, with the same bed orientation.
# Keep the roots of the springs and the seating faces for the original bell.
SAMPLES = {'neck_sample': ('hull', 80.1, 100), 'nose_sample': ('nose', R.JOINT - 1, 100),
           'tube_sample': ('cloud', R.CLOUD - 1.6, 42), 'collar_sample': ('hull', R.WAIST - 1, R.FLOOR + 0.3)}


def lay(name):
    """The part the way it is printed: turned, on the bed, its middle at 0, 0."""
    if name in SAMPLES:
        part, low, high = SAMPLES[name]
        piece = solid(mesh(part)) ^ block((-30, 30), (-30, 30), (low, high))
        if name == 'tube_sample':
            piece ^= m3.Manifold.cylinder(50, 17, 17, 144)
        result = piece.to_mesh()
        t = trimesh.Trimesh(result.vert_properties[:, :3], result.tri_verts)
    else:
        t = mesh(name)
    if name in FLAT:
        t.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, {'x': (1, 0, 0), '-x': (-1, 0, 0), 'y': (0, 1, 0)}[FLAT[name]]))
    low, high = t.bounds
    t.apply_translation([-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2]])
    return t


def bridges(t, steepest=50):
    """The widest place that hangs over by more than `steepest` degrees, which the printer has to bridge."""
    down, middle = t.face_normals[:, 2], t.triangles_center[:, 2]
    faces = np.where((down < -math.sin(math.radians(steepest))) & (middle > 0.25))[0]
    if not len(faces):
        return 0.0
    patches = t.submesh([faces], append=True, repair=False).split(only_watertight=False)
    shapes = [unary_union([Polygon(q[:, :2]).buffer(1e-4) for q in p.triangles]) for p in patches if p.area > 1.5]
    return max([2 * maximum_inscribed_circle(s, 0.05).length for s in shapes], default=0.0)


def too_thin(t, line=0.38):
    """Area of the largest spot that is narrower than one line of the nozzle for three layers or more."""
    heights, spots = np.arange(0.1, t.bounds[1][2], 0.2), {}
    for z, s in zip(heights, t.section_multiplane((0, 0, 0), (0, 0, 1), heights)):
        if s is None:
            continue
        place = s.metadata['to_3D']
        shape = unary_union(s.polygons_full)
        gone = shape.difference(shape.buffer(-line / 2, join_style=2).buffer(line / 2 * 1.02, join_style=2))
        for g in getattr(gone, 'geoms', [gone]):
            if g.area > 0.12:
                x, y = (place @ [g.centroid.x, g.centroid.y, 0, 1])[:2]
                spots.setdefault((round(x / 3), round(y / 3)), []).append(g.area)
    return max([sum(a) for a in spots.values() if len(a) >= 3], default=0.0)


def printable(name):
    t = lay(name)
    return name, t.is_watertight, len(t.split(only_watertight=False)), bridges(t), too_thin(t), t


def skin():
    """Check the cloud around the coins and the small internal bridges."""
    def stack(profile):
        return m3.CrossSection([[(0, profile[0][1])] + profile + [(0, profile[-1][1])]]).revolve(120)
    balls = [m3.Manifold.sphere(r, 120).translate((d * math.cos(math.radians(a)), d * math.sin(math.radians(a)), z)) for a, d, z, r in R.LUMPS]
    air = block((-50, 50), (-50, 50), (0.01, R.CLOUD)) - m3.Manifold.batch_boolean([stack(R.CORE), *balls], m3.OpType.Add)
    pocket = stack(R.POCKET) ^ block((-50, 50), (-50, 50), (0.3, 50))
    cuts = [pocket.translate((s * R.COINS['x'], R.COINS['y'], 0)) for s in (-1, 1)]
    cuts.extend(m3.Manifold.cylinder(1.63, r, r, 90).translate((x, y, z - 1.63)) for x, y, r, z in R.RELIEFS)
    return min(cut.min_gap(air, 5) for cut in cuts)


def cloud_layers(t):
    # A tiny disconnected island can escape the general bridge-width check.
    prev = None
    for s in t.section_multiplane((0, 0, 0), (0, 0, 1), np.arange(0.1, R.CLOUD, 0.2)):
        layer = s.polygons_full
        if prev is not None and any(g.area > 0.001 and not g.intersects(prev) for g in layer):
            return False
        prev = unary_union(layer)
    return True


def write_3mf(file, parts):
    """Several named parts on one plate. The file is the same, byte for byte, as long as the parts are."""
    objects, items = [], []
    for i, (name, t, (x, y)) in enumerate(parts, 1):
        v = ''.join('<vertex x="%.4f" y="%.4f" z="%.4f"/>' % tuple(p) for p in t.vertices)
        f = ''.join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(q) for q in t.faces)
        objects.append(f'<object id="{i}" name="{name}" type="model"><mesh><vertices>{v}</vertices><triangles>{f}</triangles></mesh></object>')
        items.append(f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {x} {y} 0"/>')
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    files = {
        '[Content_Types].xml': xml + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>',
        '_rels/.rels': xml + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        '3D/3dmodel.model': xml + '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources>' + ''.join(objects) + '</resources><build>' + ''.join(items) + '</build></model>',
    }
    with zipfile.ZipFile(file, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, text in files.items():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text, zipfile.ZIP_DEFLATED)


def main():
    extras = ['test_piece', 'clip_short', 'clip_long']
    names = PRINTED + ['meter']
    missing = [n for n in names + extras if not os.path.exists(os.path.join(BUILD, n + '.stl'))]
    if missing:
        sys.exit(f'Not in {BUILD}: {", ".join(missing)}. Run `python3 case/build.py` first.')
    M = {n: solid(mesh(n)) for n in PRINTED}
    M['meter'] = m3.Manifold.batch_boolean([solid(p) for p in mesh('meter').split(only_watertight=True)], m3.OpType.Add)
    together(M)
    fins(M)
    button(M)
    meter(M)
    nose(M)
    cloud(M)
    tray(M)
    plugs(M)
    print('Printing')
    with concurrent.futures.ProcessPoolExecutor(6) as pool:
        flat = {}
        for name, closed, bodies, bridge, thin, t in pool.map(printable, PRINTED + extras + list(SAMPLES)):
            flat[name] = t
            size = ' x '.join(f'{e:.0f}' for e in t.extents)
            say(closed and bodies == 1 and bridge <= 14 and thin < 3,
                f'{name:10s} {size:13s} mm, widest bridge {bridge:4.1f} mm' + ('' if closed and bodies == 1 else ', not one closed body') + (f', {thin:.1f} mm2 too thin' if thin >= 3 else ''))
    say(cloud_layers(flat['cloud']), 'no floating islands inside the cloud at 0.2 mm layers')
    least = skin()
    say(least > 0.8, f'the cloud is at least {least:.2f} mm thick around the coin pockets and interior recesses')
    for plate, parts in PLATES.items():
        spots = [np.concatenate([np.array(at) - flat[n].extents[:2] / 2, np.array(at) + flat[n].extents[:2] / 2]) for n, at in parts.items()]
        apart = [max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3]) for a, b in itertools.combinations(spots, 2)]
        say(min(apart, default=9) > 7 and np.min(spots) > 20 and np.max(spots) < 165, f'the parts of {plate} have room on the bed')
    if wrong:
        sys.exit(f'\n{len(wrong)} of the checks failed; nothing written.')
    if '--check' in sys.argv:
        return
    os.makedirs(os.path.join(PRINT, 'stl'), exist_ok=True)
    for name, t in flat.items():
        t.export(os.path.join(PRINT, 'stl', name.replace('_', '-') + '.stl'))
    for plate, parts in PLATES.items():
        write_3mf(os.path.join(PRINT, plate + '.3mf'), [(n.replace('_', ' '), flat[n], at) for n, at in parts.items()])
    print('\nWritten: ' + ', '.join(p + '.3mf' for p in PLATES) + ', and every part as an STL, in ' + PRINT)


if __name__ == '__main__':
    main()
