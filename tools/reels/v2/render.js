// node render.js <rils.html> <izlaz_dir> <od_kadra> <do_kadra>          -> kadrovi 00001.jpg ...
// node render.js <rils.html> <izlaz_dir> --pregled 1.0,5.2,...           -> pregled_XX.jpg
// node render.js <rils.html> <izlaz_dir> --proveri <END>                  -> provera sigurne zone, sečenja i preklapanja na svakih 0,1 s
const { chromium } = require('playwright');
(async () => {
  const [html, out, a, b, c] = process.argv.slice(2);
  const br = await chromium.launch({ args: ['--no-sandbox', '--allow-file-access-from-files'] });
  const pg = await (await br.newContext({ viewport: { width: 540, height: 960 }, deviceScaleFactor: 2 })).newPage();
  pg.on('pageerror', e => console.error('GRESKA:', e.message)); pg.on('console', m => { if (m.type() === 'error') console.error('KONZOLA:', m.text()); });
  await pg.goto('file://' + html); await pg.evaluate(() => document.fonts.ready); await pg.waitForTimeout(1500);
  const fps = 30;
  if (a === '--pregled') {
    const ts = b.split(',').map(Number);
    for (let k = 0; k < ts.length; k++) { await pg.evaluate(t => render(t), ts[k]); await pg.screenshot({ path: `${out}/pregled_${String(k).padStart(2, '0')}.jpg`, type: 'jpeg', quality: 88 }); }
  } else if (a === '--proveri') {
    const end = +b; const sve = {};
    for (let t = 0; t < end; t += 0.1) { await pg.evaluate(t => render(t), t); const bad = await pg.evaluate(() => proveri()); bad.forEach(x => { (sve[x] = sve[x] || []).push(t.toFixed(1)); }); }
    const keys = Object.keys(sve);
    keys.forEach(k => console.log(k, '@', sve[k].slice(0, 6).join(','), sve[k].length > 6 ? '...(' + sve[k].length + ')' : ''));
    console.log(keys.length ? 'PROVERA: ' + keys.length + ' problema' : 'PROVERA: sve u redu');
  } else {
    for (let f = +a; f < +b; f++) {
      await pg.evaluate(t => render(t), f / fps);
      await pg.screenshot({ path: `${out}/${String(f).padStart(5, '0')}.jpg`, type: 'jpeg', quality: 90 });
    }
  }
  await br.close();
})();
