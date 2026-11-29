/* Run against a dedicated QA stack: creates two disposable incidents. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
async function main() {
  const base = process.env.BASE_URL || 'http://127.0.0.1:28580';
  const output = path.resolve(process.env.OUTPUT_DIR || 'test-results/dataset-conclusions');
  await fs.mkdir(output, { recursive: true });
  const browser = await chromium.launch();
  const report = { errors: [] };
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    page.on('pageerror', error => report.errors.push(error.message));
    await page.goto(base + '/predictions', { waitUntil: 'networkidle' });
    await page.waitForFunction(() => !document.getElementById('sample').disabled);
    const fixture = JSON.parse(await fs.readFile(path.join(__dirname, '../services/python-analytics/tests/fixtures/mixed-units.json'), 'utf8'));
    await page.locator('#sample').click();
    await page.waitForFunction(() => document.getElementById('title').value && !document.getElementById('analyze').disabled);
    await page.locator('details').first().locator('summary').click();
    await page.locator('#payload').fill(JSON.stringify(fixture));
    await page.locator('#analyze').click();
    await page.waitForFunction(() => document.getElementById('notice').textContent.includes('Analysis saved'), null, { timeout: 75000 });
    const id = (await page.locator('#revision').innerText()).split(' · ')[0];
    const result = (await (await page.request.get(`${base}/api/incidents/${id}/analysis`)).json()).diagnosis;
    assert.equal(result.status, 'completed');
    assert(result.rootCause);
    assert.match(await page.locator('#diagnosis .result-warning').innerText(), /Mixed measurement scales/);
    assert.doesNotMatch(await page.locator('#diagnosis .summary').innerText(), /No supported conclusion/);
    await page.locator('#diagnosis').scrollIntoViewIfNeeded();
    await page.locator('#diagnosis').screenshot({ path: path.join(output, 'debt-conclusion.png') });
    report.mixedUnits = { status: result.status, rootCause: result.rootCause, mixedUnitsExplained: true };
    let seed = 193;
    const random = () => { seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0; return seed / 4294967296; };
    const records = Array.from({ length: 300 }, (_, i) => ({ id: `N-${i}`, timestamp: '2026-01-01T00:00:00Z', a: random(), b: random(), value: random() }));
    const noise = { data: { title: 'Independent noise negative control', symptoms: ['Check whether any relationship is supported'], sources: [{ id: 'noise', name: 'Independent generated noise', description: 'dataset:noise;rows=300/300;target=value;timestamp=synthetic;target_kind=numeric', records }] } };
    const editor = page.locator('details').first();
    if (!(await editor.evaluate(element => element.open))) await editor.locator('summary').click();
    await page.locator('#payload').fill(JSON.stringify(noise));
    await page.locator('#analyze').click();
    await page.waitForFunction(() => document.getElementById('notice').textContent.includes('Analysis saved'), null, { timeout: 75000 });
    const noiseId = (await page.locator('#revision').innerText()).split(' · ')[0];
    const unresolved = (await (await page.request.get(`${base}/api/incidents/${noiseId}/analysis`)).json()).diagnosis;
    assert.equal(unresolved.status, 'insufficient_data');
    assert.equal(unresolved.rootCause, null);
    assert(await page.locator('#diagnosis .explanation-copy').isVisible());
    assert.match(await page.locator('#diagnosis .explanation-copy').innerText(), /Outcome value is present/);
    await page.locator('#diagnosis').scrollIntoViewIfNeeded();
    await page.locator('#diagnosis').screenshot({ path: path.join(output, 'noise-conclusion.png') });
    report.noise = { status: unresolved.status, reasonVisible: true, inventedRootCause: false };
    assert.deepEqual(report.errors, []);
    report.passed = true;
  } finally {
    await browser.close();
    await fs.writeFile(path.join(output, 'report.json'), JSON.stringify(report, null, 2));
  }
  console.log(JSON.stringify(report, null, 2));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
