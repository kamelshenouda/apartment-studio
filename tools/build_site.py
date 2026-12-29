"""The site's home page (site/index.html): the apartment's name, its key numbers, the plan, and the way into the 3D.
With the studio's photographs (site/renders/renders.json) and the owner's brief, it opens on the best room, tells the design
in plain words (the style, who it is for, why each room is furnished as it is) and shows every room with its picture.

  python3 tools/build_site.py
"""
import datetime, html as htmlmod, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import apartment  # noqa: E402
import build_plans as bp  # noqa: E402
import sunpath  # noqa: E402
import build_studio  # noqa: E402
import brief as briefmod  # noqa: E402

STUDIO_CARD = ('    <a class="card wide" href="studio.html"><b>Make one from your own&nbsp;drawing&nbsp;→</b><span>Drop your floor plan as DWG, DXF or PDF and get its plan, '
               'a furnished 3D and a picture of every room, made in your browser. Your drawing never leaves your device.</span></a>\n')
NAMES16 = {'N': 'north', 'NNE': 'north-north-east', 'NE': 'north-east', 'ENE': 'east-north-east', 'E': 'east', 'ESE': 'east-south-east',
           'SE': 'south-east', 'SSE': 'south-south-east', 'S': 'south', 'SSW': 'south-south-west', 'SW': 'south-west',
           'WSW': 'west-south-west', 'W': 'west', 'WNW': 'west-north-west', 'NW': 'north-west', 'NNW': 'north-north-west'}
PASSAGE = ('corridor', 'passage', 'lobby', 'landing')


def exact(v):
    """A measurement as it is: no rounding, only trailing zeros trimmed (16.92, 98.31, 135)."""
    return f'{v:.4f}'.rstrip('0').rstrip('.')
esc = htmlmod.escape
NUM = {1: 'one', 2: 'two', 3: 'three', 4: 'four'}
GARDEN = {'both': 'a table for meals outside and a lounge corner', 'dine': 'a table for meals outside', 'lounge': 'a lounge corner in the shade'}
LEAD = ('living', 'reception', 'recdin', 'dining', 'kitchen', 'master')


def photos():
    """The studio's photographs, as renders/renders.json lists them: [{'file', 'name', 'view', 'kind', 'hour'}]."""
    p = os.path.join(ROOT, 'site', 'renders', 'renders.json')
    try:
        return [q for q in json.load(open(p)) if os.path.exists(os.path.join(ROOT, 'site', q['file']))]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def who(b):
    hh, kids = b.get('household'), int(b.get('kids') or 0)
    if hh == 'family':
        return f"a family with {NUM.get(kids, 'three or more') if kids else ''} {'child' if kids == 1 else 'children'}".replace('  ', ' ')
    return {'solo': 'one person', 'couple': 'a couple', 'sharing': 'friends sharing', 'extended': 'three generations under one roof'}.get(hh)


def style():
    try:
        S = json.load(open(os.path.join(HERE, 'styles.json')))
    except (OSError, ValueError):
        return None
    sid = apartment.BRIEF.get('style') or (S['default'] if apartment.BRIEF else None)
    return next((q for q in S['styles'] if q['id'] == sid), None)


def sname(st):
    n = st['n']
    return n if n.split()[0] in ('Japandi', 'Scandinavian', 'Mediterranean') else n[0].lower() + n[1:]


def hhmm(h):
    return f'{int(h):02d}:{round((h % 1) * 60):02d}'


def design(plan, st):
    """The design, in plain words: the style with its colours, who it is for and what they asked for."""
    b, C = apartment.BRIEF, briefmod.CHOICES
    if not b:
        return ''
    said = dict((k, dict(C[k])) for k in C)
    told = []
    for k in ('cook', 'work', 'guests'):
        if b.get(k) and b[k] in said[k] and not (k == 'work' and b[k] == 'none') and not (k == 'guests' and b[k] == 'rarely'):
            t = said[k][b[k]]
            told.append({'work': f'Working from home: {t.lower()}'}.get(k, t))
    told += [said['priorities'][p] for p in b.get('priorities') or [] if p in said['priorities']]
    sw = ''.join(f'<i style="background:{c}"></i>' for c in (st or {}).get('swatch', []))
    w = who(b)
    head = f'<div class="eyebrow">The design</div><h2>{esc(st["n"]) if st else "Your design"}</h2>'
    lay = b.get('layout') or {}
    layout = (f'<div class="eyebrow" style="margin-top:10px">The layout</div><p class="for">{esc(lay["name"])}</p>'
              + ''.join(f'<p>{esc(t)}</p>' for t in lay.get('what') or [])) if lay.get('name') else ''
    return ('<section class="design" aria-label="The design"><div>' + head +
            (f'<p>{esc(st["blurb"])}</p>' if st else '') + (f'<div class="sw" role="img" aria-label="The colour palette of the style">{sw}<span>The palette</span></div>' if sw else '') + layout + '</div><div>' +
            (f'<div class="eyebrow">Made for</div><p class="for">{esc(w[0].upper() + w[1:])}</p>' if w else '') +
            (('<div class="eyebrow" style="margin-top:6px">You said, so the studio did</div><dl class="because">' + ''.join(f'<div><dt>{esc(q["you"])}</dt><dd>{esc(q["did"])}.</dd></div>' for q in plan['because']) + '</dl>') if plan.get('because') else
             ''.join(f'<span class="chip">{esc(t)}</span>' for t in told) and '<div class="eyebrow" style="margin-top:6px">What you told the studio</div><div class="chips">' + ''.join(f'<span class="chip">{esc(t)}</span>' for t in told) + '</div>') +
            '</div></section>')


def spot(view):
    """The view in the 3D a photograph belongs to: the table in a living room has a photograph of its own, but no view."""
    return re.sub(r'^(room\d+)t$', r'\1', view)


def room_cards(shots, plan, sizes):
    cards = []
    shots = [q for q in shots if q['view'] != 'overview']
    lead = next((q for k in LEAD for q in shots if q.get('kind') == k), None)
    if lead and len(shots) > 3:               # the room at the top of the page has its size and its reason there
        shots = [q for q in shots if q is not lead]
    for q in shots:
        n, view = q['name'], spot(q['view'])
        if q['view'] == 'garden':
            why, dim = GARDEN.get(plan.get('garden') or '', ''), ''
        else:
            why = (plan.get('why') or {}).get(n, '')
            if q['view'] != view:      # the table: how many it seats, as the design story says
                why = next((re.sub(r'^A table for', 'Seats', b['did'].split(',')[0]) + ', in the living room' for b in plan.get('because') or [] if b['did'].startswith('A table for')), '')
            r = sizes.get(n)
            dim = f"{r['w'] / 100:.2f} × {r['d'] / 100:.2f} m · {exact(r['w'] * r['d'] / 1e4)} m²" if r else ''
        cards.append(f'<article class="room{" garden" if q["view"] == "garden" else ""}"><a href="3d.html#{esc(view)}" tabindex="-1" aria-hidden="true"><img src="{esc(q["file"])}" alt="{esc(n)}, in 3D" loading="lazy" width="1500" height="1000"></a>'
                     f'<div class="rt"><h3>{esc(n)}</h3>' + (f'<span class="dim">{dim}</span>' if dim else '') + '</div>' +
                     (f'<p>{esc(why[0].upper() + why[1:])}.</p>' if why else '') +
                     f'<a class="go" href="3d.html#{esc(view)}">Stand in it, in&nbsp;3D&nbsp;→<span class="vh"> ({esc(n)})</span></a></article>')
    if not cards:
        return ''
    return '<section aria-label="Room by room"><div class="eyebrow">Room by room</div><h2>The main rooms, furnished for how you live</h2><div class="rooms">' + ''.join(cards) + '</div></section>'


ROOT = apartment.ROOT


def placed():
    """The furniture placed in the 3D (furnish.json), for the plan as drawn."""
    fj = os.path.join(ROOT, 'furnish.json')
    return ((json.load(open(fj)).get('existing') or {}).get('pieces') or []) if os.path.exists(fj) else []


def facts():
    rooms = [e for e in apartment.PLAN if e['k'] == 'room' and e.get('rect')]
    area = sum((e['rect'][2] - e['rect'][0]) * (e['rect'][3] - e['rect'][1]) for e in rooms) / 1e4
    pts = apartment.garden_points()
    garden = abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))) / 2e4 if pts else 0
    lived = [e for e in rooms if not any(w in (e.get('name') or '').lower() for w in PASSAGE)]
    more = len(rooms) - len(lived)
    out = [('Floor area', f'{exact(area)} m²'),
           ('Rooms', str(len(rooms)) + (f'<small> with the {"corridor" if more == 1 else "corridors"}</small>' if more else ''))]     # counted as the studio counts them
    if garden:
        out.append(('Garden', f'{exact(garden)} m²'))
    out.append(('Windows & glass doors', str(len(apartment.OPENINGS))))
    out.append(('Top of the plan faces', f'{NAMES16[sunpath.compass(sunpath.FACING)]} · {exact(sunpath.FACING)}°'))
    return out


def page():
    tpl = open(os.path.join(HERE, 'index_template.html')).read()
    f = ''.join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in facts())
    plan_svg = bp.svg(bp.with_placed(bp.as_built(), 'existing'))
    m = re.search(r'<g class="glabels">.*?</g>', plan_svg)             # the garden's name over its furniture, not under it
    if m and '<g class="labels"' in plan_svg:
        plan_svg = plan_svg.replace(m.group(0), '', 1).replace('<g class="labels"', m.group(0) + '<g class="labels"', 1)
    shots, st = photos(), style()
    rooms = apartment.rooms()
    pieces = placed()
    plan = briefmod.truly(briefmod.plan(rooms, apartment.BRIEF), rooms, pieces) if apartment.BRIEF else {}
    if plan:
        plan['because'] = briefmod.because(rooms, apartment.BRIEF, plan, pieces) if pieces else []
    sizes = {r['name']: r for r in rooms}
    lay_name = ((apartment.BRIEF or {}).get('layout') or {}).get('name')
    intro = ('Every wall, door and window where the drawing puts it, to the centimetre. Walk through the rooms at true size, '
             'watch the sun cross them through the year, and place real-size furniture.')
    if apartment.BRIEF:
        w = who(apartment.BRIEF)
        intro = ((f'Designed for {w}' if w else 'Designed') + (f', in a {sname(st)} style' if st else '') +
                 ': every room furnished at its real size, from the architect\'s drawing to the centimetre. '
                 'Walk through it in 3D, at any hour of the year.')
    if apartment.STORY:
        intro = apartment.STORY
    if shots:
        kinds = {q.get('kind'): q for q in shots}
        lead = next((kinds[k] for k in LEAD if k in kinds), next((q for q in shots if q['view'] != 'overview'), shots[0]))
        over = next((q for q in shots if q['view'] == 'overview'), None)
        lr, lw = sizes.get(lead['name']), (plan.get('why') or {}).get(lead['name'], '')
        lsize = f" · {lr['w'] / 100:.2f} × {lr['d'] / 100:.2f} m · {exact(lr['w'] * lr['d'] / 1e4)} m²" if lr else ''
        lwhy = f' · {esc(lw[0].upper() + lw[1:])}.' if lw else '.'
        hero = (f'<figure class="lead"><a href="3d.html#{esc(spot(lead["view"]))}"><img src="{esc(lead["file"])}" alt="{esc(lead["name"])}, in 3D" width="1500" height="1000">'
                f'<span class="leadgo" aria-hidden="true">Stand in this room, in&nbsp;3D&nbsp;→</span></a>'
                f'<figcaption><b>{esc(lead["name"])}</b>{lsize}{lwhy} Made from the plan, in 3D, at {hhmm(lead.get("hour", 12))}.</figcaption></figure>')
        plansec = ('<section class="plansec" aria-label="The plan"><div><div class="eyebrow">The plan</div><h2>The plan, furnished</h2>'
                   '<p class="hint" style="margin-bottom:10px">' + (f'The layout chosen: {esc(lay_name)}. Everything else is as the architect drew it, with the studio\'s furniture.' if lay_name else 'Walls, doors and windows as the architect drew them, with the studio\'s furniture.') + '</p>'
                   '<a class="planprev planlink" href="plan.html" aria-label="Open the plan">' + plan_svg + '</a>'
                   '<a class="go" href="plan.html">Open the plan to zoom, with every size and the&nbsp;sun&nbsp;→</a></div>' +
                   (f'<figure class="over"><img src="{esc(over["file"])}" alt="The whole home from above" loading="lazy" width="1500" height="1000">'
                    '<figcaption>From above, with every piece of furniture</figcaption></figure>' if over else '') + '</section>')
        planprev = ''
    else:
        hero, plansec, planprev = '', '', '<div class="planprev" aria-label="The plan">' + plan_svg + '</div>'
    ctas = ('<nav class="links ctas" aria-label="Open"><a class="btn primary" href="3d.html">Walk through it in 3D</a>'
            '<a class="btn" href="plan.html">The plan</a></nav>')
    tpl = (tpl.replace('{{LEAD}}', hero).replace('{{INTRO}}', esc(intro)).replace('{{CTAS}}', ctas)
              .replace('{{INTRONOTE}}', '<p class="note" style="font-size:13px;color:var(--muted)">Written by Claude from the studio\'s notes on your home.</p>' if apartment.STORY else '').replace('{{PLANPREV}}', planprev)
              .replace('{{DESIGN}}', design(plan, st)).replace('{{ROOMS}}', room_cards(shots, plan, sizes) if shots else '')
              .replace('{{PLANSEC}}', plansec).replace('{{HEROCLASS}}', ' solo' if not planprev else ''))
    day = lambda d: f'{d.day} {d:%b %Y}'
    lock = os.path.join(ROOT, 'plan-lock.json')                      # where tools/plan_lock.py keeps it
    locked = (f"Plan measurements approved {day(datetime.date.fromisoformat(json.load(open(lock))['locked']))}"
              if os.path.exists(lock) else '')
    return (tpl.replace('{{NAME}}', htmlmod.escape(apartment.NAME))
               .replace('{{BUILT}}', day(datetime.date.today())).replace('{{LOCKED}}', locked)
               .replace('{{STUDIO}}', STUDIO_CARD if build_studio.wanted() else '')
               .replace('{{FACTS}}', f))


if __name__ == '__main__':
    out = os.path.join(ROOT, 'site', 'index.html')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    h = page()
    open(out, 'w').write(h)
    print('wrote', os.path.relpath(out, ROOT), len(h))
