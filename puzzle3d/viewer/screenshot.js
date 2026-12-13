// Render viewer presets to PNG with headless Chromium (Playwright).
// usage: node screenshot.js <viewer.html> <out_dir> '<json [{name, hash, w, h}]>'
const path = require('path');
let chromium;
try { ({ chromium } = require('playwright')); }
catch (e) { ({ chromium } = require(path.join(require('child_process').execSync('npm root -g').toString().trim(), 'playwright'))); }

(async () => {
  const [html, outDir, presetsJson] = process.argv.slice(2);
  const presets = JSON.parse(presetsJson);
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  for (const p of presets) {
    await page.setViewportSize({ width: p.w || 1200, height: p.h || 900 });
    await page.goto('file://' + path.resolve(html) + '#' + p.hash);
    await page.waitForFunction(() => window.__ready === true, null, { timeout: 120000 });
    await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
    if (p.hideUi) await page.addStyleTag({ content: '#ui,#info{display:none!important}' });
    await page.screenshot({ path: path.join(outDir, p.name + '.png') });
  }
  await browser.close();
  if (errors.length) { console.error('PAGE ERRORS:\n' + errors.join('\n')); process.exit(2); }
})();
