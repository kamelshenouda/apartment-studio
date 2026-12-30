// The example home's rooms, all the way round (example/real/<layout>-<view>.jpg and spots.json), taken by the 3D itself.
//   node tools/example/make_rounds.js <folder of the built site> [width] [samples] [drawings] [view ...]
// Slow in a browser without a graphics card: 10 to 25 minutes a room. Pictures already there are kept: delete one to take it again.
const fs = require('fs'), path = require('path'), http = require('http');
const { chromium } = require('playwright');
const [, , site, width = '3072', spp = '16', shots = '24', ...only] = process.argv, OUT = path.join(__dirname, 'real');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.json': 'application/json', '.woff2': 'font/woff2' };
(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const srv = http.createServer((q, r) => { const f = path.join(site, decodeURIComponent(q.url.split('?')[0])); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); return; } r.writeHead(200, { 'content-type': TYPES[path.extname(f)] || 'application/octet-stream' }); r.end(b); }); }).listen(0);
  const at = `http://localhost:${srv.address().port}/example/3d.html?msaa=0&bounce=0`, sj = path.join(OUT, 'spots.json'), spots = fs.existsSync(sj) ? JSON.parse(fs.readFileSync(sj)) : {};
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  let views = null, i = 0;
  do {   // a fresh page for each room: it starts as a visitor's does
    const p = await b.newPage({ viewport: { width: 1280, height: 800 } }), ev = s => p.evaluate(s => APT_PLAN.ev(s), s);
    p.on('pageerror', e => console.log('page:', e.message)); p.on('console', m => /photograph:/.test(m.text()) && console.log(m.text()));
    await p.goto(at); await p.waitForFunction(() => window.APT_PLAN, null, { timeout: 120000 }); await p.waitForTimeout(2500);
    if (!views) views = JSON.parse(await ev("JSON.stringify(Object.keys(VIEWS).filter(function(k){ return k!=='overview'&&k!=='garden'; }))")).filter(v => !only.length || only.includes(v));
    const v = views[i], L = await ev('LAYOUT'), f = path.join(OUT, `${L}-${v}.jpg`);
    if (!fs.existsSync(f)) {
      const t = Date.now(); await ev(`goto('${v}',1);1`); await p.waitForTimeout(3000);
      const s = JSON.parse(await ev("(function(){ var q=function(n){ return Math.round(n*10)/10; }, d=controls.target.clone().sub(camera.position).normalize().multiplyScalar(300); return JSON.stringify({pos:[q(camera.position.x/S),q(camera.position.z/S),q(camera.position.y/S)],look:[q(camera.position.x/S+d.x),q(camera.position.z/S+d.z),q(camera.position.y/S+d.y)]}); })()"));
      await ev(`window.__r=null;roundShoot({pos:${JSON.stringify(s.pos)},w:${width},n:${shots},spp:${spp},ms:1e7},function(c,e){ window.__r=e?'ERR '+e.message:c.toDataURL('image/jpeg',.86); });1`);
      await p.waitForFunction(() => window.__r, null, { timeout: 5400000, polling: 2000 });
      const r = await p.evaluate(() => window.__r); if (r.startsWith('ERR')) { console.log(v, r); } else {
        fs.writeFileSync(f, Buffer.from(r.split(',')[1], 'base64')); (spots[L] = spots[L] || {})[v] = s; fs.writeFileSync(sj, JSON.stringify(spots, null, 1) + '\n'); console.log(v, Math.round((Date.now() - t) / 1000) + ' s', JSON.stringify(s)); }
    }
    await p.close();
  } while (++i < views.length);
  await b.close(); srv.close();
})();
