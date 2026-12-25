"""The front page's before and after, from the example's own pictures: the living room's photograph as a line drawing
(the same frame, so one turns into the other) and the sample plan it came from. Run after retaking the photographs:

    python3 tools/build_all.py && python3 tools/example/make_hero.py && python3 tools/build_all.py

Needs Pillow, numpy and Playwright. Writes tools/example/renders/hero-line.jpg and hero-plan.jpg.
"""
import asyncio, io, json, os
import numpy as np
from PIL import Image, ImageFilter
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, 'renders')


def line_drawing(src):
    """The edges of a photograph as a pencil line on paper. Flat walls and soft shadows stay clean."""
    im = Image.open(src).convert('RGB').filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(1.1))
    a = np.asarray(im, dtype=np.float32)
    a = np.log1p(a)                                             # an edge in the shade counts as much as one in the light
    gx = np.abs(np.roll(a, -1, 1) - np.roll(a, 1, 1)).max(2)
    gy = np.abs(np.roll(a, -1, 0) - np.roll(a, 1, 0)).max(2)
    g = np.hypot(gx, gy)
    g[:3] = g[-3:] = 0
    g[:, :3] = g[:, -3:] = 0
    k = np.clip((g - .035) / .16, 0, 1) ** .8 * .82             # how dark the line is
    paper, ink = np.array([246, 249, 253], np.float32), np.array([28, 52, 92], np.float32)
    return Image.fromarray((paper + (ink - paper) * k[..., None]).astype(np.uint8))


EYE = (46, 824, .8638, -.5039)      # where the living room's photograph was taken from and which way (the 3D's spot for room0, printed with it)


async def plan():
    """The sample plan on the photograph's own frame, with the living room lit and an eye where the camera stood."""
    async with async_playwright() as p:
        kw = {'executable_path': '/opt/pw-browsers/chromium'} if os.path.exists('/opt/pw-browsers/chromium') else {}
        b = await p.chromium.launch(**kw)
        pg = await b.new_page(viewport={'width': 1500, 'height': 1000}, color_scheme='light')
        await pg.goto('file://' + os.path.join(ROOT, 'site', 'example', 'plan.html'))
        await pg.wait_for_timeout(800)
        box = next(r['box'] for r in json.load(open(os.path.join(ROOT, 'apartment.json')))['plan'] if r.get('k') == 'zone')     # the living room is the plan's first zone
        await pg.evaluate("""([e, r]) => { const s = document.querySelector('svg.plan'), N = 'http://www.w3.org/2000/svg';
          const add = (t, a) => { const n = document.createElementNS(N, t); for (const k in a) n.setAttribute(k, a[k]); s.appendChild(n); return n; };
          s.querySelectorAll('.rdim,.dims,.scale,.north').forEach(n => n.style.display = 'none');
          add('rect', {x: r[0], y: r[1], width: r[2] - r[0], height: r[3] - r[1], fill: '#1E6FE0', opacity: .13});
          const a = Math.atan2(e[3], e[2]), L = 330, h = 38 * Math.PI / 180, q = d => (e[0] + L * Math.cos(a + d)) + ' ' + (e[1] + L * Math.sin(a + d));
          add('path', {d: `M${e[0]} ${e[1]}L${q(-h)}A${L} ${L} 0 0 1 ${q(h)}Z`, fill: '#1E6FE0', opacity: .2});
          add('circle', {cx: e[0], cy: e[1], r: 26, fill: '#1E6FE0', stroke: '#fff', 'stroke-width': 7}); add('circle', {cx: e[0], cy: e[1], r: 8, fill: '#fff'});
          s.setAttribute('viewBox', '-830 -40 2100 1400'); s.style.cssText = 'position:fixed;inset:0;width:1500px;height:1000px;max-height:none;z-index:99999;background:#F6F9FD'; document.body.appendChild(s); }""", [EYE, box])
        png = await pg.screenshot()
        await b.close()
    return Image.open(io.BytesIO(png)).convert('RGB')


if __name__ == '__main__':
    line_drawing(os.path.join(OUT, 'living.jpg')).save(os.path.join(OUT, 'hero-line.jpg'), quality=80, optimize=True, progressive=True)
    asyncio.run(plan()).save(os.path.join(OUT, 'hero-plan.jpg'), quality=86, optimize=True, progressive=True)
    print('wrote hero-line.jpg and hero-plan.jpg')
