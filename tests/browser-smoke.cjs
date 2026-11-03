/* Optional integration dependency only; never installs or silently skips. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawn } = require('node:child_process');
let chromium;
try { ({ chromium } = require('playwright')); }
catch (error) { if (error.code !== 'MODULE_NOT_FOUND' || !error.message.includes("'playwright'")) throw error; console.error('Browser smoke requires optional Playwright (set NODE_PATH to its installation) and Chromium. No packages installed.'); process.exit(1); }

const args = process.argv.slice(2);
let screenshot;
if (args.length) {
  assert.equal(args.length, 2, 'Usage: --screenshot /absolute/path/desktop.png');
  assert.equal(args[0], '--screenshot');
  assert.ok(path.isAbsolute(args[1]) && args[1].endsWith('.png'));
  screenshot = args[1];
}

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'quoteproof-smoke-'));
  const child = spawn('python3', ['-m', 'quoteproof', '--port', '0', '--db', path.join(tmp, 'reviews.sqlite3')], { cwd: path.resolve(__dirname, '..'), stdio: ['ignore', 'pipe', 'pipe'] });
  let browser;
  const errors = [];
  try {
    const url = await new Promise((resolve, reject) => {
      let output = '';
      const timer = setTimeout(() => reject(new Error('Server startup timeout')), 15000);
      child.stdout.on('data', data => {
        output += data;
        const match = output.match(/http:\/\/127\.0\.0\.1:\d+/);
        if (match) { clearTimeout(timer); resolve(match[0]); }
      });
      child.once('exit', code => { clearTimeout(timer); reject(new Error(`Server exited ${code}`)); });
    });
    assert.equal((await fetch(url + '/health')).status, 200);
    browser = await chromium.launch({ headless: true });
    const page = await browser.newPage({ acceptDownloads: true, viewport: { width: 1440, height: 900 } });
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(url);
    await page.locator('#decision-form').waitFor();
    if (screenshot) {
      await page.screenshot({ path: screenshot, fullPage: true });
      await page.setViewportSize({ width: 375, height: 812 });
      await page.screenshot({ path: screenshot.replace(/\.png$/, '-mobile.png'), fullPage: true });
      await page.setViewportSize({ width: 1440, height: 900 });
    }
    const cards = page.locator('#detail .comparison .summary-card strong');
    assert.equal(await cards.nth(0).innerText(), '5 ST');
    assert.equal(await cards.nth(1).innerText(), '4');
    assert.equal(await cards.nth(3).innerText(), '10');
    for (const button of await page.locator('[data-export$=":final"]').all()) assert.equal(await button.isDisabled(), true);
    const downloadEvent = page.waitForEvent('download');
    await page.locator('[data-export="json:draft"]').click();
    const download = await downloadEvent;
    const draft = JSON.parse(fs.readFileSync(await download.path(), 'utf8'));
    assert.ok(draft.unresolved_ids.length > 0);
    await page.locator('#quantity').fill('bad');
    await page.locator('#rationale').fill('Retained edit');
    await page.locator('#decision-form button').click();
    await page.locator('#feedback.error').waitFor();
    assert.equal(await page.locator('#quantity').inputValue(), 'bad');
    assert.equal(await page.locator('#rationale').inputValue(), 'Retained edit');
    await page.locator('#quantity').fill('5');
    await page.locator('#rationale').fill('Demo assumption, not measured: use customer claim pending specialist verification.');
    await page.locator('input[name="evidence_ids"]').first().check();
    const retainedRationale = await page.locator('#rationale').inputValue();
    for (const [status, error] of [[409, 'Evidence fingerprint changed; reload and re-review'], [500, 'Server failure']]) {
      await page.route('**/api/decisions/**', route => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify({ error }) }), { times: 1 });
      await page.locator('#decision-form button').click();
      await page.locator('#feedback.error').waitFor();
      assert.ok((await page.locator('#feedback').innerText()).includes(error));
      if (status === 409) assert.match(await page.locator('#feedback').innerText(), /reload/i);
      assert.equal(await page.locator('#quantity').inputValue(), '5');
      assert.equal(await page.locator('#rationale').inputValue(), retainedRationale);
      assert.equal(await page.locator('input[name="evidence_ids"]').first().isChecked(), true);
      await page.unroute('**/api/decisions/**');
    }
    await page.locator('#decision-form button').click();
    await page.getByText('Human review status: reviewed', { exact: true }).waitFor();
    await page.reload();
    await page.getByText('Human review status: reviewed', { exact: true }).waitFor();
    assert.equal(await page.locator('input[name="evidence_ids"]').first().isChecked(), true);
    assert.match(await page.locator('#rationale').inputValue(), /Demo assumption/);
    await page.locator('#rationale').fill('Dirty retained');
    page.once('dialog', dialog => dialog.dismiss());
    await page.locator('#item-list .item-row').nth(1).click();
    assert.equal(await page.locator('#rationale').inputValue(), 'Dirty retained');
    const pdfHref = await page.locator('#detail a[href*=".pdf"]').first().getAttribute('href');
    const pdf = await page.request.get(url + pdfHref);
    assert.equal(pdf.status(), 200);
    assert.equal((await pdf.body()).subarray(0, 4).toString(), '%PDF');
    page.once('dialog', dialog => dialog.accept());
    await page.locator('#item-list .item-row').nth(1).click();
    assert.notEqual(await page.locator('#rationale').inputValue(), 'Dirty retained');
    await page.setViewportSize({ width: 375, height: 812 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
    assert.deepEqual(errors, []);
    console.log('Browser smoke passed');
  } finally {
    if (browser) await browser.close();
    if (child.exitCode === null) {
      const exited = new Promise(resolve => child.once('exit', resolve));
      child.kill('SIGINT');
      const timer = setTimeout(() => child.kill('SIGKILL'), 5000);
      await exited;
      clearTimeout(timer);
    }
    fs.rmSync(tmp, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
