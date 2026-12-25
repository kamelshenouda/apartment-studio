"""The studio page (site/studio.html): anyone drops a floor plan as DWG, DXF or PDF and gets the plan, the 3D and the home page,
built inside their own browser by these same tools (Python in the page, through Pyodide). Nothing is uploaded.

  python3 tools/build_studio.py      -> site/studio.html (also site/index.html: the template's own site opens on it) and site/studio/ (the tools, the ezdxf wheel, LibreDWG's
                                         dwg2dxf for the browser, a file list)
"""
import glob, json, os, re, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SITE = os.path.join(ROOT, 'site')
TOOLS = ['apartment.py', 'sunpath.py', 'openings.py', 'plan_lock.py', 'build_plans.py', 'plan_template.html', 'build_3d.py',
         'viewer.html', 'build_site.py', 'build_studio.py', 'index_template.html', 'dxf_import.py', 'pdf_import.py', 'catalogue.json', 'plan_trial.js', 'brief.py', 'styles.json', 'horizon.webp']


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
    pick = sorted([q for q in shots if q['view'] != 'overview'], key=lambda q: (rank.get(q.get('kind'), 5) if q['view'] != 'garden' else 2.5))[:5]
    over = [q for q in shots if q['view'] == 'overview']
    hero = pick[0]['file'] if pick else ''
    pick = over[:1] + pick[1:5] if len(pick) >= 4 else pick + over     # not the living room: it is the picture at the top of the page
    b = ex.get('brief') or {}
    w = build_site.who(b) or 'a household'
    st = next((S for S in json.load(open(os.path.join(HERE, 'styles.json')))['styles'] if S['id'] == b.get('style')), None)
    cells = ''.join(f'<a href="example/3d.html#{html.escape(build_site.spot(q["view"]))}"><img src="example/{html.escape(q["file"])}" alt="{html.escape(q["name"])}, photographed in the 3D" loading="lazy" width="1500" height="1000"><span>{html.escape(q["name"])}</span></a>' for q in pick)
    return (f'  <section class="show" id="show" aria-labelledby="showh" data-hero="example/{html.escape(hero)}">\n    <div class="copy"><div class="eyebrow">Made here, from the sample plan</div>'
            '<h2 id="showh">This is what you get</h2>'
            f'<p>The sample plan, furnished for {html.escape(w)}' + (f' in a {html.escape(build_site.sname(st))} style' if st else '') +
            ', then photographed room by room by the 3D. Nothing here was drawn by hand: every picture came out of this page.</p>'
            '<div class="row"><a class="btn" href="example/index.html">See the finished home →</a><a class="btn ghost" href="example/3d.html">Walk through it</a></div></div>\n'
            f'    <div class="showgrid">{cells}</div>\n  </section>\n' + looks(b.get('style')))


def looks(now):
    """The same living room in each of the studio's styles (the pictures of the style question, tools/studio/styles)."""
    import html
    S = json.load(open(os.path.join(HERE, 'styles.json')))['styles']
    S.sort(key=lambda q: (q['id'] == now, q['id'] != 'modern-classic'))     # opens on the one furthest from the picture at the top of the page, which is the example's own style
    tabs = ''.join(f'<button type="button" data-s="{q["id"]}" data-b="{html.escape(q["blurb"])}" aria-pressed="{"true" if i == 0 else "false"}"><span class="sw" aria-hidden="true">'
                   + ''.join(f'<i style="background:{c}"></i>' for c in q['swatch'][:3]) + f'</span>{html.escape(q["n"])}</button>' for i, q in enumerate(S))
    return ('  <section class="looks rise" aria-labelledby="looksh"><div class="lookstop"><h2 id="looksh">The same room, six ways</h2>'
            f'<p id="lookb">{html.escape(S[0]["blurb"])}</p></div>\n    <div class="lookpic"><img id="lookimg" src="studio/styles/{S[0]["id"]}.jpg" alt="The sample living room, {html.escape(S[0]["n"])}" width="1200" height="800" loading="lazy"></div>\n'
            f'    <div class="lookt" role="group" aria-label="Style">{tabs}</div>\n'
            '    <div class="lookend"><b>Your home next.</b><button type="button" class="btn primary" data-go="file">Choose your floor plan</button><button type="button" class="btn ghost" data-go="samplebtn">Try the sample plan</button></div>\n  </section>\n')


LEGAL = {
    'privacy': ('Privacy policy', '16 Dec 2026', [
        ('In short', '<p>Apartment Studio turns a floor plan into a furnished 3D home, inside your browser. <strong>Your drawing file never leaves your device.</strong> '
         'If you sign in, we keep the designs you make so you can open them again anywhere. No advertising, no analytics, and we never sell your data.</p>', 'lead'),
        ('Who we are', '<p>Apartment Studio is a small, free, open-source project. “We” on these pages means the people who run it. '
         'Its code is public on <a href="https://github.com/kamelshenouda/apartment-studio">GitHub</a>.</p>'),
        ('Your drawing', '<p>The DWG, DXF or PDF you drop is read inside your own browser. The file is not uploaded to us or to anyone else. '
         'If you sign in, the plan read from it (walls, doors, windows and rooms, not the file) is saved in your account: see below.</p>'),
        ('What we keep if you sign in', '<ul><li>Your email address and, if you use Google, the name and picture Google shares with us, so we know the account is yours.</li>'
         '<li>Each design you save: the plan read from your drawing with its room names, the city you chose (used for the sun), your answers about your household '
         '(who lives there, how many children and their ages, working from home, cooking, guests, what matters most), the style and layout you picked, your changes and furniture, '
         'and the story if you asked for one.</li></ul>'
         '<p>These are stored with Supabase, our database provider, in the European Union. Other users cannot see them. We look at a design only if you ask us to, for example to help with a problem.</p>'),
        ('Without signing in', '<p>Your work is saved in this browser only. A share link carries the whole design inside the link itself (the plan, room names, your city and your answers), '
         'so nothing is stored on a server, but anyone who has the link can open it. Share it only with people you would show your plan to.</p>'),
        ('The optional design story', '<p>If you press “Tell it as a short story”, the summary lines shown just above the button are sent to our small story server (run on Vercel), '
         'which passes them to Anthropic’s Claude to write about 100 words. Those lines include your room names as you typed them, your answers about your household, '
         'the style and layout you chose, and your city. They do not include your drawing, your email or your account. The server keeps your internet address in memory '
         'until the end of the day at most, only to limit how many stories one visitor can ask for, and keeps no copy of the lines or the story. Nothing is sent unless you press the button.</p>'),
        ('Services that see your connection', '<p>Like any website, the studio is delivered by other companies, and each sees your internet address when your browser asks it for something: '
         'GitHub Pages (the site itself), Google Fonts (the lettering), jsDelivr (the drawing reader and the sign-in code), Supabase (sign-in and saved designs, if you sign in) '
         'and Vercel (only if you ask for a story). We add no advertising or analytics on top. Your sign-in is remembered in your browser’s storage, not in a tracking cookie.</p>'),
        ('Children', '<p>The studio is made for adults planning a home. Answers about children (how many, their ages) are used only to choose rooms and furniture and are kept with your design; '
         'we never ask for their names.</p>'),
        ('What we don’t do with your data', '<ul><li>No advertising and no tracking cookies.</li><li>We never sell or rent your data.</li><li>We use your email only to sign you in.</li></ul>'),
        ('Your choices', '<p>You can sign out at any time. You can see every saved design in “Your designs”, change one by opening it, keep a copy with “Download it (.zip)”, '
         'and delete any design yourself: press Delete next to it (you can undo it for a few seconds).</p>'
         '<p>To delete your whole account, delete your designs first, then open a request on the <a href="https://github.com/kamelshenouda/apartment-studio/issues">studio’s GitHub page</a> '
         'saying you want your account removed. <strong>Don’t write your email there</strong>: anything posted on GitHub is public. We will reply on the request and arrange it privately.</p>'),
    ]),
    'terms': ('Terms of service', '16 Dec 2026', [
        ('In short', '<p>A free tool, offered as it is. Your designs stay yours. Its measurements and layout ideas may be wrong: check them with a professional before building, '
         'and never remove a wall without a structural engineer.</p>', 'lead'),
        ('Before you build anything', '<p>The plan, measurements, 3D, layout options and photographs are made automatically from your drawing and may contain mistakes. '
         'The layout options (for example an open kitchen or two rooms joined) are ideas, not approved designs. Check every measurement with your architect or engineer '
         'before you build, buy or remove anything, and <strong>never remove or cut into a wall without a structural engineer’s written approval</strong>.</p>', 'warn'),
        ('Using the studio', '<p>Apartment Studio is a free tool to see and plan an apartment: one you live in, own, or are thinking of buying or renting. '
         'Use it with drawings you are allowed to use; if a drawing isn’t yours, ask the person who gave it to you.</p>'),
        ('Your work stays yours', '<p>Your drawings and designs belong to you. We keep signed-in designs only to give them back to you.</p>'),
        ('The story written by Claude', '<p>If you ask for it, a short paragraph about your design is written by Claude, an AI model made by Anthropic. It works only from the summary '
         'the studio shows you, but it can still word things wrongly: read it before you share your home page.</p>'),
        ('Using it fairly', '<p>Don’t try to break, overload or misuse the studio, its sign-in or its story server, and only open drawings you have the right to use.</p>'),
        ('Keep your own copy', '<p>The studio is free and may change or stop. Use “Download it (.zip)” on the finished design to keep the whole site and your apartment.json on your own computer; '
         'it works without us.</p>'),
        ('No warranty', '<p>The studio is offered as it is, without any promise that it is accurate, complete or always available. As far as the law allows, we are not responsible '
         'for losses that come from decisions made using its results. Nothing here takes away rights you have by law.</p>'),
        ('Changes', '<p>We may improve the studio and change these terms. The date at the top shows when they last changed. If a change affects what we keep about you, '
         'we will say so in the studio before it applies. You can stop using the studio and ask for your account to be deleted at any time.</p>'),
    ]),
}


def legal():
    """privacy.html and terms.html: the plain policies Google sign-in asks for. A part may carry a class ('lead', 'warn')."""
    tpl = open(os.path.join(HERE, 'legal_template.html'), encoding='utf-8').read()
    for name, (title, date, parts) in LEGAL.items():
        body = '\n'.join('<section id="%s"%s><h2>%s</h2>%s</section>' % (
            re.sub(r'[^a-z]+', '-', p[0].lower()).strip('-'), ' class="%s"' % p[2] if len(p) > 2 else '', p[0], p[1]) for p in parts)
        sid = lambda h: re.sub(r'[^a-z]+', '-', h.lower()).strip('-')
        toc = '<ul class="toc" aria-label="On this page">' + ''.join('<li><a href="#%s">%s</a></li>' % (sid(p[0]), p[0]) for p in parts[1:]) + '</ul>'
        h = tpl.replace('{{TITLE}}', title).replace('{{BODY}}', body).replace('{{DATE}}', date)
        h = h.replace('</section>', '</section>\n' + toc, 1)            # the summary first, then where to find the rest
        h = h.replace(f'href="{name}.html"', f'href="{name}.html" aria-current="page"')
        open(os.path.join(SITE, name + '.html'), 'w', encoding='utf-8').write(h)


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
    shutil.copytree(os.path.join(HERE, 'studio', 'styles'), os.path.join(out, 'styles'), dirs_exist_ok=True)   # one living room in each style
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
    # a link sent in a chat shows the example's living room; the picture needs the site's full address (APT_SITE_URL)
    base = os.environ.get('APT_SITE_URL', '').strip().rstrip('/')
    page = page.replace('{{OG}}', '<meta property="og:type" content="website"><meta property="og:title" content="Your apartment, designed around how you live">'
                        '<meta property="og:description" content="Add your architect’s floor plan and walk through your home in 3D, furnished, in about a minute.">'
                        f'<meta property="og:image" content="{base + "/" if base else ""}example/renders/living.jpg"><meta property="og:image:width" content="1500"><meta property="og:image:height" content="1000">'
                        '<meta name="twitter:card" content="summary_large_image">')
    open(os.path.join(SITE, 'studio.html'), 'w', encoding='utf-8').write(page)
    open(os.path.join(SITE, 'index.html'), 'w', encoding='utf-8').write(page)   # the template's own site opens on the studio; its example is the finished home
    legal()
    print('wrote site/studio.html and site/studio/:', len(TOOLS), 'tools,', len(lib), 'library files')


if __name__ == '__main__':
    main()
