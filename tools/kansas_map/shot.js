const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const dir = '/tmp/claude-0/s/436876487249/scratchpad/ksmap/site';
const out = '/tmp/claude-0/s/436876487249/scratchpad/ksmap/shots';
fs.mkdirSync(out, { recursive: true });
const srv = http.createServer((q, r) => { const f = path.join(dir, q.url === '/' ? 'index.html' : q.url.split('?')[0]);
  fs.readFile(f, (e, b) => { if (e) { r.statusCode = 404; r.end(); return; } r.setHeader('Content-Type', f.endsWith('.html') ? 'text/html' : 'application/json'); r.end(b); }); }).listen(8765);
(async () => {
  const b = await chromium.launch();
  for (const [w, scheme] of [[1300, 'light'], [420, 'dark']]) {
    const p = await b.newPage({ viewport: { width: w, height: 1000 }, colorScheme: scheme }); await p.route(/fonts\.(googleapis|gstatic)/, r => r.abort());
    const errs = []; p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); }); p.on('pageerror', e => errs.push(String(e)));
    await p.goto('http://localhost:8765/'); await p.waitForSelector('#pins circle', { timeout: 20000 });
    await p.fill('#yr', '1878'); await p.dispatchEvent('#yr', 'input');
    await p.screenshot({ path: `${out}/y1878_${w}.png`, fullPage: w > 500 });
    await p.$eval('#yr', e => { e.value = 1905; e.dispatchEvent(new Event('input')); });
    const pins = await p.$$('#pins circle.price'); if (pins.length) await pins[Math.min(3, pins.length - 1)].click();
    await p.waitForTimeout(300);
    await p.screenshot({ path: `${out}/y1905_${w}.png`, fullPage: true });
    const sw = await p.evaluate(() => document.documentElement.scrollWidth);
    console.log(w, scheme, 'errors:', JSON.stringify(errs), 'scrollWidth', sw, 'title', await p.$eval('#panel h2', e => e.textContent));
  }
  await b.close(); srv.close();
})();
