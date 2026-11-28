'use strict';
(() => {
  const root = document.getElementById('incident-analysis');
  if (!root) throw new Error('Incident analysis container is missing.');
  const $ = id => root.querySelector(`#${id}`);
  let current = null;
  let savedId = null;
  let dirty = false;
  let busy = false;
  const displayedModes = new Set();
  const storage = {
    get() { try { return localStorage.getItem('signal-sense-incident'); } catch { return null; } },
    set(id) { try { localStorage.setItem('signal-sense-incident', id); } catch { /* Server save remains successful. */ } }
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
  function message(text) { $('notice').textContent = text || ''; $('notice').hidden = !text; }
  function clearResults() {
    displayedModes.clear();
    for (const id of ['statistics', 'diagnosis', 'timeline']) $(id).replaceChildren(node('p', 'No results for this input yet.', 'empty'));
    $('mode').textContent = 'No analysis yet';
  }
  async function request(path, options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 75000);
    try {
      const response = await fetch(path, { ...options, signal: controller.signal,
        headers: { 'Content-Type': 'application/json', ...(options.headers || {}) } });
      const body = await response.json().catch(() => null);
      if (!response.ok) throw new Error(body?.message || `Request failed (${response.status}).`);
      return body;
    } finally { clearTimeout(timer); }
  }
  const post = (path, data) => request(path, { method: 'POST', body: JSON.stringify(data) });
  async function task(action) {
    if (busy) return;
    busy = true;
    root.querySelectorAll('button,input,textarea,select').forEach(e => { e.disabled = true; });
    message('Working…');
    try { await action(); }
    catch (error) { message(error.name === 'AbortError' ? 'Analysis took too long. Try again.' : error.message || 'The service could not be reached.'); }
    finally {
      busy = false;
      root.querySelectorAll('button,input,textarea,select').forEach(e => { e.disabled = false; });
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
  }
  async function refreshIncidents(selected = savedId) {
    const incidents = await request('/api/incidents');
    $('incident').replaceChildren(new Option('Choose an incident…', ''));
    for (const item of incidents) $('incident').add(new Option(`${item.id} — ${item.title}`, item.id));
    if (selected) $('incident').value = selected;
  }
  function list(parent, title, values) {
    if (!values?.length) return;
    parent.append(node('h3', title));
    const ul = node('ul');
    for (const value of values) ul.append(node('li', value));
    parent.append(ul);
  }
  function renderStatistics(result) {
    if (!result) return;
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
    for (const item of result.observations || []) {
      box.append(node('p', item.statement || item.description), node('div', (item.evidenceIds || []).join(' · '), 'refs'));
    }
    list(box, 'Data limitations', [...(result.dataQuality?.missingFields || []), ...(result.dataQuality?.issues || []).map(issue => `${issue.sourceId}: ${issue.description}`)]);
    $('timeline').replaceChildren();
    for (const item of result.timeline || []) {
      const entry = node('div', null, 'timeline-item');
      const date = new Date(item.timestamp);
      entry.append(node('time', Number.isNaN(date.getTime()) ? item.timestamp : date.toLocaleString()),
        node('div', item.label || item.description), node('div', (item.evidenceIds || []).join(' · '), 'refs'));
      $('timeline').append(entry);
    }
    if (!result.timeline?.length) $('timeline').append(node('p', 'No timestamped evidence.', 'empty'));
  }
  function renderDiagnosis(result) {
    if (!result) return;
    labelMode(result);
    const box = $('diagnosis'); box.replaceChildren();
    const winner = result.rootCause || result.hypotheses?.find(h => h.id === result.rootCauseHypothesisId)?.title;
    box.append(node('div', result.status === 'insufficient_data' ? 'More evidence is needed.' : `Best-supported explanation: ${winner || 'See hypotheses below.'}`, 'summary'), node('p', result.explanation));
    for (const hypothesis of result.hypotheses || []) {
      const item = node('article', null, 'hypothesis');
      item.append(node('h3', `${hypothesis.id} · ${hypothesis.title}`));
      if (hypothesis.rationale) item.append(node('p', hypothesis.rationale));
      item.append(node('div', `Support: ${(hypothesis.supportingEvidenceIds || []).join(', ') || 'none'}`, 'refs'),
        node('div', `Counter-evidence: ${(hypothesis.contradictingEvidenceIds || []).join(', ') || 'none'}`, 'refs'));
      if (hypothesis.rejectionReason) item.append(node('p', hypothesis.rejectionReason));
      list(item, 'Missing information', hypothesis.missingInformation);
      box.append(item);
    }
    list(box, 'Uncertainty', result.uncertainty);
    for (const step of result.evidenceChain || []) box.append(node('p', step.statement), node('div', step.evidenceIds.join(' · '), 'refs'));
  }
  async function save() {
    if (!current) throw new Error('Load a sample or import data first.');
    if (savedId && !dirty) return savedId;
    const data = inputData();
    if (!data.title) throw new Error('Enter an incident title before saving.');
    const incident = await post('/api/incidents', { title: data.title, symptoms: data.symptoms,
      initialHypothesis: data.initialHypothesis, evidence: data.evidence || [], sources: data.sources || [] });
    fill({ ...data, incidentId: incident.id }, incident.id, incident.revision);
    storage.set(incident.id);
    await refreshIncidents();
    return incident.id;
  }
  $('sample').onclick = () => task(async () => {
    fill((await request('/api/samples/vip-churn')).data);
    message('Synthetic VIP churn sample loaded. Save & analyze to calculate its result.');
  });
  $('file').onchange = event => {
    const file = event.target.files[0]; if (!file) return;
    task(async () => {
      if (file.size > 900000) throw new Error('Choose a file smaller than 900 KB.');
      const content = await file.text();
      const result = await post('/api/imports', { format: file.name.toLowerCase().endsWith('.csv') ? 'csv' : 'json', content });
      fill(result.data); message('File imported. Enter a title, then save & analyze.');
    });
  };
  $('load').onclick = () => task(async () => {
    const id = $('incident').value; if (!id) throw new Error('Choose a saved incident.');
    const incident = await request(`/api/incidents/${encodeURIComponent(id)}`);
    fill({ incidentId: incident.id, title: incident.title, symptoms: incident.symptoms,
      initialHypothesis: incident.initialHypothesis, evidence: incident.evidence, sources: incident.sources }, incident.id, incident.revision);
    const result = await request(`/api/incidents/${encodeURIComponent(id)}/analysis`);
    renderStatistics(result.statistics); renderDiagnosis(result.diagnosis);
    message('Saved incident loaded. Only results for its current revision are shown.');
  });
  $('save').onclick = () => task(async () => { const id = await save(); message(`Saved as ${id}.`); });
  $('analyze').onclick = () => task(async () => {
    const id = await save();
    clearResults();
    const outcomes = await Promise.allSettled([
      post('/api/statistics', { data: { incidentId: id } }),
      post('/api/predictions', { data: { incidentId: id } })
    ]);
    if (outcomes[0].status === 'fulfilled') renderStatistics(outcomes[0].value);
    if (outcomes[1].status === 'fulfilled') renderDiagnosis(outcomes[1].value);
    const errors = outcomes.filter(result => result.status === 'rejected').map(result => result.reason.message);
    message(errors.length ? errors.join(' ') : `Analysis saved for ${id}. You can reload this incident later.`);
  });
  for (const id of ['title', 'symptoms', 'hypothesis', 'payload']) $(id).addEventListener('input', () => {
    if (!current) return;
    dirty = true; clearResults();
    $('save').textContent = savedId ? 'Save as new incident' : 'Save incident';
    if (savedId) message('Edited input will be saved as a new incident. The original stays in your saved list.');
  });
  task(async () => {
    let readinessMessage = '';
    try {
      const readiness = await request('/api/health/ready');
      const mode = readiness.components?.python?.mode;
      $('service-state').textContent = mode === 'mock' ? 'Services ready · demo mode'
        : mode === 'live' ? 'Services ready · computed analysis' : 'Services ready · mode not reported';
    } catch (error) {
      $('service-state').textContent = 'Services not ready';
      readinessMessage = 'Readiness check failed: ' + (error.message || 'Service unavailable.');
    }
    await refreshIncidents(storage.get());
    message(readinessMessage || 'Load the VIP churn sample or choose a saved incident to begin.');
  });
})();
