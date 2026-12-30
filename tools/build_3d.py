"""Build the 3D page (site/3d.html) from apartment.json.

The plan page's drawing helpers record plain geometry while they draw (build_plans.REC); every record becomes simple
solids in centimetres: walls to the ceiling, lintels over doors, sills and glass in the windows, door leaves open and
shut (the viewer's Doors switch picks), sliding glass doors, frames and roller shutters on every exterior opening,
floors and ceilings per room, skirting, light fittings, and any furniture, joinery and garden the plan draws. The
scene is inlined into tools/viewer.html, which draws it with three.js. The viewer marks the places a project may word
or set up differently as <@name>default</@name> (see viewer_html).

A project with its own design layouts runs this file inside its own build_3d.py and replaces the hooks below
(before, column_top, tv_wall, pendant_style, details, grounds, art, labels_for, lighting, garden, site_rect, finish).

  python3 tools/build_3d.py            -> site/3d.html
"""
import base64, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import apartment  # noqa: E402
import build_plans as bp  # noqa: E402
import openings as op  # noqa: E402
import sunpath  # noqa: E402

ROOT = apartment.ROOT
CEIL = apartment.CEIL          # slab soffit
HEAD = apartment.HEAD          # door and sliding-door head
GLAZED_DOORS = []              # boxes of glazed doors the plan draws as plain openings
TALL = ('Wardrobe', 'Pantry', 'Cleaning', 'Iron', 'Larder', 'Toys', 'Coats')

items = []
DOORN = [0]        # numbers the doors and sliding leaves, so each can be opened or shut on its own ('d-open.N')
FURN = [None]      # 'loose' or 'built' while building furniture records (the viewer's Furniture switch)
LOOSE = {'chair', 'sofa', 'bed', 'roundtable', 'stool', 'rug', 'nightstand', 'bench', 'piano', 'pouf', 'playhouse', 'plant', 'dtable'}

def furn_class(r):
    if not r.get('furn'):
        return None
    if r['kind'] in LOOSE or (r['kind'] == 'rect' and r.get('cls') == 'table'):
        return 'loose'
    return 'built'

def box(x0, y0, x1, y1, z0, z1, mat, ctx=None, tag=None):
    x0, x1 = sorted((x0, x1)); y0, y1 = sorted((y0, y1))
    if x1 - x0 < 0.5 or y1 - y0 < 0.5 or z1 - z0 < 0.5:
        return
    d = {'t': 'b', 'b': [round(v, 1) for v in (x0, y0, z0, x1, y1, z1)], 'm': mat}
    if ctx:
        d['v'] = ctx
    if tag:
        d['g'] = tag
    if FURN[0]:
        d['f'] = FURN[0]
    items.append(d)

def cyl(cx, cy, r, z0, z1, mat, ctx=None):
    d = {'t': 'c', 'c': [round(cx, 1), round(cy, 1)], 'r': r, 'z': [z0, z1], 'm': mat}
    if ctx:
        d['v'] = ctx
    if FURN[0]:
        d['f'] = FURN[0]
    items.append(d)

def rounded_rect(x0, y0, x1, y1, r, n=10):
    """Outline of a rectangle with round corners, anticlockwise, for extruded table tops."""
    import math
    pts = []
    for cx, cy, a0 in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts

def wc_model(cx, cy, facing, ctx):
    """A toilet on the plan's own symbol: the cistern on the wall, a pan round in front that narrows to its foot, a closed lid."""
    turn = {'s': (0, 1), 'n': (0, -1), 'e': (1, 0), 'w': (-1, 0)}[facing]          # the way it faces
    at = lambda u, v: (cx + u * turn[1] + v * turn[0], cy - u * turn[0] + v * turn[1])      # u across, v out from the wall
    a, b = at(-19, -32), at(19, -14)
    box(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]), 36, 78, 'ceramic', ctx)
    for half, back, front, z0, z1, mat in ((12, -31, 16, 0, 16, 'ceramic'), (15.5, -31, 26, 16, 30, 'ceramic'), (18, -31, 33, 30, 40, 'ceramic'),
                                           (18.4, -13, 33.5, 40.6, 44, 'white')):
        mid = back + (front - back) * .5
        rim = [at(half * math.cos(math.pi * i / 16), mid + (front - mid) * math.sin(math.pi * i / 16)) for i in range(17)]
        poly([at(-half, back), at(half, back)] + rim, z0, z1, mat, ctx)

def poly(pts, z0, z1, mat, ctx=None, tag=None):
    if len(pts) < 3 or z1 - z0 < 0.5:
        return
    d = {'t': 'p', 'p': [[round(x, 1), round(y, 1)] for x, y in pts], 'z': [z0, z1], 'm': mat}
    if ctx:
        d['v'] = ctx
    if tag:
        d['g'] = tag
    if FURN[0]:
        d['f'] = FURN[0]
    items.append(d)


def slant3d(r, ctx=None):
    """A wall at its own angle (a 'slant' record): its outline raised to the ceiling, cut around its openings; a window
    gets its sill wall, head wall, frame, glass and stone sill, all at the wall's angle."""
    (x0, y0), (x1, y1) = r['line']; t = r['t']
    L = math.hypot(x1 - x0, y1 - y0) or 1; ux, uy = (x1 - x0) / L, (y1 - y0) / L; nx, ny = -uy, ux
    P = lambda a, o: (x0 + ux * a + nx * o, y0 + uy * a + ny * o)
    q4 = lambda a0, a1, o0, o1: [P(a0, o0), P(a1, o0), P(a1, o1), P(a0, o1)]
    pr = [(p[0] - x0) * ux + (p[1] - y0) * uy for p in r['poly']]
    cur, lo, hi = min(pr) - 1, min(pr) - 1, max(pr) + 1
    ops = sorted(r.get('openings') or [], key=lambda o: o[0])
    for o in ops + [[hi + 1, hi + 1]]:
        if o[0] > cur:
            poly(bp.clip_along([tuple(p) for p in r['poly']], x0, y0, ux, uy, cur, min(o[0], hi)), 0, CEIL, 'wall', ctx, 'wall')
        cur = max(cur, o[1])
        if o[0] > hi:
            break
        part = bp.clip_along([tuple(p) for p in r['poly']], x0, y0, ux, uy, o[0], o[1])
        w = o[2] if len(o) > 2 and isinstance(o[2], dict) else None
        if w:                                         # a window
            z0, z1 = w['s'], w['s'] + w['h']
            poly(part, 0, z0, 'wall', ctx, 'wall'); poly(part, z1, CEIL, 'wall', ctx, 'wall')
            poly(q4(o[0], o[1], -3, 3), z0, z0 + 4, 'frame', ctx); poly(q4(o[0], o[1], -3, 3), z1 - 4, z1, 'frame', ctx)
            poly(q4(o[0], o[0] + 4, -3, 3), z0, z1, 'frame', ctx); poly(q4(o[1] - 4, o[1], -3, 3), z0, z1, 'frame', ctx)
            poly(q4(o[0] + 4, o[1] - 4, -1, 1), z0 + 4, z1 - 4, 'glass', ctx)
            if z0 > 2:
                poly(q4(o[0] - 3, o[1] + 3, -t / 2 - 3, t / 2 + 3), z0 - 3, z0, 'stone', ctx)
        else:                                         # a door or passage: the wall over it
            poly(part, HEAD, CEIL, 'wall', ctx, 'wall')


def sphere(cx, cy, z, r, mat, sy=1.0, ctx=None, dt=None):
    d = {'t': 's', 'c': [round(cx, 1), round(cy, 1)], 'z': z, 'r': r, 'sy': sy, 'm': mat}
    if ctx:
        d['v'] = ctx
    if dt is not None:                                  # fewer facets for small pieces (blooms)
        d['dt'] = dt
    if FURN[0]:
        d['f'] = FURN[0]
    items.append(d)

def shrub(r, ctx=None):
    """A garden plant built from small leafy lobes: 'mound' (low and rounded), 'grass' (a clump of blades under a haze
    of plumes), 'shrub' (upright, clipped), 'climber' (trained flat against a wall or fins; n: the way it faces).
    spike: the flowers stand above the leaves (lavender); z0: the soil it grows from (a raised bed). Blooms, if any, are dotted over the outside. Placed the same
    way every build: the random numbers come from where the plant stands."""
    import math, random
    (cx, cy), rr, h, form, leaf, bloom = r['c'], r['r'], r['h'], r['form'], r['leaf'], r.get('bloom')
    rnd = random.Random(int(cx * 7919 + cy * 104729 + h))
    R1 = lambda v: round(v, 1)                          # where a lobe sits is drawn, not measured: to the mm
    hf = h * (.62 if r.get('spike') else 1)             # the leaves' height
    lobes = []                                          # (x, y, z, radius, squash)
    if form == 'mound':
        for _ in range(5):
            a, d, q = rnd.uniform(0, 2 * math.pi), rr * rnd.uniform(0, .45), rr * rnd.uniform(.52, .66)
            q = min(q, hf / 1.75)
            lobes.append((cx + d * math.cos(a), cy + d * math.sin(a), rnd.uniform(q * .85, max(q * .85, hf - q * .85)), q, .85))
    elif form == 'shrub':
        for f in (.2, .42, .64, .84):
            for _ in range(2):
                a, q = rnd.uniform(0, 2 * math.pi), rr * rnd.uniform(.55, .7) * (1 - f * .25)
                lobes.append((cx + rr * .3 * math.cos(a), cy + rr * .3 * math.sin(a), h * f, q, .9))
    elif form == 'grass':
        for i in range(5):
            a, d = i * 2 * math.pi / 5 + rnd.uniform(0, .5), rr * rnd.uniform(.15, .45)
            lobes.append((cx + d * math.cos(a), cy + d * math.sin(a), h * .3, rr * .22, h * .3 / (rr * .22)))
    elif form == 'climber':
        nx, ny = r.get('n', (0, 1)); ax, ay = -ny, nx       # along the wall
        z = 28
        while z < h - 12:
            for t in (-.62, 0, .62):
                q = rr * rnd.uniform(.32, .4)
                lobes.append((cx + ax * rr * t + nx * 9 + rnd.uniform(-3, 3), cy + ay * rr * t + ny * 9 + rnd.uniform(-3, 3),
                              z + rnd.uniform(-7, 7), q, .9))
            z += rr * .5
        cyl(cx, cy, 3, r.get('z0', 0), r.get('z0', 0) + 30, 'trunk', ctx)
    z0 = r.get('z0', 0)
    lobes = [(x, y, R1(z0 + z), R1(q), round(sy, 3)) for x, y, z, q, sy in lobes]
    for x, y, z, q, sy in lobes:
        sphere(x, y, z, q, leaf, sy, ctx, 1)
    if not bloom:
        return
    bs = r.get('bs', 3)
    if form == 'grass':                                 # the plumes: a light haze of small tufts over the blades
        for i in range(12):
            a, d = rnd.uniform(0, 2 * math.pi), rr * rnd.uniform(.1, .6)
            sphere(cx + d * math.cos(a), cy + d * math.sin(a), R1(z0 + h * rnd.uniform(.62, .98)), R1(rr * .13), bloom, 1.5, ctx, 0)
        return
    n = {'mound': 12, 'shrub': 16, 'climber': len(lobes)}[form]
    for _ in range(n):
        if r.get('spike'):                              # flower spikes standing above the leaves
            a, d = rnd.uniform(0, 2 * math.pi), rr * rnd.uniform(0, .75)
            sphere(cx + d * math.cos(a), cy + d * math.sin(a), R1(z0 + rnd.uniform(hf, h)), bs, bloom, 1.6, ctx, 0)
            continue
        x, y, z, q, sy = lobes[rnd.randrange(len(lobes))]
        a, e = rnd.uniform(0, 2 * math.pi), rnd.uniform(.05, 1.0)
        if form == 'climber':                           # on the face away from the wall
            nx, ny = r.get('n', (0, 1)); a = math.atan2(ny, nx) + rnd.uniform(-1.2, 1.2); e = rnd.uniform(-.6, .9)
        sphere(x + q * math.cos(a) * math.cos(e), y + q * math.sin(a) * math.cos(e), R1(z + q * sy * math.sin(e)), bs, bloom, 1.0, ctx, 0)


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]

def centre(b):
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)

def opening_of(b):
    """The exterior opening (apartment.json openings) at this box, if any."""
    return next((o for o in op.OPENINGS if overlaps(o[2], b)), None)


def window_spec(b):
    """A window's sill and glass height, from the openings schedule (100 and 120 cm if it is not there)."""
    o = opening_of(b)
    return (o[3], o[4]) if o and o[3] > 0 else (100, 120)

ART = []           # framed art: (image, axis, wall face, side, from, to, bottom, top) in plan cm; images in ASSETS
ASSETS = os.path.join(HERE, 'assets')

def webp_uri(im, quality=80):
    """A picture as a WebP data URI: about a third the size of the same picture as JPEG, at the same look."""
    import io
    buf = io.BytesIO(); im.convert('RGB').save(buf, 'WEBP', quality=quality, method=6)
    return 'data:image/webp;base64,' + base64.b64encode(buf.getvalue()).decode()


def art_uris():
    """Small data URIs of the artworks for the web viewer."""
    from PIL import Image
    out = {}
    for name in sorted({a[0] for a in ART}):
        im = Image.open(os.path.join(ASSETS, f'art_{name}.jpg')).convert('RGB')
        im.thumbnail((384, 384))
        out[name] = webp_uri(im, 80)
    return out

LAYOUTS = {'existing': ('as_built', 'As built')}   # key: (plan function in build_plans, label shown in the viewer)

def windows_and_shutters():
    """Aluminium frames on the windows and sliders, and an exterior roller shutter on every opening:
    guide rails always, the curtain half down ('sh-half') or fully down ('sh-closed')."""
    for o in op.OPENINGS:
        code, _, (x0, y0, x1, y1), sill, hgt, (nx, ny) = o
        door = code.startswith('D')
        z0, top = (0, HEAD) if door else (sill, sill + hgt)
        along_x = bool(ny)
        cy, cx = (y0 + y1) / 2, (x0 + x1) / 2

        def fr(a0, a1, b0, b1, c0, c1, mat='frame', ctx=None):
            # a runs along the opening, b across the wall, c is height
            if along_x:
                box(a0, b0, a1, b1, c0, c1, mat, ctx)
            else:
                box(b0, a0, b1, a1, c0, c1, mat, ctx)
        a0, a1 = (x0, x1) if along_x else (y0, y1)
        c = cy if along_x else cx
        # frame: jambs at both ends; windows also get a head, a sill rail and a mullion (two casement sashes)
        fr(a0, a0 + 5, c - 3, c + 3, z0, top); fr(a1 - 5, a1, c - 3, c + 3, z0, top)
        if not door:
            fr(a0, a1, c - 3, c + 3, top - 5, top); fr(a0, a1, c - 3, c + 3, z0, z0 + 5)
            fr((a0 + a1) / 2 - 2.5, (a0 + a1) / 2 + 2.5, c - 3, c + 3, z0, top)
        # shutter on the outside face
        f = (y0 if ny < 0 else y1) if along_x else (x0 if nx < 0 else x1)
        sg = ny if along_x else nx
        b_out = sorted((f, f + sg * 7))
        fr(a0, a0 + 4, b_out[0], b_out[1], z0, top, 'frame'); fr(a1 - 4, a1, b_out[0], b_out[1], z0, top, 'frame')
        cur = sorted((f + sg * 3, f + sg * 5))
        fr(a0 + 2, a1 - 2, cur[0], cur[1], top - (top - z0) / 2, top, 'shutter', 'sh-half')
        fr(a0 + 2, a1 - 2, cur[0], cur[1], z0, top, 'shutter', 'sh-closed')


MATNAME = {'oak': 'oak', 'oakdark': 'dark oak', 'white': 'white lacquer', 'quartz': 'grey stone', 'travertine': 'travertine',
           'black': 'black', 'fabric': 'oatmeal fabric', 'linen': 'cream upholstery', 'ceramic': 'white ceramic',
           'steel': 'stainless steel', 'sinkst': 'stainless steel', 'stone': 'stone', 'wallpaint': 'painted to match the wall', 'bronze': 'dark bronze', 'brass': 'brushed brass',
           'satin': 'frameless satin-etched glass, oak top rail', 'fluted': 'fluted glass in an oak frame', 'slats': 'oak slats',
           'cstone': 'cream stone', 'flute': 'fluted oak', 'cane': 'cane'}
APPNAME = {'Fridge': 'Fridge', 'Oven·MW': 'Oven and microwave', 'DW': 'Dishwasher', 'W+D': 'Washer-dryer', 'Washer': 'Washing machine'}

def piece_name(r):
    """What the viewer calls a recorded piece, and what it is made of (None: not a piece)."""
    k, t = r['kind'], (r.get('label') or '')
    jm, jt = r.get('m') or 'oak', r.get('top') or 'travertine'
    if k == 'join':
        x0, y0, x1, y1 = r['box']; h = r.get('h') or 90; z0 = r.get('z0') or 0
        thin = min(x1 - x0, y1 - y0)
        if not t:
            if z0 >= 140:
                t = 'Hook rail' if h - z0 <= 6 and thin <= 8 else 'Wall cupboards' if h - z0 > 20 else 'Shelf'
            elif z0 >= 60:
                t = 'Breakfast bar' if jm == 'oak' and 75 <= z0 <= 85 else 'Hook rail' if h - z0 <= 6 and thin <= 8 else 'Worktop'
            elif h <= 95:
                t = 'Island' if thin >= 90 else 'Kitchen run' if r.get('top') else 'Counter'
            else:
                t = 'Oak wall panel' if thin <= 15 else 'Tall joinery'
        mt = MATNAME.get(jm, jm) + (', ' + MATNAME.get(jt, jt) + ' top' if (h or 90) <= 95 and z0 < 60 and t not in ('Breakfast bar', 'Desk') else '')
        t = {'Changing': 'Changing table', 'DB · keys': 'Fuse board and keys cupboard', 'Basket': 'Laundry basket pull-out',
             'Cleaning': 'Cleaning cupboard', 'Iron': 'Ironing board cabinet', 'Broom · vacuum': 'Broom and vacuum cupboard',
             'Bench · shoes': 'Shoe bench', 'Coats · DB · keys': 'Coats, fuse board and keys', 'BBQ · sink · prep': 'Outdoor kitchen',
             'Toys · guest wardrobe': 'Toys and guest wardrobe', 'Media · drawers': 'Media unit with drawers', 'W+D': 'Washer-dryer'}.get(t, t)
        return {'Sink': 'Sink run', 'TV': 'TV unit', 'Counter': 'Counter'}.get(t, t), mt
    if k == 'app':
        return APPNAME.get(t, t), {'Fridge': 'black, in oak joinery', 'Oven·MW': 'black, in oak joinery'}.get(t, 'appliance')
    if k == 'bed':
        x0, y0, x1, y1 = r['box']; w = min(x1 - x0, y1 - y0)
        return ('Double bed' if w >= 140 else 'Single bed'), 'oak frame, linen'
    if k == 'dtable':
        return 'Dining table', 'solid oak, two routed grooves'
    if k == 'stoneisland':
        return 'Island (trial)', 'cream stone, stone end; fluted oak base with an LED strip; black sink, dishwasher'
    if k == 'stonetable':
        return 'Dining table for 8 (trial)', 'cream stone, 8 cm edge, on the island\'s line, stone pedestal'
    if k == 'chair':
        if r.get('m') == 'cream':
            return 'Dining chair', 'cream upholstery, oak frame'
        if r.get('m') == 'cane':
            return 'Dining chair', 'oak frame, cane back, cream seat'
        return ('Armchair', 'oatmeal fabric') if r['s'] >= 60 else ('Chair', 'oak')
    if k == 'stool':
        return ('Counter stool', 'black leather, black frame') if r.get('m') == 'black' else ('Stool', 'oak')
    simple = {'sofa': ('Sofa', 'oatmeal fabric'), 'wc': ('WC', 'white ceramic'), 'basin': ('Basin and vanity', 'oak, white ceramic'),
              'shower': ('Shower', 'stone tray'), 'tub': ('Bath', 'white ceramic'), 'hob': ('Hob', 'black glass'), 'sink': ('Sink', 'black'),
              'rug': ('Rug', 'wool'), 'pouf': ('Pouf', 'fabric'), 'nightstand': ('Bedside table', 'oak'), 'cot': ('Cot', 'oak, linen'),
              'piano': ('Digital piano', 'white'), 'bench': ('Bench', 'white'), 'plant': ('Plant', 'stoneware pot'), 'tree': ('Tree', ''),
              'playhouse': ('Playhouse', 'white, oak roof'), 'pergola': ('Pergola', 'dark bronze aluminium'),
              'screen': ('Garden screen', 'oak slats'), 'roundtable': ('Round table', 'oak')}
    if k in simple:
        return simple[k]
    if k == 'rect':
        c = r.get('cls') or ''
        return {'wall': ('Wall', ''), 'wall neww': ('New wall', ''), 'col': ('Column', ''), 'island': ('Island', 'oak, travertine top'),
                'table': ('Table', 'oak'), 'tv': ('TV on the slatted oak wall', 'oak slats on felt'),
                'gpanel fluted': ('Fluted-glass screen', 'fluted glass in an oak frame'),
                'gpanel satin': ('Etched-glass sliding door', 'frameless satin-etched glass, oak top rail'),
                'gpanel opanel': ('Oak sliding panel', 'oak slats')}.get(c, (None, None))
    return None, None


SKIRT_H, SKIRT_T = 8, 1.2     # painted skirting, 8 cm high and 12 mm proud of the wall

def skirting(R):
    """White skirting along every stretch of wall that bounds a dry room's floor (not across doorways or open sides,
    not in the tiled bathrooms). Walls are found as wall boxes standing on the floor within 3 cm of the floor's edge."""
    walls = [it['b'] for it in items if it['t'] == 'b' and it.get('g') == 'wall' and it['b'][2] == 0]
    def runs(lo, hi, spans):
        spans = sorted((max(lo, a), min(hi, b)) for a, b in spans if b > lo and a < hi)
        out = []
        for a, b in spans:
            if out and a <= out[-1][1] + 0.5:
                out[-1][1] = max(out[-1][1], b)
            else:
                out.append([a, b])
        return [(a, b) for a, b in out if b - a >= 4]
    for r in R:
        if r['kind'] != 'rect' or not r['cls'].startswith('z ') or r['cls'] == 'z wetz':
            continue
        x0, y0, x1, y1 = r['box']
        for a, b in runs(x0, x1, [(w[0], w[3]) for w in walls if abs(w[4] - y0) <= 3]):   # wall beyond the top edge
            box(a, y0, b, y0 + SKIRT_T, 0, SKIRT_H, 'white')
        for a, b in runs(x0, x1, [(w[0], w[3]) for w in walls if abs(w[1] - y1) <= 3]):   # bottom edge
            box(a, y1 - SKIRT_T, b, y1, 0, SKIRT_H, 'white')
        for a, b in runs(y0, y1, [(w[1], w[4]) for w in walls if abs(w[3] - x0) <= 3]):   # left edge
            box(x0, a, x0 + SKIRT_T, b, 0, SKIRT_H, 'white')
        for a, b in runs(y0, y1, [(w[1], w[4]) for w in walls if abs(w[0] - x1) <= 3]):   # right edge
            box(x1 - SKIRT_T, a, x1, b, 0, SKIRT_H, 'white')

def lighting(layout, rooms=()):
    """A light plan any apartment can start from: a ceiling light in each small room, downlights about 1.5 m apart in
    the larger ones, and a wall light outside every glazed door to the garden."""
    out = []
    for r in rooms:
        if not r['r']:
            continue
        x0, y0, x1, y1 = r['r']
        w, d = x1 - x0, y1 - y0
        if w * d < 12e4 or min(w, d) < 200:
            out.append({'k': 'ceil', 'p': [round((x0 + x1) / 2), round((y0 + y1) / 2)]})
            continue
        nx, ny = max(2, round(w / 150)), max(2, round(d / 150))
        for i in range(nx):
            for j in range(ny):
                out.append({'k': 'down', 'p': [round(x0 + w * (i + .5) / nx), round(y0 + d * (j + .5) / ny)]})
    for o in op.OPENINGS:
        if o[3] <= 0:
            fx0, fy0, fx1, fy1 = op.exterior_face(o)
            nx, ny = o[5]
            along = 1 if abs(nx) > abs(ny) else 0                          # on the wall beside the door, never in front of its glass
            lo, hi = (fy0, fy1) if along else (fx0, fx1)
            others = [op.exterior_face(q) for q in op.OPENINGS if q is not o]
            for c in (hi + 30, lo - 30):
                px, py = ((fx0 + fx1) / 2, c) if along else (c, (fy0 + fy1) / 2)
                wall = any(r['r'] and r['r'][along] - 5 < c < r['r'][along + 2] + 5 and
                           r['r'][1 - along] - 60 < (px, py)[1 - along] < r['r'][3 - along] + 60 for r in rooms)
                if wall and not any(b[0] - 25 < px < b[2] + 25 and b[1] - 25 < py < b[3] + 25 for b in others):
                    out.append({'k': 'ext', 'p': [round(px + nx * 12), round(py + ny * 12)]})
                    break
    return out


# ---- the Styling switch: props drawn from the furniture the plan already has ('st-on', off by default)
def styling(R):
    """Cushions on sofas, a vase and a bowl on dining tables, books on coffee tables and desks, a throw and cushions
    on beds. Only furniture outside any trial or variant gets them, so nothing floats when a switch changes."""
    FURN[0] = 'loose'
    V = 'st-on'
    for r in R:
        if r['ctx'] or not r.get('furn'):
            continue
        k = r['kind']
        if k == 'sofa':
            for i, (x0, y0, x1, y1) in enumerate(r.get('back', [])):
                along_x = (x1 - x0) >= (y1 - y0)
                L = (x1 - x0) if along_x else (y1 - y0)
                n = max(1, min(3, int(L // 70)))
                for j in range(n):
                    c = (x0 if along_x else y0) + L * (j + .5) / n
                    mat = 'linen' if (i + j) % 2 else 'fabric'
                    if along_x:
                        cy = (y0 + y1) / 2; sg = 1 if cy < sum(q[1] for q in r['pts']) / len(r['pts']) else -1
                        box(c - 22, y1 if sg > 0 else y0 - 14, c + 22, (y1 + 14) if sg > 0 else y0, 42, 84, mat, V)
                    else:
                        cx = (x0 + x1) / 2; sg = 1 if cx < sum(q[0] for q in r['pts']) / len(r['pts']) else -1
                        box(x1 if sg > 0 else x0 - 14, c - 22, (x1 + 14) if sg > 0 else x0, c + 22, 42, 84, mat, V)
        elif k == 'dtable':
            x0, y0, x1, y1 = r['box']; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            cyl(cx, cy, 6, 75, 101, 'ceramic', V); cyl(cx + (25 if x1 - x0 > y1 - y0 else 0), cy + (0 if x1 - x0 > y1 - y0 else 25), 15, 75, 81, 'oakdark', V)
        elif k == 'rect' and r.get('cls') == 'table':
            x0, y0, x1, y1 = r['box']; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            h = 75 if (x1 - x0) * (y1 - y0) > 12000 else 40
            for i, mat in enumerate(('linen', 'black', 'fabric')):
                box(cx - 13 + i, cy - 9, cx + 11 + i, cy + 8, h + i * 3, h + i * 3 + 3, mat, V)
        elif k == 'join' and 'Desk' in (r.get('label') or ''):
            x0, y0, x1, y1 = r['box']; h = r.get('h') or 75
            box(x0 + 8, y0 + 6, x0 + 30, y0 + 22, h, h + 9, 'linen', V)
            cyl(x1 - 15, (y0 + y1) / 2, 7, h, h + 2, 'black', V); cyl(x1 - 15, (y0 + y1) / 2, 1, h + 2, h + 38, 'black', V)
            cyl(x1 - 15, (y0 + y1) / 2, 10, h + 30, h + 44, 'linen', V)
        elif k == 'bed':
            x0, y0, x1, y1 = r['box']; head = r['head']
            if head in 'we':
                fx = x1 - 45 if head == 'w' else x0 + 5
                box(fx, y0 + 2, fx + 40, y1 - 2, 52, 56, 'fabric', V)
                hx = x0 + 58 if head == 'w' else x1 - 70
                for yy in ((y0 + y1) / 2 - 30, (y0 + y1) / 2 + 2):
                    box(hx, yy, hx + 12, yy + 28, 56, 86, 'linen', V)
            else:
                fy = y1 - 45 if head == 'n' else y0 + 5
                box(x0 + 2, fy, x1 - 2, fy + 40, 52, 56, 'fabric', V)
                hy = y0 + 58 if head == 'n' else y1 - 70
                for xx in ((x0 + x1) / 2 - 30, (x0 + x1) / 2 + 2):
                    box(xx, hy, xx + 28, hy + 12, 56, 86, 'linen', V)
    FURN[0] = None


# ---- the power plan: sockets, switches and data points on the nearest wall face ('pw', off by default)
POWER_Z = {'socket': 30, 'data': 30, 'switch': 105, 'keypad': 105}


def power(layout):
    """[{k: socket|switch|keypad|data, p: (x, y), t: label, z: cm}] for this layout (none by default)."""
    return []


def power_plan(layout, pieces):
    walls = [it['b'] for it in items if it['t'] == 'b' and it.get('g') == 'wall' and it['b'][2] == 0 and it['b'][5] >= 200]
    names = {'socket': 'Socket', 'switch': 'Light switch', 'keypad': 'Lighting keypad', 'data': 'Data point'}
    for q in power(layout):
        x, y = q['p']; z = q.get('z', POWER_Z.get(q['k'], 30)); best = None
        for b in walls:                                   # the nearest face of a wall, and the side the point is on
            cx, cy = min(max(x, b[0]), b[3]), min(max(y, b[1]), b[4]); d = math.hypot(x - cx, y - cy)
            if best is None or d < best[0]:
                best = (d, b)
        if not best or best[0] > 80:
            continue
        b = best[1]; w = 15 if q['k'] == 'keypad' else 8.5
        side = 'x0' if x < b[0] else 'x1' if x > b[3] else 'y0' if y < b[1] else 'y1' if y > b[4] else \
            min((x - b[0], 'x0'), (b[3] - x, 'x1'), (y - b[1], 'y0'), (b[4] - y, 'y1'))[1]   # drawn inside the wall: its nearer face
        y = min(max(y, b[1] + w / 2), b[4] - w / 2) if side[0] == 'x' and b[4] - b[1] >= w else y   # kept on the wall's length
        x = min(max(x, b[0] + w / 2), b[3] - w / 2) if side[0] == 'y' and b[3] - b[0] >= w else x
        bx = {'x0': (b[0] - 1.2, y - w / 2, b[0], y + w / 2), 'x1': (b[3], y - w / 2, b[3] + 1.2, y + w / 2),
              'y0': (x - w / 2, b[1] - 1.2, x + w / 2, b[1]), 'y1': (x - w / 2, b[4], x + w / 2, b[4] + 1.2)}[side]
        box(bx[0], bx[1], bx[2], bx[3], z - 4.25, z + 4.25, 'white', 'pw')
        pieces.append({'n': names.get(q['k'], 'Socket') + (' · ' + q['t'] if q.get('t') and q['k'] in ('socket', 'data') else ''),
                       'b': [round(v, 1) for v in (bx[0], bx[1], z - 4.25, bx[2], bx[3], z + 4.25)],
                       'mt': 'white, %d cm from the floor' % round(z), 'v': 'pw'})


# ---- hooks: what a project adds to the 3D of its own layouts (this engine's defaults do nothing special)
def before(layout):
    """Called after the layout is drawn and before its records are read: a project can draw 3D-only extras."""


def column_top(b):
    """How high a column stands (cm)."""
    return CEIL


def tv_wall(b, ctx):
    """A 'tv' rect: a screen on the wall."""
    x0, y0, x1, y1 = b
    box(x0, y0, x1, y1, 100, 180, 'black', ctx)


def pendant_style(it, layout):
    """A pendant light's style ('st') and height ('z'), by layout."""


def details(layout):
    """Built-in details of a layout that the plan does not draw (called with the furniture switch on 'built')."""


def grounds(layout):
    """The site around the apartment: boundary walls, fences."""


def art(layout):
    """Framed art (ART) hung in this layout."""
    for img, axis, face, sgn, a, b, z0, z1 in ART:
        items.append({'t': 'a', 'img': img, 'w': [axis, face, sgn], 'a': a, 'b': b, 'z': [z0, z1], 'f': 'loose'})


def labels_for(layout, rooms):
    """The names written over the model from above: the rooms, and the garden."""
    labels = [(r['n'], r['at'][0], r['at'][1]) for r in rooms]
    gp = apartment.garden_points()
    if gp:
        labels.append(('Garden', round(sum(q[0] for q in gp) / len(gp)), round(sum(q[1] for q in gp) / len(gp))))
    return labels


def garden():
    return [list(q) for q in apartment.garden_points()]


def site_rect():
    x0, y0, x1, y1 = apartment.extent(0)
    return [x0 - 300, y0 - 300, x1 + 300, y1 + 300]


def finish(out, layout):
    """The layout's scene, last chance to change it."""
    return out


def plan2d(R):
    """The plan as the editable 2D plan needs it. Wall pieces and the openings between them are joined into wall
    lines (one per straight run of the same thickness), each with its openings: 'door', 'win' (window) or 'gl' (glazed
    or sliding door). A line is locked when it is on the façade (outside the floor on one side, or glazed) or is
    concrete (mostly a column); the doors in it are locked with it. 'src' lists the plan records each came from."""
    windows = [r['box'] for r in R if r['kind'] == 'window']
    sliders = [r['box'] for r in R if r['kind'] == 'slider']
    cols = [list(r['box']) for r in R if r['kind'] == 'rect' and r.get('cls') == 'col']
    zones = [list(r['box']) + [r['cls'][2:], ri, (r['ctx'][-1] if r['ctx'] else None)] for ri, r in enumerate(R)
             if r['kind'] == 'rect' and str(r.get('cls', '')).startswith('z ')]
    segs = []
    for ri, r in enumerate(R):
        if r['kind'] == 'rect' and r.get('cls') in ('wall', 'wall neww'):
            segs.append((ri, r['box'], 'w'))
        elif r['kind'] == 'opening':
            b = r['box']
            t = 'win' if any(overlaps(b, w) for w in windows) else \
                'gl' if any(overlaps(b, q) for q in sliders) or any(overlaps(b, g) for g in GLAZED_DOORS) else 'door'
            segs.append((ri, b, t))
    lines = []
    for o in 'hv':
        groups = {}
        for ri, b, t in segs:
            x0, y0, x1, y1 = b
            if ('h' if (x1 - x0) >= (y1 - y0) else 'v') != o:
                continue
            key = (round(y0, 1), round(y1, 1)) if o == 'h' else (round(x0, 1), round(x1, 1))
            groups.setdefault(key, []).append(((x0, x1) if o == 'h' else (y0, y1), ri, t))
        for key in sorted(groups):
            cur = None
            for (a0, a1), ri, t in sorted(groups[key]):
                if cur and a0 <= cur['a'][1] + 0.6:
                    cur['a'][1] = max(cur['a'][1], a1)
                else:
                    cur = {'o': o, 'c': list(key), 'a': [a0, a1], 'ops': [], 'src': []}
                    lines.append(cur)
                cur['src'].append(ri)
                if t != 'w':
                    cur['ops'].append([a0, a1, t, ri])

    # a square the drawing puts where two walls meet is the end of the wall it caps, not a wall of its own
    keep = []
    for S in lines:
        if (S['a'][1] - S['a'][0]) <= (S['c'][1] - S['c'][0]) + 1 and not S['ops']:
            M = next((M for M in lines if M is not S and M['o'] != S['o'] and abs(M['c'][0] - S['a'][0]) <= .6 and abs(M['c'][1] - S['a'][1]) <= .6
                      and (abs(M['a'][0] - S['c'][1]) <= 1 or abs(M['a'][1] - S['c'][0]) <= 1 or S['c'][0] - 1 <= M['a'][0] <= S['c'][1] + 1
                           or S['c'][0] - 1 <= M['a'][1] <= S['c'][1] + 1)), None)
            if M:
                M['a'] = [min(M['a'][0], S['c'][0]), max(M['a'][1], S['c'][1])]
                M['src'] += S['src']
                continue
        keep.append(S)
    lines = keep
    solid = [b for _, b, _ in segs] + cols                  # where walls meet, the point lands in a wall, not outside

    def inside(x, y):
        return any(z[0] <= x <= z[2] and z[1] <= y <= z[3] for z in zones) or \
            any(b[0] - 1 <= x <= b[2] + 1 and b[1] - 1 <= y <= b[3] + 1 for b in solid)

    def facade_at(L, a):
        """Façade here: glazing, or no floor on one side of the wall."""
        if any(op[0] <= a <= op[1] and op[2] in ('win', 'gl') for op in L['ops']):
            return True
        c0, c1 = L['c']; mid = (c0 + c1) / 2; off = (c1 - c0) / 2 + 20
        p, q = ((a, mid - off), (a, mid + off)) if L['o'] == 'h' else ((mid - off, a), (mid + off, a))
        return not (inside(*p) and inside(*q))

    # a run that is façade for part of its length (a bedroom wall that carries on past the house as the garden wall)
    # is cut where it changes, so only the façade part is locked
    cut = []
    for L in lines:
        a0, a1 = L['a']; n = max(2, int((a1 - a0) / 5))
        st = [facade_at(L, a0 + (a1 - a0) * (j + .5) / n) for j in range(n)]
        runs = []
        for j, v in enumerate(st):
            if runs and runs[-1][2] == v:
                runs[-1][1] = j
            else:
                runs.append([j, j, v])
        while len(runs) > 1 and any((r[1] - r[0] + 1) * (a1 - a0) / n < 15 for r in runs):   # ignore slivers under 15 cm
            k = min(range(len(runs)), key=lambda i: runs[i][1] - runs[i][0])
            m = k - 1 if k else 1
            runs[m][0], runs[m][1] = min(runs[m][0], runs[k][0]), max(runs[m][1], runs[k][1]); runs.pop(k)
            j = 0
            while j < len(runs) - 1:                        # neighbours left with the same status join again
                if runs[j][2] == runs[j + 1][2]:
                    runs[j][1] = runs[j + 1][1]; runs.pop(j + 1)
                else:
                    j += 1
        if len(runs) == 1:
            L['fac'] = runs[0][2]; cut.append(L); continue
        def snap(v):                                       # a cut lands on the middle of the wall meeting it there
            near = [(M['c'][0] + M['c'][1]) / 2 for M in lines if M['o'] != L['o'] and M['a'][0] <= L['c'][1] + 2 and M['a'][1] >= L['c'][0] - 2
                    and abs((M['c'][0] + M['c'][1]) / 2 - v) <= 8]
            return min(near, key=lambda m: abs(m - v)) if near else v
        for r0, r1, v in runs:
            b0 = snap(a0 + (a1 - a0) * r0 / n) if r0 else a0
            b1 = snap(a0 + (a1 - a0) * (r1 + 1) / n) if r1 < n - 1 else a1
            cut.append({'o': L['o'], 'c': L['c'], 'a': [round(b0, 1), round(b1, 1)], 'src': L['src'], 'fac': v,
                        'ops': [op for op in L['ops'] if op[1] > b0 and op[0] < b1]})
    lines = cut
    for i, L in enumerate(lines):
        L['id'] = i
        c0, c1 = L['c']; a0, a1 = L['a']
        box_ = (a0, c0, a1, c1) if L['o'] == 'h' else (c0, a0, c1, a1)
        area = max(1, (box_[2] - box_[0]) * (box_[3] - box_[1]))
        conc = sum(max(0, min(box_[2], c[2]) - max(box_[0], c[0])) * max(0, min(box_[3], c[3]) - max(box_[1], c[1])) for c in cols)
        if L.pop('fac'):
            L['lock'] = 'façade'
        elif conc > .5 * area:
            L['lock'] = 'concrete'
    doors = []
    for ri, r in enumerate(R):
        if r['kind'] != 'door' or 'garden-door' in r['cls']:
            continue
        hx, hy = r['hinge']
        d = {'hinge': list(r['hinge']), 'leaf': list(r['leaf']), 'shut': list(r['shut']), 'cls': r['cls'], 'src': ri, 'line': None}
        for L in lines:
            c0, c1 = L['c']; along, across = (hx, hy) if L['o'] == 'h' else (hy, hx)
            if c0 - 3 <= across <= c1 + 3 and any(op[0] - 3 <= along <= op[1] + 3 for op in L['ops'] if op[2] == 'door'):
                d['line'] = L['id']
                break
        doors.append(d)
    sl = []                                              # walls at their own angle: kept whole, with their own openings
    for ri, r in enumerate(R):
        if r['kind'] != 'slant':
            continue
        (x0, y0), (x1, y1) = r['line']; L = math.hypot(x1 - x0, y1 - y0) or 1
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L; mx, my = (x0 + x1) / 2, (y0 + y1) / 2; off = r['t'] / 2 + 20
        S = {'id': 's%d' % len(sl), 'src': [ri], 'poly': r['poly'], 'line': r['line'], 't': r['t'],
             'ops': [[o[0], o[1], 'win' if len(o) > 2 and o[2] else 'gap'] + ([None, o[2]] if len(o) > 2 and o[2] else []) for o in r.get('openings') or []]}
        if not (inside(mx + nx * off, my + ny * off) and inside(mx - nx * off, my - ny * off)):
            S['lock'] = 'façade'
        sl.append(S)
    return {'lines': lines, 'sl': sl, 'doors': doors, 'cols': cols, 'zones': zones,
            'head': HEAD, 'ceil': CEIL, 'skirt': [SKIRT_T, SKIRT_H]}


def build(skip=(), doors_shut=False, layout='existing'):
    """skip: record kinds left out (a renderer that models those itself); 'rect:table' skips tables.
    layout: which plan to build (a key of LAYOUTS)."""
    bp.REC = []
    items.clear()                      # one shared list; each layout starts empty
    DOORN[0] = 0
    getattr(bp, LAYOUTS[layout][0])()
    before(layout)
    R = bp.REC
    windows = [r['box'] for r in R if r['kind'] == 'window']
    sliders = [r['box'] for r in R if r['kind'] == 'slider']
    labels = []

    def glazed_door(b, ctx=None):
        """Lintel, sill and head tracks and two sliding leaves: the outer one fixed, the inner one sliding over it.
        The Doors switch shows the inner leaf closed ('d-closed') or slid open ('d-open'), leaving half the width to
        walk through; with no doors it is gone."""
        x0, y0, x1, y1 = b
        box(x0, y0, x1, y1, HEAD, CEIL, 'wall', ctx, 'wall')
        cx0, cy0 = centre(b)
        along_x = (x1 - x0) > (y1 - y0)
        a0, a1 = (x0, x1) if along_x else (y0, y1)
        c = cy0 if along_x else cx0
        mid = (a0 + a1) / 2

        def fr(p0, p1, q0, q1, z0, z1, mat, v=None, tag=None):
            if along_x:
                box(p0, q0, p1, q1, z0, z1, mat, v or ctx, tag)
            else:
                box(q0, p0, q1, p1, z0, z1, mat, v or ctx, tag)
        fr(a0, a1, c - 3.5, c + 3.5, 0, 3, 'frame'); fr(a0, a1, c - 3.5, c + 3.5, HEAD - 5, HEAD, 'frame')   # tracks

        def leaf(l0, l1, cc, v):
            fr(l0 + 4, l1 - 4, cc - .8, cc + .8, 6, HEAD - 9, 'glass', v, 'glass')
            fr(l0, l0 + 4, cc - 1.6, cc + 1.6, 3, HEAD - 5, 'frame', v); fr(l1 - 4, l1, cc - 1.6, cc + 1.6, 3, HEAD - 5, 'frame', v)
            fr(l0, l1, cc - 1.6, cc + 1.6, 3, 7, 'frame', v); fr(l0, l1, cc - 1.6, cc + 1.6, HEAD - 9, HEAD - 5, 'frame', v)
        leaf(a0, mid + 2, c - 1.8, None)                      # fixed outer leaf
        DOORN[0] += 1; n = DOORN[0]
        leaf(mid - 2, a1, c + 1.8, 'd-closed.%d' % n)         # inner leaf, closed
        leaf(a0 + 6, mid + 8, c + 1.8, 'd-open.%d' % n)       # inner leaf, slid over the fixed one

    # a sliding door the plan draws straight into a wall gap, with no opening record, still needs its glass and lintel
    openings_ = [r['box'] for r in R if r['kind'] == 'opening']
    for b in sliders:
        if not any(overlaps(b, o) for o in openings_):
            glazed_door(b)

    pieces = []
    doors = [r for r in R if r['kind'] == 'door' and 'garden-door' not in r['cls']]
    # a round-topped arch: the plan marks the opening with an 'arch' rect; the wall over it follows a half circle whose
    # crown is 25 cm under the slab (an ellipse when the opening is too wide for a circle to spring above 150 cm)
    arches = [r['box'] for r in R if r['kind'] == 'rect' and r.get('cls') == 'arch']

    zones_ = [(r['cls'][2:], r['box']) for r in R if r['kind'] == 'rect' and r.get('cls', '').startswith('z ')]

    def door_floor(b, ctx):
        """The floor runs on through a doorway, taken from a dry room first, so the ground never shows between rooms."""
        x0, y0, x1, y1 = b
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2

        def at(x, y):
            return next((z for z, q in zones_ if q[0] <= x <= q[2] and q[1] <= y <= q[3]), None)
        if at(mx, my):
            return
        sides = [(mx, y0 - 6), (mx, y1 + 6)] if (x1 - x0) > (y1 - y0) else [(x0 - 6, my), (x1 + 6, my)]
        near = sorted((z for z in (at(*p) for p in sides) if z), key=lambda z: z == 'wetz')
        if near:
            box(x0, y0, x1, y1, 0, 1, {'pri': 'oakfloor', 'wetz': 'stone'}.get(near[0], 'porcelain'), ctx, 'floor')
            items[-1]['zn'] = near[0]

    def arch(b, ctx):
        x0, y0, x1, y1 = b
        along_x = (x1 - x0) > (y1 - y0)
        a0, a1 = (x0, x1) if along_x else (y0, y1)
        mid, r = (a0 + a1) / 2, (a1 - a0) / 2
        crown = CEIL - 25
        rise = min(r, crown - 150)
        spring = crown - rise
        n = 240
        pts = [(mid - r * math.cos(math.pi * i / n), spring + rise * math.sin(math.pi * i / n)) for i in range(n + 1)]
        k = 0
        while k < n:                              # slices at least 7 mm wide (the 3D drops boxes under 5 mm)
            j = k + 1
            while j < n and pts[j][0] - pts[k][0] < 0.7:
                j += 1
            (p0, z0), (p1, z1) = pts[k], pts[j]
            k = j
            lo = min(z0, z1)                      # the lower end, so the slices leave no gaps along the curve
            if along_x:
                box(p0, y0, p1, y1, lo, CEIL, 'wall', ctx, 'wall')
            else:
                box(x0, p0, x1, p1, lo, CEIL, 'wall', ctx, 'wall')

    def add_piece(r, n0):
        """One clickable piece per record: its name, material, true outer size and the switch group it shows with."""
        new = items[n0:]
        if not new:
            return
        name, mt = piece_name(r)
        if r['kind'] == 'opening':
            name, mt = ('Window', 'aluminium, dark bronze') if any(it['m'] == 'glass' and it['b'][2] > 50 for it in new if it['t'] == 'b') else \
                       ('Garden doors', 'sliding, aluminium, dark bronze') if any(it['m'] == 'glass' for it in new) else (None, None)
        elif r['kind'] == 'door':
            name, mt = {'door entry': ('Front door', 'dark oak'), 'door hidden': ('Hidden door', 'flush, painted to match the wall')}.get(r['cls'], ('Door', 'oak'))
        if not name:
            return
        byv = {}
        if r['kind'] == 'opening':                    # a window or garden door: one piece, sized by its glass when closed
            byv[None] = [it for it in new if it['m'] in ('glass', 'frame') and (it.get('v') in (None, 'w-closed') or str(it.get('v')).startswith('d-closed'))] or new
        else:
            for it in new:
                byv.setdefault(it.get('v'), []).append(it)
        for v, its in byv.items():

            bx = []
            for it in its:
                if it['t'] == 'b':
                    bx.append(it['b'])
                elif it['t'] == 'c':
                    (cx, cy), rr = it['c'], it['r']; bx.append([cx - rr, cy - rr, it['z'][0], cx + rr, cy + rr, it['z'][1]])
                elif it['t'] == 'p':
                    xs = [q[0] for q in it['p']]; ys = [q[1] for q in it['p']]; bx.append([min(xs), min(ys), it['z'][0], max(xs), max(ys), it['z'][1]])
                elif it['t'] == 's':
                    (cx, cy), rr = it['c'], it['r']; sy = it.get('sy', 1); bx.append([cx - rr, cy - rr, it['z'] - rr * sy, cx + rr, cy + rr, it['z'] + rr * sy])
            if not bx:
                continue
            b = [min(q[0] for q in bx), min(q[1] for q in bx), max(0, min(q[2] for q in bx)), max(q[3] for q in bx), max(q[4] for q in bx), max(q[5] for q in bx)]
            pc = {'n': name, 'b': [round(x, 1) for x in b]}
            if mt:
                pc['mt'] = mt
            if v:
                pc['v'] = v
            if its[0].get('f'):
                pc['f'] = its[0]['f']
            if pc.get('f') == 'loose' and v != 'st-on' and r['kind'] != 'opening':   # loose furniture can be moved in the viewer, as a trial
                for it in its:
                    it['pc'] = len(pieces)
            dn = [str(it.get('v'))[9:] for it in new if str(it.get('v')).startswith('d-closed.')]
            if r['kind'] == 'opening' and dn:              # a garden door: its sliding leaf can be opened on its own
                pc['dn'] = int(dn[0])
            pieces.append(pc)

    for ri, r in enumerate(R):
        k, ctx = r['kind'], (r['ctx'][-1] if r['ctx'] else None)
        FURN[0] = furn_class(r)
        n0, np0 = len(items), len(pieces)
        if k in skip or (k == 'rect' and r.get('cls') == 'table' and 'rect:table' in skip):
            continue
        if k == 'slant':
            slant3d(r, ctx)
        elif k == 'rect':
            x0, y0, x1, y1 = r['box']; c = r['cls']
            if c in ('wall', 'wall neww'):
                box(x0, y0, x1, y1, 0, CEIL, 'wall', ctx, 'wall')
            elif c == 'col':
                box(x0, y0, x1, y1, 0, column_top(r['box']), 'wall', ctx, 'wall')
            elif c.startswith('z '):
                zone = c[2:]
                mat = {'pri': 'oakfloor', 'wetz': 'stone'}.get(zone, 'porcelain')
                box(x0, y0, x1, y1, 0, 1, mat, ctx, 'floor')
                items[-1]['zn'] = zone          # the viewer's Floors switch turns the dry zones to wood
                box(x0, y0, x1, y1, CEIL - 1, CEIL, 'ceiling', ctx, 'ceiling')
            elif c == 'island':
                box(x0 + 4, y0 + 4, x1 - 4, y1 - 4, 0, 86, 'oak', ctx)
                box(x0, y0, x1, y1, 86, 90, 'travertine', ctx)
            elif c == 'table':
                area = (x1 - x0) * (y1 - y0)
                h = 75 if area > 12000 else 40
                box(x0, y0, x1, y1, h - 4, h, 'oak', ctx)
                for lx, ly in ((x0 + 6, y0 + 6), (x1 - 12, y0 + 6), (x0 + 6, y1 - 12), (x1 - 12, y1 - 12)):
                    box(lx, ly, lx + 6, ly + 6, 0, h - 4, 'oakdark', ctx)
            elif c == 'tv':
                tv_wall(r['box'], ctx)
            elif c == 'gpanel satin':
                # Proposal 1 foyer: frameless satin-etched glass with polished edges, no oak stiles (1 Oct: the client
                # didn't want a wooden rod at its edge); a slim oak top rail carries it on the ceiling-fixed track
                box(x0, y0, x1, y1, 1, 240, 'satin', ctx, 'glass')
                box(x0, y0 - 1, x1, y1 + 1, 240, 244, 'oak', ctx)
            elif c == 'gpanel fluted':
                # to the ceiling (client, 29 Dec 2026): the panels hang from a track let into it, so no gap stays above
                top = CEIL - 1
                box(x0, y0, x1, y1, 1, top - 2, 'fluted', ctx, 'glass')
                # oak frame: top and bottom rails, stiles at the ends
                box(x0, y0, x1, y1, 0, 6, 'oak', ctx); box(x0, y0, x1, y1, top - 6, top, 'oak', ctx)
                if (x1 - x0) > (y1 - y0):
                    box(x0, y0, x0 + 5, y1, 0, top, 'oak', ctx); box(x1 - 5, y0, x1, y1, 0, top, 'oak', ctx)
                else:
                    box(x0, y0, x1, y0 + 5, 0, top, 'oak', ctx); box(x0, y1 - 5, x1, y1, 0, top, 'oak', ctx)
                box(min(x0, x1) - 1, min(y0, y1) - 1, max(x0, x1) + 1, max(y0, y1) + 1, top, CEIL, 'oakdark', ctx)
            elif c == 'gpanel opanel':
                box(x0, y0, x1, y1, 0, 270, 'slats', ctx, 'panel')
        elif k == 'opening':
            x0, y0, x1, y1 = r['box']
            if any(overlaps(r['box'], w) for w in windows):
                sill, hgt = window_spec(r['box'])
                box(x0, y0, x1, y1, 0, sill, 'wall', ctx, 'wall')
                box(x0, y0, x1, y1, sill + hgt, CEIL, 'wall', ctx, 'wall')
                cx0, cy0 = centre(r['box'])
                along_x = (x1 - x0) > (y1 - y0)
                if along_x:
                    box(x0, cy0 - 1, x1, cy0 + 1, sill, sill + hgt, 'glass', 'w-closed', 'glass')
                else:
                    box(cx0 - 1, y0, cx0 + 1, y1, sill, sill + hgt, 'glass', 'w-closed', 'glass')
                # open: two casement sashes swung in square to the wall at the jambs ('w-open', with the Doors switch)
                o = next((o for o in op.OPENINGS if overlaps(o[2], r['box'])), None)
                if o:
                    nx, ny = o[5]
                    a0, a1 = (x0, x1) if along_x else (y0, y1)
                    half = (a1 - a0) / 2 - 5
                    face = (y0 if ny > 0 else y1) if along_x else (x0 if nx > 0 else x1)
                    inn = -ny if along_x else -nx
                    f0, f1 = sorted((face, face + inn * half))
                    for j in (a0 + 5, a1 - 8):
                        if along_x:
                            box(j, f0, j + 3, f1, sill + 4, sill + hgt - 4, 'glass', 'w-open', 'glass')
                            box(j, f0, j + 3, f1, sill, sill + 4, 'frame', 'w-open'); box(j, f0, j + 3, f1, sill + hgt - 4, sill + hgt, 'frame', 'w-open')
                        else:
                            box(f0, j, f1, j + 3, sill + 4, sill + hgt - 4, 'glass', 'w-open', 'glass')
                            box(f0, j, f1, j + 3, sill, sill + 4, 'frame', 'w-open'); box(f0, j, f1, j + 3, sill + hgt - 4, sill + hgt, 'frame', 'w-open')
            elif any(overlaps(r['box'], s) for s in sliders) or any(overlaps(r['box'], g) for g in GLAZED_DOORS):
                glazed_door(r['box'], ctx)
            elif any(overlaps(r['box'], a) for a in arches):
                arch(r['box'], ctx)
            else:
                box(x0, y0, x1, y1, HEAD, CEIL, 'wall', ctx, 'wall')
                door_floor(r['box'], ctx)
                # a door's frame: an oak lining in the reveal, 2 cm each side and over the head, 1 cm proud of both wall faces
                dr = next((d for d in doors if x0 - 3 <= d['hinge'][0] <= x1 + 3 and y0 - 3 <= d['hinge'][1] <= y1 + 3), None)
                if dr and dr['cls'] != 'door hidden':
                    fm = 'oakdark' if dr['cls'] == 'door entry' else 'oak'
                    if (x1 - x0) > (y1 - y0):
                        box(x0, y0 - 1, x0 + 2, y1 + 1, 0, HEAD, fm, ctx); box(x1 - 2, y0 - 1, x1, y1 + 1, 0, HEAD, fm, ctx)
                        box(x0, y0 - 1, x1, y1 + 1, HEAD - 2, HEAD, fm, ctx)
                    else:
                        box(x0 - 1, y0, x1 + 1, y0 + 2, 0, HEAD, fm, ctx); box(x0 - 1, y1 - 2, x1 + 1, y1, 0, HEAD, fm, ctx)
                        box(x0 - 1, y0, x1 + 1, y1, HEAD - 2, HEAD, fm, ctx)
        elif k == 'door':
            if 'garden-door' in r['cls']:
                continue
            (hx, hy), (lx, ly) = r['hinge'], r['leaf']
            mat = {'door entry': 'oakdark', 'door hidden': 'wallpaint'}.get(r['cls'], 'oak')

            def leaf(ex, ey, variant):
                handle = r['cls'] != 'door hidden'                    # the hidden door opens with a push latch
                if abs(ex - hx) > abs(ey - hy):
                    box(hx, hy - 2, ex, hy + 2, 0, HEAD - 2, mat, variant)
                    if handle:                                         # black lever both sides, 6 cm in from the free edge, at 1.05 m
                        sg = 1 if ex > hx else -1
                        box(ex - sg * 20, hy - 7, ex - sg * 6, hy + 7, 103.5, 106, 'black', variant)
                        box(ex - sg * 8, hy - 4, ex - sg * 4, hy + 4, 98, 111, 'black', variant)
                else:
                    box(hx - 2, hy, hx + 2, ey, 0, HEAD - 2, mat, variant)
                    if handle:
                        sg = 1 if ey > hy else -1
                        box(hx - 7, ey - sg * 20, hx + 7, ey - sg * 6, 103.5, 106, 'black', variant)
                        box(hx - 4, ey - sg * 8, hx + 4, ey - sg * 4, 98, 111, 'black', variant)
            if doors_shut:
                leaf(*r['shut'], ctx)
            elif r['cls'] == 'door hidden':                  # the flush hidden door always shows shut, in the wall plane
                leaf(*r['shut'], ctx or 'd-hidden')
            else:                                            # both states; the viewer's Doors switch picks one
                DOORN[0] += 1
                leaf(lx, ly, 'd-open.%d' % DOORN[0]); leaf(*r['shut'], 'd-closed.%d' % DOORN[0])
        elif k == 'join' and r.get('z0'):                  # wall-hung: cabinets, shelves, the ceiling airer
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, r['z0'], r['h'], r.get('m') or 'oak', ctx)
        elif k == 'join':
            x0, y0, x1, y1 = r['box']; t = r['label']; h = r.get('h')
            jm, jt = r.get('m') or 'oak', r.get('top') or 'travertine'
            if h is None:
                if any(w in t for w in TALL):
                    h = 240
                elif 'Desk' in t:
                    h = 75
                elif 'Bench' in t:
                    h = 45
                elif 'Changing' in t:
                    h = 90
                else:
                    h = 90
            if h <= 95 and 'Desk' not in t and 'Media' not in t:
                box(x0, y0, x1, y1, 0, h - 3, jm, ctx)
                box(x0, y0, x1, y1, h - 3, h, jt, ctx)
                if t == 'TV':                               # a 65" screen on the wall behind the low unit
                    if (y1 - y0) > (x1 - x0):
                        cy = (y0 + y1) / 2; box(x0 + 0.5, cy - 72, x0 + 4.5, cy + 72, h + 40, h + 122, 'black', ctx)
                    else:
                        cx = (x0 + x1) / 2; box(cx - 72, y0 + 0.5, cx + 72, y0 + 4.5, h + 40, h + 122, 'black', ctx)
            elif 'Desk' in t:
                box(x0, y0, x1, y1, h - 4, h, 'oak', ctx)
                box(x0, y0, x0 + 4, y1, 0, h - 4, 'oak', ctx) if (y1 - y0) > (x1 - x0) else box(x0, y0, x1, y0 + 4, 0, h - 4, 'oak', ctx)
                box(x1 - 4, y0, x1, y1, 0, h - 4, 'oak', ctx) if (y1 - y0) > (x1 - x0) else box(x0, y1 - 4, x1, y1, 0, h - 4, 'oak', ctx)
            else:
                box(x0, y0, x1, y1, 0, h, jm, ctx)
        elif k == 'app' and r.get('face') == 'e':         # in a tall oak bank to the ceiling, doors towards larger x
            x0, y0, x1, y1 = r['box']; t = r['label']
            box(x0, y0, x1, y1, 0, CEIL, 'oak', ctx)
            if t == 'Fridge':                               # black fridge doors, an oak cupboard above
                box(x1 - 0.5, y0 + 4, x1 + 1.5, y1 - 4, 2, 186, 'black', ctx)
                box(x1 - 0.5, (y0 + y1) / 2 - 0.3, x1 + 1.7, (y0 + y1) / 2 + 0.3, 2, 186, 'oakdark', ctx)
            else:                                           # oven at waist height, the microwave above it
                box(x1 - 0.5, y0 + 4, x1 + 1.5, y1 - 4, 85, 145, 'black', ctx)
                box(x1 - 0.5, y0 + 4, x1 + 1.5, y1 - 4, 150, 188, 'black', ctx)
        elif k == 'app':
            x0, y0, x1, y1 = r['box']; t = r['label']
            if t == 'Fridge':
                box(x0, y0, x1, y1, 0, 240, 'oak', ctx)
            elif t.startswith('Oven'):
                box(x0, y0, x1, y1, 0, 240, 'oak', ctx)
                box(x0 + 4, y0 - 1, x1 - 4, y0 + 2, 85, 145, 'black', ctx)
                box(x0 + 4, y0 - 1, x1 - 4, y0 + 2, 150, 188, 'black', ctx)
            elif t == 'W+D':
                box(x0, y0, x1, y1, 0, 180, 'ceramic', ctx)
            else:
                box(x0, y0, x1, y1, 0, 87, 'ceramic', ctx)
        elif k == 'bed':
            x0, y0, x1, y1 = r['box']; head = r['head']
            box(x0, y0, x1, y1, 0, 32, 'oak', ctx)
            box(x0 + 2, y0 + 2, x1 - 2, y1 - 2, 32, 52, 'linen', ctx)
            hb = {'w': (x0, y0, x0 + 8, y1), 'e': (x1 - 8, y0, x1, y1),
                  'n': (x0, y0, x1, y0 + 8), 's': (x0, y1 - 8, x1, y1)}[head]
            box(*hb, 0, 105, 'oak', ctx)
            # pillows against the headboard: two on a double, one on a single
            w = (y1 - y0) if head in 'we' else (x1 - x0)
            n = 2 if w >= 140 else 1
            pw = min(70, (w - 12) / n - 4)
            for i in range(n):
                a0 = (y0 if head in 'we' else x0) + (w - n * pw - (n - 1) * 6) / 2 + i * (pw + 6)
                if head == 'w':
                    box(x0 + 10, a0, x0 + 55, a0 + pw, 52, 66, 'linen', ctx)
                elif head == 'e':
                    box(x1 - 55, a0, x1 - 10, a0 + pw, 52, 66, 'linen', ctx)
                elif head == 'n':
                    box(a0, y0 + 10, a0 + pw, y0 + 55, 52, 66, 'linen', ctx)
                else:
                    box(a0, y1 - 55, a0 + pw, y1 - 10, 52, 66, 'linen', ctx)
            # duvet fold
            if head in 'ns':
                fy = y0 + (y1 - y0) * (0.55 if head == 'n' else 0.45)
                box(x0 + 2, fy - 12, x1 - 2, fy + 12, 52, 56, 'fabric', ctx)
            else:
                fx = x0 + (x1 - x0) * (0.55 if head == 'w' else 0.45)
                box(fx - 12, y0 + 2, fx + 12, y1 - 2, 52, 56, 'fabric', ctx)
        elif k == 'dtable':                                 # oak dining table: rounded ends, two grooves, legs set in
            x0, y0, x1, y1 = r['box']; rr = r['r']; long_y = (y1 - y0) > (x1 - x0)
            poly(rounded_rect(x0, y0, x1, y1, rr), 71, 75, 'oak', ctx)
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            for d in (-10, 10):
                if long_y:
                    box(mx + d - 0.4, y0 + 26, mx + d + 0.4, y1 - 26, 74.6, 75.2, 'oakdark', ctx)
                else:
                    box(x0 + 26, my + d - 0.4, x1 - 26, my + d + 0.4, 74.6, 75.2, 'oakdark', ctx)
            ix, iy = (8, 24) if long_y else (24, 8)
            for lx, ly in ((x0 + ix, y0 + iy), (x1 - ix - 8, y0 + iy), (x0 + ix, y1 - iy - 8), (x1 - ix - 8, y1 - iy - 8)):
                box(lx, ly, lx + 8, ly + 8, 0, 71, 'oak', ctx)
            box(x0 + ix + 2, y0 + iy + 2, x1 - ix - 2, y1 - iy - 2, 63, 71, 'oak', ctx)      # apron
        elif k == 'stoneisland':                            # island trial: a square cream-stone island; the table carries on from its stone end
            x0, y0, x1, y1 = r['box']; tz = r['top']
            box(x0, y0, x1, y1, tz - 10, tz, 'cstone', ctx)                          # 10 cm slab
            box(x1 - 10, y0, x1, y1, 0, tz - 10, 'cstone', ctx)                      # stone end down to the floor, where the table meets it
            box(x0 + 4, y0 + 4, x1 - 10, y1 - 4, 0, tz - 10, 'flute', ctx)           # square fluted oak base, set in under the slab
            box(x0 + 4, y0 + 2.8, x1 - 10, y0 + 3.8, tz - 11.5, tz - 10.5, 'led', ctx)   # LED strip under the slab: living side
            box(x0 + 2.8, y0 + 4, x0 + 3.8, y1 - 4, tz - 11.5, tz - 10.5, 'led', ctx)    # and the free end
            sx0, sy0, sx1, sy1 = r['sink']; mx = (sx0 + sx1) / 2                     # black double sink, the tap behind it (as in the design)
            box(sx0, sy0, sx1, sy1, tz, tz + 0.6, 'black', ctx); box(mx - 0.6, sy0, mx + 0.6, sy1, tz + 0.2, tz + 0.8, 'cstone', ctx)
            cyl(mx, sy0 - 7, 1.4, tz, tz + 34, 'black', ctx); box(mx - 1.2, sy0 - 7, mx + 1.2, sy0 + 16, tz + 31, tz + 34, 'black', ctx)
        elif k == 'stonetable':                             # island trial: stone table, square where it runs into the island, round at the free end
            import math
            x0, y0, x1, y1 = r['box']; h = r['h']; rr = r['r']; cy = (y0 + y1) / 2
            pts = [(x0, y1), (x0, y0)] + [(x1 - rr + rr * math.cos(math.radians(a)), cy + rr * math.sin(math.radians(a))) for a in range(-90, 91, 10)]
            poly(pts, h - 8, h, 'cstone', ctx)
            box(*r['ped'], 0, h - 8, 'cstone', ctx)
        elif k == 'chair' and r.get('m') == 'cane':       # oak frame, a woven cane back between two posts, a cream seat pad
            cx, cy = r['c']; s = r['s'] / 2; back = r['back']
            for lx, ly in ((cx - s + 3, cy - s + 3), (cx + s - 7, cy - s + 3), (cx - s + 3, cy + s - 7), (cx + s - 7, cy + s - 7)):
                box(lx, ly, lx + 4, ly + 4, 0, 42, 'oak', ctx)
            box(cx - s + 2, cy - s + 2, cx + s - 2, cy + s - 2, 40, 43, 'oak', ctx)                  # seat frame
            box(cx - s + 4, cy - s + 4, cx + s - 4, cy + s - 4, 43, 49, 'linen', ctx)                # seat pad
            if back in 'ns':
                yb = cy - s + 3 if back == 'n' else cy + s - 7
                box(cx - s + 3, yb, cx - s + 7, yb + 4, 42, 86, 'oak', ctx); box(cx + s - 7, yb, cx + s - 3, yb + 4, 42, 86, 'oak', ctx)
                box(cx - s + 7, yb + 1.5, cx + s - 7, yb + 2.5, 56, 82, 'cane', ctx); box(cx - s + 3, yb, cx + s - 3, yb + 4, 82, 88, 'oak', ctx)
            else:
                xb = cx - s + 3 if back == 'w' else cx + s - 7
                box(xb, cy - s + 3, xb + 4, cy - s + 7, 42, 86, 'oak', ctx); box(xb, cy + s - 7, xb + 4, cy + s - 3, 42, 86, 'oak', ctx)
                box(xb + 1.5, cy - s + 7, xb + 2.5, cy + s - 7, 56, 82, 'cane', ctx); box(xb, cy - s + 3, xb + 4, cy + s - 3, 82, 88, 'oak', ctx)
        elif k == 'chair' and r.get('m') == 'cream':      # upholstered dining chair on an oak frame
            cx, cy = r['c']; s = r['s'] / 2; back = r['back']
            for lx, ly in ((cx - s + 3, cy - s + 3), (cx + s - 7, cy - s + 3), (cx - s + 3, cy + s - 7), (cx + s - 7, cy + s - 7)):
                box(lx, ly, lx + 4, ly + 4, 0, 42, 'oak', ctx)
            box(cx - s + 2, cy - s + 2, cx + s - 2, cy + s - 2, 42, 49, 'linen', ctx)
            bb = {'n': (cx - s + 3, cy - s + 1, cx + s - 3, cy - s + 8), 's': (cx - s + 3, cy + s - 8, cx + s - 3, cy + s - 1),
                  'w': (cx - s + 1, cy - s + 3, cx - s + 8, cy + s - 3), 'e': (cx + s - 8, cy - s + 3, cx + s - 1, cy + s - 3)}[back]
            box(*bb, 49, 88, 'linen', ctx)
        elif k == 'chair':
            cx, cy = r['c']; s = r['s'] / 2; back = r['back']
            lounge = r['s'] >= 60
            seat = 40 if lounge else 45
            mat = 'fabric' if lounge else 'oak'
            box(cx - s, cy - s, cx + s, cy + s, 0 if lounge else seat - 5, seat, mat, ctx)
            bb = {'n': (cx - s, cy - s, cx + s, cy - s + 7), 's': (cx - s, cy + s - 7, cx + s, cy + s),
                  'w': (cx - s, cy - s, cx - s + 7, cy + s), 'e': (cx + s - 7, cy - s, cx + s, cy + s)}[back]
            box(*bb, seat, 78 if lounge else 85, mat, ctx)
            if not lounge:
                for lx, ly in ((cx - s + 3, cy - s + 3), (cx + s - 6, cy - s + 3), (cx - s + 3, cy + s - 6), (cx + s - 6, cy + s - 6)):
                    box(lx, ly, lx + 3, ly + 3, 0, seat - 5, 'oakdark', ctx)
        elif k == 'stool':
            cx, cy = r['c']
            if r.get('m') == 'black':                      # counter stool: black leather bucket seat with a low back, black sled frame
                cyl(cx, cy, 20, 60, 66, 'black', ctx)
                for dx, dy in ((-15, -15), (15, -15), (-15, 15), (15, 15)):
                    box(cx + dx - 1, cy + dy - 1, cx + dx + 1, cy + dy + 1, 0, 60, 'black', ctx)
                box(cx - 16, cy - 16, cx + 16, cy + 16, 22, 23.5, 'black', ctx)      # footrest frame
                f = r.get('face')
                if f:
                    bx = {'s': (cx - 17, cy - 21, cx + 17, cy - 18), 'n': (cx - 17, cy + 18, cx + 17, cy + 21),
                          'w': (cx + 18, cy - 17, cx + 21, cy + 17), 'e': (cx - 21, cy - 17, cx - 18, cy + 17)}[f]
                    box(*bx, 66, 88, 'black', ctx)
            else:
                cyl(cx, cy, 19, 60, 65, 'oak', ctx); cyl(cx, cy, 3, 0, 60, 'oakdark', ctx)
        elif k == 'sofa':
            poly(r['pts'], 0, 42, 'fabric', ctx)
            for b in r.get('back', []):
                box(*b, 42, 80, 'fabric', ctx)
        elif k == 'wc':
            cx, cy = r['c']
            wc_model(cx, cy, r.get('facing', 's'), ctx)
        elif k == 'basin':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, 30, 82, 'oak', ctx); box(x0, y0, x1, y1, 82, 88, 'ceramic', ctx)
        elif k == 'shower':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, 0, 4, 'stone', ctx)
        elif k == 'tub':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, 0, 55, 'ceramic', ctx)
        elif k == 'hob':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, 90, 91, 'black', ctx)
        elif k == 'sink':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, 89, 90.6, 'sinkst', ctx)
        elif k == 'pendant':
            cx, cy = r['c']
            it = {'t': 'l', 'c': [cx, cy], 'z': 182}
            if ctx:
                it['v'] = ctx
            if r.get('st') == 'dome':
                it['st'] = 'dome'                           # woven rattan dome, its rim 77 cm over the table (island trial)
                it['z'] = 152
            else:
                pendant_style(it, layout)
            items.append(it)
        elif k == 'rug':
            cx, cy = r['c']
            cyl(cx, cy, r['r'], 1, 2, 'rug', ctx)
        elif k == 'roundtable':
            cx, cy = r['c']
            cyl(cx, cy, r['r'], r['h'] - 4, r['h'], 'oak', ctx); cyl(cx, cy, 8, 0, r['h'] - 4, 'oakdark', ctx)
        elif k == 'pouf':
            cx, cy = r['c']
            cyl(cx, cy, r['r'], 0, 42, 'fabric', ctx)
        elif k == 'nightstand':
            box(*r['box'], 0, 55, 'oak', ctx)
        elif k == 'cot':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, 25, 40, 'linen', ctx)
            for bb in ((x0, y0, x1, y0 + 4), (x0, y1 - 4, x1, y1), (x0, y0, x0 + 4, y1), (x1 - 4, y0, x1, y1)):
                box(*bb, 0, 90, 'oak', ctx)
        elif k == 'piano':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, 0, 78, 'white', ctx)
            box(x0 - 2, y0 + 5, x0 + 14, y1 - 5, 74, 80, 'keys', ctx)
        elif k == 'bench':
            box(*r['box'], 0, 48, 'white', ctx)
        elif k == 'lawn':
            poly(r['pts'], -12, -10, 'grass')
        elif k == 'paving':
            mat = {'terrace': 'porcelain', 'deck': 'oakfloor', 'gravel': 'gravel'}[r['surf']]
            poly(r['pts'], -12, 0 if r['surf'] != 'gravel' else -9, mat)
        elif k == 'plantbed':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, -12, 25, 'soil', ctx)
            if r['hedge']:
                box(x0 + 10, y0 + 10, x1 - 10, y1 - 10, 25, r['hedge'], 'leaf', ctx)
        elif k == 'shrub':                                  # a garden plant (a planting scheme)
            shrub(r, ctx)
        elif k == 'plant':                                  # indoor plant: stoneware pot and a leafy head
            cx, cy = r['c']; rr = r['r']; h = r['h']
            cyl(cx, cy, rr, 0, 48, 'ceramic', ctx)
            sphere(cx, cy, h * 0.62, rr * 1.35, 'leaf', 1.3)
            sphere(cx + rr * 0.4, cy - rr * 0.3, h * 0.82, rr * 1.0, 'leaf', 1.2)
            sphere(cx - rr * 0.35, cy + rr * 0.25, h * 0.45, rr * 0.9, 'leaf', 1.1)
        elif k == 'tree':
            cx, cy = r['c']; rr = r['r']; h = r['h']
            cyl(cx, cy, 9, 0, h * 0.55, 'trunk')
            sphere(cx, cy, h * 0.72, rr * 0.9, 'leaf', 0.8)
            sphere(cx + rr * 0.35, cy - rr * 0.2, h * 0.62, rr * 0.6, 'leaf', 0.8)
            sphere(cx - rr * 0.3, cy + rr * 0.3, h * 0.66, rr * 0.65, 'leaf', 0.8)
        elif k == 'screen':
            x0, y0, x1, y1 = r['box']
            for sx in range(int(x0), int(x1), 12):
                box(sx, y0, sx + 7, y1, 0, r['h'], 'oak')
        elif k == 'pergola':
            for x0, y0, x1, y1 in r['roof']:
                box(x0, y0, x1, y0 + 12, 262, 280, 'bronze', ctx); box(x0, y1 - 12, x1, y1, 262, 280, 'bronze', ctx)
                for sx in range(int(x0) + 20, int(x1) - 10, 30):
                    box(sx, y0, sx + 6, y1, 266, 280, 'bronze', ctx)
            for px, py in r['posts']:
                box(px - 6, py - 6, px + 6, py + 6, 0, 280, 'bronze', ctx)
        elif k == 'awning':
            # A: retractable fabric roof on a slim bronze frame; B: cassette awnings on the bedroom façade.
            # 'aw-frame' shows whenever the shades are chosen, 'aw-out' only while the fabric is out.
            roof = r['name'] == 'A'
            z = 262 if roof else 246
            for (x0, y0, x1, y1), fy in zip(r['rects'], r['facade']):
                box(x0, fy - 22, x1, fy, 262, 280, 'bronze', 'aw-frame')                  # cassette on the wall
                box(x0 + 2, y0, x1 - 2, fy - 22, z, z + 2, 'canvas', 'aw-out')           # the fabric
                box(x0, y0, x1, y0 + 8, z - 10, z + 2, 'bronze', 'aw-out')               # front bar
                if roof:
                    box(x0, y0, x0 + 8, fy - 22, z - 6, z, 'bronze', 'aw-frame')        # guide rails
                    box(x1 - 8, y0, x1, fy - 22, z - 6, z, 'bronze', 'aw-frame')
            for px, py in r['posts']:
                box(px - 5, py - 5, px + 5, py + 5, 0, z, 'bronze', 'aw-frame')
        elif k == 'playhouse':
            x0, y0, x1, y1 = r['box']
            box(x0, y0, x1, y1, 0, 110, 'white')
            box(x0 - 8, y0 - 8, x1 + 8, y1 + 8, 110, 125, 'oak')
        add_piece(r, n0)
        for it in items[n0:]:                       # which plan record made it: the editable plan rebuilds walls,
            it['s'] = ri                            # doors and floors from these, and moves furniture by them
        for pc in pieces[np0:]:
            pc['s'] = ri

    FURN[0] = None
    nsk = len(items)
    skirting(R)
    for it in items[nsk:]:
        it['sk'] = 1                                # skirting: the editable plan lays it again along moved walls
    FURN[0] = 'built'
    details(layout)
    FURN[0] = None
    grounds(layout)

    windows_and_shutters()
    styling(R)
    power_plan(layout, pieces)

    art(layout)

    rooms = [{'n': r['name'], 'at': list(r['at']), 'r': list(r['rect']) if r['rect'] else None, 'd': r['dims']}
             for r in R if r['kind'] == 'room' and r.get('dims')]
    x0, y0, x1, y1 = apartment.extent(0)
    out = {'items': list(items), 'labels': labels_for(layout, rooms), 'rooms': rooms, 'pieces': pieces, 'plan2d': plan2d(R),
           'lights': lighting(layout, rooms), 'garden': garden(), 'site': site_rect(), 'bounds': [x0, y0, x1, y1]}
    return finish(out, layout)

_ENGINE = os.path.dirname(os.path.abspath(sys._getframe().f_code.co_filename))


def viewer_html(overrides=None):
    """The viewer page (tools/viewer.html). Places a project may word or set up differently are marked in it as
    <@name>default</@name>; overrides maps a name to the project's own text, and every other mark keeps its default."""
    import re
    src = open(os.path.join(_ENGINE, 'viewer.html'), encoding='utf-8').read()
    ov = overrides or {}
    return re.sub(r'<@(v\d+)>(.*?)</@\1>', lambda m: ov.get(m.group(1), m.group(2)), src, flags=re.S)


def doorway_ahead(pos, inward):
    """The doorway in front of someone who has just come in that leads to the biggest room, so the first view is
    through an open door and not at a blank wall. None when no doorway stands within 40 degrees of straight ahead."""
    rooms = [e['rect'] for e in apartment.PLAN if e['k'] == 'room' and e.get('rect')]
    here = next((r for r in rooms if r[0] <= pos[0] <= r[2] and r[1] <= pos[1] <= r[3]), None)
    if not here:
        return None
    best = None
    for e in apartment.PLAN:
        if e['k'] != 'door' or 'entry' in e.get('cls', ''):
            continue
        cx, cy = (e['hinge'][0] + e['end'][0]) / 2, (e['hinge'][1] + e['end'][1]) / 2
        if not (here[0] - 30 <= cx <= here[2] + 30 and here[1] - 30 <= cy <= here[3] + 30):
            continue
        vx, vy = cx - pos[0], cy - pos[1]
        far = math.hypot(vx, vy)
        if far < 100 or (vx * inward[0] + vy * inward[1]) / far < math.cos(math.radians(40)):
            continue
        near = [r for r in rooms if r is not here and r[0] - 30 <= cx <= r[2] + 30 and r[1] - 30 <= cy <= r[3] + 30]
        size = max(((r[2] - r[0]) * (r[3] - r[1]) for r in near), default=0)
        if size and (best is None or size > best[0]):
            best = (size, [cx + vx / far * 300, cy + vy / far * 300])
    return best and best[1]


def entry():
    """Where the viewer opens: just inside the front door, looking into the apartment (or the middle of the
    biggest room if no door is marked as the entry)."""
    for e in apartment.PLAN:
        if e['k'] == 'door' and 'entry' in e.get('cls', ''):
            (hx, hy), (lx, ly), (ex, ey) = e['hinge'], e['leaf'], e['end']
            mx, my = (hx + ex) / 2, (hy + ey) / 2
            dx, dy = lx - hx, ly - hy
            L = math.hypot(dx, dy) or 1
            inx, iny = (0, dy / L) if abs(ex - hx) >= abs(ey - hy) else (dx / L, 0)
            pos = [round(mx + inx * 70), round(my + iny * 70)]
            to = doorway_ahead(pos, (inx, iny)) or [mx + inx * 600, my + iny * 600]
            return {'pos': pos, 'look': [round(v) for v in to]}
    rooms = [e for e in apartment.PLAN if e['k'] == 'room' and e.get('rect')]
    if rooms:
        r = max(rooms, key=lambda e: (e['rect'][2] - e['rect'][0]) * (e['rect'][3] - e['rect'][1]))['rect']
        return {'pos': [r[0] + 60, r[1] + 60], 'look': [r[2], r[3]]}
    return {'pos': [0, 0], 'look': [100, 100]}


def blueprint_svg():
    """The walls as thin outlines, drawn while the 3D loads."""
    keep, bp.REC = bp.REC, []
    try:
        bp.as_built()
        recs = bp.REC
    finally:
        bp.REC = keep
    walls = [tuple(r['box']) for r in recs if r['kind'] == 'rect' and r.get('cls', '').split(' ')[0] in ('wall', 'col')]
    rs = ''.join('<rect x="%g" y="%g" width="%g" height="%g" style="--i:%d"/>' % (x0, y0, x1 - x0, y1 - y0, i % 24)
                 for i, (x0, y0, x1, y1) in enumerate(sorted(walls, key=lambda r: (r[1], r[0]))))
    x0, y0, x1, y1 = apartment.extent(40)
    return ('<svg class="bprint" id="bprint" viewBox="%g %g %g %g" aria-hidden="true"><path class="bgarden" d="%s"/>'
            '<g data-l="existing" class="on">%s</g></svg>' % (x0, y0, x1 - x0, y1 - y0, bp.GARDEN, rs))


def scene():
    sc = {'layouts': {'existing': dict(build(), name=apartment.NAME)}, 'default': 'existing', 'name': apartment.NAME}
    sc['changes'] = []
    sc['ba'] = {'keep': [], 'gone': [], 'new': []}
    sc['scenes'] = []
    sc['preview'] = False
    sc['fcat'] = json.load(open(os.path.join(HERE, 'catalogue.json')))
    fj = os.path.join(ROOT, 'furnish.json')
    sc['furnish'] = {k: [dict({'id': 'p%d' % i}, **q) for i, q in enumerate(v['pieces'])]       # the viewer tracks each piece by id
                     for k, v in (json.load(open(fj)) if os.path.exists(fj) else {}).items()}
    sc['context'] = [{'name': n, 'p': [list(q) for q in poly], 'z': [lo, hi]} for n, poly, lo, hi in sunpath.CONTEXT]
    hz = os.path.join(HERE, 'horizon.webp')                # the far trees outside a home whose neighbours aren't modelled
    if not sc['context'] and os.path.exists(hz):
        sc['horizon'] = 'data:image/webp;base64,' + base64.b64encode(open(hz, 'rb').read()).decode()
    rj = os.path.join(ROOT, 'real', 'spots.json')          # pictures all the way round, taken by the viewer itself (roundShoot): the example home has them
    if os.path.exists(rj):
        sc['real'] = {k: {n: v for n, v in d.items() if os.path.exists(os.path.join(ROOT, 'real', f'{k}-{n}.jpg'))} for k, d in json.load(open(rj)).items()}
    sc['entry'] = entry()
    sc['tz'] = {k: tz for k, _, _, tz, _ in sunpath.DAYS}
    sc['site'] = {'lat': apartment.LAT, 'lon': apartment.LON, 'facing': apartment.FACING}
    # the styles: each one's samples for the six surfaces (Finishes > Try a style), and the apartment's own, from its brief
    st = json.load(open(os.path.join(HERE, 'styles.json'), encoding='utf-8'))
    sid = lambda S, t: 's-%s-%s' % (S['id'], t)
    sc['fin'] = [dict({k: v for k, v in f.items()}, id=sid(S, f['t'])) for S in st['styles'] for f in S['fin']]
    sc['styles'] = [{'id': S['id'], 'n': S['n'], 'blurb': S['blurb'], 'fl': S['fl'], 'fin': {f['t']: sid(S, f['t']) for f in S['fin']}, 'acc': S.get('acc')} for S in st['styles']]
    if apartment.BRIEF:
        import brief
        sc['style'] = apartment.BRIEF.get('style') or st['default']
        sc['brief'] = brief.plan(apartment.rooms(), apartment.BRIEF)
        sc['answers'] = apartment.BRIEF                    # what the owner said, as they said it (the layout options weigh it)
    return sc


if __name__ == '__main__':
    import plan_lock
    plan_lock.guard()        # the plan's measurements must match plan-lock.json, or nothing is built
    sc = scene()
    tpl = viewer_html()
    html = tpl.replace('/*SCENE*/null', json.dumps(sc, separators=(',', ':')))
    html = html.replace('<!--BLUEPRINT-->', blueprint_svg(), 1)
    html = html.replace('{{NAME}}', apartment.NAME.replace('<', '&lt;'))
    out = os.path.join(ROOT, 'site', '3d.html')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    # three.js and three-mesh-bvh (MIT) are served from the site itself (tools/vendor -> site/lib), so no CDN is needed
    import re, shutil
    CDN = 'https://cdn.jsdelivr.net/npm/'
    copy = os.environ.get('APT_VENDOR') != 'skip'      # the in-browser studio adds site/lib to the download itself
    for url in set(re.findall(re.escape(CDN) + r'[^"\']+', html)):
        local = os.path.join(HERE, 'vendor', url[len(CDN):])
        if copy and not url.endswith('/') and not os.path.exists(local):
            sys.exit(f'{url} is not in tools/vendor')
    html = html.replace(CDN, './lib/').replace(' crossorigin>', '>')
    if copy:
        shutil.copytree(os.path.join(HERE, 'vendor'), os.path.join(ROOT, 'site', 'lib'), dirs_exist_ok=True)
    # a full document: without the viewport line a phone lays the page out 980 px wide
    head = '<!doctype html>\n<html lang="en">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
    open(out, 'w').write(html if html.lstrip().lower().startswith('<!doctype') else head + html)
    print('wrote', os.path.relpath(out, ROOT), len(html), 'bytes,', len(sc['layouts']['existing']['items']), 'items')
