"""Furnishes many homes for many households and says what an architect would object to. Run it after changing how
rooms are furnished (`pf...` in viewer.html, the sets in brief.py):

    python3 tools/test_homes.py [--out DIR] [plan.json ...]

The homes are the sample's plan turned, mirrored, narrowed and widened, and any other `apartment.json` given (keep real
people's plans out of this repository). It prints each home and household with its warnings, writes a sheet of plans per
household to DIR (default /tmp/homes) and ends with an error when a home that should be clean is not. Needs Playwright.
"""
import argparse, asyncio, copy, json, os, re, shutil, subprocess, sys
from playwright.async_api import async_playwright

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import brief  # noqa: E402

HOUSEHOLDS = {
    'family': dict(household='family', kids=2, ages=['small'], work='some', cook='daily', guests='family', style='warm-minimal', priorities=['play', 'storage']),
    'couple': dict(household='couple', work='one', cook='quick', guests='rarely', style='japandi', priorities=['calm']),
    'hosts': dict(household='couple', work='two', cook='host', guests='friends', style='japandi', priorities=['host']),
    'baby': dict(household='family', kids=1, ages=['baby'], work='none', cook='daily', guests='stay', style='japandi', priorities=['easy']),
    'solo': dict(household='solo', work='one', cook='quick', guests='rarely', style='japandi', priorities=['light'])}
HOMES = {      # where a point goes, and which way a wall's outside then looks
    'as drawn': (lambda x, y: (x, y), lambda n: n),
    'mirrored': (lambda x, y: (1220 - x, y), lambda n: [-n[0], n[1]]),
    'upside down': (lambda x, y: (x * 1.08, 1700 - y * 1.05), lambda n: [n[0], -n[1]]),
    'turned': (lambda x, y: (y, x), lambda n: [n[1], n[0]]),
    'wide': (lambda x, y: (x * 1.22, y * .95), lambda n: n),
    'deep': (lambda x, y: (x * .9, y * 1.2), lambda n: n),
    'large': (lambda x, y: (x * 1.25, y * 1.25), lambda n: n),
    'small': (lambda x, y: (x * .88, y * .9), lambda n: n)}
CRAMPED = {'small', 'deep'}      # some of their rooms are too small for everything asked: warnings are facts there

JS = """(function(){ ALL.brief=Object.assign({},ALL.brief||{},JSON.parse(window.homePlan)); window.homeLayout=window.homeLayout||LAYOUT; if(PE.on)peOpen(false); setLayout(window.homeLayout);
  var made=pfAutoAll(); pfSettle(); var T=peT(), out=[], b=[1e9,1e9,-1e9,-1e9];
  T.lines.forEach(function(L){ var q=peLineRect(L); b=[Math.min(b[0],q[0]),Math.min(b[1],q[1]),Math.max(b[2],q[2]),Math.max(b[3],q[3])];
    out.push('<rect x="'+q[0]+'" y="'+q[1]+'" width="'+(q[2]-q[0])+'" height="'+(q[3]-q[1])+'" fill="#222"/>');
    L.ops.forEach(function(o){ var z=L.o==='h'?[o[0],q[1],o[1]-o[0],q[3]-q[1]]:[q[0],o[0],q[2]-q[0],o[1]-o[0]]; out.push('<rect x="'+z[0]+'" y="'+z[1]+'" width="'+z[2]+'" height="'+z[3]+'" fill="'+(o[2]==='win'?'#6bf':o[2]==='gl'?'#3c9':'#fff')+'"/>'); }); });
  fList().forEach(function(p){ if(!p.gone)out.push('<g transform="translate('+p.x+' '+p.y+') rotate('+(p.r||0)+')">'+fSym(fDim(p),p.t)+'</g>'); });
  return JSON.stringify({warnings:peWarnings(T).map(function(w){ return w.t; }),notes:made.notes||[],pieces:fList().length,
    svg:'<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+[b[0]-20,b[1]-60,b[2]-b[0]+40,b[3]-b[1]+100].join(' ')+'">'+out.join('')+'</svg>'}); })()"""
STYLE = ('<style>body{margin:8px;display:grid;grid-template-columns:repeat(4,1fr);gap:10px;font:14px sans-serif}svg{width:100%;max-height:480px}'
         '.pf,.pfr,.pfs{fill:#fff;stroke:#444;stroke-width:3}.pfl,.pfd{fill:none;stroke:#999;stroke-width:2}.pfr{fill:#eee}.pfh{fill:none;stroke:#aaa;stroke-width:2}.pfg{fill:#cdb;stroke:#8a7}</style>')


def moved(a, at, facing):
    """The apartment `a` with every point put through `at`."""
    a = copy.deepcopy(a)

    def box(b):
        p, q = at(b[0], b[1]), at(b[2], b[3])
        return [min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])]
    nums = [float(n) for n in re.findall(r'-?[\d.]+', a.get('garden') or '')]
    if nums:
        a['garden'] = 'M' + ' L'.join('%s %s' % at(*nums[i:i + 2]) for i in range(0, len(nums), 2)) + ' Z'
    for o in a['openings']:
        o['box'], o['normal'] = box(o['box']), facing(o['normal'])
    for e in a['plan']:
        b0 = e.get('box')
        if e.get('openings') and b0:
            across, b1 = b0[2] - b0[0] > b0[3] - b0[1], box(b0)
            along = 0 if b1[2] - b1[0] > b1[3] - b1[1] else 1
            cut = [box([o[0], b0[1], o[1], b0[3]] if across else [b0[0], o[0], b0[2], o[1]]) for o in e['openings']]
            e['openings'] = [[c[along], c[along + 2], *o[2:]] for c, o in zip(cut, e['openings'])]
        for k in ('box', 'rect'):
            if e.get(k):
                e[k] = box(e[k])
        for k in ('hinge', 'leaf', 'end', 'label', 'from', 'to'):
            if e.get(k):
                e[k] = list(at(*e[k]))
    return a


async def built(out, name, apartment):
    """The home's own 3D page, built in a folder of its own."""
    d = os.path.join(out, name.replace(' ', '-'))
    os.makedirs(d, exist_ok=True)
    if not os.path.islink(os.path.join(d, 'tools')):
        os.symlink(TOOLS, os.path.join(d, 'tools'))
    json.dump(apartment, open(os.path.join(d, 'apartment.json'), 'w'))
    open(os.path.join(d, 'furnish.json'), 'w').write('{}')
    for cmd in (['plan_lock.py', '--accept', 'test'], ['build_3d.py']):
        p = await asyncio.create_subprocess_exec(sys.executable, os.path.join('tools', cmd[0]), *cmd[1:], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        said, _ = await p.communicate()
        if p.returncode:
            raise SystemExit(f'{name}: {cmd[0]} failed\n{said.decode()[-1500:]}')
    return os.path.join(d, 'site')


async def furnished(browser, site, name):
    page = await browser.new_page(viewport={'width': 400, 'height': 300})

    async def local(route):
        f = site + re.sub(r'^https://home\.test|[?#].*$', '', route.request.url)
        if route.request.url.startswith('https://home.test/') and os.path.isfile(f):
            await route.fulfill(path=f)
        else:
            await route.fulfill(status=404, body='')
    await page.route('**/*', local)
    await page.goto('https://home.test/3d.html')
    await page.wait_for_function('window.APT_PLAN', timeout=90000)
    rooms = json.loads(await page.evaluate("APT_PLAN.ev('JSON.stringify(SCENE.rooms.map(function(r){ return {name:r.n,area:(r.r[2]-r.r[0])*(r.r[3]-r.r[1])/1e4,rect:r.r}; }))')"))
    got = {}
    for who, answers in HOUSEHOLDS.items():
        await page.evaluate('p => { window.homePlan = p; }', json.dumps(brief.plan(rooms, answers)))
        r = got[who] = json.loads(await page.evaluate('js => APT_PLAN.ev(js)', JS))
        print(f'{name}, {who}: {r["pieces"]} pieces, ' + ('; '.join(sorted(set(r['warnings']))) or 'nothing to object to'), flush=True)
    await page.close()
    return got


async def main(plans, out):
    shutil.rmtree(out, ignore_errors=True) if os.path.exists(os.path.join(out, '.homes')) else None      # only a folder this test made
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, '.homes'), 'w').close()
    sample = json.load(open(os.path.join(ROOT, 'apartment.json')))
    homes = {k: moved(sample, *v) for k, v in HOMES.items()}
    homes.update({os.path.splitext(os.path.basename(p))[0]: json.load(open(p)) for p in plans})
    turn, results = asyncio.Semaphore(4), {}
    async with async_playwright() as p:
        kw = {'executable_path': '/opt/pw-browsers/chromium'} if os.path.exists('/opt/pw-browsers/chromium') else {}
        browser = await p.chromium.launch(args=['--use-gl=swiftshader', '--enable-unsafe-swiftshader'], **kw)

        async def one(name):
            async with turn:
                results[name] = await furnished(browser, await built(out, name, homes[name]), name)
        await asyncio.gather(*(one(n) for n in homes))
        page = await browser.new_page(viewport={'width': 1800, 'height': 1200})
        for who in HOUSEHOLDS:
            await page.set_content(STYLE + ''.join(f'<div>{n}{results[n][who]["svg"]}</div>' for n in homes))
            await page.screenshot(path=os.path.join(out, who + '.png'), full_page=True)
        await browser.close()
    bad = [f'{n}, {who}' for n in HOMES if n not in CRAMPED for who in HOUSEHOLDS if results[n][who]['warnings']]
    print(f'sheets in {out}')
    if bad:
        raise SystemExit('Should be clean, and is not: ' + '; '.join(bad))


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('plans', nargs='*')
    a.add_argument('--out', default='/tmp/homes')
    a = a.parse_args()
    asyncio.run(main([os.path.abspath(p) for p in a.plans], os.path.abspath(a.out)))
