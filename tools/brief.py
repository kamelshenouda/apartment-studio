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
    ('entry', 'bench'): 'a bench to sit on and take shoes off by the door', ('entry', 'shoe'): 'a shoe cabinet and a mirror by the door',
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
    kids = int(b.get('kids') or (1 if hh == 'family' else 0)) if hh in ('family', 'extended') else 0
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
        young = [a for a in ages if a in ('baby', 'small', 'school')]
        rooms_for_kids = min(kids, max(0, len(beds) - (1 if work in ('one', 'two') else 0))) or (1 if beds else 0)
        for i in range(rooms_for_kids):
            need.append('nursery' if ages and all(a == 'baby' for a in ages) and i == 0 and kids == 1 else 'kids')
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
    shared = kids > max(1, sum(1 for k in roles.values() if k == 'kids'))
    # the sets, room by room
    for r in rooms:
        n, k = r['name'], roles.get(r['name'])
        if not k:
            continue
        s = None
        if k in ('living', 'reception', 'recdin', 'open'):
            s = 'facing' if guests in ('friends', 'stay') or 'host' in pri else 'corner' if kids or 'play' in pri else 'sofa'
            why.setdefault(n, {'facing': 'two sofas facing, for conversation', 'corner': 'a corner sofa: room for everyone, floor left free',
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
            s = 'bunk' if (shared or 'play' in pri) and not (ages and all(a == 'teen' for a in ages)) else 'beds'
            why[n] = 'bunk beds and a play corner: the floor stays free' if s == 'bunk' else why.get(n, 'the children\'s room')
        elif k == 'office':
            s = 'two' if work == 'two' else 'desk'
        elif k == 'bed':
            s = 'ward' if 'storage' in pri or guests == 'stay' else 'desk' if work == 'some' else 'ward'
        elif k == 'bath':
            s = 'bath' if kids or r['area'] >= 5 else 'shower'
        elif k == 'entry':
            s = 'bench' if kids else 'shoe'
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
    return {'roles': roles, 'sets': sets, 'why': why, 'garden': garden, 'summary': summary}


if __name__ == '__main__':
    import json, sys
    rooms = [{'name': 'Living', 'area': 30}, {'name': 'Master Bedroom', 'area': 17}, {'name': 'Bedroom 2', 'area': 8},
             {'name': 'Kitchen', 'area': 16}, {'name': 'Bathroom', 'area': 6.5}, {'name': 'Hall', 'area': 13}]
    print(json.dumps(plan(rooms, json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}), indent=1))
