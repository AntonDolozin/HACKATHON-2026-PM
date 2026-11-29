async function verifyMichaelaUi(fs, vm, root) {
  const results = [];
  const assert = (name, condition) => { if (!condition) throw Error(name); results.push(name); };
  const landing = await fs.readFile(root + '/src/main/resources/static/js/app.js', 'utf8');
  const analysis = await fs.readFile(root + '/src/main/resources/static/js/analysis.js', 'utf8');
  const templates = await Promise.all([
    fs.readFile(root + '/src/main/resources/templates/index.html', 'utf8'),
    fs.readFile(root + '/src/main/resources/templates/analysis.html', 'utf8')
  ]);

  for (const scenario of ['live', 'mock', 'unknown', 'down', 'offline']) {
    const node = { textContent: '' }; let finished;
    const context = vm.createContext({ document: { getElementById() { return node; } },
      AbortController: class { constructor() { this.signal = {}; } abort() {} },
      setTimeout() { return 1; }, clearTimeout() { finished = true; },
      fetch: async () => { if (scenario === 'offline') throw Error('offline'); return { ok: scenario !== 'down', json: async () => ({ status: scenario === 'down' ? 'DOWN' : 'UP', components: { python: { mode: scenario } } }) }; } });
    vm.runInContext(landing, context);
    for (let i = 0; i < 15 && !finished; i++) await Promise.resolve();
    assert('Homepage handles ' + scenario + ' without claiming the dashboard is computed', node.textContent.includes('illustrative') &&
      (scenario !== 'mock' || node.textContent.includes('mock mode')) &&
      (scenario !== 'unknown' || node.textContent.includes('not reported')) &&
      (scenario !== 'offline' || node.textContent.includes('could not be checked')));
  }

  const nodes = new Map();
  function element(id) {
    if (!nodes.has(id)) nodes.set(id, { id, textContent: '', value: '', hidden: false, disabled: false, children: [], handlers: {},
      append(...values) { this.children.push(...values); }, replaceChildren(...values) { this.children = [...values]; },
      addEventListener(type, handler) { this.handlers[type] = handler; }, add(value) { this.children.push(value); },
      setAttribute(name, value) { this[name] = value; }, querySelector(selector) { return element(selector.slice(1)); },
      querySelectorAll() { return [...nodes.values()].filter(item => ['button', 'input', 'textarea', 'select'].includes(item.tagName)); } });
    return nodes.get(id);
  }
  const requestLog = [];
  let confirmAnswer = true;
  let forceCreateError = false;
  let simulateRevisionRace = false;
  let simulateMissingAnalysis = false;
  let savedOutsideFirstPage = false;
  const sample = { data: { title: 'Synthetic churn sample', symptoms: ['Closures increased'], initialHypothesis: { title: 'Gateway disruption' }, evidence: [], sources: [] } };
  const stats = { meta: { mode: 'live' }, dataQuality: { inputCount: 0 }, sources: [], observations: [], timeline: [] };
  const diagnosis = { meta: { mode: 'live' }, status: 'insufficient_data', hypotheses: [], explanation: 'More evidence needed.', uncertainty: [], evidenceChain: [] };
  const bodyResponse = (data, status = 200, requestId = 'ui-test-request') => ({ ok: status >= 200 && status < 300, status,
    headers: { get: name => name === 'X-Request-Id' ? requestId : name === 'X-Next-Cursor' && Array.isArray(data) && data[0]?.id === 'INC-2' ? 'test-next-cursor' : null }, json: async () => data });
  const sandbox = {
    document: { getElementById: element, createElement: tag => ({ tag, textContent: '', children: [], append(...values) { this.children.push(...values); } }), querySelectorAll() { return []; } },
    AbortController: class { constructor() { this.signal = {}; } abort() {} }, setTimeout() { return 1; }, clearTimeout() {},
    Option: class { constructor(text, value) { this.textContent = text; this.value = value; } },
    window: { confirm() { return confirmAnswer; } },
    localStorage: { getItem() { throw Error('denied'); }, setItem() { throw Error('denied'); } },
    fetch: async (path, options = {}) => {
      requestLog.push({ path, options });
      if (path === '/api/health/ready') return bodyResponse({ status: 'UP', components: { redis: { status: 'UP' }, python: { status: 'UP', mode: 'live' } } });
      if (path === '/api/incidents' && options.method === 'POST') return forceCreateError
        ? bodyResponse({ code: 'INVALID_REQUEST', message: 'Incident title rejected.', details: [{ field: 'title', message: 'is too long' }], requestId: 'REQ-UI-42' }, 400, 'REQ-UI-42')
        : bodyResponse({ id: 'INC-2', revision: 1, title: 'Synthetic churn sample' }, 201);
      if (path === '/api/incidents') return bodyResponse(savedOutsideFirstPage
        ? [{ id: 'INC-1', title: 'First-page incident', revision: 1 }]
        : [{ id: 'INC-2', title: 'Synthetic churn sample', revision: 1 }]);
      if (path === '/api/incidents?after=test-next-cursor') return bodyResponse([{ id: 'INC-3', title: 'Next page', revision: 1 }]);
      if (path === '/api/incidents/INC-2' && !path.endsWith('/analysis')) return bodyResponse({ id: 'INC-2', revision: simulateRevisionRace ? 2 : 1, title: 'Synthetic churn sample', symptoms: ['Closures increased'], initialHypothesis: { title: 'Gateway disruption' }, evidence: [], sources: [] });
      if (path === '/api/incidents/INC-2/analysis') return bodyResponse({ incidentId: 'INC-2', revision: 1, statistics: simulateMissingAnalysis ? null : stats, diagnosis: simulateMissingAnalysis ? null : diagnosis });
      if (path === '/api/samples/vip-churn') return bodyResponse(sample);
      if (path === '/api/datasets') return bodyResponse({ datasets: [{ id: 'claims', file: 'claims.csv', format: 'csv',
        supported: true, reason: null, sizeBytes: 100, rows: 60, columns: ['amount', 'is_fraud'] }] });
      if (path === '/api/datasets/request') return bodyResponse({ data: { title: 'Dataset review: claims',
        symptoms: ['60 of 60 rows sampled for tabular profiling.', 'Outcome column: is_fraud.'], evidence: [],
        sources: [{ id: 'dataset', name: 'claims', description: 'dataset:claims;rows=1/60;target=is_fraud;timestamp=synthetic',
          records: [{ id: 'S-0001', timestamp: '2026-01-01T00:00:00Z', amount: 10, is_fraud: 0 }] }] } });
      if (path === '/api/imports') return bodyResponse(sample);
      if (path === '/api/statistics') return bodyResponse(stats);
      if (path === '/api/predictions') return bodyResponse(diagnosis);
      return bodyResponse({ code: 'INVALID_REQUEST', message: 'Validation failed.', details: [{ field: 'title', message: 'must not be blank' }], requestId: 'REQ-UI-42' }, 400, 'REQ-UI-42');
    }
  };
  const context = vm.createContext(sandbox);
  const startupAt = analysis.lastIndexOf('  task(async () => {');
  const source = analysis.slice(0, startupAt) + 'globalThis.ui={renderStatistics,renderDiagnosis,clearResults,storage};\nglobalThis.startup=' + analysis.slice(startupAt).trimStart();
  vm.runInContext(source, context);
  await context.startup;
  const ui = context.ui;
  ui.renderStatistics({ ...stats, observations: [{ id: 'P1', metric: 'height~weight', description: 'Replicated association: height and weight', evidenceIds: ['ROW-1'] }] });
  const relationshipGroup = element('statistics').children.find(item => item.tag === 'details');
  assert('Relationships have a distinct visible section', relationshipGroup && relationshipGroup.open && relationshipGroup.children[0].textContent.includes('Relationships between columns'));
  assert('Relationships disclose independent checking and avoid causal claims', relationshipGroup.children.some(item => item.className === 'hint' && item.textContent.includes('do not establish a cause')));
  ui.renderStatistics({ ...stats, observations: [{ id: 'E1', metric: 'signal~price', description: 'Exploratory small-sample association', evidenceIds: ['ROW-1'] }] });
  const preliminaryGroup = element('statistics').children.find(item => item.tag === 'details');
  assert('Small-sample relationships are visibly separate from replicated pairs', preliminaryGroup && preliminaryGroup.open && preliminaryGroup.children[0].textContent.includes('small sample'));
  assert('Small-sample findings disclose the absence of independent confirmation', preliminaryGroup.children.some(item => item.className === 'hint' && item.textContent.includes('no independent confirmation')));
  ui.renderDiagnosis({ ...diagnosis, status: 'insufficient_data', rootCause: null,
    uncertainty: ['Tabular association profiling only: no predictor fitted.', 'Small sample: 8 rows; preliminary tests only.'],
    hypotheses: [{ id: 'H1', title: 'signal is associated with price', score: 1 }] });
  assert('Small-sample hypothesis gets a preliminary conclusion and visible warning', element('diagnosis').children[0].textContent.includes('Preliminary finding') && element('diagnosis').children.some(item => item.className === 'result-warning'));
  const longRefs = Array.from({ length: 300 }, (_, i) => `ROW-${i + 1}`);
  ui.renderStatistics({ ...stats, observations: [{ id: 'S1', description: 'Age summary', evidenceIds: longRefs }] });
  const summaryGroup = element('statistics').children.find(item => item.tag === 'details');
  assert('Large statistics groups are collapsed initially', summaryGroup && !summaryGroup.open && summaryGroup.children[0].textContent.includes('Numeric summaries'));
  const referenceDetails = summaryGroup.children[1].children[0].children.find(item => item.tag === 'details');
  assert('All 300 evidence references remain accessible behind a counted disclosure', referenceDetails.children[0].textContent.includes('300 records') && referenceDetails.children[1].textContent.includes('ROW-300'));
  ui.renderDiagnosis({ ...diagnosis, status: 'completed', rootCause: 'mileage is associated with price',
    explanation: 'Provider wording can differ.', uncertainty: ['Tabular association profiling only: no predictor fitted.'],
    hypotheses: [{ id: 'H1', title: 'mileage is associated with price', score: .65 }] });
  assert('Dataset profiles keep association wording even with provider explanations', element('diagnosis').children.some(item => item.textContent.includes('Strongest measured association')));
  assert('Dataset profiles disclose that predictive accuracy was not measured', element('diagnosis').children.some(item => item.textContent.includes('Predictive accuracy has not been measured')));
  ui.renderDiagnosis({ ...diagnosis, status: 'insufficient_data', rootCause: null, hypotheses: [],
    explanation: 'No independent explanatory attribute cleared the checks.',
    uncertainty: ['Tabular association profiling only: no predictor fitted.',
      'Outcome summary: 29 of 40 recorded incidents were fatal; 11 were non-fatal.',
      'Calendar context: year is a time coordinate.',
      'Outcome-linked field: fatalities describes the outcome.'] });
  assert('Outcome-linked inputs get a concrete conclusion instead of a generic placeholder', element('diagnosis').children[0].textContent.includes('no independent explanatory factor'));
  assert('Dataset outcome counts are visible without opening technical details', element('diagnosis').children.some(item => item.className === 'result-context' && item.textContent.includes('29 of 40')));
  const roles = element('diagnosis').children.find(item => item.tag === 'details' && item.children[0].textContent.includes('input fields'));
  assert('Calendar context and outcome-linked fields have a visible interpretation', roles && roles.open && roles.children.some(item => item.textContent.includes('fatalities')));
  const profile = { ...diagnosis, status: 'completed', rootCause: 'duration is associated with deposit',
    uncertainty: ['Tabular association profiling only: no predictor fitted.', 'Prediction timing: duration is unavailable before a call.'],
    hypotheses: [{ id: 'H1', title: 'duration is associated with deposit', rationale: 'Measured relation.', score: .45, supportingEvidenceIds: ['A'] }],
    evidenceChain: [{ step: 1, statement: 'Measured relation.', evidenceIds: ['A'] }] };
  ui.renderDiagnosis(profile);
  assert('Prediction timing warnings remain visible outside collapsed details', element('diagnosis').children.some(item => item.className === 'result-warning'));
  assert('Duplicate rationale is not repeated as an evidence chain', !element('diagnosis').children.some(item => item.tag === 'details' && item.children[0].textContent.includes('Evidence chain')));
  ui.renderDiagnosis({ ...profile, evidenceChain: [{ step: 1, statement: 'Measured relation.', evidenceIds: ['A', 'EXTRA'] }] });
  assert('Evidence steps with additional references are preserved', element('diagnosis').children.some(item => item.tag === 'details' && item.children[0].textContent.includes('Evidence chain')));
  const descendants = item => typeof item === 'string' ? [] : [item, ...(item.children || []).flatMap(descendants)];
  const textOf = item => typeof item === 'string' ? item : (item.textContent || '') + (item.children || []).map(textOf).join('');
  const richResult = { ...profile, rootCause: 'x81 is associated with financial distress',
    meta: { mode: 'live', llm: 'groq' },
    explanation: 'Conclusion: **x81 is associated with financial distress**. Confidence: **not available**. Code: `x81`. <img src=x onerror=alert(1)>',
    hypotheses: [{ ...profile.hypotheses[0], title: 'x81 is associated with financial distress', score: .792 }] };
  const unchangedResult = JSON.stringify(richResult);
  ui.renderDiagnosis(richResult);
  const rendered = element('diagnosis');
  const explanation = rendered.children.find(item => item.tag === 'details' && item.children[0].textContent === 'Full explanation');
  assert('Full provider explanation is preserved in a closed disclosure', explanation && !explanation.open && textOf(explanation).includes('Confidence: not available'));
  assert('Inline bold and code are rendered without exposing Markdown markers', descendants(explanation).some(item => item.tag === 'strong' && item.textContent.includes('x81')) && descendants(explanation).some(item => item.tag === 'code' && item.textContent === 'x81') && !textOf(explanation).includes('**'));
  assert('Provider HTML remains inert text instead of becoming image/script nodes', textOf(explanation).includes('<img src=x onerror=alert(1)>') && !descendants(explanation).some(item => ['img', 'script'].includes(item.tag)));
  assert('Anonymous feature headings retain the original column code', rendered.children.some(item => item.tag === 'article' && item.children[0].textContent.includes('Feature x81')));
  assert('Missing feature definitions are disclosed instead of invented', rendered.children.some(item => item.className === 'feature-key' && textOf(item).includes('their business meaning is unknown')));
  assert('Rendering preserves the entire analysis payload and evidence references', JSON.stringify(richResult) === unchangedResult && descendants(rendered).some(item => item.textContent?.includes('Example records: A')));
  ui.renderDiagnosis({ ...richResult, rootCause: 'mileage is associated with price', hypotheses: [{ id: 'H1', title: 'mileage is associated with price', score: .65 }] });
  assert('Readable feature names are kept and do not receive an anonymous-column warning', !element('diagnosis').children.some(item => item.className === 'feature-key') && element('diagnosis').children[0].textContent.includes('mileage'));
  ui.clearResults();
  assert('Readiness reports the live mode', element('service-state').textContent.includes('live computed analysis'));
  assert('Unavailable browser storage does not interrupt server-backed workflow', ui.storage.get() === null && ui.storage.set('INC-1') === undefined);
  assert('Dataset catalog is offered with supported files', element('dataset').children.some(item => item.value === 'claims'));
  element('dataset').value = 'claims';
  element('dataset').handlers.change();
  assert('Outcome columns follow the selected dataset', element('dataset-target').children.some(item => item.value === 'is_fraud'));
  element('dataset-target-kind').value = 'categorical';
  await element('load-dataset').handlers.click();
  assert('Explicit outcome type is sent to Java', requestLog.some(request => request.path === '/api/datasets/request' && JSON.parse(request.options.body).targetKind === 'categorical'));
  assert('Dataset sample is loaded through Java and fills the editor', requestLog.some(request => request.path === '/api/datasets/request') && element('title').value === 'Dataset review: claims');
  ui.renderStatistics({ ...stats, observations: [] });
  const emptyRelationships = element('statistics').children.find(item => item.tag === 'details' && /relationships/i.test(item.children[0].textContent));
  assert('Empty relationship results explain the sample requirement and saved-result refresh', emptyRelationships && emptyRelationships.open && emptyRelationships.children.some(item => item.textContent.includes('Re-analyze')));

  assert('Startup loads incident list from Java', requestLog.some(request => request.path === '/api/incidents'));
  assert('More incidents control is visible when the API offers another page', !element('more-incidents').hidden);
  await element('more-incidents').handlers.click();
  assert('More incidents follow the cursor and keep earlier choices', requestLog.some(request => request.path === '/api/incidents?after=test-next-cursor') && element('incident').children.some(item => item.value === 'INC-2') && element('incident').children.some(item => item.value === 'INC-3') && element('more-incidents').hidden);

  await element('sample').handlers.click();
  assert('Sample control calls Java and fills the editor', requestLog.some(request => request.path === '/api/samples/vip-churn') && element('title').value === sample.data.title);
  element('payload').value = JSON.stringify({ data: { title: 'Payload title', symptoms: ['Payload symptom'], initialHypothesis: { title: 'Payload hypothesis' }, evidence: [], sources: [] } });
  element('payload').handlers.input();
  assert('JSON editor and visible title/symptom/hypothesis fields stay synchronized', element('title').value === 'Payload title' && element('symptoms').value === 'Payload symptom' && element('hypothesis').value === 'Payload hypothesis');
  savedOutsideFirstPage = true;
  await element('save').handlers.click();
  assert('Saved incident beyond the first page remains selected and available', element('incident').value === 'INC-2' && element('incident').children.some(item => item.value === 'INC-2'));
  savedOutsideFirstPage = false;
  assert('Save control persists to Java and reports ID/revision', requestLog.some(request => request.path === '/api/incidents' && request.options.method === 'POST') && element('notice').textContent.includes('INC-2') && element('notice').textContent.includes('revision 1'));
  await element('analyze').handlers.click();
  assert('Analyze runs both Java operations using incidentId envelope', requestLog.some(request => request.path === '/api/statistics' && JSON.parse(request.options.body).data.incidentId === 'INC-2') && requestLog.some(request => request.path === '/api/predictions' && JSON.parse(request.options.body).data.incidentId === 'INC-2'));
  assert('Analysis refreshes the persisted current-revision snapshot', requestLog.some(request => request.path === '/api/incidents/INC-2/analysis') && element('notice').textContent.includes('Analysis saved for INC-2'));
  simulateRevisionRace = true;
  await element('analyze').handlers.click();
  assert('Revision changes during analysis clear the returned older results', element('mode').textContent === 'No analysis yet' && element('notice').textContent.includes('changed during analysis'));
  simulateRevisionRace = false;

  element('incident').value = 'INC-2';
  simulateMissingAnalysis = true;
  await element('load').handlers.click();
  assert('Missing current-revision results explain outdated analysis and offer re-analysis', element('notice').textContent.includes('may be outdated') && element('notice').textContent.includes('re-analyze'));
  simulateMissingAnalysis = false;
  await element('load').handlers.click();
  assert('Saved incident load restores its input and stored analysis', element('title').value === 'Synthetic churn sample' && element('mode').textContent.includes('Computed'));
  element('title').value = 'Edited title';
  element('title').handlers.input();
  confirmAnswer = false;
  const sampleCalls = requestLog.filter(request => request.path === '/api/samples/vip-churn').length;
  await element('sample').handlers.click();
  assert('Dirty input is preserved when replacement is declined', requestLog.filter(request => request.path === '/api/samples/vip-churn').length === sampleCalls && element('title').value === 'Edited title');
  confirmAnswer = true;
  const fileControl = element('file');
  fileControl.files = [{ name: 'input.json', size: 12, async text() { return '{"data":{}}'; } }];
  await fileControl.handlers.change({ target: fileControl });
  assert('Import sends file format and contents through Java and clears the file control', requestLog.some(request => request.path === '/api/imports' && JSON.parse(request.options.body).format === 'json') && fileControl.value === '' && element('title').value === sample.data.title);
  element('title').value = 'Edited before rejected save'; element('title').handlers.input();
  forceCreateError = true;
  await element('save').handlers.click();
  assert('Server validation error and request ID are visible', element('notice').textContent.includes('Incident title rejected') && element('notice').textContent.includes('title: is too long') && element('notice').textContent.includes('REQ-UI-42'));

  ui.clearResults(); ui.renderDiagnosis({ status: 'insufficient_data', meta: { mode: 'mock' }, hypotheses: [] });
  assert('A diagnosis-only mock result is clearly labelled', element('mode').textContent === 'Demo · canned response');
  ui.clearResults(); ui.renderDiagnosis({ status: 'insufficient_data', meta: { mode: 'live' }, hypotheses: [] });
  assert('A diagnosis-only live result is explicitly labelled', element('mode').textContent === 'Computed · transparent rules');
  ui.clearResults(); ui.renderDiagnosis({ status: 'insufficient_data', hypotheses: [] });
  assert('Missing mode metadata is never presented as live', element('mode').textContent === 'Analysis mode not reported');
  ui.clearResults(); ui.renderStatistics({ meta: { mode: 'live' }, observations: [], timeline: [] }); ui.renderDiagnosis({ status: 'insufficient_data', meta: { mode: 'mock' }, hypotheses: [] });
  assert('Mixed-mode results are identified for re-analysis', element('mode').textContent.includes('Mixed analysis modes'));
  ui.clearResults();
  assert('Clearing results resets all output sections and mode state', element('mode').textContent === 'No analysis yet' && ['statistics', 'diagnosis', 'timeline'].every(id => element(id).children.length === 1));

  assert('Templates contain no dead hash or legacy overview-hash links', templates.every(html => !/<a\b[^>]*href=["']#|<a\b[^>]*href=["']index\.html#/i.test(html)));
  assert('Analysis navigation points to connected page routes', templates[1].includes('href="/statistics"') && templates[1].includes('href="/predictions"'));
  assert('Illustrative search and sector filters update the visible collection and empty state', templates[0].includes("$('#search').addEventListener('input', renderCards)") && templates[0].includes("$('#sector').addEventListener('change', renderCards)") && templates[0].includes("$('#empty-state').hidden = filtered.length > 0"));
  assert('Watchlist is locally persisted and exposes its selected state and live count', templates[0].includes('localStorage.setItem(WATCHLIST_KEY') && templates[0].includes("setAttribute('aria-pressed', saved.has(current.id))") && templates[0].includes("$('#watch-count').textContent = saved.size"));
  assert('Export contains a timestamp and only the active evidence filter', templates[0].includes("'Exported: ' + new Date().toLocaleString()") && templates[0].includes('VISIBLE EVIDENCE TRAIL') && templates[0].includes('evidenceFilter === \'all\''));
  assert('Dialogs close on backdrop and return focus to their opener', templates[0].includes("if (e.target === $('#dialog')) closeDialog()") && templates[0].includes("addEventListener('close'") && templates[0].includes('dialogTrigger.focus()'));
  assert('Overview history navigation restores its active local view', templates[0].includes("window.addEventListener('popstate'") && templates[0].includes('routeView()'));
  assert('Homepage exposes a prominent link to the connected product', templates[0].includes('id="analyze-incident-cta"') && templates[0].indexOf('id="analyze-incident-cta"') < templates[0].indexOf('id="overview-view"'));
  assert('Homepage does not execute the analysis-only script', !/<script[^>]+src=["'][^"']*analysis\.js/.test(templates[0]));
  return { passed: results.length, checks: results };
}

module.exports = verifyMichaelaUi;
if (require.main === module) {
  verifyMichaelaUi(require('node:fs/promises'), require('node:vm'), require('node:path').resolve(__dirname, '..'))
    .then(result => console.log(JSON.stringify(result, null, 2)))
    .catch(error => { console.error(error.stack || error.message); process.exitCode = 1; });
}
