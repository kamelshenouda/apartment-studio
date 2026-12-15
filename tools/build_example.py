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
            if os.path.isfile(os.path.join(HERE, f)) and f.endswith(('.py', '.html', '.json', '.js')):
                shutil.copy(os.path.join(HERE, f), os.path.join(tmp, 'tools'))
        for f in ('apartment.json', 'furnish.json'):
            if os.path.exists(os.path.join(SRC, f)):
                shutil.copy(os.path.join(SRC, f), tmp)
        shutil.copytree(os.path.join(SRC, 'renders'), os.path.join(tmp, 'site', 'renders'))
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
            if n == 'index':                                          # the example sits inside the studio: a way back at the top
                h = h.replace('<body>', '<body>' + EXBAR, 1)
            open(os.path.join(OUT, n + '.html'), 'w', encoding='utf-8').write(h)
        shutil.copytree(os.path.join(tmp, 'site', 'renders'), os.path.join(OUT, 'renders'))
        print('wrote site/example/:', len(os.listdir(os.path.join(OUT, 'renders'))) - 1, 'photographs')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


EXBAR = ('<div style="position:sticky;top:0;z-index:20;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px clamp(16px,4vw,40px);'
         'background:color-mix(in srgb,#F2F0EC 86%,transparent);backdrop-filter:blur(14px);border-bottom:1px solid rgba(0,0,0,.07);font:500 14px var(--font,system-ui)">'
         '<a href="../studio.html" style="color:inherit;text-decoration:none">&larr; Apartment studio</a>'
         '<style>@media (max-width:640px){.exbarn{display:none}}</style><span class="exbarn" style="color:#6b6f73;font-size:13px">An example: the sample plan, designed by the studio</span>'
         '<a href="../studio.html" style="background:#111;color:#fff;text-decoration:none;padding:8px 16px;border-radius:999px;font-weight:600">Make your own</a></div>\n')


if __name__ == '__main__':
    main()
