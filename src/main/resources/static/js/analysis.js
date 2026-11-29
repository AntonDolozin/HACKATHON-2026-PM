'use strict';
(() => {
  const root = document.getElementById('incident-analysis');
  if (!root) throw new Error('Incident analysis container is missing.');
  if (!document.getElementById('workspace-main')) root.hidden = false;
  const $ = id => root.querySelector(`#${id}`);
  let current = null;
  let savedId = null;
  let savedRevision = null;
  let lastStatistics = null;
  let lastDiagnosis = null;
  let dirty = false;
  let busy = false;
  let incidentCursor = null;
  const catalog = new Map();
  const incidentIds = new Set();
  const displayedModes = new Set();
  const base = document.body.dataset.base || '/';
  function emit(name, detail) { document.dispatchEvent(new CustomEvent(name, { detail })); }
  function announceIncident(data, id, revision) {
    emit('signal:incident', { incident: id ? { ...data, id, revision } : null });
  }
  function updateMutationControls() {
    const canAppend = !!savedId && !dirty && !busy;
    if ($('view-results')) $('view-results').disabled = busy || !(lastStatistics || lastDiagnosis);
    for (const id of ['append-evidence', 'append-source']) if ($(id)) $(id).disabled = !canAppend;
    if ($('refresh-analysis')) $('refresh-analysis').disabled = busy || !savedId;
    if ($('export-analysis')) $('export-analysis').disabled = busy || !current;
    if ($('mutation-hint')) $('mutation-hint').textContent = canAppend
      ? `New records will be appended to ${savedId}, revision ${savedRevision}. Stored analysis will be invalidated.`
      : 'Save or load a case first. Edited input must be saved before appending records.';
  }
  const storage = {
    get() { try { return localStorage.getItem('signal-sense-incident'); } catch { return null; } },
    set(id) { try { localStorage.setItem('signal-sense-incident', id); } catch { /* Server save remains successful. */ } },
    clear() { try { localStorage.removeItem('signal-sense-incident'); } catch { /* Storage is optional. */ } }
  };
  function labelMode(result) {
    displayedModes.add(result.meta?.mode || 'unknown');
    $('mode').textContent = displayedModes.size > 1 ? 'Mixed analysis modes — rerun both analyses'
      : displayedModes.has('mock') ? 'Demo · canned response'
      : displayedModes.has('live') ? 'Computed · transparent rules' : 'Analysis mode not reported';
  }

  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text !== undefined && text !== null) element.textContent = String(text);
    if (className) element.className = className;
    return element;
  }
  // Render the provider's supported inline formatting as DOM nodes, never as HTML.
  function formattedText(tag, text, className) {
    const element = node(tag, null, className);
    const value = String(text ?? '');
    const tokens = /\*\*([^*]+)\*\*|__([^_]+)__|`([^`]+)`/g;
    let offset = 0;
    for (const match of value.matchAll(tokens)) {
      element.append(value.slice(offset, match.index));
      element.append(node(match[3] !== undefined ? 'code' : 'strong', match[1] ?? match[2] ?? match[3]));
      offset = match.index + match[0].length;
    }
    element.append(value.slice(offset));
    return element;
  }
  function featureLabel(text) {
    return String(text ?? '').replace(/\bx\d+\b/gi, (code, offset, original) =>
      /(?:feature|column)\s$/i.test(original.slice(0, offset)) ? code : `feature ${code}`)
      .replace(/^feature /, 'Feature ');
  }
  function message(text) { $('notice').textContent = text || ''; $('notice').hidden = !text; }
  function clearResults() {
    lastStatistics = null;
    lastDiagnosis = null;
    displayedModes.clear();
    for (const id of ['statistics', 'diagnosis', 'timeline']) $(id).replaceChildren(node('p', 'No results for this input yet.', 'empty'));
    $('mode').textContent = 'No analysis yet';
  }
  function apiError(body, response) {
    const detail = (body?.details || []).map(item => item.field ? `${item.field}: ${item.message}` : item.message).filter(Boolean).join(' ');
    const requestId = body?.requestId || response.headers?.get?.('X-Request-Id');
    return [body?.message || `Request failed (${response.status}).`, detail, requestId ? `Request ID: ${requestId}` : ''].filter(Boolean).join(' ');
  }
  async function request(path, options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 75000);
    try {
      const { onResponse, ...fetchOptions } = options;
      const response = await fetch(base + path.replace(/^\//, ''), { ...fetchOptions, signal: controller.signal,
        headers: { 'Content-Type': 'application/json', ...(options.headers || {}) } });
      const body = await response.json().catch(() => null);
      if (!response.ok) {
        const error = new Error(apiError(body, response));
        error.status = response.status;
        throw error;
      }
      if (onResponse) onResponse(response);
      return body;
    } finally { clearTimeout(timer); }
  }
  const post = (path, data) => request(path, { method: 'POST', body: JSON.stringify(data) });
  async function task(action) {
    if (busy) return;
    busy = true;
    root.querySelectorAll('button,input,textarea,select').forEach(e => { e.disabled = true; });
    message('Working…');
    try { return await action(); }
    catch (error) { message(error.name === 'AbortError' ? 'Analysis took too long. Try again.' : error.message || 'The service could not be reached.'); }
    finally {
      busy = false;
      root.querySelectorAll('button,input,textarea,select').forEach(e => { e.disabled = false; });
      updateDatasetControls();
      updateMutationControls();
    }
  }
  function inputData() {
    let parsed;
    try { parsed = JSON.parse($('payload').value); }
    catch { throw new Error('The input JSON is not valid. Load a sample or import a supported file.'); }
    if (!parsed?.data || typeof parsed.data !== 'object' || Array.isArray(parsed.data)) throw new Error('The input needs a data object.');
    const data = parsed.data;
    data.title = $('title').value.trim();
    data.symptoms = $('symptoms').value.split('\n').map(value => value.trim()).filter(Boolean);
    const title = $('hypothesis').value.trim();
    if (title) data.initialHypothesis = { ...(data.initialHypothesis || {}), title };
    else delete data.initialHypothesis;
    return data;
  }
  function fill(data, id = null, revision = null) {
    current = data;
    savedId = id;
    savedRevision = revision;
    dirty = !id;
    $('title').value = data.title || '';
    $('symptoms').value = (data.symptoms || []).join('\n');
    $('hypothesis').value = data.initialHypothesis?.title || '';
    $('payload').value = JSON.stringify({ data }, null, 2);
    $('revision').textContent = id ? `${id} · revision ${revision}` : 'Unsaved input';
    $('save').textContent = 'Save incident';
    const records = (data.sources || []).reduce((sum, source) => sum + source.records.length, 0);
    $('input-summary').textContent = `${data.sources?.length || 0} sources · ${records} source records · ${data.evidence?.length || 0} evidence items`;
    clearResults();
    updateMutationControls();
    announceIncident(data, id, revision);
  }
  async function loadIncidentPage(after = null) {
    let next = null;
    const path = after ? `/api/incidents?after=${encodeURIComponent(after)}` : '/api/incidents';
    const incidents = await request(path, { onResponse(response) {
      next = response.headers?.get?.('X-Next-Cursor') || null;
    } });
    for (const item of incidents) {
      if (incidentIds.has(item.id)) continue;
      incidentIds.add(item.id);
      $('incident').add(new Option(`${item.id} — ${item.title}`, item.id));
    }
    incidentCursor = next;
    $('more-incidents').hidden = !incidentCursor;
  }
  async function refreshIncidents(selected = savedId) {
    $('incident').replaceChildren(new Option('Choose an incident…', ''));
    incidentIds.clear();
    incidentCursor = null;
    $('more-incidents').hidden = true;
    await loadIncidentPage();
    // A just-saved or restored incident can lie beyond the first page.
    if (selected && !incidentIds.has(selected)) {
      try {
        const item = await request(`/api/incidents/${encodeURIComponent(selected)}`);
        incidentIds.add(item.id);
        $('incident').add(new Option(`${item.id} — ${item.title}`, item.id));
      } catch (error) {
        if (error.status !== 404) throw error;
        if (storage.get() === selected) storage.clear();
      }
    }
    $('incident').value = selected && incidentIds.has(selected) ? selected : '';
  }
  $('more-incidents').addEventListener('click', () => task(async () => {
    if (!incidentCursor) return;
    await loadIncidentPage(incidentCursor);
    message('More saved incidents loaded.');
  }));
  function list(parent, title, values) {
    if (!values?.length) return;
    parent.append(node('h3', title));
    const ul = node('ul');
    for (const value of values) ul.append(node('li', value));
    parent.append(ul);
  }
  function disclosure(title, className = '') {
    const details = node('details', null, `result-details ${className}`);
    details.append(node('summary', title));
    return details;
  }
  function references(parent, ids, title = 'Evidence') {
    const unique = [...new Set(ids || [])];
    if (!unique.length) return;
    if (unique.length <= 8) {
      const refs = node('div', null, 'refs'); refs.append(node('span', title + ': '));
      for (const id of unique) { const link = node('button', id, 'evidence-ref'); link.type = 'button'; link.dataset.evidenceRef = id; refs.append(link); }
      parent.append(refs);
      return;
    }
    const details = disclosure(`${title} · ${unique.length} records`);
    const refs = node('div', null, 'refs reference-list');
    for (const id of unique) { const link = node('button', id, 'evidence-ref'); link.type = 'button'; link.dataset.evidenceRef = id; refs.append(link); }
    details.append(refs);
    parent.append(details);
  }
  function renderStatistics(result) {
    if (!result) return;
    lastStatistics = result;
    labelMode(result);
    const box = $('statistics'); box.replaceChildren();
    box.append(node('div', result.dataQuality?.inputCount ?? 0, 'count'), node('p', 'input records', 'hint'));
    if (result.sources?.length) {
      const table = node('table');
      const head = node('tr'); head.append(node('th', 'Source'), node('th', 'Records')); table.append(head);
      for (const source of result.sources) {
        const row = node('tr'); row.append(node('td', source.id), node('td', source.recordCount)); table.append(row);
      }
      box.append(table);
    }
    const groups = new Map();
    for (const item of result.observations || []) {
      const group = /^E\d+$/.test(item.id || '') ? 'Preliminary relationships · small sample'
        : /^[PC]\d+$/.test(item.id || '') ? 'Relationships between columns'
        : item.kind === 'anomaly' ? 'Unusual readings'
        : /^S\d+$/.test(item.id || '') ? 'Numeric summaries'
        : item.kind === 'data_quality' ? 'Data quality details' : 'Other measured observations';
      if (!groups.has(group)) groups.set(group, []);
      groups.get(group).push(item);
    }
    if (current?.sources?.some(source => source.description?.startsWith('dataset:'))
        && !groups.has('Relationships between columns') && !groups.has('Preliminary relationships · small sample')) {
      const count = current.sources.reduce((total, source) => total + source.records.length, 0);
      groups.set(count < 60 ? 'Preliminary relationships · small sample' : 'Relationships between columns', []);
    }
    const relationships = [];
    for (const [title, items] of groups) {
      const details = disclosure(`${title} · ${items.length}`);
      if (title === 'Preliminary relationships · small sample') {
        details.open = true;
        details.append(node('p', 'Small-sample mode uses the full sample with exact or permutation tests and a correction for all tested pairs. These findings are preliminary; there is no independent confirmation set.', 'hint'));
        if (!items.length) details.append(node('p', 'No pair cleared the checks. At least 5 usable distinct rows, varying values and 2 records per category are needed. Re-analyze to refresh saved results.', 'hint'));
      }
      if (title === 'Relationships between columns') {
        details.open = true;
        if (!items.length) details.append(node('p', 'No independently checked pairs are included in this result. Larger samples use separate discovery and confirmation rows; smaller samples use preliminary full-sample tests. Weak or inconsistent relationships are filtered. Re-analyze to refresh saved results.', 'hint'));
        details.append(node('p', 'Pairs across all eligible columns, checked on separate rows with a correction for multiple tests. These relationships do not establish a cause or explain the selected outcome by themselves.', 'hint'));
      }
      if (title === 'Unusual readings') details.append(node('p', 'Values outside a statistical range are unusual readings, not automatically errors or causes.', 'hint'));
      const isRelationship = title === 'Relationships between columns' || title === 'Preliminary relationships · small sample';
      if (isRelationship) {
        const charts = window.SignalSenseCharts?.render(items, current);
        if (charts) details.append(charts);
      }
      const content = node('div', null, 'observation-list');
      for (const item of items) {
        const row = node('article', null, 'observation');
        row.append(node('p', item.statement || item.description));
        references(row, item.evidenceIds);
        content.append(row);
      }
      if (isRelationship && items.length) {
        const measurements = disclosure(`Measurements and record references · ${items.length} pairs`);
        measurements.append(content); details.append(measurements);
      } else details.append(content);
      if (title === 'Relationships between columns' || title === 'Preliminary relationships · small sample') relationships.push(details);
      else box.append(details);
    }
    // Put measured relationships first, including their explicit empty state.
    box.prepend(...relationships);
    list(box, 'Data limitations', [...(result.dataQuality?.missingFields || []), ...(result.dataQuality?.issues || []).map(issue => `${issue.sourceId}: ${issue.description}`)]);
    const timeline = result.timeline || [];
    $('timeline').replaceChildren();
    const timelineEntry = item => {
      const entry = node('div', null, 'timeline-item');
      const date = new Date(item.timestamp);
      entry.append(node('time', Number.isNaN(date.getTime()) ? item.timestamp : date.toLocaleString()),
        node('div', item.label || item.description), node('div', (item.evidenceIds || []).join(' · '), 'refs'));
      return entry;
    };
    if (timeline.length >= 6) {
      // Keep chronological order down each column; an odd count leaves the
      // extra entry in the left column.
      const split = Math.ceil(timeline.length / 2);
      const columns = node('div', null, 'timeline-columns');
      for (const items of [timeline.slice(0, split), timeline.slice(split)]) {
        const column = node('div', null, 'timeline-column');
        for (const item of items) column.append(timelineEntry(item));
        columns.append(column);
      }
      $('timeline').append(columns);
    } else {
      for (const item of timeline) $('timeline').append(timelineEntry(item));
    }
    if (!timeline.length) $('timeline').append(node('p', 'No timestamped evidence.', 'empty'));
  }
  function renderDiagnosis(result) {
    if (!result) return;
    lastDiagnosis = result;
    labelMode(result);
    const box = $('diagnosis'); box.replaceChildren();
    const winner = result.rootCause || result.hypotheses?.find(h => h.id === result.rootCauseHypothesisId)?.title;
    const profile = result.uncertainty?.some(item => item.startsWith('Tabular association profiling only:'))
      || result.explanation?.startsWith('Tabular association profile');
    const smallSampleNote = result.uncertainty?.find(item => item.startsWith('Small sample:'));
    const hypotheses = result.hypotheses || [];
    const lead = hypotheses.find(h => h.id === result.rootCauseHypothesisId) || hypotheses[0];
    const unresolved = result.status === 'insufficient_data';
    const status = node('p', unresolved ? (smallSampleNote ? 'Preliminary result' : 'No supported final conclusion') : profile ? 'Measured relationship' : 'Explanation supported by the supplied evidence', 'prediction-status');
    box.append(status);
    box.append(node('div', result.status === 'insufficient_data'
      ? (profile ? (result.hypotheses?.some(h => h.score != null)
          ? (smallSampleNote ? 'Preliminary finding from a small sample.' : 'Measured associations found; no single stable leader.')
          : result.uncertainty?.some(item => item.startsWith('Outcome-linked field:'))
            ? 'Conclusion: no independent explanatory factor passed the checks.'
            : 'Conclusion: more information is needed for the selected outcome.') : 'More evidence is needed.')
      : `${profile ? 'Strongest measured association' : 'Best-supported explanation'}: ${featureLabel(winner) || 'See hypotheses below.'}`, 'summary'));
    if (profile) box.append(node('p', 'Association profile only. Predictive accuracy has not been measured.', 'result-context'));
    const meaning = node('section', null, 'prediction-takeaway');
    meaning.append(node('h4', 'What this means'));
    const association = lead?.title?.split(' is associated with ');
    meaning.append(node('p', profile && association?.length === 2
      ? `In these records, ${featureLabel(association[0])} and ${featureLabel(association[1])} vary together. This does not show that changing one changes the other.${unresolved ? ' This finding still needs confirmation.' : ''}`
      : unresolved ? 'The supplied evidence does not support choosing one explanation yet. Review the reasons and missing information below.'
      : 'This is the explanation best supported by the supplied records. Compare its supporting evidence with any counter-evidence below.'));
    meaning.append(node('strong', 'Next step'));
    meaning.append(node('p', profile
      ? smallSampleNote ? 'Add more independent records and run again before acting on this finding.'
        : unresolved ? 'Check the selected outcome and the missing information below, then add relevant records.'
        : 'Check what the columns mean and validate this relationship on new records.'
      : 'Review the supporting and opposing records before choosing an action.'));
    box.append(meaning);
    if (smallSampleNote) box.append(node('p', smallSampleNote, 'result-warning'));
    const outcomeSummary = result.uncertainty?.find(item => item.startsWith('Outcome summary:'));
    if (outcomeSummary) box.append(node('p', outcomeSummary, 'result-context'));
    const roles = (result.uncertainty || []).filter(item => item.startsWith('Calendar context:') || item.startsWith('Outcome-linked field:'));
    if (roles.length) {
      const interpretation = disclosure('How the input fields were interpreted');
      interpretation.open = true;
      for (const role of roles) interpretation.append(node('p', role));
      box.append(interpretation);
    }
    const anonymous = profile ? [...new Set((result.hypotheses || []).flatMap(h => h.title?.match(/\bx\d+\b/gi) || []))] : [];
    if (anonymous.length) {
      const key = node('aside', null, 'feature-key');
      key.append(node('strong', 'About the column names'));
      key.append(node('p', `${anonymous.join(', ')} are original column codes. Descriptions are not included in this input; their business meaning is unknown.`));
      box.append(key);
    }
    if (result.explanation) {
      const explanation = disclosure('Full explanation');
      // An unresolved analysis must show its concrete conclusion/reason immediately.
      explanation.open = result.status === 'insufficient_data';
      if (result.meta?.llm && !['none', 'stub'].includes(result.meta.llm))
        explanation.append(node('p', 'AI-assisted wording of the measured result. The measurements and selected conclusion are unchanged.', 'hint'));
      explanation.append(formattedText('p', result.explanation, 'explanation-copy'));
      box.append(explanation);
    }
    for (const warning of result.uncertainty || []) {
      if (warning.startsWith('Prediction timing:') || warning.startsWith('Mixed measurement scales:')) box.append(node('p', warning, 'result-warning'));
    }
    const alternatives = disclosure(`Other findings and explanations · ${Math.max(0, hypotheses.length - 1)}`, 'prediction-alternatives');
    for (const hypothesis of hypotheses) {
      const item = node('article', null, 'hypothesis');
      const isLead = hypothesis === lead;
      const verdict = hypothesis.verdict === 'rejected' ? 'Not supported' : hypothesis.verdict === 'confirmed' ? 'Passed the reported checks' : hypothesis.verdict === 'open' ? 'Needs confirmation' : 'Review the evidence';
      item.append(node('p', `${isLead ? unresolved ? 'Leading candidate' : 'Leading finding' : 'Alternative'} · ${verdict}`, 'hypothesis-label'));
      item.append(node('h4', `${hypothesis.id} · ${featureLabel(hypothesis.title)}`));
      if (profile && typeof hypothesis.score === 'number' && Number.isFinite(hypothesis.score)) {
        item.append(node('p', `Effect size: ${hypothesis.score.toFixed(3)} / 1 (not prediction accuracy)`, 'effect-size'));
        item.append(node('p', 'Describes the measured relationship, not the chance that an outcome will happen.', 'hint'));
      }
      if (profile) {
        const details = disclosure('Measurement details and evidence');
        if (hypothesis.rationale) details.append(node('p', hypothesis.rationale));
        references(details, hypothesis.supportingEvidenceIds, 'Example records');
        references(details, hypothesis.contradictingEvidenceIds, 'Counter-evidence');
        list(details, 'Missing information', hypothesis.missingInformation);
        item.append(details);
      } else {
        if (hypothesis.rationale) item.append(node('p', hypothesis.rationale));
        references(item, hypothesis.supportingEvidenceIds, 'Support');
        references(item, hypothesis.contradictingEvidenceIds, 'Counter-evidence');
        list(item, 'Missing information', hypothesis.missingInformation);
      }
      if (hypothesis.rejectionReason) item.append(node('p', hypothesis.rejectionReason));
      if (isLead) box.append(item); else alternatives.append(item);
    }
    if (hypotheses.length > 1) box.append(alternatives);
    const limitations = disclosure('Method and limitations');
    list(limitations, 'Uncertainty', (result.uncertainty || []).filter(item => !item.startsWith('Prediction timing:')));
    box.append(limitations);
    const steps = (result.evidenceChain || []).filter(step => !(result.hypotheses || []).some(hypothesis =>
      hypothesis.rationale === step.statement && (step.evidenceIds || []).every(id =>
        [...(hypothesis.supportingEvidenceIds || []), ...(hypothesis.contradictingEvidenceIds || [])].includes(id))));
    if (steps.length) {
      const chain = disclosure(`Evidence chain · ${steps.length} steps`);
      for (const step of steps) {
        chain.append(node('p', step.statement)); references(chain, step.evidenceIds);
      }
      box.append(chain);
    }
  }
  async function save() {
    if (!current) throw new Error('Load a sample or import data first.');
    if (savedId && !dirty) return { id: savedId, created: false };
    const data = inputData();
    if (!data.title) throw new Error('Enter an incident title before saving.');
    const incident = await post('/api/incidents', { title: data.title, symptoms: data.symptoms,
      initialHypothesis: data.initialHypothesis, evidence: data.evidence || [], sources: data.sources || [] });
    fill({ ...data, incidentId: incident.id }, incident.id, incident.revision);
    storage.set(incident.id);
    try { await refreshIncidents(incident.id); }
    catch (error) {
      $('incident').add(new Option(`${incident.id} — ${incident.title}`, incident.id));
      $('incident').value = incident.id;
      message(`Incident ${incident.id} was saved, but the saved list could not refresh: ${error.message}`);
    }
    return { id: incident.id, created: true, revision: incident.revision };
  }
  function confirmReplace(label) {
    return !dirty || window.confirm(`Replace the unsaved edits with ${label}?`);
  }
  async function loadIncident(id) {
    const incident = await request(`/api/incidents/${encodeURIComponent(id)}`);
    fill({ incidentId: incident.id, title: incident.title, symptoms: incident.symptoms,
      initialHypothesis: incident.initialHypothesis, evidence: incident.evidence, sources: incident.sources }, incident.id, incident.revision);
    storage.set(incident.id);
    const result = await request(`/api/incidents/${encodeURIComponent(id)}/analysis`);
    if (result.revision !== incident.revision) {
      clearResults();
      message(`Incident ${id} changed while loading. Reload its latest revision before interpreting results.`);
      return;
    }
    renderStatistics(result.statistics); renderDiagnosis(result.diagnosis);
    if (!result.statistics && !result.diagnosis) {
      message(`Loaded ${incident.id} · revision ${incident.revision}. No current-revision analysis is stored; it may be outdated or not yet run. Use Save & run to re-analyze.`);
    } else {
      message(`Saved incident ${incident.id} · revision ${incident.revision} loaded. Showing only results stored for this revision.`);
    }
  }
  $('sample').addEventListener('click', () => task(async () => {
    if (!confirmReplace('the sample')) return;
    fill((await request('/api/samples/vip-churn')).data);
    message('Synthetic VIP churn sample loaded. Save & run to calculate its result.');
  }));
  function datasetLabel(item) {
    const shape = `${item.rows ?? 0} rows · ${(item.columns || []).length} columns`;
    return `${item.id} · ${shape}${item.supported ? '' : ' · unsupported'}`;
  }
  function updateDatasetControls() {
    const readable = [...catalog.values()].some(item => item.supported);
    $('dataset').disabled = busy || !catalog.size;
    $('load-dataset').disabled = busy || !readable;
    const selected = catalog.get($('dataset').value);
    $('dataset-target').disabled = busy || !selected?.supported;
    $('dataset-target-kind').disabled = busy || !selected?.supported;
  }
  function fillTargets() {
    $('dataset-target-kind').value = '';
    const item = catalog.get($('dataset').value);
    const target = $('dataset-target');
    target.replaceChildren(new Option('Auto-detect', ''));
    for (const column of item?.columns || []) target.add(new Option(column, column));
    updateDatasetControls();
  }
  async function loadDatasetCatalog() {
    catalog.clear();
    try {
      const body = await request('/api/datasets');
      catalog.clear();
      const select = $('dataset');
      select.replaceChildren(new Option('Choose a dataset…', ''));
      for (const item of body.datasets || []) {
        catalog.set(item.id, item);
        const option = new Option(datasetLabel(item), item.id);
        option.disabled = !item.supported;
        if (item.reason) option.title = item.reason;
        select.add(option);
      }
      if (!catalog.size) select.replaceChildren(new Option('No datasets found in the analytics folder', ''));
      fillTargets();
    } catch (error) {
      $('dataset').replaceChildren(new Option('Dataset catalog unavailable', ''));
      $('dataset').disabled = true;
      $('load-dataset').disabled = true;
    }
  }
  $('dataset').addEventListener('change', fillTargets);
  $('load-dataset').addEventListener('click', () => task(async () => {
    const dataset = $('dataset').value;
    if (!dataset) throw new Error('Choose a dataset first.');
    if (!confirmReplace('the selected dataset sample')) return;
    const target = $('dataset-target').value;
    const targetKind = $('dataset-target-kind').value;
    const body = await post('/api/datasets/request', { dataset, limit: 300, target: target || undefined, targetKind: targetKind || undefined });
    fill(body.data);
    message(`Dataset ${dataset} loaded (${body.data.sources?.[0]?.records?.length || 0} sampled records). Save & run to profile it.`);
  }));
  $('file').addEventListener('change', event => {
    const file = event.target.files[0]; if (!file) return;
    return task(async () => {
      try {
        if (!confirmReplace('the imported file')) return;
        if (file.size > 900000) throw new Error('Choose a file smaller than 900 KB.');
        if (!/\.(json|csv)$/i.test(file.name)) throw new Error('Choose a .json or .csv file.');
        const content = await file.text();
        const result = await post('/api/imports', { format: file.name.toLowerCase().endsWith('.csv') ? 'csv' : 'json', content });
        fill(result.data); message('File imported. Enter a title, then save & analyze.');
      } finally { event.target.value = ''; }
    });
  });
  $('load').addEventListener('click', () => task(async () => {
    const id = $('incident').value; if (!id) throw new Error('Choose a saved incident.');
    if (!confirmReplace('the selected saved incident')) return;
    await loadIncident(id);
  }));
  $('save').addEventListener('click', () => task(async () => {
    const outcome = await save();
    message(outcome.created ? `Saved new incident ${outcome.id} · revision ${outcome.revision}.` : `Incident ${outcome.id} is already saved at its current revision.`);
  }));
  $('analyze').addEventListener('click', () => task(async () => {
    const outcome = await save();
    const id = outcome.id;
    clearResults();
    const outcomes = await Promise.allSettled([
      post('/api/statistics', { data: { incidentId: id } }),
      post('/api/predictions', { data: { incidentId: id } })
    ]);
    if (outcomes[0].status === 'fulfilled') renderStatistics(outcomes[0].value);
    if (outcomes[1].status === 'fulfilled') renderDiagnosis(outcomes[1].value);
    const errors = outcomes.flatMap((result, index) => result.status === 'rejected'
      ? [`${index === 0 ? 'Statistics' : 'Predictions'} failed: ${result.reason.message}`] : []);
    try {
      const [latest, stored] = await Promise.all([
        request(`/api/incidents/${encodeURIComponent(id)}`),
        request(`/api/incidents/${encodeURIComponent(id)}/analysis`)
      ]);
      if (latest.revision !== savedRevision || stored.revision !== savedRevision) {
        clearResults();
        message(`Incident ${id} changed during analysis. Results for the older revision were cleared; load the latest revision and re-analyze.${errors.length ? ` ${errors.join(' ')}` : ''}`);
        return;
      }
      clearResults();
      renderStatistics(stored.statistics); renderDiagnosis(stored.diagnosis);
      announceIncident(latest, latest.id, latest.revision);
      if (!errors.length && (!stored.statistics || !stored.diagnosis)) errors.push('The server did not retain both results for this revision. Missing results are not displayed.');
    } catch (error) {
      clearResults();
      errors.push(`Could not verify the stored revision; results were cleared. ${error.message}`);
    }
    const succeeded = outcomes.filter(result => result.status === 'fulfilled').length;
    message(errors.length ? `${succeeded} of 2 analyses succeeded. ${errors.join(' ')}` : `Analysis saved for ${id} · revision ${$('revision').textContent.split('revision ').pop()}. You can reload this incident later.`);
  }));
  function syncFieldsToPayload() {
    try {
      const parsed = JSON.parse($('payload').value);
      if (!parsed?.data || typeof parsed.data !== 'object' || Array.isArray(parsed.data)) return;
      parsed.data.title = $('title').value.trim();
      parsed.data.symptoms = $('symptoms').value.split('\n').map(value => value.trim()).filter(Boolean);
      const title = $('hypothesis').value.trim();
      if (title) parsed.data.initialHypothesis = { ...(parsed.data.initialHypothesis || {}), title };
      else delete parsed.data.initialHypothesis;
      $('payload').value = JSON.stringify(parsed, null, 2);
    } catch { /* inputData reports malformed JSON when the user saves */ }
  }
  function syncPayloadToFields() {
    try {
      const parsed = JSON.parse($('payload').value);
      if (!parsed?.data || typeof parsed.data !== 'object' || Array.isArray(parsed.data)) return;
      $('title').value = parsed.data.title || '';
      $('symptoms').value = (parsed.data.symptoms || []).join('\n');
      $('hypothesis').value = parsed.data.initialHypothesis?.title || '';
    } catch { /* leave the visible fields intact while the JSON is incomplete */ }
  }
  for (const id of ['title', 'symptoms', 'hypothesis', 'payload']) $(id).addEventListener('input', () => {
    if (id === 'payload') syncPayloadToFields();
    else syncFieldsToPayload();
    if (!current) return;
    dirty = true; clearResults();
    updateMutationControls();
    $('save').textContent = savedId ? 'Save as new incident' : 'Save incident';
    if (savedId) message('Edited input will be saved as a new incident. The original stays in your saved list.');
  });
  async function reloadCurrent() {
    if (!savedId) throw new Error('Load a saved incident first.');
    if (!confirmReplace('the latest saved revision')) return;
    await loadIncident(savedId);
  }
  root.addEventListener('click', event => {
    const link = event.target.closest('[data-evidence-ref]'); if (!link) return;
    const id = link.dataset.evidenceRef;
    let record = (current?.evidence || []).find(item => item.id === id);
    let source = record?.source;
    if (!record) for (const group of current?.sources || []) {
      record = (group.records || []).find(item => item.id === id);
      if (record) { source = group.name || group.id; break; }
    }
    if (!record) { message(`Evidence reference ${id} does not resolve to the loaded input.`); return; }
    let dialog = document.getElementById('record-dialog');
    if (!dialog) { dialog = node('dialog'); dialog.id = 'record-dialog'; dialog.setAttribute('aria-label', 'Original evidence record'); document.body.append(dialog); }
    dialog.replaceChildren(node('h2', id), node('p', source), node('pre', JSON.stringify(record, null, 2), 'original-record'));
    const close = node('button', 'Close record', 'secondary'); close.type = 'button'; close.addEventListener('click', () => dialog.close()); dialog.append(close); dialog.showModal();
  });
  $('new-input')?.addEventListener('click', () => task(async () => {
    if (confirmReplace('a new empty incident')) {
      fill({ title: '', symptoms: [], evidence: [], sources: [] });
      message('New incident. Enter a title and symptoms; add records in the JSON editor or save before appending evidence.');
      $('title').focus();
    }
  }));
  $('refresh-analysis')?.addEventListener('click', () => task(reloadCurrent));
  $('view-results')?.addEventListener('click', () => {
    $('analysis-results').scrollIntoView({behavior:'smooth',block:'start'});
    $('analysis-results').focus({preventScroll:true});
  });
  async function appendRecord(kind, body) {
    if (!savedId || dirty) throw new Error('Save or load an unedited incident before appending records.');
    const id = savedId;
    const updated = await post(`/api/incidents/${encodeURIComponent(id)}/${kind}`, body);
    fill({ incidentId: updated.id, title: updated.title, symptoms: updated.symptoms,
      initialHypothesis: updated.initialHypothesis, evidence: updated.evidence, sources: updated.sources }, updated.id, updated.revision);
    // The append response is authoritative. Old results are cleared even if reloading the list fails.
    storage.set(updated.id);
    try { await refreshIncidents(updated.id); } catch { /* The append has already succeeded. */ }
    message(`Records appended to ${updated.id} · revision ${updated.revision}. Previous analysis was cleared. Run Save & run for this revision.`);
    return updated;
  }
  $('append-evidence-form')?.addEventListener('submit', event => {
    event.preventDefault();
    task(async () => {
      const timestamp = new Date($('evidence-time').value + 'Z');
      if (Number.isNaN(timestamp.getTime())) throw new Error('Enter a valid UTC timestamp.');
      const body = { id: $('evidence-id').value.trim(), source: $('evidence-source').value.trim(),
        timestamp: timestamp.toISOString(), observation: $('evidence-observation').value.trim() };
      const component = $('evidence-component').value.trim();
      if (component) body.component = component;
      await appendRecord('evidence', body);
      event.target.reset();
    });
  });
  $('append-source-form')?.addEventListener('submit', event => {
    event.preventDefault();
    task(async () => {
      let records;
      try { records = JSON.parse($('source-records').value); } catch { throw new Error('Source records must be a valid JSON array.'); }
      if (!Array.isArray(records)) throw new Error('Source records must be an array.');
      const body = { id: $('source-id').value.trim(), records };
      const name = $('source-name').value.trim();
      if (name) body.name = name;
      await appendRecord('sources', body);
      event.target.reset();
    });
  });
  $('export-analysis')?.addEventListener('click', () => {
    try {
      const data = inputData();
      const report = { exportedAt: new Date().toISOString(), incidentId: savedId, revision: savedRevision,
        editedInput: dirty, data, statistics: dirty ? null : lastStatistics, diagnosis: dirty ? null : lastDiagnosis };
      const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }));
      const link = document.createElement('a'); link.href = url;
      link.download = `signal-sense-${savedId || 'unsaved'}-revision-${savedRevision || 'new'}.json`;
      document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      message('Exported the current input and only the results still valid for it.');
    } catch (error) { message(error.message); }
  });
  if (location.protocol === 'file:') {
    $('service-state').textContent = 'Backend connection unavailable';
    message('This file preview cannot connect to saved data. Run the app and open its local server address (Docker default: http://localhost:18080).');
    root.querySelectorAll('button,input,textarea,select').forEach(element => { element.disabled = true; });
    return;
  }
  const ready = task(async () => {
    let readinessMessage = '';
    try {
      const readiness = await request('/api/health/ready');
      const mode = readiness.components?.python?.mode;
      const redis = readiness.components?.redis?.status || 'unknown';
      const python = readiness.components?.python?.status || 'unknown';
      $('service-state').textContent = readiness.status !== 'UP'
        ? `Services unavailable · Redis ${redis} · analytics ${python}`
        : mode === 'mock' ? 'Services ready · mock mode (canned results)'
          : mode === 'live' ? 'Services ready · live computed analysis'
            : 'Services ready · analysis mode unknown';
      emit('signal:service', { ready: readiness.status === 'UP', label: $('service-state').textContent });
    } catch (error) {
      $('service-state').textContent = 'Services not ready';
      emit('signal:service', { ready: false, label: 'Services not ready' });
      readinessMessage = 'Readiness check failed: ' + (error.message || 'Service unavailable.');
    }
    await loadDatasetCatalog();
    const selected = storage.get();
    await refreshIncidents(selected);
    let restored = false;
    if (selected && $('incident').value === selected) {
      try { await loadIncident(selected); restored = true; }
      catch (error) { message(`Could not restore saved incident ${selected}: ${error.message}`); }
    }
    if (!restored && selected && $('incident').value !== selected) {
      message(`Previously selected incident ${selected} is not in the saved list. Choose another incident or load a sample.`);
    } else if (!restored && !selected) message(readinessMessage || 'Load the VIP churn sample or choose a saved incident to begin.');
    else if (!restored && readinessMessage) message(readinessMessage);
  });
  window.SignalSenseAnalysis = {
    ready,
    loadInput: (data, label='the selected input') => task(async () => {
      if (!confirmReplace(label)) return;
      fill(JSON.parse(JSON.stringify(data)));
      message('Synthetic scenario loaded as unsaved input. Inspect the records, then choose Save & run to calculate its result.');
    }),
    loadDataset: id => task(async () => {
      if (!catalog.has(id)) await loadDatasetCatalog();
      const item=catalog.get(id);
      if (!item?.supported) throw new Error('This dataset is not available for analysis. Refresh the catalog and try again.');
      if (!confirmReplace('the selected dataset')) return;
      $('dataset').value=id;fillTargets();
      const response=await post('/api/datasets/request',{dataset:id,limit:300});
      fill(response.data);
      message(`Dataset ${item.file || id} loaded. Review the outcome column or choose Save & run to continue.`);
    }),
    refresh: () => task(async () => {
      await loadDatasetCatalog();
      await refreshIncidents(savedId);
      if (savedId && !dirty) await loadIncident(savedId);
      else message('Saved cases and the dataset catalog were refreshed. Unsaved input was preserved.');
    }),
    load: id => task(async () => { if (confirmReplace('the selected saved incident')) await loadIncident(id); }),
    newIncident: () => task(async () => {
      if (!confirmReplace('a new empty incident')) return;
      fill({ title: '', symptoms: [], evidence: [], sources: [] });
      message('New incident. Enter a title, symptoms and input records, then save it.');
      $('title').focus();
    })
  };
})();
