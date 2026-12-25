"""The brief: what the owner told the studio, by choices, and what it decides for each room.

apartment.json may carry
  "brief": {"household": "family", "kids": 2, "ages": ["small", "school"], "work": "one", "cook": "daily",
            "guests": "stay", "style": "japandi", "priorities": ["storage", "play"], "roles": {"Bedroom 2": "kids"}}

Every field is optional. plan(rooms, brief) gives, for each room by its name, the kind of room it is used as
(the 3D's furnishing kinds: master, kids, nursery, office, bed, living, dining, kitchen, bath...), the set of furniture it
gets (one of the 3D's sets for that kind), and a short plain sentence saying why, for the home page. The same answers
always give the same plan, so nothing here needs a model to run.
"""
import re

CHOICES = {      # the questions' answers, as the studio offers them (the key is stored, the text is shown)
    'household': [('solo', 'Just me'), ('couple', 'A couple'), ('family', 'A family with children'),
                  ('sharing', 'Friends sharing'), ('extended', 'Three generations')],
    'kids': [(1, 'One'), (2, 'Two'), (3, 'Three or more')],
    'ages': [('baby', 'Baby or toddler'), ('small', '3 to 7'), ('school', '8 to 12'), ('teen', 'Teenager')],
    'work': [('none', 'Nobody'), ('some', 'Some days'), ('one', 'One of us, most days'), ('two', 'Two of us')],
    'cook': [('quick', 'Quick meals'), ('daily', 'We cook every day'), ('host', 'We love cooking for others')],
    'guests': [('rarely', 'Rarely'), ('family', 'Family visits often'), ('friends', 'We often have friends over'),
               ('stay', 'Guests often stay the night')],
    'priorities': [('storage', 'Plenty of storage'), ('calm', 'A calm bedroom'), ('work', 'Room to work'),
                   ('play', 'Room for the children to play'), ('host', 'Easy to host'), ('light', 'Light and openness'),
                   ('easy', 'Easy to keep tidy')],
}
BEDROOMISH = ('master', 'bed', 'kids', 'nursery', 'office')
SAY = {   # the plain sentence for a room's set, when nothing more particular was said
    ('kitchen', 'L'): 'an L-shaped kitchen, with worktop enough to cook every day', ('kitchen', 'run'): 'one straight run: quick to cook in, easy to keep tidy',
    ('kitchen', 'table'): 'a kitchen with a table, to cook and talk together', ('dining', 'rect'): 'a long table, with room for everyone',
    ('dining', 'round'): 'a round table: easy to sit at, easy to pass around', ('bath', 'bath'): 'a full bath', ('bath', 'shower'): 'a walk-in shower',
    ('entry', 'bench'): 'a bench to sit on and take shoes off by the door', ('entry', 'cupb'): 'a coat cupboard, and a bench to sit on', ('entry', 'shoe'): 'a shoe cabinet and a mirror by the door',
    ('dressing', 'built'): 'built-in storage, wall to wall', ('dressing', 'open'): 'open rails and shelves', ('office', 'two'): 'two desks, side by side',
    ('office', 'desk'): 'a desk by the window', ('bed', 'ward'): 'a bed and a full wardrobe', ('bed', 'desk'): 'a bed and a desk',
    ('corridor', 'console'): 'a console for keys and post', ('corridor', 'art'): 'art along the wall', ('laundry', 'stack'): 'washer and dryer stacked',
    ('laundry', 'side'): 'washer and dryer side by side, with a worktop'}


def kind(name):
    """The 3D's kind for a room name (as pfType in viewer.html)."""
    n = name.lower()
    if re.search(r'(corridor|passage|landing|hallway|gallery)', n):
        return None if 'stair' in n else 'corridor'
    uses = [bool(re.search(r'kitchen', n)), bool(re.search(r'dining', n)), bool(re.search(r'(living|lounge|family room|sitting)', n))]
    if sum(uses) >= 2:      # one room, several uses: kitchen, dining and living
        return 'open'
    for pat, k in [(r'kitchen', 'kitchen'), (r'dining', 'dining'), (r'(reception|salon|sitting)', 'reception'),
                   (r'(living|lounge|family room|\btv\b|den)', 'living'), (r'(office|study|work)', 'office'),
                   (r'(nursery|baby)', 'nursery'), (r'(kid|child|boy|girl)', 'kids'), (r'(nanny|maid|staff|helper)', 'nanny'),
                   (r'master', 'master'), (r'(bed|guest room)', 'bed'), (r'(dressing|walk-in|closet|wardrobe)', 'dressing'),
                   (r'(bath|shower|ensuite)', 'bath'), (r'(\bwc\b|toilet|powder)', 'wc'), (r'(laundry|utility)', 'laundry'),
                   (r'(lobby|entrance|entry|foyer|\bhall\b)', 'entry'), (r'(store|storage|pantry)', 'store'),
                   (r'(terrace|garden|balcony|patio)', 'outdoor')]:
        if re.search(pat, n):
            if k == 'dining' and re.search(r'(reception|salon)', n):
                return 'recdin'
            return k
    return None


def plan(rooms, brief):
    """rooms: [{'name', 'area' (m²), 'w', 'd' (cm)}]. -> {'roles': {name: kind}, 'sets': {name: set}, 'why': {name: text},
    'garden': set or None, 'summary': [lines]}"""
    b = dict(brief or {})
    hh, work, guests, cook = b.get('household'), b.get('work', 'none'), b.get('guests', 'rarely'), b.get('cook', 'daily')
    pri = set(b.get('priorities') or [])
    kids = int(b.get('kids') or (2 if hh == 'family' else 0)) if hh in ('family', 'extended') else 0
    ages = list(b.get('ages') or [])
    told = dict(b.get('roles') or {})
    roles, sets, why = {}, {}, {}
    for r in rooms:
        k = kind(r['name'])
        if k:
            roles[r['name']] = k
    # the bedrooms, largest first: the main bedroom, then the children, a place to work, a guest room
    beds = sorted([r for r in rooms if roles.get(r['name']) in BEDROOMISH and r['name'] not in told],
                  key=lambda r: -r['area'])
    for n, k in told.items():
        roles[n] = k
    taken = {n for n, k in told.items() if k in BEDROOMISH}
    if not any(k == 'master' for k in roles.values() if k) and beds:
        m = beds.pop(0); roles[m['name']] = 'master'; why[m['name']] = 'the largest bedroom, for the two of you' if hh in ('couple', 'family', 'extended') else 'the largest bedroom'
    elif beds and roles.get(beds[0]['name']) == 'master':
        beds.pop(0)
    beds = [r for r in beds if r['name'] not in taken]
    need = []
    if kids:
        rooms_for_kids = min(kids, max(0, len(beds) - (1 if work in ('one', 'two') else 0))) or (1 if beds else 0)
        for i in range(rooms_for_kids):
            alone = rooms_for_kids >= kids                    # a room each: a baby's is a nursery; sharing, the cot goes in with the others
            need.append('nursery' if alone and 'baby' in ages and (i == 0 or ages == ['baby']) else 'kids')
    if work in ('one', 'two'):
        need.append('office')
    if guests == 'stay' or hh in ('sharing', 'extended'):
        need.append('bed')
    for r in list(beds):              # a room whose name already says what it is keeps that use, when the household needs it
        k0 = kind(r['name'])
        if k0 in need and k0 != 'bed':
            need.remove(k0); beds.remove(r); roles[r['name']] = k0
            why[r['name']] = {'kids': 'the children\'s room', 'nursery': 'the nursery', 'office': 'a room to work in'}.get(k0, why.get(r['name'], ''))
    for r in beds:
        k = need.pop(0) if need else ('office' if work == 'some' else 'bed')
        roles[r['name']] = k
        why[r['name']] = {'kids': 'the children\'s room', 'nursery': 'the nursery', 'office': 'a room to work in',
                          'bed': 'for guests' if guests == 'stay' else 'a second bedroom'}[k]
    shared = kids > max(1, sum(1 for k in roles.values() if k in ('kids', 'nursery')))
    cots = kids and 'baby' in ages and not any(k == 'nursery' for k in roles.values())
    older = any(a in ('school', 'teen') for a in ages) if ages else None     # None: nobody said
    # the sets, room by room
    for r in rooms:
        n, k = r['name'], roles.get(r['name'])
        if not k:
            continue
        s = None
        if k in ('living', 'reception', 'recdin', 'open'):
            s = 'facing' if guests in ('friends', 'stay') or 'host' in pri else 'corner' if kids or 'play' in pri else 'sofa'
            why.setdefault(n, {'facing': 'two sofas facing, for conversation', 'corner': 'a corner sofa that seats everyone and leaves the floor free',
                               'sofa': 'a sofa and armchairs'}[s])
        elif k == 'dining':
            s = 'rect' if guests in ('family', 'friends', 'stay') or 'host' in pri or kids >= 2 else 'round'
        elif k == 'kitchen':
            s = 'L' if cook in ('daily', 'host') else 'run'
            if cook == 'host' and r['area'] >= 12:
                s = 'table'
        elif k == 'master':
            s = 'desk' if work in ('some', 'one') and 'office' not in roles.values() else 'read' if 'calm' in pri else 'dresser'
            why[n] = {'desk': 'the main bedroom, with a desk to work at', 'read': 'the main bedroom, with a quiet reading corner',
                      'dresser': 'the main bedroom, with a dresser'}[s]
        elif k == 'kids':
            # an upper bunk is for children of six and over: only when every child sharing is known to be old enough
            s = ('cots' if ages == ['baby'] else 'cotbed') if cots else 'bunk' if (shared or 'play' in pri) and ages and all(a in ('school', 'teen') for a in ages) and 'school' in ages else 'trundle' if shared and r['area'] < 12.5 else 'beds'
            why[n] = 'two cots, a changing table and a chair to feed in' if s == 'cots' else 'a cot and a bed, side by side' if s == 'cotbed' else 'bunk beds and a play corner: the floor stays free' if s == 'bunk' else 'a low bed with a second one that slides out from under it' if s == 'trundle' else why.get(n, 'the children\'s room')
        elif k == 'office':
            s = 'two' if work == 'two' else 'desk'
        elif k == 'bed':
            s = 'ward' if 'storage' in pri or guests == 'stay' else 'desk' if work == 'some' else 'ward'
        elif k == 'bath':
            s = 'bath' if kids or r['area'] >= 5 else 'shower'
        elif k == 'entry':
            s = 'cupb' if 'storage' in pri else 'bench' if kids else 'shoe'
        elif k == 'dressing':
            s = 'built' if 'storage' in pri or r['area'] < 6 else 'open'
        elif k == 'corridor':
            s = 'console' if 'storage' in pri else 'art'
        elif k == 'laundry':
            s = 'stack' if r['area'] < 4 else 'side'
        if s:
            sets[n] = s
            why.setdefault(n, SAY.get((k, s), ''))
            if not why[n]:
                del why[n]
    garden = 'both' if guests in ('friends', 'stay') or 'host' in pri else 'dine' if kids or hh == 'family' else 'lounge'
    summary = []
    for n, k in roles.items():
        if n in why and k in BEDROOMISH + ('living', 'reception', 'recdin', 'open'):
            summary.append(f'{n}: {why[n]}')
    return {'roles': roles, 'sets': sets, 'why': why, 'garden': garden, 'summary': summary, 'older': older, 'sleep': guests == 'stay', 'guess': hh == 'family' and not b.get('kids')}


NUM = ('no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve')


def some(n, one, many=None):
    return f"{NUM[n] if n < len(NUM) else n} {one if n == 1 else many or one + 's'}"


def inside(rooms, pieces):
    """{room name: {piece type: how many}}; pieces outside every room are under None (the garden). rooms carry 'rect' (cm)."""
    out = {}
    for p in pieces or []:
        rm = next((r['name'] for r in rooms if r.get('rect') and r['rect'][0] <= p['x'] <= r['rect'][2] and r['rect'][1] <= p['y'] <= r['rect'][3]), None)
        c = out.setdefault(rm, {})
        c[p['t']] = c.get(p['t'], 0) + 1
    return out


def seats_at(c):
    """Seats at the dining table: its chairs, less any that stand at a desk in the same room."""
    tables = [k for k in c if k.startswith('dt')]
    if not tables:
        return 0
    chairs, desks = c.get('dchair', 0), sum(v for k, v in c.items() if k.startswith('desk') or k == 'kdesk')
    room = sum(int(m.group()) * c[k] for k in tables if (m := re.search(r'\d+', k)))
    return min(chairs, room) if room else max(chairs - desks, 0)


def n_of(c, *starts):
    return sum(v for k, v in c.items() if k.startswith(starts))


def with_baby(c):
    """What stands beside a cot, in words."""
    has = [t for k, t in (('changing', 'a changing table'), ('nursing', 'a chair to feed in')) if c.get(k)]
    return ', with ' + ' and '.join(has) if has else ''


def desk_for(c, plan):
    old = plan.get('older')
    return ('' if not c.get('kdesk') else ', and a desk' if old is None else ', and a desk for homework' if old else ', and a small desk to draw at') + (' (for two children: the studio assumed two)' if plan.get('guess') else '')


def truly(plan, rooms, pieces):
    """The plan's sentences, corrected to the furniture that is really in each room: the set asked for doesn't always fit,
    and the owner may have changed it since."""
    if not pieces:
        return plan
    at, why = inside(rooms, pieces), dict(plan['why'])
    for r in rooms:
        n, c = r['name'], at.get(r['name'], {})
        k = plan['roles'].get(n)
        if not c or not k:
            continue
        sofas, corner, arms = n_of(c, 'sofa') - c.get('sofabed', 0), n_of(c, 'corner', 'chaise'), c.get('arm', 0)
        desk = n_of(c, 'desk')
        if k in ('living', 'reception', 'recdin', 'open'):
            opens = c.get('sofabed', 0)
            sofas += opens
            why[n] = ('a corner sofa that seats everyone and leaves the floor free' if corner else 'two sofas facing, for conversation' if sofas >= 2 else
                      f"a {'long ' if c.get('sofa4') else ''}sofa{' that opens into a bed' if opens else ''} and {'an armchair' if arms == 1 else some(arms, 'armchair')} round a low table, for conversation" if sofas and arms else
                      f"a sofa{' that opens into a bed' if opens else ''} and a low table" if sofas else '')
        elif k == 'master':
            why[n] = 'the main bedroom' + (', with a desk to work at' if desk else ', with a quiet reading corner' if arms else ', with a dresser' if c.get('dresser') else '')
        elif k == 'kids' or k == 'nursery' and c.get('cot'):
            beds, cot = n_of(c, 'bedS', 'bedKid'), c.get('cot', 0)
            why[n] = (f"{some(cot, 'cot')}{' and a bed' if beds == 1 else ' and ' + some(beds, 'bed') if beds else ''}" + with_baby(c) if cot else 'a bunk bed, so the floor stays free to play' if c.get('bunk') else 'a low bed with a second one that slides out from under it, so the floor is free to play' if c.get('bedT') else f"{some(beds, 'bed')} for the children" if beds else "the children's room") + desk_for(c, plan)
        elif k == 'dining':
            seats, rnd = seats_at(c), n_of(c, 'dtR')
            if seats:
                why[n] = f"a {'round ' if rnd else ''}table for {NUM[seats] if seats < len(NUM) else seats}"
        elif k == 'bath':
            why[n] = ('a bath' + (' and a walk-in shower' if c.get('sh120') else ' and a shower' if n_of(c, 'sh') else '') + (', with drawers under the basin' if n_of(c, 'van') else '')) if n_of(c, 'bath') else 'a walk-in shower' if c.get('sh120') else 'a shower' if n_of(c, 'sh') else ''
        elif k == 'entry':
            why[n] = 'a coat cupboard, and a bench to sit on' if n_of(c, 'ward') and c.get('ebench') else 'a coat cupboard' if n_of(c, 'ward') else 'a bench to sit on and take shoes off by the door' if c.get('ebench') else 'a shoe cabinet by the door' if c.get('shoe') else ''
        elif k == 'office':
            why[n] = 'two desks, side by side' if desk >= 2 else 'a desk of its own' if desk else ''
        if not why.get(n):
            why.pop(n, None)
    summary = [f'{n}: {why[n]}' for n, k in plan['roles'].items() if n in why and k in BEDROOMISH + ('living', 'reception', 'recdin', 'open')]
    return dict(plan, why=why, summary=summary)


def because(rooms, brief, plan, pieces):
    """What the owner said, beside what was done about it, with the room to see it in: [{'you', 'did', 'room'}], the most
    telling first. Only from the furniture really placed; an answer nothing came of is left out."""
    b, at, out = dict(brief or {}), inside(rooms, pieces), []
    pri, tot = set(b.get('priorities') or []), {}
    for c in at.values():
        for t, v in c.items():
            tot[t] = tot.get(t, 0) + v
    where = lambda *ks: next((r['name'] for r in sorted(rooms, key=lambda r: -r.get('area', 0)) if plan['roles'].get(r['name']) in ks and at.get(r['name'])), None)
    having = lambda *ts: next((n for n, c in at.items() if n and n_of(c, *ts)), None)
    kids = int(b.get('kids') or 0) if b.get('household') in ('family', 'extended') else 0
    k = where('kids', 'nursery')
    if kids and k:
        c, ages = at[k], [dict(CHOICES['ages']).get(a, '').lower() for a in b.get('ages') or []]
        did = ('A bunk bed, so the floor stays free to play' if c.get('bunk') else 'A low bed with a second one that slides out from under it, so the floor is free to play' if c.get('bedT') else 'A cot, with a chair beside it' if c.get('cot') and c.get('nursing') else 'A cot' if c.get('cot') else
               f"{some(n_of(c, 'bedS', 'bedKid'), 'bed').capitalize()} of their own" if n_of(c, 'bedS', 'bedKid') else '')
        if c.get('cot', 0) > 1 or c.get('cot') and n_of(c, 'bedS', 'bedKid'):
            did = (some(c['cot'], 'cot') + (' and a bed' if n_of(c, 'bedS', 'bedKid') else '') + with_baby(c)).capitalize()
        if did:
            out.append({'you': {1: 'You have a child', 2: 'You have two children'}.get(kids, 'You have three children or more'), 'did': did + desk_for(c, plan), 'room': k})
    if b.get('work') in ('some', 'one', 'two'):
        r = where('office') or having('desk')
        if r:
            d = n_of(at[r], 'desk')
            out.append({'you': {'some': 'Someone works from home some days', 'one': 'One of you works from home', 'two': 'Two of you work from home'}[b['work']],
                        'did': f"{'Two desks' if d >= 2 else 'A desk'} in {'the ' + r.lower() if r.split()[0].lower() in ('master', 'living', 'office', 'study', 'main') else r}" if d else '', 'room': r})
    seats, outside = sum(seats_at(c) for n, c in at.items() if n), tot.get('ochairO', 0)
    if (b.get('guests') in ('family', 'friends', 'stay') or 'host' in pri) and seats:
        r = having('dt')
        table = f"A table for {NUM[seats] if seats < len(NUM) else seats}" + (f", and another for {NUM[outside] if outside < len(NUM) else outside} in the garden" if outside else '')
        if b.get('guests') == 'stay':        # what they need first is somewhere to sleep
            bed = next((n for n, c in at.items() if n and plan['roles'].get(n) == 'bed' and n_of(c, 'bed')), None)
            sofa = having('sofabed')
            own = lambda n: 'the living room' if n.lower() == 'living' else ('the ' + n.lower() if n.split()[0].lower() in ('living', 'reception', 'office', 'study', 'guest') else n)
            table, r = (f'A bed of their own in {own(bed)}', bed) if bed else (f'A sofa that opens into a bed, in {own(sofa)}', sofa) if sofa else (table + '. No room is left for a guest bed', r)
        out.append({'you': {'family': 'Family visits often', 'friends': 'You often have friends over', 'stay': 'Guests often stay the night'}.get(b.get('guests'), 'You want it easy to host'),
                    'did': table, 'room': r})
    kit = where('kitchen', 'open')
    if b.get('cook') in ('daily', 'host') and kit:
        run = sum(v * int(re.sub(r'\D', '', t) or 0) for t, v in at[kit].items() if re.match(r'(base|drawer|sink|dw|hob)\d', t))
        if run >= 180:
            out.append({'you': 'You cook every day' if b['cook'] == 'daily' else 'You love cooking for others', 'did': f"{run / 100:g} m of kitchen units, with the sink and the hob along one worktop", 'room': kit})
    if 'storage' in pri:
        halls = [n for n in at if n and plan['roles'].get(n) in ('entry', 'corridor')]
        cup = sum(n_of(at[n], 'ward') for n in halls)
        w = n_of(tot, 'ward', 'bw') - cup
        bare = [r['name'] for r in rooms if plan['roles'].get(r['name']) in ('master', 'bed', 'kids') and at.get(r['name']) and not n_of(at[r['name']], 'ward', 'bw')]
        if w:
            parts = [some(w, 'wardrobe')] + (['a coat cupboard by the door'] if cup else []) + (['a sideboard'] if tot.get('sideboard') else [])
            out.append({'you': 'You asked for plenty of storage', 'did': ((', '.join(parts[:-1]) + ' and ' + parts[-1]) if len(parts) > 1 else parts[0]).capitalize()
                        + (f". {bare[0]} has no free wall for one" if len(bare) == 1 else ''), 'room': having('ward', 'bw')})
    if 'calm' in pri and where('master'):
        m = where('master')
        out.append({'you': 'You asked for a calm bedroom', 'did': 'The largest bedroom is yours' + (', with a chair to read in' if at[m].get('arm') else ''), 'room': m})
    return [o for o in out if o['did']]


if __name__ == '__main__':
    import json, sys
    rooms = [{'name': 'Living', 'area': 30}, {'name': 'Master Bedroom', 'area': 17}, {'name': 'Bedroom 2', 'area': 8},
             {'name': 'Kitchen', 'area': 16}, {'name': 'Bathroom', 'area': 6.5}, {'name': 'Hall', 'area': 13}]
    print(json.dumps(plan(rooms, json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}), indent=1))
