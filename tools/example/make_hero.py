"""The front page's before and after, from the example's own pictures: the living room's photograph as a line drawing
(the same frame, so one turns into the other) and the sample plan it came from. Run after retaking the photographs:

    python3 tools/build_all.py && python3 tools/example/make_hero.py && python3 tools/build_all.py

Needs Pillow, numpy and Playwright. Writes tools/example/renders/hero-line.jpg and hero-plan.jpg.
"""
import asyncio, io, os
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


async def plan():
    async with async_playwright() as p:
        kw = {'executable_path': '/opt/pw-browsers/chromium'} if os.path.exists('/opt/pw-browsers/chromium') else {}
        b = await p.chromium.launch(**kw)
        pg = await b.new_page(viewport={'width': 1200, 'height': 900}, device_scale_factor=2, color_scheme='light')
        await pg.goto('file://' + os.path.join(ROOT, 'site', 'example', 'plan.html'))
        await pg.wait_for_timeout(800)
        png = await pg.locator('#stage svg, .stage svg').first.screenshot()
        await b.close()
    im = Image.open(io.BytesIO(png)).convert('RGB')
    a = np.asarray(im).astype(int)                              # the home and its garden only, not the scale bar and compass
    busy = np.abs(a - a[4, 4]).max(2) > 12
    ys, xs = np.flatnonzero(busy.mean(1) > .2), np.flatnonzero(busy[busy.mean(1) > .2].mean(0) > .1)
    im = im.crop((xs[0] - 14, ys[0] - 14, xs[-1] + 14, ys[-1] + 14))
    im.thumbnail((560, 560), Image.LANCZOS)
    return im


if __name__ == '__main__':
    line_drawing(os.path.join(OUT, 'living.jpg')).save(os.path.join(OUT, 'hero-line.jpg'), quality=80, optimize=True, progressive=True)
    asyncio.run(plan()).save(os.path.join(OUT, 'hero-plan.jpg'), quality=86, optimize=True, progressive=True)
    print('wrote hero-line.jpg and hero-plan.jpg')
