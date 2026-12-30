"""The template's own finished home (site/example/): what the studio made from the sample plan, kept as its inputs in
tools/example/ (apartment.json with the owner's brief, furnish.json with the furniture the 3D placed, and the photographs
the 3D took, renders/). Built with these same tools, so it always shows what they make today. Only the template's own site
has it, like the studio.

  python3 tools/build_example.py      -> site/example/ (index, plan and 3D pages, and the photographs)
"""
import os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_studio  # noqa: E402

SRC = os.path.join(HERE, 'example')
OUT = os.path.join(build_studio.SITE, 'example')


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    if not build_studio.wanted() or not os.path.exists(os.path.join(SRC, 'apartment.json')):
        print('example: left out')
        return
    tmp = tempfile.mkdtemp(prefix='apt-example-')
    try:
        os.makedirs(os.path.join(tmp, 'tools'))                    # a copy (not a link: Python would follow it home), so the tools find this apartment beside them
        for f in os.listdir(HERE):
            if os.path.isfile(os.path.join(HERE, f)) and f.endswith(('.py', '.html', '.json', '.js', '.webp')):
                shutil.copy(os.path.join(HERE, f), os.path.join(tmp, 'tools'))
        for f in ('apartment.json', 'furnish.json'):
            if os.path.exists(os.path.join(SRC, f)):
                shutil.copy(os.path.join(SRC, f), tmp)
        shutil.copytree(os.path.join(SRC, 'renders'), os.path.join(tmp, 'site', 'renders'))
        real = os.path.join(SRC, 'real')                          # the rooms all the way round (example/make_rounds.js)
        if os.path.isdir(real):
            shutil.copytree(real, os.path.join(tmp, 'real'))
        env = dict(os.environ, APT_VENDOR='skip')
        env.pop('APARTMENT', None)
        for step in ('build_plans.py', 'build_3d.py', 'build_site.py'):
            r = subprocess.run([sys.executable, os.path.join(tmp, 'tools', step)], env=env, cwd=tmp, capture_output=True, text=True)
            if r.returncode:
                sys.exit(f'example: {step} stopped.\n{r.stdout}{r.stderr}')
        os.makedirs(OUT)
        for n in ('index', 'plan', '3d'):
            h = open(os.path.join(tmp, 'site', n + '.html'), encoding='utf-8').read()
            h = h.replace('"./lib/', '"../lib/').replace("'./lib/", "'../lib/").replace('(./lib/', '(../lib/').replace('href="studio.html"', 'href="../studio.html"')
            if n == 'plan':
                h = h.replace('<a class="btn" href="index.html">Home</a>', '<a class="btn" href="index.html">Home</a><a class="btn" href="../studio.html">Make your own</a>', 1)
            if n == '3d':                                          # from the plan and the 3D too, there is a way on to one's own
                h = h.replace('</body>', EXPILL + '</body>', 1) if '</body>' in h else h + EXPILL
            if n == 'index':                                          # the example sits inside the studio: a way back at the top
                h = h.replace('<body>', '<body>' + EXBAR, 1)
                for a, b in EXAMPLE_COPY:
                    h = h.replace(a, b)
            open(os.path.join(OUT, n + '.html'), 'w', encoding='utf-8').write(h)
        shutil.copytree(os.path.join(tmp, 'site', 'renders'), os.path.join(OUT, 'renders'))
        if os.path.isdir(real):
            shutil.copytree(real, os.path.join(OUT, 'real'), ignore=shutil.ignore_patterns('spots.json'))
        print('wrote site/example/:', len(os.listdir(os.path.join(OUT, 'renders'))) - 1, 'photographs')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


EXPILL = ('<style>.expill{position:fixed;left:344px;top:12px;z-index:30;display:inline-flex;align-items:center;min-height:44px;padding:0 18px;border-radius:999px;'
          'background:#1D2125;color:#fff;font:600 14px/1 "Plus Jakarta Sans",system-ui,sans-serif;text-decoration:none;white-space:nowrap;box-shadow:0 6px 20px -8px rgba(0,0,0,.5)}'
          'body:has(.pefull) .expill{display:none} .expill:hover{filter:brightness(1.2)} @media (max-width:1120px){.expill{top:64px}} @media (max-width:760px){.expill{left:12px;top:62px;padding:0 14px}} .sv .expill{left:66px;top:calc(10px + env(safe-area-inset-top,0px))} .sv:has(.svfull) .expill,.quiet .expill{display:none}</style>'
          '<a class="expill" href="../studio.html">Make your own →</a>')
EXBAR = ('<style>.exbar{position:sticky;top:0;z-index:20;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px clamp(16px,4vw,40px);'
         'background:color-mix(in srgb,var(--paper) 86%,transparent);backdrop-filter:blur(14px);border-bottom:1px solid var(--line);font:500 14px var(--display);color:var(--ink)}'
         '.exbar a{color:var(--ink);text-decoration:none;display:inline-flex;align-items:center;gap:8px;min-height:40px;white-space:nowrap}'
         '.exbar .exmk{border:1px solid var(--ink);padding:6px 16px;border-radius:999px;font-weight:600}'
         '.exbar .exmk:hover,.exbar .exmk:focus-visible{background:var(--ink);color:var(--paper)}'
         '.exbarn{color:var(--muted);font-size:13px} .exs{display:none;font-size:11px;letter-spacing:.08em;text-transform:uppercase;padding:2px 8px;border-radius:999px;'
         'background:var(--accent-soft);color:var(--ink2)}'
         '@media (max-width:640px){.exbarn{display:none}.exs{display:inline}.exbar .exmk{padding:6px 12px}}</style>'
         '<div class="exbar"><a href="../studio.html">&larr; Apartment Studio <span class="exs">Example</span></a>'
         '<span class="exbarn">An example: the studio\'s sample plan, designed for a sample family</span>'
         '<a class="exmk" href="../studio.html">Make your own</a></div>\n')
EXAMPLE_COPY = (                                               # on the example, the reader is not the family it was made for
    ('<title>Sample apartment</title>', '<title>Sample apartment · an example from Apartment Studio</title>'),
    ('What you told the studio', 'What the family told the studio'),
    ('The main rooms, furnished for how you live', 'The main rooms, furnished for how this family lives'),
)


if __name__ == '__main__':
    main()
