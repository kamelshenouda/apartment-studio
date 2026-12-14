"""The studio page (site/studio.html): anyone drops a floor plan as DWG, DXF or PDF and gets the plan, the 3D and the home page,
built inside their own browser by these same tools (Python in the page, through Pyodide). Nothing is uploaded.

  python3 tools/build_studio.py      -> site/studio.html (also site/index.html: the template's own site opens on it) and site/studio/ (the tools, the ezdxf wheel, LibreDWG's
                                         dwg2dxf for the browser, a file list)
"""
import glob, json, os, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SITE = os.path.join(ROOT, 'site')
TOOLS = ['apartment.py', 'sunpath.py', 'openings.py', 'plan_lock.py', 'build_plans.py', 'plan_template.html', 'build_3d.py',
         'viewer.html', 'build_site.py', 'build_studio.py', 'index_template.html', 'dxf_import.py', 'pdf_import.py', 'catalogue.json', 'plan_trial.js', 'brief.py', 'styles.json']


def wanted():
    """The studio belongs to the template's own site (the made-up sample); an apartment's own site leaves it out,
    unless APT_STUDIO=1."""
    import sys
    sys.path.insert(0, HERE)
    import apartment
    return os.environ.get('APT_STUDIO') == '1' or apartment.NAME == 'Sample apartment'


def showcase():
    """The studio's front page shows what it makes: the example home (tools/example, built by build_example.py into
    site/example), its photographs as the 3D took them."""
    import html
    try:
        shots = json.load(open(os.path.join(HERE, 'example', 'renders', 'renders.json')))
        ex = json.load(open(os.path.join(HERE, 'example', 'apartment.json')))
    except (OSError, ValueError):
        return ''
    import build_site, brief as B
    rank = {'living': 0, 'reception': 0, 'master': 1, 'kitchen': 2, 'kids': 3, 'dining': 3}
    pick = sorted([q for q in shots if q['view'] != 'overview'], key=lambda q: (rank.get(q.get('kind'), 5) if q['view'] != 'garden' else 2.5))[:4]
    over = [q for q in shots if q['view'] == 'overview']
    pick = pick[:1] + pick[1:4] + over[:1] if len(pick) >= 4 else pick + over
    pick = pick[:5]
    b = ex.get('brief') or {}
    w = build_site.who(b) or 'a household'
    st = next((S for S in json.load(open(os.path.join(HERE, 'styles.json')))['styles'] if S['id'] == b.get('style')), None)
    cells = ''.join(f'<a href="example/3d.html#{html.escape(q["view"])}"><img src="example/{html.escape(q["file"])}" alt="{html.escape(q["name"])}, photographed in the 3D" loading="lazy" width="1500" height="1000"><span>{html.escape(q["name"])}</span></a>' for q in pick)
    return ('  <section class="show" id="show" aria-labelledby="showh">\n    <div class="copy"><div class="eyebrow">Made here, from the sample plan</div>'
            '<h2 id="showh">This is what you get</h2>'
            f'<p>The sample plan, furnished for {html.escape(w)}' + (f' in a {html.escape(build_site.sname(st))} style' if st else '') +
            ', then photographed room by room by the 3D. Nothing here was drawn by hand: every picture came out of this page, in under two minutes.</p>'
            '<div class="row"><a class="btn" href="example/index.html">See the finished home →</a><a class="btn ghost" href="example/3d.html">Walk through it</a></div></div>\n'
            f'    <div class="showgrid">{cells}</div>\n  </section>\n')


def main():
    out = os.path.join(SITE, 'studio')
    if not wanted():
        shutil.rmtree(out, ignore_errors=True)
        if os.path.exists(os.path.join(SITE, 'studio.html')):
            os.remove(os.path.join(SITE, 'studio.html'))
        print('studio: left out (this is an apartment\'s own site; APT_STUDIO=1 adds it)')
        return
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(os.path.join(out, 'tools'))
    for f in TOOLS:
        shutil.copy(os.path.join(HERE, f), os.path.join(out, 'tools', f))
    shutil.copy(os.path.join(HERE, 'studio_driver.py'), os.path.join(out, 'driver.py'))
    wheel = sorted(glob.glob(os.path.join(HERE, 'studio', 'ezdxf-*.whl')))[-1]
    shutil.copy(wheel, out)
    shutil.copytree(os.path.join(HERE, 'studio', 'libredwg'), os.path.join(out, 'libredwg'))   # GPL-3: see its README
    vendor = os.path.join(HERE, 'vendor')
    lib = sorted(os.path.relpath(os.path.join(r, f), vendor).replace(os.sep, '/')
                 for r, _, fs in os.walk(vendor) for f in fs if not f.startswith('.') and f != 'README.md')
    # the tools' version: a page left open re-reads them when it changes, and every fetch names it (no stale cache)
    import hashlib
    h = hashlib.sha1()
    for f in TOOLS + ['studio_driver.py']:
        h.update(open(os.path.join(HERE, f), 'rb').read())
    json.dump({'v': h.hexdigest()[:12], 'tools': TOOLS, 'wheel': os.path.basename(wheel), 'dwg': 'libredwg/dwg2dxf.js', 'lib': lib},
              open(os.path.join(out, 'files.json'), 'w'), indent=1)
    shutil.copy(os.path.join(HERE, 'studio', 'cities.json'), out)          # places to pick from (GeoNames, CC BY 4.0)
    sample = os.path.join(ROOT, 'drawings', 'sample-apartment.dxf')
    if os.path.exists(sample):
        shutil.copy(sample, os.path.join(out, 'sample.dxf'))              # Try it with a sample plan
    st = json.load(open(os.path.join(HERE, 'styles.json'), encoding='utf-8'))
    json.dump([{'id': S['id'], 'n': S['n'], 'blurb': S['blurb'], 'swatch': S['swatch']} for S in st['styles']],
              open(os.path.join(out, 'styles.json'), 'w'))
    import brief
    json.dump({k: v for k, v in brief.CHOICES.items()}, open(os.path.join(out, 'choices.json'), 'w'))
    page = open(os.path.join(HERE, 'studio_template.html'), encoding='utf-8').read().replace('{{SHOWCASE}}', showcase())
    page = page.replace('{{STORY_URL}}', json.dumps(os.environ.get('APT_STORY_URL', '').strip())[1:-1])
    # accounts (Supabase): the project's address and its publishable key, both public by design; empty leaves sign-in out
    page = page.replace('{{SUPABASE_URL}}', json.dumps(os.environ.get('APT_SUPABASE_URL', '').strip())[1:-1])
    page = page.replace('{{SUPABASE_KEY}}', json.dumps(os.environ.get('APT_SUPABASE_KEY', '').strip())[1:-1])
    open(os.path.join(SITE, 'studio.html'), 'w', encoding='utf-8').write(page)
    open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8').write(page)   # the template's own site opens on the studio; its example is the finished home
    print('wrote site/studio.html and site/studio/:', len(TOOLS), 'tools,', len(lib), 'library files')


if __name__ == '__main__':
    main()
