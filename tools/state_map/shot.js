// Page check: node shot.js <site dir> <shots dir>. Loads the page at a few years (slider and arrow keys), opens a
// town panel, ticks a commodity, toggles layers; exits 1 on console errors or raw template text on the page.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const dir = process.argv[2], out = process.argv[3];
fs.mkdirSync(out, { recursive: true });
const srv = http.createServer((q, r) => {
  const f = path.join(dir, q.url === '/' ? 'index.html' : q.url.split('?')[0]);
  fs.readFile(f, (e, b) => {
    if (e) { r.statusCode = 404; r.end(); return; }
    r.setHeader('Content-Type', f.endsWith('.html') ? 'text/html' : 'application/json'); r.end(b);
  });
}).listen(0);
(async () => {
  const port = srv.address().port, b = await chromium.launch(); let bad = 0;
  for (const [w, scheme] of [[1300, 'light'], [420, 'dark']]) {
    const p = await b.newPage({ viewport: { width: w, height: 1000 }, colorScheme: scheme });
    await p.route(/fonts\.(googleapis|gstatic)/, r => r.abort());
    const errs = [];
    p.on('console', m => { if (m.type() === 'error' && !/fonts\.g|ERR_FAILED/.test(m.text())) errs.push(m.text()); });
    p.on('pageerror', e => errs.push(String(e)));
    await p.goto(`http://localhost:${port}/`); await p.waitForSelector('#figs div', { timeout: 30000 });
    const raw = async tag => {
      const t = await p.evaluate(() => document.body.innerText + ' ' + [...document.querySelectorAll('*')]
        .map(e => (e.getAttribute('title') || '') + ' ' + (e.getAttribute('aria-label') || '')).join(' ') + ' ' + document.title);
      const hit = ['${', '{{', 'undefined', 'NaN'].filter(s => t.includes(s));
      if (hit.length) { console.log(w, tag, 'RAW/BAD TEXT', hit); bad++; }
    };
    const info = async tag => console.log(w, scheme, tag, 'year', await p.$eval('#year', e => e.textContent),
      'pins', (await p.$$('#pins circle.pin')).length, 'price', (await p.$$('#pins circle.price')).length,
      'nonca', (await p.$$('#pins circle.nonca')).length, 'rail', (await p.$$('#rail path')).length,
      'stops', (await p.$$('#stops circle')).length);
    // a page with source layers (Nebraska) opens on the all-years view, where the pins are hidden: check it, open a
    // town from an Advantage site (its panel should name the site), then switch to the year-by-year view
    if (await p.$eval('#modes', e => !e.hidden)) {
      // the page opens on the year slider: its pins must be there before any click
      await p.waitForSelector('#pins circle', { timeout: 30000 });
      if (!(await p.$eval('body', e => e.classList.contains('yr')))) { console.log(w, 'FAIL: does not open on the year view'); bad++; }
      await p.click('#md-ov');
      await p.waitForSelector('#ov .ov', { timeout: 30000 });
      console.log(w, 'all-years view: sites', (await p.$$('#ov .ov')).length, 'adv', (await p.$$('#ov .ov.adv')).length,
        'unl', (await p.$$('#ov .ov.unl')).length, 'report rings', (await p.$$('#ov .ov.rep')).length);
      await raw('overview'); await p.screenshot({ path: `${out}/overview_${w}.png`, fullPage: w > 500 });
      for (const s of ['adv', 'unl']) {
        const site = await p.$(`#ov .ov.${s}`);
        if (!site) continue;
        await site.dispatchEvent('click'); await p.waitForTimeout(250);
        const pop = await p.$eval('#pop', e => e.style.display === 'block' ? e.querySelector('h4').textContent : '');
        const ph = await p.$eval('#panel', e => e.innerText);
        const named = /Advantage Archives|UNL Nebraska Newspapers/.test(ph);
        console.log(w, s, 'site popup', pop, '| panel', await p.$eval('#panel h2', e => e.textContent), 'names site', named);
        if (!pop || !named) bad++;
        await p.keyboard.press('Escape');
      }
      await (await p.$('#panel')).screenshot({ path: `${out}/portalpanel_${w}.png` });
      await p.click('#md-yr');
    }
    await p.waitForSelector('#pins circle', { timeout: 30000 });
    await info('start'); await raw('start');
    await p.screenshot({ path: `${out}/start_${w}.png`, fullPage: w > 500 });
    for (const y of [1880, 1895, 1910]) {
      await p.$eval('#yr', (e, y) => { e.value = y; e.dispatchEvent(new Event('input')); }, y);
      await p.waitForTimeout(250); await info('y' + y); await raw('y' + y);
      await (await p.$('main section')).screenshot({ path: `${out}/y${y}_${w}.png` });
    }
    await p.$eval('#play', e => e.blur());
    await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowLeft');
    const ky = await p.$eval('#year', e => e.textContent);
    console.log(w, 'after Right, Right, Left from 1910:', ky); if (ky !== '1911') bad++;
    const pins = await p.$$('#pins circle.price');
    if (pins.length) await pins[Math.min(3, pins.length - 1)].click({ force: true });
    await p.waitForTimeout(300);
    const ch = await p.$$('#chk .chips input');
    if (ch.length > 1) await ch[ch.length - 1].click();
    await p.waitForTimeout(300); await raw('panel');
    console.log(w, 'panel', await p.$eval('#panel h2', e => e.textContent), 'chips', ch.length,
      'charts', (await p.$$('#charts .mini')).length, 'strips', (await p.$$('.strip')).length);
    await p.screenshot({ path: `${out}/panel_${w}.png`, fullPage: true });
    const nc = await p.$$('#pins circle.nonca');
    if (nc.length) {
      await nc[0].click({ force: true }); await p.waitForTimeout(200); await raw('nonca panel');
      console.log(w, 'non-CA town panel', await p.$eval('#panel h2', e => e.textContent), (await p.$$('#panel .nc li')).length, 'titles');
      await (await p.$('#panel')).screenshot({ path: `${out}/ncpanel_${w}.png` });
    }
    for (const id of ['#tg-rail', '#tg-stop', '#tg-nc']) await p.click(id);
    const hid = await p.evaluate(() => ['#rail', '#stops'].map(s => getComputedStyle(document.querySelector(s)).display));
    const sw = await p.evaluate(() => document.documentElement.scrollWidth);
    console.log(w, scheme, 'layers toggled off', hid, 'scrollWidth', sw, 'errors:', JSON.stringify(errs));
    if (errs.length || sw > w) bad++;
    await p.close();
  }
  await b.close(); srv.close(); console.log(bad ? `FAIL ${bad}` : 'OK'); process.exit(bad ? 1 : 0);
})();
