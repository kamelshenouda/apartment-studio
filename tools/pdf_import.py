#!/usr/bin/env python3
"""Read an apartment's plan from a PDF drawn by CAD (a vector PDF, not a scan) and write a draft apartment.json with
a check page, through the same importer as DWG and DXF.

A PDF has no layers, so the plan is read from how it is drawn:
  scale        the title block's "1 : 50" (or --scale 1:50), checked against the dimensions' own numbers; a sheet without
               one takes it from the dimensions (in mm, cm or m: whichever gives a usual scale, 1:20 to 1:200)
  walls        solid dark fills (wall hatches), with the pieces of one wall on either side of an opening kept together;
               a small copy of the plan elsewhere on the sheet (a key plan) is left out. A sheet without solid fills
               draws its walls as outlines hatched with thin slanted lines (CAD's ANSI31): the outlines are closed
               into faces, and the faces hatched densely in one direction, as the walls are, are the walls
  columns      compact solid fills at least 18 cm across both ways, or light fills hatched with slanted lines
  openings     the frame CAD draws for each door and window: a jamb line across the wall at each end and the wall's
               faces drawn between them (dashed for a door, a full line for glass); the tag beside it (W03, D06)
               says window or door. A drawing without frames falls back to gaps between two pieces of one wall
  rooms        the room names written inside the plan; a name written outside it follows its leader line in
  dimensions   numbers on a thin line, measured between the tick marks either side of them

The PDF is rebuilt as a plain DXF (walls, columns, door and window openings as blocks, tags, room names, dimensions)
and read by dxf_import.py, so rooms, door swings, the openings schedule and the check page are the same as for a DWG.
What a PDF cannot say (door swings, sills, heights, the site) is assumed and listed on the check page.

  python3 tools/pdf_import.py plan.pdf OUTDIR [--page 1] [--scale 1:50] [--name ..] [--lat .. --lon .. --facing ..]
"""
import argparse, json, math, os, re, statistics, sys
import numpy as np
import pymupdf
import ezdxf
from ezdxf.enums import TextEntityAlignment

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dxf_import as dx  # noqa: E402

TAG = re.compile(r'^[DW]-?\d{1,3}[A-Z]?$')
PT_CM = 2.54 / 72                                     # one PDF point on paper, in cm


def lum(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] if c else 1


def paths(g):
    """The closed outlines of a fill, as lists of points (pt)."""
    out, cur = [], []
    for it in g['items']:
        if it[0] == 're':
            r = it[1]; out.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)])
        elif it[0] == 'qu':
            q = it[1]; out.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)])
        elif it[0] == 'l':
            a, b = it[1], it[2]
            if not cur:
                cur = [(a.x, a.y)]
            elif math.hypot(cur[-1][0] - a.x, cur[-1][1] - a.y) > .05:
                if len(cur) > 2:
                    out.append(cur)
                cur = [(a.x, a.y)]
            cur.append((b.x, b.y))
        elif it[0] == 'c':
            a, b = it[1], it[-1]
            if not cur:
                cur = [(a.x, a.y)]
            cur.append((b.x, b.y))
    if len(cur) > 2:
        out.append(cur)
    return out


def hatched_walls(drawings):
    """Walls drawn as outlines hatched with thin parallel slanted lines, as many offices print them (no solid fill).

    Every stroke that is not hatching is an edge; the edges are closed into faces. Hatching is the slanted strokes of the
    colours drawn almost all in slanted strokes (hatches, plants, curved furniture), so a wall's outline, drawn square,
    stays an edge even where it runs on the slant. A face crossed by hatching of one colour in one direction is a wall
    when it carries the walls' hatching (of the hatchings that cross faces in one direction, the one that covers the most
    paper) about as closely as the walls do; faces hatched
    both ways (a bed's quilt, a rug) or loosely (a floor's tiles) are not. Returns (outlines in pt, report lines)."""
    from collections import Counter
    from shapely.geometry import LineString, MultiLineString, Polygon
    from shapely.ops import polygonize, unary_union
    from shapely.strtree import STRtree
    strokes = []
    for g in drawings:
        if g['type'] not in ('s', 'fs'):
            continue
        c = tuple(round(x, 2) for x in (g.get('color') or ()))
        for it in g['items']:
            if it[0] == 'l':
                strokes.append((c, (it[1].x, it[1].y), (it[2].x, it[2].y)))
            elif it[0] in ('re', 'qu'):
                if it[0] == 're':
                    r = it[1]; q = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
                else:
                    u = it[1]; q = [(u.ul.x, u.ul.y), (u.ur.x, u.ur.y), (u.lr.x, u.lr.y), (u.ll.x, u.ll.y)]
                strokes += [(c, q[i], q[(i + 1) % 4]) for i in range(4)]
            elif it[0] == 'c':
                strokes.append((c, (it[1].x, it[1].y), (it[-1].x, it[-1].y)))
    slant = lambda a, b: abs(a[0] - b[0]) > .3 and abs(a[1] - b[1]) > .3
    n, ns = Counter(), Counter()
    for c, a, b in strokes:
        n[c] += 1; ns[c] += slant(a, b)
    hc = {c for c in n if n[c] > 50 and ns[c] > .6 * n[c]}
    hat, kind = [], []
    for c, a, b in strokes:
        if c in hc and slant(a, b):
            hat.append(LineString([a, b])); kind.append((c, round(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180)))
    R = lambda q: (round(q[0], 2), round(q[1], 2))
    edges = [[R(a), R(b)] for c, a, b in strokes if not (c in hc and slant(a, b)) and R(a) != R(b)]
    if not hat or not edges:
        return [], []
    faces = [f for f in polygonize(unary_union(MultiLineString(edges))) if f.area > 1]
    tree = STRtree(hat)
    rows = []                                         # (face, its main hatching, how closely, its share of the face's hatching)
    for f in faces:
        per = Counter()
        for i in tree.query(f):
            L = hat[i].intersection(f).length
            if L > 0:
                per[kind[i]] += L
        if not per:
            continue
        (key, L), tot = per.most_common(1)[0], sum(per.values())
        rows.append((f, key, L / f.area, L / tot))
    # the walls' hatching: of the faces hatched closely in one direction, the hatching that covers the most paper
    cover = Counter()
    for f, key, d, share in rows:
        if share >= .85 and d >= .05:
            cover[key] += f.area
    if not cover:
        return [], []
    key = cover.most_common(1)[0][0]
    dens = sorted(d for f, k2, d, share in rows if k2 == key and share >= .85 and d >= .05)
    typical = dens[len(dens) // 2]
    walls = [f for f, k2, d, share in rows if k2 == key and share >= .7 and d >= .35 * typical]
    thick = sorted(2 * f.area / f.length for f in walls)[len(walls) // 2]   # the walls' usual thickness
    # a wall whose outline is not closed (a door, a column or a cupboard breaks a face) shares its face with a room:
    # there the wall is the band its hatching covers, each pair of neighbouring hatch lines spanning the wall from face
    # to face, so the band's long edges are the wall's own faces
    gap = 4 / typical                                 # hatch lines this close are one wall's hatching (a few may be missing)
    ang = math.radians(key[1]); ux, uy = math.cos(ang), math.sin(ang); nx, ny = -uy, ux
    bands = 0
    for f, k2, d, share in rows:
        if f in walls:
            continue
        ls = []
        for i in tree.query(f):
            if kind[i] != key:
                continue
            g = hat[i].intersection(f)
            for q in getattr(g, 'geoms', [g]):
                if q.geom_type == 'LineString' and q.length > .5:
                    (ax, ay), (bx, by) = q.coords[0], q.coords[-1]
                    ta, tb = ax * ux + ay * uy, bx * ux + by * uy
                    if ta > tb:
                        (ax, ay), (bx, by), ta, tb = (bx, by), (ax, ay), tb, ta
                    ls.append((ax * nx + ay * ny, ta, tb, (ax, ay), (bx, by)))
        ls.sort()
        quads = []
        for i, a in enumerate(ls):                    # each line with its next neighbour of the same wall (a floor's
            for b in ls[i + 1:]:                      # hatching of the same slant may lie between them)
                if b[0] - a[0] > gap:
                    break
                if (b[0] - a[0] > 0 and min(a[2], b[2]) - max(a[1], b[1]) > .5
                        and math.dist(a[3], b[3]) <= 1.5 * gap and math.dist(a[4], b[4]) <= 1.5 * gap):
                    quads.append(Polygon([a[3], a[4], b[4], b[3]]).buffer(0)); break
        if len(quads) >= 3:
            band = unary_union(quads).buffer(.3, join_style=2).buffer(-.3, join_style=2).intersection(f)
            band = [q for q in getattr(band, 'geoms', [band]) if q.geom_type == 'Polygon' and q.area > 4 / typical ** 2]
            # hatching stops on the slant at a band's ends, and a door's swing may cut its face: square the band off
            env = lambda q: min(q.bounds[2] - q.bounds[0], q.bounds[3] - q.bounds[1])
            band = [(q.envelope if env(q) <= 1.5 * thick else q) for q in band]
            band = [q for b in band for q in getattr(b, 'geoms', [b]) if q.geom_type == 'Polygon' and q.area > 1]
            walls += band; bands += len(band)
    # walls drawn as bare outlines beside hatched ones (a partition the office left unhatched): an unhatched face as
    # thick as the hatched walls, long (a door's frame is shorter), square, that meets the hatched walls only at its
    # ends (a cupboard stands along a wall) and is not on the plan's outside (a window's frame is)
    hatched_faces = {id(f) for f, *_ in rows}
    walled = unary_union(walls)
    outside = unary_union(faces).exterior if hasattr(unary_union(faces), 'exterior') else unary_union([g.exterior for g in getattr(unary_union(faces), 'geoms', [])])
    bare = 0
    for f in faces:
        if id(f) in hatched_faces or f.interiors:
            continue
        r = f.minimum_rotated_rectangle
        xs, ys = r.exterior.coords.xy
        sides = sorted(math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]) for i in range(4))
        short, long_ = sides[0], sides[-1]
        if not (.5 * thick <= short <= 1.3 * thick and long_ >= 2.5 * short and f.area >= .9 * r.area):
            continue
        touch = f.boundary.intersection(walled.buffer(.3)).length
        if not .3 * short <= touch <= 2.6 * short + 1 or f.boundary.intersection(outside.buffer(.3)).length > .5:
            continue
        if touch > 1.4 * short + .5 and long_ < 8 * thick:
            continue                                  # walls at both ends, short: a door's frame across its opening
        walls.append(f); bare += 1
    merged = unary_union(walls)
    parts = list(getattr(merged, 'geoms', [merged]))
    out = []
    from shapely.geometry import box as sbox
    for g in parts:
        if g.area < 2:
            continue
        g = g.simplify(.02)
        pieces = [g]
        if g.interiors:
            # a wall that closes on itself (the outer walls all round) has the rooms as holes: cut it in bands at
            # the holes' top and bottom edges, so every piece is a plain outline
            x0, y0, x1, y1 = g.bounds
            cuts = sorted({y0, y1} | {v for h in g.interiors for v in (min(y for _, y in h.coords), max(y for _, y in h.coords))})
            pieces = []
            for a, b in zip(cuts, cuts[1:]):
                band = g.intersection(sbox(x0 - 1, a, x1 + 1, b))
                pieces += [q for q in getattr(band, 'geoms', [band]) if q.geom_type == 'Polygon' and q.area > .01]
        for q in pieces:
            # a straight piece whose end was cut on the slant (by a door's swing, or where its hatching stops) is
            # squared off: walls run square to the sheet unless they are long and slanted themselves (a bay)
            e = q.envelope
            ex0, ey0, ex1, ey1 = e.bounds
            if min(ex1 - ex0, ey1 - ey0) <= 2 * thick and q.area >= .5 * e.area:
                # the wall is where the piece runs (nearly) its whole length; a wedge beside it is the cut
                horiz = ex1 - ex0 >= ey1 - ey0
                lo, hi = (ey0, ey1) if horiz else (ex0, ex1)
                full = []
                for i in range(41):
                    v = lo + (hi - lo) * (i + .5) / 41
                    ln = LineString([(ex0 - 1, v), (ex1 + 1, v)] if horiz else [(v, ey0 - 1), (v, ey1 + 1)])
                    if q.intersection(ln).length >= .7 * ((ex1 - ex0) if horiz else (ey1 - ey0)):
                        full.append(v)
                if full:
                    a, b = min(full) - (hi - lo) / 82, max(full) + (hi - lo) / 82
                    q = sbox(ex0, max(a, lo), ex1, min(b, hi)) if horiz else sbox(max(a, lo), ey0, min(b, hi), ey1)
            out.append([(x, y) for x, y in list(q.exterior.coords)[:-1]])
    report = [f'The walls are drawn as outlines hatched with slanted lines (no solid fill): {len(walls) - bands - bare} hatched '
              f'face(s) were read as walls' + (f', and {bands} stretch(es) of hatching whose outline is not closed' if bands else '')
              + (f'; {bare} unhatched outline(s) between them were taken as walls too' if bare else '') + '.']
    return out, report


def framed_openings(drawings, P, k, inreg, M):
    """Openings drawn as CAD draws them in plan: a jamb line across the wall at each end (where the wall fill stops)
    and the two wall faces drawn between the jambs, dashed for a door and with a full line for glass.
    Returns [(box in cm, glass)]."""
    H, W = M.shape
    hs, vs = [], []                                   # (fixed coordinate, start, end) in cm
    for g in drawings:
        if g['type'] not in ('s', 'fs'):
            continue
        for it in g['items']:
            if it[0] != 'l':
                continue
            a, b = it[1], it[2]
            if not inreg(a.x, a.y):
                continue
            (x0, y0), (x1, y1) = P(a.x, a.y), P(b.x, b.y)
            if abs(y0 - y1) < .05 and abs(x0 - x1) > .3:
                hs.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1)))
            elif abs(x0 - x1) < .05 and abs(y0 - y1) > .3:
                vs.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1)))

    def wall_at(x, y):
        i, j = int(math.floor(y)), int(math.floor(x))
        return 0 <= i < H and 0 <= j < W and M[i, j]

    def covered(lines, c, a, b):
        """How much of a..b along the line at c is drawn, and whether one stroke draws (nearly) all of it."""
        parts = sorted((max(s, a), min(e, b)) for f, s, e in lines if abs(f - c) < .3 and e > a and s < b)
        tot, end, full = 0, a, False
        for s, e in parts:
            if e - s >= .9 * (b - a):
                full = True
            if e > end:
                tot += e - max(s, end); end = e
        return tot / (b - a), full

    out = []
    for jambs, faces, across in ((vs, hs, True), (hs, vs, False)):
        # jambs across a wall: 5 to 45 cm long, wall on one side and none on the other
        groups = {}
        for c, s, e in jambs:
            if not 5 <= e - s <= 45:
                continue
            m = (s + e) / 2
            side = (lambda d: wall_at(c + d, m)) if across else (lambda d: wall_at(m, c + d))
            if side(-1.5) and not side(1.5):
                groups.setdefault((round(s * 2) / 2, round(e * 2) / 2), []).append((c, 'start'))
            elif side(1.5) and not side(-1.5):
                groups.setdefault((round(s * 2) / 2, round(e * 2) / 2), []).append((c, 'end'))
        for (s, e), js in groups.items():
            js = sorted(set(js))
            for (a, ka), (b, kb) in zip(js, js[1:]):
                if ka != 'start' or kb != 'end' or not 40 <= b - a <= 400:
                    continue
                c1, f1 = covered(faces, s, a, b)
                c2, f2 = covered(faces, e, a, b)
                if c1 < .4 or c2 < .4:
                    continue
                box = (a, s, b, e) if across else (s, a, e, b)
                inner = M[int(math.ceil(box[1])):int(math.floor(box[3])), int(math.ceil(box[0])):int(math.floor(box[2]))]
                if inner.size and inner.mean() > .05:
                    continue
                out.append((box, f1 or f2))
    return out


def read_pdf(path, page=1, scale=None):
    doc = pymupdf.open(path)
    pg = doc[page - 1]
    report = []
    drawings = pg.get_drawings()
    spans, nums = [], []
    for b in pg.get_text('dict')['blocks']:
        for ln in b.get('lines', []):
            text = ' '.join(s['text'].strip() for s in ln['spans'] if s['text'].strip())
            if text:
                x0 = min(s['bbox'][0] for s in ln['spans']); y0 = min(s['bbox'][1] for s in ln['spans'])
                x1 = max(s['bbox'][2] for s in ln['spans']); y1 = max(s['bbox'][3] for s in ln['spans'])
                spans.append({'t': text, 'box': (x0, y0, x1, y1), 'vertical': abs(ln['dir'][1]) > .5})
            for sp in ln['spans']:                    # a chain of dimensions may come as one line of several numbers
                if re.fullmatch(r'\d+(\.\d+)?', sp['text'].strip()):
                    nums.append({'t': sp['text'].strip(), 'box': tuple(sp['bbox']), 'vertical': abs(ln['dir'][1]) > .5})

    # walls: dark solid fills. The plan is where they are; the title block and legends lie outside it.
    fills = [g for g in drawings if g['type'] in ('f', 'fs') and g.get('fill') and lum(g['fill']) < .3]
    hatched_sheet = not fills
    if not fills:
        hw, said = hatched_walls(drawings)
        if not hw:
            raise SystemExit('No walls found: this PDF neither fills its walls solid nor hatches them (or it is a scan). '
                             'Export the plan from CAD with the walls hatched, or use the DWG.')
        report += said
        fills = [{'rect': pymupdf.Rect(min(x for x, _ in q), min(y for _, y in q), max(x for x, _ in q), max(y for _, y in q)),
                  'outline': q} for q in hw]
    # a sheet may also show the plan small (a key plan in the title block) or a black north arrow: group the fills
    # that touch or nearly touch and keep the group that spans the most paper
    boxes = [g['rect'] for g in fills]
    parent = list(range(len(fills)))
    find = lambda i: i if parent[i] == i else find(parent[i])
    near = lambda a, b, d: a.x0 - d <= b.x1 and b.x0 - d <= a.x1 and a.y0 - d <= b.y1 and b.y0 - d <= a.y1
    for i, a in enumerate(boxes):
        for j in range(i):
            b = boxes[j]
            # touching, or two pieces of one wall either side of an opening: the same thickness on the same line,
            # up to 150 pt apart (2.6 m at 1:50)
            inline = near(a, b, 150) and any(abs(a[k] - b[k]) < .5 and abs(a[k + 2] - b[k + 2]) < .5 and a[k + 2] - a[k] < 25
                                             for k in (0, 1))
            if near(a, b, 30) or inline:
                parent[find(i)] = find(j)
    groups = {}
    for i in range(len(fills)):
        groups.setdefault(find(i), []).append(i)
    span = lambda ix: ((max(boxes[i].x1 for i in ix) - min(boxes[i].x0 for i in ix))
                       * (max(boxes[i].y1 for i in ix) - min(boxes[i].y0 for i in ix)))
    keep = max(groups.values(), key=span)
    if len(groups) > 1:
        report.append(f'{len(fills) - len(keep)} dark fill(s) away from the plan (a key plan, a north arrow) were left out.')
    fills = [fills[i] for i in keep]
    polys = [p for g in fills for p in ([g['outline']] if 'outline' in g else paths(g))]
    xs = [x for p in polys for x, _ in p]; ys = [y for p in polys for _, y in p]
    region = (min(xs) - 120, min(ys) - 120, max(xs) + 120, max(ys) + 120)
    inreg = lambda x, y: region[0] <= x <= region[2] and region[1] <= y <= region[3]

    # the scale: the title block's 1:N, checked against the dimensions (a number on a line of matching length)
    k_title = None
    for s in spans:
        m = re.search(r'1\s*:\s*(\d{1,4})\b', s['t'])
        if m and not inreg((s['box'][0] + s['box'][2]) / 2, (s['box'][1] + s['box'][3]) / 2):
            k_title = int(m.group(1)) * PT_CM
            report.append(f'Scale 1:{m.group(1)} read from the title block.')
            break
    if scale:
        k_title = int(scale.split(':')[1]) * PT_CM
    widths = sorted({round(g.get('width') or 0, 2) for g in drawings if g['type'] == 's'})
    thin = widths[0] if widths else 0
    segs = []
    for g in drawings:
        if g['type'] != 's' or round(g.get('width') or 0, 2) != thin:
            continue
        for it in g['items']:
            if it[0] == 'l':
                a, b = it[1], it[2]
                if (abs(a.x - b.x) < .05 or abs(a.y - b.y) < .05) and math.hypot(a.x - b.x, a.y - b.y) > 4 and inreg(a.x, a.y):
                    segs.append((a.x, a.y, b.x, b.y))
    # tick marks: the ends of short slanted strokes (or dots) where they sit on a dimension line
    ticks = [q for g in drawings if g['type'] == 's' for it in g['items'] if it[0] == 'l'
             and abs(it[1].x - it[2].x) > .3 and abs(it[1].y - it[2].y) > .3 and math.hypot(it[1].x - it[2].x, it[1].y - it[2].y) < 15
             for q in ((it[1].x, it[1].y), (it[2].x, it[2].y)) if inreg(*q)]
    def loose_ratios():
        """Dimensions as some offices draw them: every number turned (written across its line), the line broken for
        the number, and arrowheads at its ends."""
        # arrowheads: small filled shapes; a dimension line runs on to the tip of the arrow at each end
        arrows = [g['rect'] for g in drawings if g['type'] == 'f' and g.get('rect') and max(g['rect'].width, g['rect'].height) < 15
                  and inreg(g['rect'].x0, g['rect'].y0)]
        ratios = []
        for s in nums:
            v = float(s['t']); cx, cy = (s['box'][0] + s['box'][2]) / 2, (s['box'][1] + s['box'][3]) / 2
            if not inreg(cx, cy) or v <= 0:
                continue
            best = None
            for horiz in (True, False):
                # some offices turn every number on the sheet; a number written across its line is taken too, second best
                pen = 0 if horiz != s['vertical'] else 3
                half = (s['box'][3] - s['box'][1] if horiz else s['box'][2] - s['box'][0]) / 2
                ta, tb = (s['box'][0], s['box'][2]) if horiz else (s['box'][1], s['box'][3])
                t = cx if horiz else cy
                for c in sorted({round(y0 if horiz else x0, 2) for x0, y0, x1, y1 in segs if (abs(y0 - y1) < .05) == horiz}):
                    off = abs((cy if horiz else cx) - c)
                    if off >= half + 6:                 # the number sits on or just beside its line
                        continue
                    # the line's pieces: joined where they touch, and across the gap the number is written in
                    iv = sorted((min(x0, x1), max(x0, x1)) if horiz else (min(y0, y1), max(y0, y1))
                                for x0, y0, x1, y1 in segs if (abs(y0 - y1) < .05) == horiz and abs((y0 if horiz else x0) - c) < .15)
                    runs = []
                    for lo, hi in iv:
                        if runs and (lo - runs[-1][1] <= 1 or (runs[-1][1] >= ta - 8 and lo <= tb + 8 and lo - runs[-1][1] <= tb - ta + 16)):
                            runs[-1][1] = max(runs[-1][1], hi)
                        else:
                            runs.append([lo, hi])
                    run = next((r for r in runs if r[0] < t < r[1]), None)
                    if not run:
                        continue
                    lo, hi = run
                    for r in arrows:                    # on to the arrows' tips
                        a0, a1, p0, p1 = (r.x0, r.x1, r.y0, r.y1) if horiz else (r.y0, r.y1, r.x0, r.x1)
                        if p0 - .2 <= c <= p1 + .2:
                            if abs(a1 - lo) < 1:
                                lo = min(lo, a0)
                            elif abs(a0 - hi) < 1:
                                hi = max(hi, a1)
                    # a chain of dimensions is one line: the number measures between the ticks either side of it
                    on = sorted({round(qx if horiz else qy, 2) for qx, qy in ticks if abs((qy if horiz else qx) - c) < .15 and lo - .1 <= (qx if horiz else qy) <= hi + .1} | {lo, hi})
                    a_ = max((u for u in on if u <= t), default=lo); b_ = min((u for u in on if u >= t), default=hi)
                    seg = (a_, c, b_, c) if horiz else (c, a_, c, b_)
                    if b_ > a_ and (best is None or off + pen < best[0]):
                        best = (off + pen, seg, b_ - a_)
            if best and best[2] > 0:
                ratios.append((v, best[2], best[1]))
        return ratios

    dims, ratios = [], []
    for s in nums:
        v = float(s['t']); cx, cy = (s['box'][0] + s['box'][2]) / 2, (s['box'][1] + s['box'][3]) / 2
        if not inreg(cx, cy) or v <= 0:
            continue
        best = None
        for x0, y0, x1, y1 in segs:
            horiz = abs(y0 - y1) < .05
            if horiz == s['vertical']:
                continue
            lo, hi = (min(x0, x1), max(x0, x1)) if horiz else (min(y0, y1), max(y0, y1))
            c, t = (y0, cx) if horiz else (x0, cy)
            off = abs((cy if horiz else cx) - c)
            half = (s['box'][3] - s['box'][1] if horiz else s['box'][2] - s['box'][0]) / 2
            if off >= half + 6 or not lo < t < hi:      # the number sits on or just beside its line
                continue
            # a chain of dimensions is one line: the number measures between the ticks either side of it
            on = sorted({round(qx if horiz else qy, 2) for qx, qy in ticks if abs((qy if horiz else qx) - c) < .15 and lo - .1 <= (qx if horiz else qy) <= hi + .1} | {lo, hi})
            a = max((u for u in on if u <= t), default=lo); b = min((u for u in on if u >= t), default=hi)
            seg = (a, c, b, c) if horiz else (c, a, c, b)
            if best is None or off < best[0]:
                best = (off, seg, b - a)
        if best and best[2] > 0:
            ratios.append((v, best[2], best[1]))
    agree = lambda rs: rs and sum(1 for v, L, _ in rs if abs(v / L / statistics.median([v2 / L2 for v2, L2, _ in rs]) - 1) < .015) >= 2
    if not agree(ratios):
        loose = loose_ratios()
        if agree(loose):
            ratios = loose
    k_dims = statistics.median([v / L for v, L, _ in ratios]) if ratios else None
    unit_cm = 1
    printed = bool(k_title)                           # a scale is written on the sheet
    if k_dims and k_title:
        r = k_dims / k_title                          # numbers in cm give 1, in mm 10, in m 0.01
        for u, f in (('cm', 1), ('mm', 10), ('m', .01)):
            if abs(r / f - 1) < .03:
                unit_cm = 1 / f; report.append(f'The dimensions are written in {u} and agree with the scale.'); break
        else:
            # a sheet printed smaller or larger than its title block says: its own dimensions, when most of them agree with
            # each other, are the real sizes
            same = sum(1 for v, L, _ in ratios if abs(v / L / k_dims - 1) < .015)
            f, u = min(((1, 'cm'), (10, 'mm'), (.01, 'm')), key=lambda fu: abs(math.log(r / fu[0])))
            if not scale and same >= 5 and same >= .6 * len(ratios) and .5 < r / f < 2:
                unit_cm = 1 / f; k_dims /= f; k_title = None
                report.append(f'The title block\'s scale does not fit the drawing (printed larger or smaller?): {same} dimensions, written in {u}, '
                              f'agree on 1:{k_dims / PT_CM:.1f}, and that was used.')
            else:
                report.append(f'The dimensions do not agree with the title block\'s scale (ratio {r:.3f}); the title block was used.')
    if k_dims and not printed:
        # no scale on the sheet: the dimensions give it, written in mm, cm or m; the one that makes a drawing scale
        # architects use (1:20 to 1:200) is taken
        std = (20, 25, 50, 75, 100, 125, 200)
        f, u = min(((f, u) for f, u in ((1, 'cm'), (.1, 'mm'), (100, 'm'))),
                   key=lambda fu: min(abs(k_dims * fu[0] / PT_CM / n - 1) for n in std))
        n = k_dims * f / PT_CM
        agree = sum(1 for v, L, _ in ratios if abs(v / L / k_dims - 1) < .015)
        if min(abs(n / m - 1) for m in std) < .03:
            unit_cm = f; k_dims *= f
            report.append(f'No scale on the sheet: the dimensions, written in {u}, give 1:{round(n)}.')
        elif agree >= 2 and 10 <= n <= 500:
            # a sheet printed to fit the paper is at no usual scale; when the dimensions agree with each other they
            # give it all the same
            unit_cm = f; k_dims *= f
            report.append(f'No usual scale on the sheet (printed to fit the paper?): {agree} dimensions, written in {u}, '
                          f'agree on about 1:{n:.1f}, and that was used.')
        else:
            k_dims = None
    k = k_title or (k_dims * 1 if k_dims else None)
    if not k:
        raise SystemExit('The scale could not be found: give it with --scale 1:50.')
    across = max(region[2] - region[0], region[3] - region[1]) * k / 100
    if not 2 <= across <= 200:
        raise SystemExit(f'At 1:{round(k / PT_CM)} the plan would be {across:.0f} m across, so the scale is wrong: '
                         'give it with --scale 1:50.')
    for v, L, seg in ratios:
        if abs(v * unit_cm / (L * k) - 1) < .02:
            dims.append((seg, v * unit_cm))

    # the plan's origin: the region's corner, nudged by under a centimetre so that the walls' edges land on whole
    # centimetres as they were drawn (a PDF stores points, so 1:50 gives cm with a fraction of noise)
    def phase(vals):
        a = [2 * math.pi * ((v * k) % 1) for v in vals]
        return math.atan2(sum(map(math.sin, a)), sum(map(math.cos, a))) / (2 * math.pi)
    ox = region[0] + phase([x - region[0] for x in xs]) / k
    oy = region[1] + phase([y - region[1] for y in ys]) / k
    # PDF pt -> plan cm (y already runs down). A PDF keeps a few thousandths of a point of noise from CAD's export,
    # so 613 cm comes back as 612.996: values are kept to the millimetre, which the drawing itself never goes below
    P = lambda x, y: (round((x - ox) * k, 1), round((y - oy) * k, 1))

    # columns: compact fills, at least 18 cm across both ways; the rest are walls
    walls, cols = [], []
    for p in polys:
        q = [P(*a) for a in p]
        w = max(x for x, _ in q) - min(x for x, _ in q); h = max(y for _, y in q) - min(y for _, y in q)
        area = abs(sum(q[i - 1][0] * q[i][1] - q[i][0] * q[i - 1][1] for i in range(len(q)))) / 2
        # a column is compact and solid; a wall's outline that turns corners can span a wide box but fills little of it
        col = min(w, h) >= 18 and max(w, h) / max(min(w, h), 1) < 6 and area >= .6 * w * h
        if col and hatched_sheet:                     # a hatched sheet's wall pieces meet; a column stands alone
            bx = (min(x for x, _ in q) - 2, min(y for _, y in q) - 2, max(x for x, _ in q) + 2, max(y for _, y in q) + 2)
            col = not any(o is not p and any(bx[0] <= P(*a)[0] <= bx[2] and bx[1] <= P(*a)[1] <= bx[3] for a in o) for o in polys)
        (cols if col else walls).append(q)
    if cols:
        report.append(f'{len(cols)} fill(s) at least 18 cm across both ways were read as columns.')
    # columns drawn hatched rather than solid: a light fill crossed by at least three parallel slanted strokes
    # that run edge to edge inside it
    slants = [((it[1].x, it[1].y), (it[2].x, it[2].y)) for g in drawings if g['type'] == 's' for it in g['items']
              if it[0] == 'l' and abs(it[1].x - it[2].x) > .3 and abs(it[1].y - it[2].y) > .3 and inreg(it[1].x, it[1].y)]
    hatched = 0
    for g in drawings:
        if g['type'] not in ('f', 'fs') or not g.get('fill') or lum(g['fill']) < .3 or not inreg(g['rect'].x0, g['rect'].y0):
            continue
        r = g['rect']
        if not 5 <= min(r.width, r.height) * k and max(r.width, r.height) * k <= 300:
            continue
        on = lambda q: (r.x0 - .2 <= q[0] <= r.x1 + .2 and r.y0 - .2 <= q[1] <= r.y1 + .2
                        and min(abs(q[0] - r.x0), abs(q[0] - r.x1), abs(q[1] - r.y0), abs(q[1] - r.y1)) < .2)
        dirs = [round(math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi, 1) for a, b in slants if on(a) and on(b)]
        if dirs and max(dirs.count(x) for x in set(dirs)) >= 3:
            for p in paths(g):
                cols.append([P(*a) for a in p]); hatched += 1
    if hatched:
        report.append(f'{hatched} hatched fill(s) were read as columns.')

    # openings: a gap between two pieces of the same wall (same line, same thickness)
    W = int(max(P(region[2], 0)[0], 1)) + 4; H = int(max(P(0, region[3])[1], 1)) + 4
    from PIL import Image, ImageDraw
    im = Image.new('1', (W * 2, H * 2), 0); d = ImageDraw.Draw(im)
    for q in walls + cols:
        d.polygon([(x * 2, y * 2) for x, y in q], fill=1)
    M = np.array(im, dtype=bool)[1::2, 1::2]
    R = dx.rects(M)
    tags = [(s['t'], P((s['box'][0] + s['box'][2]) / 2, (s['box'][1] + s['box'][3]) / 2)) for s in spans if TAG.match(s['t'])]
    gaps = []
    for a in R:
        for b in R:
            if a is b:
                continue
            # along x: b starts after a ends, same band
            ov = min(a[3], b[3]) - max(a[1], b[1]); thick = min(a[3] - a[1], b[3] - b[1])
            # (on a hatched sheet a wall is 5 cm thick at least: thinner pieces are the steps of a slanted edge)
            if (5 if hatched_sheet else 0) <= thick <= 45 and ov >= .8 * thick and 40 <= b[0] - a[2] <= 400 and a[3] - a[1] <= 45 and b[3] - b[1] <= 45:
                y0, y1 = max(a[1], b[1]), min(a[3], b[3])
                if not M[y0:y1, a[2]:b[0]].any():
                    gaps.append((a[2], y0, b[0], y1))
            ov = min(a[2], b[2]) - max(a[0], b[0]); thick = min(a[2] - a[0], b[2] - b[0])
            if (5 if hatched_sheet else 0) <= thick <= 45 and ov >= .8 * thick and 40 <= b[1] - a[3] <= 400 and a[2] - a[0] <= 45 and b[2] - b[0] <= 45:
                x0, x1 = max(a[0], b[0]), min(a[2], b[2])
                if not M[a[3]:b[1], x0:x1].any():
                    gaps.append((x0, a[3], x1, b[1]))
    # a wall that stops short of the wall across its end, 40 cm to 1.3 m before it: the opening between is a door
    # (the second wall runs the other way, so the pairs above do not find it)
    Hm, Wm = M.shape
    for a in (R if hatched_sheet else []):
        x0, y0, x1, y1 = a
        for horiz in (True, False):
            t = (y1 - y0) if horiz else (x1 - x0)
            if not 5 <= t <= 45 or ((x1 - x0) if horiz else (y1 - y0)) < .5 * t:
                continue
            for step in (1, -1):
                start = (x1 if step > 0 else x0 - 1) if horiz else (y1 if step > 0 else y0 - 1)
                for d in range(0, 131):
                    u = start + step * d
                    if not (0 <= u < (Wm if horiz else Hm)):
                        break
                    strip = M[y0:y1, u] if horiz else M[u, x0:x1]
                    if strip.any():                   # the wall across may start on the slant: look a little deeper
                        near = [M[y0:y1, v] if horiz else M[v, x0:x1] for v in range(u, u + 12 * step, step)
                                if 0 <= v < (Wm if horiz else Hm)]
                        cover = max(q.mean() for q in near)
                    else:
                        cover = 0
                    if cover >= .8:
                        if d >= 40:
                            lo, hi = sorted((start, u - step))
                            g = (lo, y0, hi + 1, y1) if horiz else (x0, lo, x1, hi + 1)
                            gaps.append(g)
                        break
                    if strip.any():
                        break
    gaps = sorted(set(gaps))
    # one opening read twice (from two pairs of wall pieces around it): keep the first
    keep = [] if hatched_sheet else gaps
    for g in (gaps if hatched_sheet else []):
        if not any(g[0] < h[2] and h[0] < g[2] and g[1] < h[3] and h[1] < g[3] for h in keep):
            keep.append(g)
    gaps = keep
    framed = framed_openings(drawings, P, k, inreg, M)
    if framed:
        report.append(f'{len(framed)} opening(s) were read from their frames (jamb lines across the wall with the wall '
                      'faces drawn between them); a full line along a face marks glass.')
        # on a hatched sheet, gaps the frames do not already cover are openings too (a door drawn without a frame)
        ov = lambda g, h: g[0] < h[2] and h[0] < g[2] and g[1] < h[3] and h[1] < g[3]
        gaps = [g for g in gaps if not any(ov(g, h) for h, _ in framed)] if hatched_sheet else []
    # a gap is an opening when a tag stands beside it; untagged gaps up to 1.3 m are taken as doors
    openings, used, open_passages = [], set(), 0
    for g, glass in framed:
        cx, cy = (g[0] + g[2]) / 2, (g[1] + g[3]) / 2
        near = sorted((math.hypot(x - cx, y - cy), t, i) for i, (t, (x, y)) in enumerate(tags))
        near = [n for n in near if n[0] <= 160]
        tag = near[0][1] if near else None
        kind = ('window' if tag.upper().startswith('W') else 'door') if tag else ('window' if glass else 'door')
        openings.append((g, kind, tag))
    for g in gaps:
        cx, cy = (g[0] + g[2]) / 2, (g[1] + g[3]) / 2
        near = sorted((math.hypot(x - cx, y - cy), t, i) for i, (t, (x, y)) in enumerate(tags) if i not in used)
        near = [n for n in near if n[0] <= 160]
        L = max(g[2] - g[0], g[3] - g[1])
        if near:
            used.add(near[0][2]); openings.append((g, 'window' if near[0][1].upper().startswith('W') else 'door', near[0][1]))
        elif L <= 130:
            openings.append((g, 'door', None))
        else:
            open_passages += 1
    if open_passages:
        report.append(f'{open_passages} wide untagged gap(s) were left open (a passage, not a door).')
    if any(o[2] is None for o in openings):
        report.append(f'{sum(1 for o in openings if o[2] is None)} untagged gap(s) up to 1.30 m were taken as doors.')

    rooms = []
    for s in spans:
        t = s['t']; cx, cy = (s['box'][0] + s['box'][2]) / 2, (s['box'][1] + s['box'][3]) / 2
        if not inreg(cx, cy) or TAG.match(t) or not re.search(r'[A-Za-z؀-ۿ]{3}', t) or re.search(r'm²|m2|sqm|scale', t, re.I):
            continue
        rooms.append((t, P(cx, cy), s['box']))
    # a name written outside the plan points into its room with a leader: a thin line from the name's edge
    from scipy import ndimage
    shut = M.copy()
    for g, _, _ in openings:
        shut[int(g[1]):int(math.ceil(g[3])) + 1, int(g[0]):int(math.ceil(g[2])) + 1] = True
    lab, _ = ndimage.label(~shut)
    outside = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    zone = lambda q: lab[min(max(int(q[1]), 0), H - 1), min(max(int(q[0]), 0), W - 1)]
    lines = [((it[1].x, it[1].y), (it[2].x, it[2].y)) for g in drawings if g['type'] == 's' for it in g['items'] if it[0] == 'l']
    led = 0
    for i, (t, q, (x0, y0, x1, y1)) in enumerate(rooms):
        if zone(q) not in outside:
            continue
        for a, b in lines:
            for near, far in ((a, b), (b, a)):
                if (x0 - 2 <= near[0] <= x1 + 2 and y0 - 2 <= near[1] <= y1 + 2 and math.hypot(far[0] - near[0], far[1] - near[1]) > 10
                        and zone(P(*far)) not in outside and zone(P(*far))):
                    z = zone(P(*far)); ys_, xs_ = np.nonzero(lab == z)
                    mid = (float(xs_.min() + xs_.max() + 1) / 2, float(ys_.min() + ys_.max() + 1) / 2)
                    rooms[i] = (t, mid if zone(mid) == z else P(*far), None); led += 1   # the label goes mid-room
                    break
            if rooms[i][2] is None:
                break
    if led:
        report.append(f'{led} room name(s) written outside the plan were placed where their leader line points.')
    rooms = [(t, q) for t, q, _ in rooms]
    return {'k': k, 'size': (W, H), 'walls': walls, 'cols': cols, 'openings': openings, 'tags': tags, 'rooms': rooms,
            'dims': [((P(s[0], s[1]), P(s[2], s[3])), v) for s, v in dims], 'report': report}


def to_dxf(r, out):
    """The plan as read, written as a plain DXF in cm (y up) for dxf_import.py."""
    doc = ezdxf.new('R2018', setup=True); doc.header['$INSUNITS'] = 5
    msp = doc.modelspace()
    Y = lambda p: (p[0], -p[1])
    for q in r['walls']:
        h = msp.add_hatch(dxfattribs={'layer': 'A-WALL'}); h.paths.add_polyline_path([Y(p) for p in q], is_closed=True)
    for q in r['cols']:
        h = msp.add_hatch(dxfattribs={'layer': 'S-COLS'}); h.paths.add_polyline_path([Y(p) for p in q], is_closed=True)
    for i, (g, kind, tag) in enumerate(r['openings']):
        name = ('Window Opening %d' if kind == 'window' else 'Door Opening %d') % i
        blk = doc.blocks.new(name)
        x0, y0, x1, y1 = g
        pts = [Y((x0, y0)), Y((x1, y0)), Y((x1, y1)), Y((x0, y1))]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            blk.add_line(a, b)
        msp.add_blockref(name, (0, 0), dxfattribs={'layer': 'A-DETL'})
    for t, p in r['tags']:
        msp.add_text(t, height=12, dxfattribs={'layer': 'A-DOOR-IDEN'}).set_placement(Y(p), align=TextEntityAlignment.MIDDLE_CENTER)
    for t, p in r['rooms']:
        msp.add_text(t, height=18, dxfattribs={'layer': 'A-AREA-IDEN'}).set_placement(Y(p), align=TextEntityAlignment.MIDDLE_CENTER)
    for (a, b), v in r['dims']:
        horiz = abs(a[1] - b[1]) < .5
        dim = msp.add_linear_dim(base=Y(a), p1=Y(a), p2=Y(b), angle=0 if horiz else 90, dxfattribs={'layer': 'A-ANNO-DIMS'})
        dim.render()
    doc.saveas(out)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('pdf'); ap.add_argument('outdir')
    ap.add_argument('--page', type=int, default=1); ap.add_argument('--scale', help='1:50, if the title block does not say')
    ap.add_argument('--lat', type=float); ap.add_argument('--lon', type=float); ap.add_argument('--facing', type=float)
    ap.add_argument('--name', help="the apartment's name (default: the PDF's file name)")
    a = ap.parse_args()
    r = read_pdf(a.pdf, a.page, a.scale)
    os.makedirs(os.path.join(a.outdir, 'converted'), exist_ok=True)
    dxf = to_dxf(r, os.path.join(a.outdir, 'converted', os.path.splitext(os.path.basename(a.pdf))[0] + '.dxf'))
    A, size, src = dx.import_dxf(dxf, 'cm', None, {'lat': a.lat, 'lon': a.lon, 'facing': a.facing})
    A['import']['source'] = os.path.basename(a.pdf)
    A['import']['assumed'] = r['report'] + A['import']['assumed']
    A['about'] = 'Imported from ' + os.path.basename(a.pdf) + ' by pdf_import.py: a draft to check on check.html before it is locked.'
    A['name'] = a.name or os.path.splitext(os.path.basename(a.pdf))[0]
    p = dx.write(A, a.outdir)
    c = dx.check_page(A, size, src, a.outdir)
    print('wrote', p, 'and', c)
    print(json.dumps(A['import']['counts']))
    for x in A['import']['assumed']:
        print('assumed:', x)
    for x in A['import']['warnings']:
        print('could not read:', x)


if __name__ == '__main__':
    main()
