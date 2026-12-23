"""A rocket for Pipnik: builds every printed part of the case as a Fusion design.

You only need this to change the case; the files to print are in print/. `python3 case/build.py` has Fusion run
it. It works in a document of its own, never touches another one and saves nothing in the cloud. The parts are
exported to build/ next to this file; `uv run case/make.py` then checks that they fit and move, and turns them
into the files to print.

All sizes are in millimetres.  x: to the right, seen from the front.  y: to the back.  z: up from the desk.
"""
import math
import os

try:
    import adsk.core, adsk.fusion
except ImportError:          # the numbers below are also used by the checks, which run outside Fusion
    adsk = None

# ---------------------------------------------------------------- the meter (Waveshare ESP32-C6-LCD-1.47)
PCB_W, PCB_H = 20.32, 36.37          # from the maker's drawing
BOARD_Z = 50.0                       # lower edge of the circuit board, its USB end, above the desk
GLASS = -12.6                        # where the front of the glass is
TO_BACK = 5.1                        # glass to the back of the board     \  worked out from the maker's photo,
USB_BACK, POST_BACK = 8.35, 7.7      # glass to the USB shell, the posts   > the spring accommodates variation
BUTTON = (11.35, GLASS + TO_BACK + 0.9, BOARD_Z + 7.1)   # tip of BOOT    /
LIT = (17.39, BOARD_Z + 3.3, BOARD_Z + 35.65)            # width, lower and upper edge of what lights up

# ---------------------------------------------------------------- the rocket
FACE = -14.6                                             # the flat front
CLOUD, WAIST, FLOOR, JOINT = 22.0, 35.5, 41.0, 91.5      # heights: top of the cloud, end of the hull, inside, nose
BODY = [(35.5, 16.6), (38, 18.0), (43, 19.55), (50, 20.75), (58, 21.25), (66, 21.3), (74, 21.0), (82, 20.25), (88, 19.35), (91.5, 18.7)]
BODY_IN = [(41, 17.0), (43, 17.55), (50, 18.75), (58, 19.25), (66, 19.3), (74, 19.0), (82, 18.25), (87, 17.2), (91.5, 15.0)]
BELL = [(22, 17.7), (25, 17.0), (28.5, 16.2), (32, 15.7), (35.5, 15.5)]
NOSE = [(91.5, 19.0), (94, 18.9), (97, 18.35), (101, 17.0), (105.5, 14.6), (110, 11.2), (114, 7.3), (117, 3.6), (118.2, 1.9)]

# ---------------------------------------------------------------- the window
GLOW = 0.85                                              # what is left of the wall where light should show through
WINDOW = dict(half=11.0, low=47.6, r=3.0)                # opening in the front of the hull, open at the top
LAND, SLOPE = 0.5, 0.9                                   # its edge: straight for LAND, then 45 degrees outwards
PLAY = 0.16                                              # clearance per side in the slide
FLANGE, TRACK_BACK = 12.25, -11.25                       # captured behind both edges of the hull
GUIDE = PCB_W / 2 + 0.15                                 # board pocket, measured from its centre
POST_WALL = 1.16
TRACK_PADS = (53.0, 80.5)
PAD_DEPTH = 0.32                  # local interference on the flange, with a ramp for insertion

# Hidden lights in the flat front: spots beside the screen, and below it Pip's face (x, z), whose right half is given.
SPOT_X, SPOT_R, SPOTS = 13.93, 1.05, (56.5, 61.5, 66.5, 71.5, 76.5)
CHEEK, EAR = [(0, 41.6), (1.7, 41.75), (2.9, 42.4), (3.3, 43.4), (3.2, 44.5)], [(3.0, 46.2), (1.4, 45.1)]
EYES = dict(x=1.4, z=43.5, r=0.55)

# ---------------------------------------------------------------- the twist joints: a tube with lugs in a collar with grooves
TUBE, TUBE_IN, COLLAR = 13.0, 11.6, 13.17                 # cloud (tube) and hull (collar)
NECK, NECK_IN, CAP = 16.2, 15.0, 16.37                    # hull (tube) and nose (collar)
BELL_IN = 16.1                                           # inside of the bell at its mouth
LUG, LUG_W, TWIST = 1.0, 16, 32                          # how far the lugs stick out, how wide (degrees), how far to turn
LOW_LUGS, HIGH_LUGS = (345, 90, 205), (0, 90, 180)       # uneven below, so the rocket goes onto the cloud one way only
# Each bayonet ends at a solid stop. Independent fingers spring into dimples at that angle.
# The height is measured from the seam, the root from the same datum.
HIGH_SNAP = ((45, 135), 6.55, 0.0, 0.92)
LOW_SNAP = ((38, 148, 265), 3.35, -5.8, 1.15)
BUTTON_R, RISE, SOCKET_PLAY = 1.25, 0.53, 0.17
FINGER_W, SLIT = 4.6, 0.85
STOP = 1.0                            # degrees past the dimple
TRACK_PLAY = 0.11                     # axial play at the end of the twist

# ---------------------------------------------------------------- the fins: flat plates, held by hooks behind the wall
FIN_Y, FIN_T = BUTTON[1], 3.2        # the side fins lie in the plane of the button
SLOT_W, DROP, HOOK, LEAF = 3.4, 2.5, 1.9, 1.5
BEVEL = 0.6
GRIP = 0.18                           # tapered crush ribs, each side of the top hook
GROOVE, BEHIND = 0.6, 1.7            # depth of the groove for the fin, and the wall that stays behind it
OUTER = [(17.2, 91.3), (19.3, 86), (21.15, 80), (22.9, 74), (24.65, 68), (26.45, 62), (28.3, 56), (30.05, 50), (31.6, 44), (32.9, 38), (33.9, 32), (34.5, 26.5), (34.6, 22.6)]
INNER = [(32.8, 21.8), (31.0, 26.8), (28.7, 32), (25.9, 36.8), (22.7, 41.2), (18.9, 45.0)]
# what goes through the wall: lower edge, upper edge, and how far down its hook reaches
TOP, MIDDLE, LOW, PUSH = (82.6, 86.0, 80.4), (72.2, 75.6, 70.0), (47.6, 51.2, 45.4), (55.0, 58.6, 52.8)
TIP = BUTTON[0] + 0.25               # where the end of the pusher waits, just off the button

# A flat H-shaped spring. Its ears click into two windows in the carrier.
# Each arm bears only on a brass post. The arms are printed relaxed, facing up.
CLIP_Y, CLIP_T, PRELOAD = 0.3, 1.2, 0.9
EAR_X, EAR_LOW, EAR_HIGH = 11.08, 66.3, 70.3
LATCH_LOW, LATCH_HIGH = 64.6, 72.0
POSTS = ((8.16, BOARD_Z + 2.40), (6.64, BOARD_Z + PCB_H - 1.97))

# ---------------------------------------------------------------- the cloud: angle, distance from the middle, height, radius
LUMPS = [(4.9, 20.6, 7.4, 10.9), (48.5, 18.6, 5.5, 9.2), (103.9, 18.2, 6.1, 10.4), (140.6, 19.5, 7.3, 11.3), (181.0, 20.2, 7.3, 11.0), (240.3, 21.1, 7.5, 11.3), (287.9, 21.1, 6.5, 9.6), (324.2, 20.9, 6.5, 10.5),
         (24.0, 24.6, 3.6, 6.6), (73.7, 26.7, 3.7, 6.7), (107.3, 26.5, 2.8, 5.1), (161.0, 23.4, 4.6, 7.4), (186.0, 27.0, 2.6, 5.2), (212.0, 22.6, 5.3, 8.4), (258.7, 25.6, 2.7, 4.9), (316.9, 25.6, 3.7, 6.2), (343.0, 24.4, 4.6, 7.4),
         (41.1, 13.3, 15.9, 6.7), (109.2, 12.9, 15.0, 7.8), (152.4, 12.8, 15.3, 7.6), (219.9, 13.0, 14.8, 7.6), (279.2, 13.2, 15.1, 7.4), (331.3, 12.9, 15.4, 6.9)]
# Where hollow lobes intersect the central cavity, flatten the little hanging
# tips into printable bridges. Each recess is (x, y, radius, ceiling).
RELIEFS = [(5.6, 22.3, 3.95, 6.76), (-16.4, -9.6, 2.24, 11.86),
           (10.1, -15.2, 1.6, 12.76), (-16, 5, 1.6, 14.76)]
HOLLOW = 17                          # the first ones are hollow, the rest lies under the bell
SKIN, CEILING = 1.25, 0.88           # wall of the cloud; its hollows end in a small flat ceiling, which prints without support
FOOT, TRAY = 27.9, 26.1              # radius of the foot, and of the room for the tray in it
TONGUES = (42, 162, 282)
CABLE = 3.3                          # half the width of the way out for the cable
CORE = [(FOOT, 0), (FOOT, 2.4), (23.6, 6.2), (17.6, 15), (17.2, CLOUD)]                  # what the lumps grow out of
COINS = dict(x=14.1, y=-1.0, r=11.3, floor=1.5, top=7.6)  # two stacks of coins as a weight: up to 22 mm wide, 6 mm high
POCKET = [(COINS['r'] + 0.6, -1), (COINS['r'] + 0.6, COINS['top']), (COINS['r'] - 5.4, COINS['top'] + 6)]    # room for each


def spline(points):
    """A natural cubic spline through (z, r)."""
    z, r = [p[0] for p in points], [p[1] for p in points]
    n = len(z)
    h = [z[i + 1] - z[i] for i in range(n - 1)]
    b, d, m = [1.0] * n, [0.0] * n, [0.0] * n
    for i in range(1, n - 1):
        b[i] = 2 * (h[i - 1] + h[i])
        d[i] = 6 * ((r[i + 1] - r[i]) / h[i] - (r[i] - r[i - 1]) / h[i - 1])
    for i in range(2, n - 1):
        w = h[i - 1] / b[i - 1]
        b[i] -= w * h[i - 1]
        d[i] -= w * d[i - 1]
    for i in range(n - 2, 0, -1):
        m[i] = (d[i] - h[i] * m[i + 1]) / b[i]

    def f(x):
        x = min(max(x, z[0]), z[-1])
        i = min(max(k for k in range(n) if z[k] <= x), n - 2)
        p, q = z[i + 1] - x, x - z[i]
        return (m[i] * p ** 3 + m[i + 1] * q ** 3) / (6 * h[i]) + (r[i] / h[i] - m[i] * h[i] / 6) * p + (r[i + 1] / h[i] - m[i + 1] * h[i] / 6) * q
    return f


hull_r, hull_in, bell_r, nose_r = (spline(p) for p in (BODY, BODY_IN, BELL, NOSE))
fin_edge = spline([(z, u) for u, z in reversed(OUTER)])
fin_back = spline([(z, u) for u, z in INNER])


def across(r, y):
    return math.sqrt(max(r * r - y * y, 0))


def groove(z, rear=False):
    """How far out the bottom of the groove for a fin is."""
    return hull_r(z) - 1.2 if rear else across(hull_r(z), SLOT_W / 2 - FIN_Y) - GROOVE


def behind(z, rear=False):
    return groove(z, rear) - BEHIND


def plain(z, rear=False):
    """The inside of the wall, where a hook meets it first."""
    return across(hull_in(z), SLOT_W / 2 if rear else SLOT_W / 2 - FIN_Y)


def further(z, rear):
    """The rear fin stands in the middle, so the hull reaches further out there."""
    z = max(z, 46)
    return hull_r(z) - across(hull_r(z), FIN_Y) if rear else 0.0


def slot(part, below=0.1, above=0.3):
    return part[0] - below, part[1] + DROP + above


def gap(z, kind):
    """Room between a fin and the hull. The left fin needs more of it: it moves."""
    return 0.25 + 0.13 * max(67 - z, 0) if kind == 'left' else 0.2 + 0.035 * max(60 - z, 0)


def steps(a, b, n):
    return [a + (b - a) * i / n for i in range(n + 1)]


def fin_outlines(kind):
    """The parts a fin is made of, seen from the side: (distance from the middle, height)."""
    rear = kind == 'rear'

    def edge(z, less=0.0):
        return fin_edge(z) + further(z, rear) - less

    def back(z):
        return fin_back(z) + further(z, rear)

    def line(f, a, b, n=8):
        return ('S', [(f(z), z) for z in steps(a, b, n)][1:])

    def hook(t, face, c, end):
        def near(z):
            return face(z, rear) - c

        def far(z):
            return near(z) - HOOK
        return [(far(t[2]), t[2]), (near(t[2]) - 0.6, t[2]), (near(t[2] + 0.8), t[2] + 0.8), (near(t[0]), t[0]), (end, t[0]), (end, t[1]), (far(t[1]), t[1]), line(far, t[1], t[2], 4)]

    s = groove(80, rear) + 1.2
    parts = {
        'blade': [(14, 45), (back(45), 45), line(back, 45, 21.8), (edge(22.6), 22.6), line(edge, 22.6, 60.6, 12), (14, 60.6), (14, 45)],
        'leaf': [(edge(60), 60), line(edge, 60, 72.5, 5), (edge(72.5, LEAF * 1.045), 72.5), line(lambda z: edge(z, LEAF * 1.045), 72.5, 60, 5), (edge(60), 60)],
        'spine': [(groove(71.2, rear) + 0.1, 71.2), line(lambda z: groove(z, rear) + 0.1, 71.2, 91.3), (edge(91.3), 91.3), line(edge, 91.3, 71.2), (groove(71.2, rear) + 0.1, 71.2)],
        'upper hook': hook(TOP, behind, 0.15, s)}
    if kind == 'left':
        parts['middle hook'] = hook(MIDDLE, behind, 0.15, groove(74) + 1.2)
        parts['stop'] = hook(PUSH, plain, 0.35, 24)
        parts['pusher'] = [(TIP, PUSH[0]), (TIP, PUSH[1] - 1), (TIP + 1, PUSH[1]), (24, PUSH[1]), (24, PUSH[0]), (TIP, PUSH[0])]
    else:
        parts['lower hook'] = hook(LOW, plain, 0.15, 24)
    return parts


def points(outline):
    """An outline as plain corners."""
    out = []
    for p in outline:
        out += p[1] if p[0] == 'S' else [p]
    return out


# ================================================================ drawing in Fusion
class Part:
    """A component, and short ways to add sketches and solids to it. Points are (x, y, z) in millimetres."""

    def __init__(self, root, name, color=None):
        self.occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
        self.c = self.occ.component
        self.c.name = name
        self.color = color
        self.planes = {'z': self.c.xYConstructionPlane, 'y': self.c.xZConstructionPlane, 'x': self.c.yZConstructionPlane}

    def draw(self, axis, name, *outlines, at=0):
        """Closed outlines on the plane across `axis`. An outline is a list: a point, then points,
        ('S', points) for a smooth line and ('A', middle, end) for an arc; or ['circle', centre, radius]."""
        plane = self.planes[axis]
        if at:
            i = self.c.constructionPlanes.createInput()
            n = plane.geometry.normal
            i.setByOffset(plane, adsk.core.ValueInput.createByReal(at / 10 * (1 if n.x + n.y + n.z > 0 else -1)))
            plane = self.c.constructionPlanes.add(i)
            plane.isLightBulbOn = False
        s = self.c.sketches.add(plane)
        s.name = name
        s.isComputeDeferred = True
        curves = s.sketchCurves

        def to(p):
            return s.modelToSketchSpace(adsk.core.Point3D.create(p[0] / 10, p[1] / 10, p[2] / 10))
        for o in outlines:
            if o[0] == 'circle':
                curves.sketchCircles.addByCenterRadius(to(o[1]), o[2] / 10)
                continue
            first = last = None
            start, rest = o[0], o[1:]
            for k, step in enumerate(rest):
                closing = k == len(rest) - 1 and first is not None
                a = last if last is not None else to(start)
                if step[0] == 'S':
                    pts = adsk.core.ObjectCollection.create()
                    pts.add(a)
                    for p in step[1][:-1]:
                        pts.add(to(p))
                    pts.add(first if closing else to(step[1][-1]))
                    e = curves.sketchFittedSplines.add(pts)
                elif step[0] == 'A':
                    e = curves.sketchArcs.addByThreePoints(a, to(step[1]), first if closing else to(step[2]))
                else:
                    e = curves.sketchLines.addByTwoPoints(a, first if closing else to(step))
                ends = [e.startSketchPoint, e.endSketchPoint]          # an arc may be stored the other way round
                if first is None:
                    first = min(ends, key=lambda p: p.geometry.distanceTo(to(start)))
                want = to(step[1][-1] if step[0] == 'S' else step[2] if step[0] == 'A' else step)
                last = min(ends, key=lambda p: p.geometry.distanceTo(want))
        s.isComputeDeferred = False
        return s

    def profile(self, sketch):
        ps = sketch.profiles
        if ps.count == 0:
            raise RuntimeError('no closed outline in ' + sketch.name)
        if ps.count == 1:
            return ps.item(0)
        c = adsk.core.ObjectCollection.create()
        for i in range(ps.count):
            c.add(ps.item(i))
        return c

    def ops(self, op):
        o = adsk.fusion.FeatureOperations
        return {'new': o.NewBodyFeatureOperation, 'join': o.JoinFeatureOperation, 'cut': o.CutFeatureOperation, 'common': o.IntersectFeatureOperation}[op]

    def solid(self, sketch, a, b, op='new', of=None, taper=0):
        """The outline of a sketch on a main plane, from a to b along the axis across it; with a taper it grows from a to b."""
        i = self.c.features.extrudeFeatures.createInput(self.profile(sketch), self.ops(op))
        n = sketch.xDirection.crossProduct(sketch.yDirection)
        sign = 1 if n.x + n.y + n.z > 0 else -1
        real = adsk.core.ValueInput.createByReal
        i.startExtent = adsk.fusion.OffsetStartDefinition.create(real(a * sign / 10))
        way = adsk.fusion.ExtentDirections
        i.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(real(abs(b - a) / 10)), way.PositiveExtentDirection if (b - a) * sign > 0 else way.NegativeExtentDirection, real(math.radians(taper)))
        if of:
            i.participantBodies = list(of)
        f = self.c.features.extrudeFeatures.add(i)
        f.name = sketch.name
        sketch.isVisible = False
        return f.bodies.item(0) if f.bodies.count else None

    def turned(self, name, outline, op='new', of=None):
        """An outline of (radius, height), turned about the upright axis."""
        def up(p):
            return ('S', [(q[0], 0, q[1]) for q in p[1]]) if p[0] == 'S' else ('A', (p[1][0], 0, p[1][1]), (p[2][0], 0, p[2][1])) if p[0] == 'A' else (p[0], 0, p[1])
        sketch = self.draw('y', name, [up(p) for p in outline])
        i = self.c.features.revolveFeatures.createInput(self.profile(sketch), self.c.zConstructionAxis, self.ops(op))
        i.setAngleExtent(False, adsk.core.ValueInput.createByReal(2 * math.pi))
        if of:
            i.participantBodies = list(of)
        f = self.c.features.revolveFeatures.add(i)
        f.name = name
        sketch.isVisible = False
        return f.bodies.item(0)

    def loft(self, a, b, op='new', of=None):
        i = self.c.features.loftFeatures.createInput(self.ops(op))
        i.loftSections.add(self.profile(a))
        i.loftSections.add(self.profile(b))
        if of:
            i.participantBodies = list(of)
        f = self.c.features.loftFeatures.add(i)
        f.name = b.name
        a.isVisible = b.isVisible = False
        return f.bodies.item(0)

    def combine(self, target, tools, op, name=None):
        c = adsk.core.ObjectCollection.create()
        for t in tools:
            c.add(t)
        i = self.c.features.combineFeatures.createInput(target, c)
        i.operation = self.ops(op)
        f = self.c.features.combineFeatures.add(i)
        if name:
            f.name = name
        return f.bodies.item(0)

    def box(self, x, y, z, op='new', of=None, name='box'):
        return self.solid(self.draw('z', name, [(x[0], y[0], 0), (x[1], y[0], 0), (x[1], y[1], 0), (x[0], y[1], 0), (x[0], y[0], 0)]), z[0], z[1], op, of)

    def put(self, shape, name):
        """A solid made with the functions below."""
        f = self.c.features.baseFeatures.add()
        f.startEdit()
        self.c.bRepBodies.add(shape, f)
        f.finishEdit()
        f.name = name
        return self.c.bRepBodies.item(self.c.bRepBodies.count - 1)


# solids made of simple shapes: round things about the upright axis, balls, slices of a cake
def _t():
    return adsk.fusion.TemporaryBRepManager.get()


def _p(x, y, z):
    return adsk.core.Point3D.create(x / 10, y / 10, z / 10)


def merge(a, b, op='join'):
    k = adsk.fusion.BooleanTypes
    if not _t().booleanOperation(a, b, {'join': k.UnionBooleanType, 'cut': k.DifferenceBooleanType, 'common': k.IntersectionBooleanType}[op]):
        raise RuntimeError('solids do not combine')
    return a


def stack(profile, x=0, y=0):
    """Discs and cones on top of each other: [(radius, height), ...] from the bottom up."""
    out = None
    for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
        if z1 - z0 < 1e-6:
            continue
        b = _t().createCylinderOrCone(_p(x, y, z0), r0 / 10, _p(x, y, z1), r1 / 10)
        out = b if out is None else merge(out, b)
    return out


def brick(x, y, z):
    o = adsk.core.OrientedBoundingBox3D.create(_p((x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2), adsk.core.Vector3D.create(1, 0, 0), adsk.core.Vector3D.create(0, 1, 0), (x[1] - x[0]) / 10, (y[1] - y[0]) / 10, (z[1] - z[0]) / 10)
    return _t().createBox(o)


def cake(shape, a, b):
    """What lies between the directions a and b (degrees, less than half a turn)."""
    for way, side in ((a, 90), (b, -90)):
        w, m = math.radians(way), math.radians(way + side)
        o = adsk.core.OrientedBoundingBox3D.create(_p(60 * math.cos(m), 60 * math.sin(m), 60), adsk.core.Vector3D.create(math.cos(w), math.sin(w), 0), adsk.core.Vector3D.create(math.cos(m), math.sin(m), 0), 30, 12, 40)
        shape = merge(shape, _t().createBox(o), 'common')
    return shape


def ball(at, r):
    return _t().createSphere(_p(*at), r / 10)


def lugs(tube, z, at):
    """Lugs on a tube whose joint starts at height z. Their lower side slopes, so they print without support."""
    out = None
    for a in at:
        b = cake(stack([(tube, z + 1.5), (tube + LUG, z + 1.5 + LUG), (tube + LUG, z + 3.7), (tube, z + 3.7 + LUG)]), a - LUG_W / 2, a + LUG_W / 2)
        out = b if out is None else merge(out, b)
    return merge(out, stack([(tube - 0.5, z), (tube - 0.5, z + 6)]), 'cut')


def bump(tube, z, angle, extra=0):
    """The same centre for the button and its slightly larger seat."""
    r, a = tube + RISE - BUTTON_R, math.radians(angle)
    return ball((r * math.cos(a), r * math.sin(a), z), BUTTON_R + extra)


def fingers(body, tube, z, snap):
    """Cut two vertical slits per finger. Thin the inside so the full tube can still guide the joint."""
    angles, height, root, thick = snap
    half, gap = (math.degrees(w / tube) for w in (FINGER_W / 2, SLIT))
    for a in angles:
        opening = stack([(tube + 1, z + root), (tube + 1, z + 9)])
        merge(body, cake(opening, a - half - gap, a + half + gap), 'cut')
        top = z + height + 1.15
        strip = cake(stack([(tube, z + root), (tube, top - 0.3), (tube - 0.3, top)]), a - half, a + half)
        merge(strip, bump(tube, z + height, a))
        merge(strip, stack([(tube - thick, z + root - 1), (tube - thick, top + 1)]), 'cut')
        merge(body, strip)
    return body


def grooves(collar, tube, z, at, snap):
    """Open entries, then a lead-in and a short close-fitting track under each lug."""
    out = None
    for a in at:
        right = a + LUG_W / 2
        start = a - TWIST
        def channel(first, last, bottom):
            return cake(stack([(collar, z + bottom), (collar + LUG, z + bottom + LUG),
                               (collar + LUG, z + 4.4), (collar, z + 4.4 + LUG)]), first, last)
        entry = cake(stack([(collar + LUG, z - 1), (collar + LUG, z + 4.4), (collar, z + 4.4 + LUG)]),
                     start - LUG_W / 2 - 2, start + LUG_W / 2 + 2)
        floor = 1.5 + collar - tube - TRACK_PLAY
        merge(entry, channel(start, right - 10, floor - 0.22))
        merge(entry, channel(right - 11, right + STOP, floor))
        out = entry if out is None else merge(out, entry)
    merge(out, stack([(collar - 0.5, z - 2), (collar - 0.5, z + 8)]), 'cut')
    # The cap has four equivalent starts. Give every start a pair of seats.
    for angle in (snap[0] + (225, 315) if snap == HIGH_SNAP else snap[0]):
        merge(out, bump(tube, z + snap[1], angle, SOCKET_PLAY))
    return out


def rounded(cx, cz, w, h, r, y=0):
    """A rectangle with round corners, seen from the front."""
    k = r * (1 - math.sqrt(0.5))
    x0, x1, z0, z1 = cx - w / 2, cx + w / 2, cz - h / 2, cz + h / 2
    return [(x0 + r, y, z0), (x1 - r, y, z0), ('A', (x1 - k, y, z0 + k), (x1, y, z0 + r)), (x1, y, z1 - r), ('A', (x1 - k, y, z1 - k), (x1 - r, y, z1)),
            (x0 + r, y, z1), ('A', (x0 + k, y, z1 - k), (x0, y, z1 - r)), (x0, y, z0 + r), ('A', (x0 + k, y, z0 + k), (x0 + r, y, z0))]


def opening(more, top, less=0.0):
    """The opening in the front, `more` wider all round: straight sides, round corners at the bottom, open at the top."""
    h, low, r = WINDOW['half'] + more - less, WINDOW['low'] - more + less, WINDOW['r'] + more - less
    k = r * (1 - math.sqrt(0.5))
    return [(h, 0, top), (h, 0, low + r), ('A', (h - k, 0, low + k), (h - r, 0, low)), (r - h, 0, low), ('A', (k - h, 0, low + k), (-h, 0, low + r)), (-h, 0, top), (h, 0, top)]


def line(f, a, b, n):
    return ('S', [(f(z), z) for z in steps(a, b, n)][1:])


# ================================================================ the parts
def meter(root):
    """Stands in for the real thing, to see that everything fits. Not to be printed."""
    p = Part(root, 'Meter (not printed)', 'board')
    z, g = BOARD_Z, GLASS
    back = g + TO_BACK
    p.solid(p.draw('y', 'display', rounded(0, z + 0.4 + 18.14, 19.39, 36.28, 3.2)), g, g + 1.46)
    p.solid(p.draw('y', 'clear layer', rounded(0, z + PCB_H / 2, 19.6, 35.6, 2.4)), g + 1.46, back - 0.9)
    p.solid(p.draw('y', 'board', rounded(0, z + PCB_H / 2, PCB_W, PCB_H, 2.6)), back - 0.9, back)
    p.box((-4.47, 4.47), (back + 0.05, g + USB_BACK), (z - 1.16, z + 6.2), name='USB socket')
    p.box((-5.7, 5.2), (back, back + 1.9), (z + 7.9, z + 13.6), name='card slot')
    p.box((-4.7, 7.4), (g + 1.4, back - 0.1), (z - 1.4, z + 0.5), name='ribbon')
    for s in (-1, 1):
        p.box((s * 8.3, s * 10.1), (back, back + 1.8), (z + 4.75, z + 9.45), name='switch')
        p.box((s * 10.0, s * BUTTON[0]), (BUTTON[1] - 0.6, BUTTON[1] + 0.6), (BUTTON[2] - 1, BUTTON[2] + 1), name='BOOT' if s < 0 else 'RST')
        for x, height in POSTS:
            p.solid(p.draw('y', 'post', ['circle', (s * x, 0, height), 1.72]), back, g + POST_BACK)
    y = back + 1.7
    plug = [((q[0], q[2] + y, 0) if not isinstance(q[0], str) else ('A', (q[1][0], q[1][2] + y, 0), (q[2][0], q[2][2] + y, 0))) for q in rounded(0, 0, 12.4, 7.4, 3.2)]
    p.solid(p.draw('z', 'plug', plug), z - 24, z - 1.4)
    return p


def hull(root):
    p = Part(root, 'Hull', 'white')
    body = p.turned('outside', [(0, WAIST), (hull_r(WAIST), WAIST), line(hull_r, WAIST, JOINT, 18), (0, JOINT), (0, WAIST)])
    body = p.box((-40, 40), (-40, FACE), (WAIST - 1, JOINT + 1), 'cut', [body], 'flat front')

    # The room inside. Whatever is taken out of it stays standing in the hull.
    room = p.turned('inside', [(0, FLOOR), (hull_in(FLOOR), FLOOR), line(hull_in, FLOOR, JOINT, 18), (0, JOINT), (0, FLOOR)])
    room = p.box((-40, 40), (-40, GLASS), (WAIST, JOINT + 1), 'cut', [room], 'front wall')
    # Retain material behind the slide. The carrier guides the board itself.
    room = p.box((-11.7, 11.7), (GLASS, -5), (78, JOINT), 'join', [room], 'carrier entrance')
    for s in (-1, 1):
        rail = [(s * 11.68, 0, 48.5), (s * 16.8, 0, 43.38), (s * 16.8, 0, JOINT),
                (s * 11.68, 0, JOINT), (s * 11.68, 0, 48.5)]
        room = p.solid(p.draw('y', 'back of slide', rail), GLASS, -9.75, 'cut', [room])
        # a thicker wall behind the grooves of the side fins
        low = 66 if s < 0 else 77
        o = [(s * behind(low + 2), 0, low + 2), ('S', [(s * behind(z), 0, z) for z in steps(low + 2, JOINT, 8)][1:]), (s * 30, 0, JOINT), (s * 30, 0, low - 1), (s * plain(low - 1), 0, low - 1), (s * behind(low + 2), 0, low + 2)]
        room = p.solid(p.draw('y', 'behind the fin', o), FIN_Y - 3.4, FIN_Y + 3.4, 'cut', [room])
    o = [(0, behind(79, True), 79), ('S', [(0, behind(z, True), z) for z in steps(79, JOINT, 6)][1:]), (0, 30, JOINT), (0, 30, 75), (0, plain(75, True), 75), (0, behind(79, True), 79)]
    room = p.solid(p.draw('x', 'behind the rear fin', o), -3.4, 3.4, 'cut', [room])
    body = p.combine(body, [room], 'cut', 'hollow')

    # The front: the panel slides down behind its edges, from the top.
    top = JOINT + 1
    p.solid(p.draw('y', 'opening', opening(0, top)), -20, FACE + LAND, 'cut', [body])
    p.solid(p.draw('y', 'slope behind its edge', opening(0, top)), FACE + LAND, FACE + LAND + SLOPE, 'cut', [body], 45)
    p.solid(p.draw('y', 'room for the panel', opening(SLOPE, top)), FACE + LAND + SLOPE - 0.01, GLASS + 0.1, 'cut', [body])
    for s in (-1, 1):
        p.box((s * 10.5, s * (FLANGE + PLAY)), (FACE + LAND + SLOPE, TRACK_BACK + 0.15),
              (50.4, top), 'cut', [body], 'captured slide')
        # Two short crush ribs bias the carrier forward into the bevels.
        # Full-length interference would make the whole slide bind.
        for z in TRACK_PADS:
            back = TRACK_BACK + 0.15
            rib = [(0, back - d, z + dz) for d, dz in
                   [(-0.25, -0.9), (PAD_DEPTH, -0.22), (PAD_DEPTH, 0.22), (-0.25, 1.45), (-0.25, -0.9)]]
            p.solid(p.draw('x', 'slide grip', rib), s * 11.72, s * 12.33, 'join', [body])
    # Thin spots beside the screen: the light of the meter shows through them.
    for s in (-1, 1):
        p.solid(p.draw('y', 'lights', *[['circle', (s * SPOT_X, 0, z), SPOT_R] for z in SPOTS]), FACE + GLOW, -9.5, 'cut', [body])
    # And Pip, hidden in the lower front until the light is on.
    right, left = ([(s * x, 0, z) for x, z in CHEEK + EAR] for s in (1, -1))
    n = len(CHEEK)
    face = p.solid(p.draw('y', 'Pip', [right[0], ('S', right[1:n]), *right[n:], *left[:n - 1:-1], left[n - 1], ('S', left[n - 2::-1])]), FACE + GLOW, GLASS + 1)
    face = p.solid(p.draw('y', 'eyes', *[['circle', (s * EYES['x'], 0, EYES['z']), EYES['r']] for s in (-1, 1)]), FACE, GLASS + 2, 'cut', [face])
    p.combine(body, [face], 'cut', 'Pip')

    # The fins: a groove outside, and slots for the hooks.
    for s, kind in ((-1, 'left'), (1, 'right')):
        y = (FIN_Y - SLOT_W / 2, FIN_Y + SLOT_W / 2)
        o = [(s * groove(70), 0, 70), ('S', [(s * groove(z), 0, z) for z in steps(70, JOINT, 8)][1:]), (s * 40, 0, JOINT), (s * 40, 0, 70), (s * groove(70), 0, 70)]
        p.solid(p.draw('y', 'groove for the ' + kind + ' fin', o), *y, 'cut', [body])
        for t, inside in (((TOP, 13.0), (MIDDLE, 14.0), (PUSH, 10.6)) if s < 0 else ((TOP, 13.0), (LOW, 13.2))):
            p.box((s * inside, s * 40), y, slot(t), 'cut', [body], 'slot')
        # room for the hooks where they pass the rails
        p.solid(p.draw('y', 'room for the hooks', [(s * 12.6, 0, 79.5), (s * 12.6, 0, JOINT + 1), (s * behind(JOINT), 0, JOINT + 1), ('S', [(s * (behind(z) - .02), 0, z) for z in steps(JOINT, 79.5, 6)]), (s * 12.6, 0, 79.5)]), *y, 'cut', [body])
        z = (51.5, 62) if s < 0 else (45.0, 54.5)
        p.solid(p.draw('y', 'room for the hook', [(s * 12.4, 0, z[0]), (s * 12.4, 0, z[1]), (s * (plain(z[1]) - .02), 0, z[1]), ('S', [(s * (plain(q) - .02), 0, q) for q in steps(z[1], z[0], 4)][1:]), (s * 12.4, 0, z[0])]), *y, 'cut', [body])
    o = [(0, groove(70, True), 70), ('S', [(0, groove(z, True), z) for z in steps(70, JOINT, 8)][1:]), (0, 40, JOINT), (0, 40, 70), (0, groove(70, True), 70)]
    p.solid(p.draw('x', 'groove for the rear fin', o), -SLOT_W / 2, SLOT_W / 2, 'cut', [body])
    for t in (TOP, LOW):
        p.box((-SLOT_W / 2, SLOT_W / 2), (13.5, 40), slot(t), 'cut', [body], 'slot')

    # A short pinch right at the bottom of the top slot. The tip of the hook
    # passes above it on the way in. Only the last fraction of the drop is snug.
    for direction in (-1, 1, 0):
        rear = direction == 0
        start = behind(TOP[0], rear) + 0.25
        for side in (-1, 1):
            def pad(dw, h):
                w = side * (SLOT_W / 2 - dw)
                z = slot(TOP)[0] + h
                return (w, 0, z) if rear else (0, FIN_Y + w, z)
            rib = [pad(-0.2, -0.1), pad(GRIP, -0.1), pad(GRIP, 0.25), pad(-0.2, 0.93), pad(-0.2, -0.1)]
            sign = direction or 1
            p.solid(p.draw('y' if rear else 'x', 'fin grip', rib), sign * start, sign * (start + 1.1), 'join', [body])

    # Below: the collar that turns onto the tube of the cloud. Above: the tube for the nose, open in front.
    p.turned('collar', [(0, WAIST - 1), (COLLAR + 0.5, WAIST - 1), (COLLAR + 0.5, WAIST), (COLLAR, WAIST + 0.5), (COLLAR, FLOOR + 1), (0, FLOOR + 1), (0, WAIST - 1)], 'cut', [body])
    body = p.combine(body, [p.put(grooves(COLLAR, TUBE, WAIST, LOW_LUGS, LOW_SNAP), 'grooves for the cloud')], 'cut')
    end = JOINT + 5.3
    neck = stack([(NECK, JOINT), (NECK, end - 0.5), (NECK - 0.5, end)])
    merge(neck, stack([(NECK_IN, JOINT - 1), (NECK_IN, end - 0.8), (NECK_IN + 0.4, end)]), 'cut')
    merge(neck, brick((-13, 13), (-20, -9.35), (JOINT - 1, end + 1)), 'cut')
    fingers(neck, NECK, JOINT, HIGH_SNAP)
    p.combine(body, [p.put(neck, 'neck with spring catches'), p.put(lugs(NECK, JOINT, HIGH_LUGS), 'lugs for the nose')], 'join')
    return p


def test_piece(root):
    """The actual slide and all its grips in an open-backed test stand."""
    p = hull(root)
    p.c.name = 'Test piece'
    p.box((-16.5, 16.5), (-40, -9.45), (42.1, JOINT), 'common', [p.c.bRepBodies.item(0)], 'slice')
    for s in (-1, 1):
        p.box((s * 12, s * 15.7), (-14, -1.5), (42.1, 44.1), 'join', [p.c.bRepBodies.item(0)], 'foot')
    return p


def nose(root):
    p = Part(root, 'Nose', 'red')
    o = [(CAP + 0.5, JOINT), (18.6, JOINT), (19.0, JOINT + 0.4), ('S', [(nose_r(z), z) for z in steps(JOINT + 0.4, 118.2, 16)][1:]), (1.6, 120.02), ('A', (2.7, 122.2), (0, 124.9)), (0, 112.4), (1.5, 112.4), (CAP, JOINT + 7.85), (CAP, JOINT + 0.5), (CAP + 0.5, JOINT)]
    body = p.turned('nose', o)
    p.combine(body, [p.put(grooves(CAP, NECK, JOINT, HIGH_LUGS + (270,), HIGH_SNAP), 'grooves')], 'cut')
    return p


def bell(root):
    p = Part(root, 'Engine bell', 'dark')
    r = TUBE + LUG + 0.25                                   # it has to pass over the lugs
    p.turned('bell', [(BELL_IN, CLOUD), (18.3, CLOUD), (18.3, CLOUD + 1.1), (bell_r(CLOUD + 2), CLOUD + 2), line(bell_r, CLOUD + 2, 28.6, 4), (bell_r(28.6) + 0.5, 29.1), (bell_r(29.9) + 0.5, 29.9), (bell_r(30.4), 30.4), line(bell_r, 30.4, WAIST, 3), (r, WAIST), (r, 30), (BELL_IN, CLOUD)])
    return p


def panel(root):
    """A face-down carrier. Load the board and snap on the H spring before insertion."""
    p = Part(root, 'Screen frame', 'dark')
    top, y = JOINT + 3, FACE + LAND - PLAY + 0.09
    a = p.solid(p.draw('y', 'front', opening(0, top, PLAY)), FACE - 0.5, y)
    b = p.solid(p.draw('y', 'slope', opening(0, top, PLAY)), y, y + SLOPE, taper=45)
    c = p.solid(p.draw('y', 'flat screen seat', opening(SLOPE, top, PLAY)), y + SLOPE, GLASS)
    body = p.combine(a, [b, c], 'join')
    p.box((-30, 30), (-20, 0), (JOINT - 0.15, JOINT + 9), 'cut', [body], 'top')
    w, low, high = LIT[0] + 0.8, LIT[1] - 0.45, LIT[2] + 0.4
    middle, y = (low + high) / 2, GLASS - 0.4
    small, large = rounded(0, middle, w, high - low, 2.6), rounded(0, middle, w + 2.1, high - low + 3.8, 3.6)
    p.solid(p.draw('y', 'window', small), y, GLASS + 1, 'cut', [body])
    p.loft(p.draw('y', 'window, back', [_lift(q, y) for q in small], at=y), p.draw('y', 'window, front', [_lift(q, FACE - 0.5) for q in large], at=FACE - 0.5), 'cut', [body])
    for s in (-1, 1):
        def strip(name, x0, x1, back, low, high):
            return p.box((s * x0, s * x1), (GLASS - 0.3, back), (low, high), 'join', [body], name)
        # The flange is continuous. The guides stop short of both switches.
        strip('slide flange', 10.2, FLANGE, TRACK_BACK, 50.55, 91.35)
        strip('lower guide', GUIDE, GUIDE + POST_WALL, -7.25, 51.65, 53.6)
        strip('upper guide', GUIDE, GUIDE + POST_WALL, -7.25, 78, 84.6)
        strip('lower corner ledge', 7.65, 9.7, -7.15, 48.4, BOARD_Z)
        # Follow the PCB corners outside the glass profile. The glass extends
        # beyond the centre of the board and must pass the stops on insertion.
        stop = [(s * x, 0, z) for x, z in [(8.35, 86.51), (10.55, 85.19), (10.55, 89.45),
                                          (8.35, 89.45), (8.35, 86.51)]]
        p.solid(p.draw('y', 'upper corner ledge', stop), GLASS - 0.2, -7.15, 'join', [body])
        strip('spring latch', GUIDE, GUIDE + POST_WALL, CLIP_Y + 1.9, LATCH_LOW, LATCH_HIGH)
        p.box((s * 10, s * 12), (CLIP_Y - CLIP_T - 0.4, CLIP_Y),
              (EAR_LOW - 0.22, EAR_HIGH + 0.22), 'cut', [body], 'spring window')
        # Lead-in to ease the spring ears past the bridges.
        edge = [(s * x, y, 0) for x, y in [(10, 1.0), (GUIDE, 1.0), (GUIDE + 0.72, 2.2),
                                           (GUIDE + 0.72, 3), (10, 3), (10, 1.0)]]
        p.solid(p.draw('z', 'lead in', edge), LATCH_LOW - 1, LATCH_HIGH + 1, 'cut', [body])
    return p


def _lift(q, y):
    return ('A', (q[1][0], y, q[1][2]), (q[2][0], y, q[2][2])) if q[0] == 'A' else (q[0], y, q[2])


def _fin(root, kind, name):
    p = Part(root, name, 'red')
    rear, s = kind == 'rear', -1 if kind == 'left' else 1

    def at(q):
        if q[0] == 'S':
            return ('S', [at(k) for k in q[1]])
        return (0, q[0], q[1]) if rear else (s * q[0], 0, q[1])
    side = (-FIN_T / 2, FIN_T / 2) if rear else (FIN_Y - FIN_T / 2, FIN_Y + FIN_T / 2)
    made = {k: p.solid(p.draw('x' if rear else 'y', k, [at(q) for q in o]), *side) for k, o in fin_outlines(kind).items()}
    body = made.pop('blade')
    room = p.turned('room for the hull', [(0, 36), (hull_r(36) + gap(36, kind), 36), line(lambda z: hull_r(z) + gap(z, kind), 36, 62, 14), (0, 62), (0, 36)])
    body = p.combine(body, [room], 'cut', 'clear of the hull')
    body = p.combine(body, list(made.values()), 'join', 'fin')
    # A bevel along the outer edges, which are the ones you see and squeeze.
    edges = adsk.core.ObjectCollection.create()
    across_ = (lambda q: (q.y * 10, q.x * 10)) if rear else (lambda q: (abs(q.x) * 10, q.y * 10))
    for e in body.edges:
        ends = [across_(v.geometry) for v in (e.startVertex, e.endVertex) if v] + [across_(e.pointOnEdge)]
        heights = [v.geometry.z * 10 for v in (e.startVertex, e.endVertex) if v] + [e.pointOnEdge.z * 10]
        flat_ = all(abs(abs(b - (0 if rear else FIN_Y)) - FIN_T / 2) < 1e-3 for a, b in ends)
        if flat_ and all(a > fin_edge(h) + further(h, rear) - 0.02 or (h < 44.9 and abs(a - fin_back(h) - further(h, rear)) < 0.02) for (a, b), h in zip(ends, heights)):
            edges.add(e)
    if edges.count:
        i = p.c.features.chamferFeatures.createInput2()
        i.chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, adsk.core.ValueInput.createByReal(BEVEL / 10), False)
        p.c.features.chamferFeatures.add(i).name = 'bevel'
    # The right one and the rear one look alike: one dot or two, on a hook that disappears in the wall, tell which is which.
    z, near = (LOW[0] + LOW[1]) / 2, plain((LOW[0] + LOW[1]) / 2, rear)
    dots = dict(right=[near + 0.25], rear=[near - 0.95, near + 1.1]).get(kind)
    if dots:
        circles = p.draw('x' if rear else 'y', 'dots', *[['circle', at((d, z)), 0.7] for d in dots])
        p.solid(circles, *((side[0] - 0.1, side[0] + 0.45) if rear else (side[1] - 0.45, side[1] + 0.1)), 'cut', [body])
    return p


def fin_left(root):
    return _fin(root, 'left', 'Fin, left (button)')


def fin_right(root):
    return _fin(root, 'right', 'Fin, right')


def fin_rear(root):
    return _fin(root, 'rear', 'Fin, rear')


def _clip(root, name, adjustment, dots):
    """Single flat print. Both ears register in the carrier and four independent leaves load the posts."""
    p = Part(root, name, 'dark')
    front = CLIP_Y - CLIP_T
    bar = [(x, y, 0) for x, y in [(-EAR_X, CLIP_Y), (EAR_X, CLIP_Y), (EAR_X, front + 0.5),
                                   (EAR_X - 0.5, front),
                                   (-EAR_X + 0.5, front), (-EAR_X, front + 0.5), (-EAR_X, CLIP_Y)]]
    body = p.solid(p.draw('z', 'latch bar', bar), EAR_LOW, EAR_HIGH)
    p.box((-10.10, 10.10), (front - 1.25, front + 0.15), (EAR_LOW, EAR_HIGH), 'join', [body], 'stiff centre')
    # The short central pointer identifies the end away from the USB socket.
    arrow = [(x, 0, z) for x, z in [(-2.5, 70), (2.5, 70), (0, 73.5), (-2.5, 70)]]
    p.solid(p.draw('y', 'up', arrow), front, CLIP_Y, 'join', [body])
    for s in (-1, 1):
        for i, (x, z) in enumerate(POSTS):
            low, high = (z - 1.3, EAR_LOW + 0.4) if not i else (EAR_HIGH - 0.4, z + 1.3)
            p.box((s * (x - 1.5), s * (x + 1.5)), (front, CLIP_Y), (low, high), 'join', [body], 'leaf')
            p.box((s * (x - 1.25), s * (x + 1.25)), (GLASS + POST_BACK - PRELOAD - adjustment, front + 0.2),
                  (z - 1.2, z + 1.2), 'join', [body], 'post pad')
    for i in range(dots):
        x = (i - (dots - 1) / 2) * 2.7
        p.solid(p.draw('y', 'fit mark', ['circle', (x, 0, (EAR_LOW + EAR_HIGH) / 2), 0.78]),
                front - 2, CLIP_Y + 1, 'cut', [body])
    return p


def clip(root):
    return _clip(root, 'Spring clip', 0, 2)


# Same latch and arm stiffness, different pad reach for variations in the assembled board.
def clip_short(root):
    return _clip(root, 'Short pads', -0.6, 1)


def clip_long(root):
    return _clip(root, 'Long pads', 0.6, 3)


def cloud(root):
    p = Part(root, 'Cloud', 'white')

    def lump(l, less=0.0):
        a = math.radians(l[0])
        at = (l[1] * math.cos(a), l[1] * math.sin(a), l[2])
        b = ball(at, l[3] - less)
        return b if not less else merge(b, brick((at[0] - 30, at[0] + 30), (at[1] - 30, at[1] + 30), (-30, at[2] + CEILING * (l[3] - less))), 'common')
    solid = stack(CORE)
    for l in LUMPS:
        merge(solid, lump(l))
    merge(solid, brick((-60, 60), (-60, 60), (0, CLOUD)), 'common')
    hollow = stack([(TRAY + 0.4, -1), (TRAY + 0.4, 0), (TRAY, 0.4), (TRAY + 0.6, 1.0), (TRAY + 0.6, 1.2), (TRAY, 1.8), (TRAY, 2.0), (22.3, 5.8), (16.9, 13.8), (TUBE_IN, 19.1)])
    for l in LUMPS[:HOLLOW]:
        merge(hollow, lump(l, SKIN))
    for s in (-1, 1):
        merge(hollow, stack(POCKET, s * COINS['x'], COINS['y']))
    for x, y, r, top in RELIEFS:
        merge(hollow, stack([(r, top - 1.63), (r, top)], x, y))
    # Keep a continuous lip, even where a hollow lobe would swallow a tray catch.
    lip = stack([(FOOT - 0.1, 0), (FOOT - 0.1, 2.2)])
    merge(lip, stack([(TRAY + 0.25, -1), (TRAY + 0.25, 0), (TRAY - 0.15, 0.4),
                      (TRAY - 0.15, 0.44), (TRAY + 0.58, 1.04), (TRAY + 0.58, 1.2),
                      (TRAY, 1.8), (TRAY, 3)]), 'cut')
    merge(solid, hollow, 'cut')
    merge(solid, lip)
    merge(solid, stack([(TUBE, 18.6), (TUBE, WAIST + 4.6), (TUBE - 0.5, WAIST + 5.1)]))
    merge(solid, stack([(BELL_IN - 0.25, CLOUD - 1), (BELL_IN - 0.25, CLOUD), (BELL_IN - 0.55, CLOUD + 1.4)]))    # keeps the bell in the middle
    merge(solid, lugs(TUBE, WAIST, LOW_LUGS))
    merge(solid, stack([(TUBE_IN, -1), (TUBE_IN, 60)]), 'cut')
    fingers(solid, TUBE, WAIST, LOW_SNAP)
    way = _t().createCylinderOrCone(_p(0, 9, 4.2), CABLE / 10, _p(0, 60, 4.2), CABLE / 10)
    merge(way, brick((-CABLE, CABLE), (9, 60), (-2, 4.2)))
    merge(solid, way, 'cut')
    p.put(solid, 'cloud')
    return p


def tray(root):
    """Closes the cloud from below and holds two stacks of coins, so the rocket stands firmly."""
    p = Part(root, 'Coin tray', 'white')
    t = COINS['floor']
    body = stack([(TRAY - 0.7, 0), (TRAY - 0.3, 0.4), (TRAY - 0.3, t)])
    for s in (-1, 1):                                       # low walls around the coins, where the cloud leaves room
        x, y, r = s * COINS['x'], COINS['y'], COINS['r']
        wall = merge(stack([(r + 0.9, t - 0.5), (r + 0.9, t + 2.5)], x, y), stack([(r, 0), (r, 20)], x, y), 'cut')
        merge(body, merge(wall, stack([(21.2, 0), (21.2, 20)]), 'common'))
    merge(body, brick((-CABLE + 0.3, CABLE - 0.3), (22, FOOT + 1.5), (0, t)))      # closes the way out for the cable below
    for a in TONGUES:                                # three springy tongues that click into the cloud
        gap_ = merge(cake(stack([(TRAY - 1.7, -1), (TRAY - 1.7, 9)]), a - 19, a + 19), stack([(TRAY - 2.7, -2), (TRAY - 2.7, 10)]), 'cut')
        end_ = merge(cake(stack([(TRAY + 2, -1), (TRAY + 2, 9)]), a + 17, a + 19), stack([(TRAY - 2.7, -2), (TRAY - 2.7, 10)]), 'cut')
        merge(merge(body, gap_, 'cut'), end_, 'cut')
        bump = cake(stack([(TRAY - 0.4, 0.3), (TRAY + 0.35, 1.0), (TRAY + 0.35, 1.1), (TRAY - 0.05, t)]), a + 11, a + 16.9)
        merge(body, merge(bump, stack([(TRAY - 1.2, 0), (TRAY - 1.2, 3)]), 'cut'))
    p.put(body, 'tray')
    return p


PARTS = [('Meter (not printed)', meter), ('Hull', hull), ('Nose', nose), ('Engine bell', bell), ('Screen frame', panel), ('Fin, left (button)', fin_left),
         ('Fin, right', fin_right), ('Fin, rear', fin_rear), ('Spring clip', clip), ('Cloud', cloud), ('Coin tray', tray), ('Test piece', test_piece),
         ('Short pads', clip_short), ('Long pads', clip_long)]


# ================================================================ running it
TAG = ('pipnik', 'rocket')
COLOURS = {'white': 'Plastic - Matte (White)', 'red': 'Plastic - Matte (Red)', 'dark': 'Plastic - Matte (Black)', 'board': 'Plastic - Matte (Green)'}


def own_document(app):
    """The design made by an earlier run, or a new document."""
    for i in range(app.documents.count):
        d = app.documents.item(i)
        design = adsk.fusion.Design.cast(d.products.itemByProductType('DesignProductType'))
        if design and design.attributes.itemByName(*TAG):
            d.activate()
            return design
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    design = adsk.fusion.Design.cast(app.activeProduct)
    design.attributes.add(TAG[0], TAG[1], '1')
    return design


def make(folder, wanted=()):
    """Builds the parts named in `wanted` (all of them if it is empty) and exports them. Returns what was made."""
    app = adsk.core.Application.get()
    design = own_document(app)
    root, out = design.rootComponent, design.exportManager
    library = app.materialLibraries.itemByName('Fusion Appearance Library')
    os.makedirs(folder, exist_ok=True)
    todo = [(name, f) for name, f in PARTS if not wanted or f.__name__ in wanted]
    for i in reversed(range(root.occurrences.count)):
        if root.occurrences.item(i).component.name in [name for name, f in todo]:
            root.occurrences.item(i).deleteMe()
    made = []
    for name, f in todo:
        if f is test_piece and not wanted:                  # the whole rocket, without the test piece on top of it
            # Not as a Fusion archive (.f3d): Fusion fills those up with leftovers of its memory, even of your sign-in.
            out.execute(out.createSTEPExportOptions(os.path.join(folder, 'rocket.step'), root))
        part = f(root)
        paint = library and library.appearances.itemByName(COLOURS[part.color])
        for b in part.c.bRepBodies:
            if paint:
                b.appearance = paint
        o = out.createSTLExportOptions(part.occ, os.path.join(folder, f.__name__ + '.stl'))
        o.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh
        o.isBinaryFormat = True
        out.execute(o)
        part.occ.isLightBulbOn = f not in (test_piece, clip_short, clip_long)
        made.append((name, part))
    return made


def run(context):
    """What Fusion calls when this file is one of its own scripts."""
    made = make(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'build'))
    adsk.core.Application.get().userInterface.messageBox('%d parts built and exported to case/build.\nNext: uv run case/make.py' % len(made))
