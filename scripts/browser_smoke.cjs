/* Real Chromium + live Java/Python/Redis. Run only against a dedicated QA stack. */
const { chromium } = require('playwright');
const AxeBuilder = require('@axe-core/playwright').default;
const fs = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');

async function main() {
  const base = process.env.BASE_URL || 'http://127.0.0.1:18080';
  const output = path.resolve(process.env.OUTPUT_DIR || 'test-results/browser');
  await fs.mkdir(output, { recursive: true });
  const browser = await chromium.launch();
  const report = { baseUrl: base, browser: 'Chromium', viewports: [], errors: [] };
  try {
    for (const viewport of [{ width: 1440, height: 1000 }, { width: 390, height: 844 }]) {
      const mobile = viewport.width < 500;
      const name = mobile ? 'mobile' : 'desktop';
      const context = await browser.newContext({ viewport, reducedMotion: 'reduce' });
      const page = await context.newPage();
      page.on('pageerror', error => report.errors.push(`${name}: ${error.message}`));
      page.on('console', message => { if (message.type() === 'error') report.errors.push(`${name}: ${message.text()}`); });
      const health = await (await page.request.get(base + '/api/health/ready')).json();
      assert.equal(health.status, 'UP');
      assert.equal(health.components.python.mode, 'live');
      assert.equal(health.components.python.contractStatus, 'MATCH');
      await page.goto(base + '/', { waitUntil: 'networkidle' });
      await page.locator('[data-nav="analysis"]').waitFor({ state: 'visible' });
      assert(await page.locator('[data-nav="analysis"]').evaluate(element => { const box = element.getBoundingClientRect(); return box.top < innerHeight && box.bottom > 0; }));
      await page.screenshot({ path: path.join(output, name + '-home.png'), fullPage: true });
      await page.locator('[data-nav="analysis"]').click();
      await page.waitForURL('**/analysis');
      await page.locator('#sample').waitFor({ state: 'visible' });
      assert.equal(await page.locator('.sidebar [data-nav="analysis"]').count(), 1);
      assert.equal(await page.locator('.sidebar [data-nav="statistics"], .sidebar [data-nav="predictions"]').count(), 0);
      const layout = await page.evaluate(() => {
        const input = document.querySelector('.incident-workspace > .incident-card').getBoundingClientRect();
        const results = document.querySelector('.incident-results').getBoundingClientRect();
        return { stacked: results.top >= input.bottom, aligned: Math.abs(input.left - results.left) < 2, sameWidth: Math.abs(input.width - results.width) < 2 };
      });
      assert(layout.stacked && layout.aligned && layout.sameWidth, 'Input is above full-width results');
      await page.waitForFunction(() => !document.getElementById('sample').disabled);
      await page.locator('#sample').click();
      await page.waitForFunction(() => document.getElementById('title').value.length > 0 && !document.getElementById('analyze').disabled);
      await page.locator('#analyze').click();
      await page.waitForFunction(() => document.getElementById('notice').textContent.includes('Analysis saved'), null, { timeout: 75000 });
      assert.match(await page.locator('#diagnosis').innerText(), /Gateway disruption/);
      assert.match(await page.locator('#diagnosis').innerText(), /CR-001/);
      assert.match(await page.locator('#mode').innerText(), /Computed/);
      const id = (await page.locator('#revision').innerText()).split(' · ')[0];
      const snapshot = await (await page.request.get(`${base}/api/incidents/${encodeURIComponent(id)}/analysis`)).json();
      assert.equal(snapshot.revision, 1);
      assert.equal(snapshot.diagnosis.status, 'completed');
      assert(snapshot.statistics && snapshot.diagnosis.evidenceChain.length);
      const known = new Set();
      const incident = await (await page.request.get(`${base}/api/incidents/${id}`)).json();
      for (const item of incident.evidence || []) known.add(item.id);
      for (const source of incident.sources || []) for (const item of source.records) known.add(item.id);
      assert(snapshot.diagnosis.evidenceChain.every(step => step.evidenceIds.every(ref => known.has(ref))));
      await page.locator('#diagnosis').scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(output, name + '-result.png'), fullPage: true });
      const scan = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze();
      await fs.writeFile(path.join(output, name + '-accessibility.json'), JSON.stringify(scan.violations, null, 2));
      assert.deepEqual(scan.violations.map(item => ({ id: item.id, impact: item.impact, nodes: item.nodes.map(n => n.target) })), [], name + ' accessibility violations');
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), name + ' horizontal overflow');
      await page.locator('#timeline').scrollIntoViewIfNeeded();
      const response = await page.request.post(`${base}/api/incidents/${id}/evidence`, { data: { id: 'QA-EXTRA', source: 'qa-review', timestamp: '2026-11-28T12:00:00Z', observation: 'New context added after the calculation' } });
      assert.equal(response.status(), 200);
      const changed = await (await page.request.get(`${base}/api/incidents/${id}/analysis`)).json();
      assert.equal(changed.revision, 2); assert.equal(changed.statistics, null); assert.equal(changed.diagnosis, null);
      await page.locator('#load').click();
      await page.waitForFunction(() => document.getElementById('notice').textContent.includes('No current-revision analysis'));
      const sample = await (await page.request.get(base + '/api/samples/vip-churn')).json();
      sample.data.title = 'Synthetic incomplete-input demonstration';
      sample.data.sources = sample.data.sources.filter(source => source.id !== 'push_log');
      await page.locator('#incident-analysis details').first().locator('summary').click();
      await page.locator('#payload').fill(JSON.stringify(sample, null, 2));
      await page.locator('#analyze').click();
      await page.waitForFunction(() => document.getElementById('notice').textContent.includes('Analysis saved'), null, { timeout: 75000 });
      assert.match(await page.locator('#diagnosis').innerText(), /More evidence is needed/);
      await page.locator('#diagnosis').scrollIntoViewIfNeeded();
      await page.screenshot({ path: path.join(output, name + '-insufficient.png'), fullPage: true });
      report.viewports.push({ name, viewport, rootCause: snapshot.diagnosis.rootCause, evidenceReferencesValid: true, revisionInvalidation: true, insufficientData: true, horizontalOverflow: false, automatedAccessibilityViolations: scan.violations.length });
      await context.close();
    }
    // Recover from an ID whose Redis record expired, even if the catalog is down.
    const recovery = await browser.newContext();
    await recovery.addInitScript(() => localStorage.setItem('signal-sense-incident', 'INC-MISSING-REVIEW'));
    const recoveryPage = await recovery.newPage();
    await recoveryPage.route('**/api/datasets', route => route.fulfill({ status: 503, contentType: 'application/json', body: JSON.stringify({ message: 'Catalog unavailable' }) }));
    await recoveryPage.goto(base + '/predictions', { waitUntil: 'networkidle' });
    await recoveryPage.waitForFunction(() => !document.getElementById('sample').disabled);
    assert.match(await recoveryPage.locator('#notice').innerText(), /Previously selected incident/);
    assert.equal(await recoveryPage.evaluate(() => localStorage.getItem('signal-sense-incident')), null);
    for (const id of ['dataset', 'load-dataset', 'dataset-target', 'dataset-target-kind']) assert(await recoveryPage.locator('#' + id).isDisabled());
    await recoveryPage.locator('#sample').click();
    await recoveryPage.waitForFunction(() => document.getElementById('title').value.length > 0 && !document.getElementById('sample').disabled);
    assert(await recoveryPage.locator('#load-dataset').isDisabled());
    await recovery.close();
    const datasets = (await (await browser.newContext()).request.get(base + '/api/datasets')).json();
    const catalog = (await datasets).datasets;
    assert.equal(new Set(catalog.map(item => item.id)).size, catalog.length);
    assert(catalog.find(item => item.id === 'european_government_debt_quickstart').supported);
    report.recovery = { staleIncident: true, unavailableCatalog: true, uniqueDatasetIds: true, datasets: catalog.length };
    assert.deepEqual(report.errors, [], 'Browser errors');
    report.passed = true;
  } finally {
    await browser.close();
    await fs.writeFile(path.join(output, 'browser-report.json'), JSON.stringify(report, null, 2));
  }
  console.log(JSON.stringify(report, null, 2));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
