'use strict';
/* Connected workspace. Incident calculations and persistence belong to the Java API. */
(() => {
  const $ = id => document.getElementById(id);
  const all = selector => [...document.querySelectorAll(selector)];
  const base = document.body.dataset.base || '/';
  const cases = new Map();
  let datasets = [], starters = [], datasetFormat = 'all', datasetSearch = '', datasetSort = 'name';
  let nextCursor = null, pageLoading = false, listReady = false;
  let selected = null, query = '', kind = 'all', view = 'overview', listError = null;
  function node(tag, text, className) { const el = document.createElement(tag); if (text != null) el.textContent = String(text); if (className) el.className = className; return el; }
  function button(text, action, className = 'secondary') { const el = node('button', text, className); el.type = 'button'; el.dataset.action = action; return el; }
  const records = c => (c.evidence || []).length + (c.sources || []).reduce((sum, source) => sum + (source.records || []).length, 0);
  const names = {overview:'Overview',investigations:'Investigations',statistics:'Statistics',predictions:'Predictions',sources:'Data sources','incident-analysis':'Analyze incident'};
  function toast(message) { $('toast').textContent = message; $('toast').classList.add('visible'); clearTimeout(toast.timer); toast.timer = setTimeout(() => $('toast').classList.remove('visible'), 3500); }
  function notice(message, retry = false) { const el = $('workspace-notice'); el.replaceChildren(); el.hidden = !message; if (message) el.append(node('span',message)); if (retry) el.append(button('Retry connection', 'refresh')); }
  async function get(path, onResponse) {
    const controller = new AbortController(), timer = setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(base + path.replace(/^\//,''), {headers:{Accept:'application/json'},signal:controller.signal});
      const body = await response.json().catch(() => null);
      if (!response.ok) { const error = new Error(body?.message || `Request failed (${response.status}).`); error.requestId = body?.requestId || response.headers.get('X-Request-Id'); throw error; }
      if (onResponse) onResponse(response);
      return body;
    } finally { clearTimeout(timer); }
  }
  function errorText(error) { return (error.name === 'AbortError' ? 'The server did not respond in time.' : error.message || 'Could not reach the project API.') + (error.requestId ? ' Request ID: '+error.requestId : ''); }
  function list() { return [...cases.values()].sort((a,b) => String(b.updatedAt || '').localeCompare(String(a.updatedAt || '')) || a.id.localeCompare(b.id)); }
  function empty(title, description) { const el = node('div', null, 'empty-state'); el.append(node('h3',title),node('p',description)); el.append(button('New incident','new'),button('Explore financial examples','show-starters')); return el; }
  function card(c) {
    const card = node('article',null,'case-card'+(selected?.id===c.id?' active':''));
    const open = node('button',null,'case-open'); open.type='button'; open.dataset.caseId=c.id;
    const top=node('span',null,'case-top');top.append(node('span','◇','sector-icon mint'),node('span',c.id),node('span','↗','case-menu'));
    open.append(top,node('strong',c.title,'case-name'),node('span',(c.symptoms||[]).join(' · ')||'No symptoms recorded.','case-summary'));
    const stats=node('span',null,'connected-case-meta');stats.append(node('span',records(c)+' records'),node('span',(c.sources||[]).length+' structured sources'),node('span','Revision '+c.revision));open.append(stats);
    const foot=node('div',null,'case-footer');const stamp=new Date(c.updatedAt);foot.append(node('span',Number.isNaN(stamp.getTime())?'Saved case':stamp.toLocaleString('en-GB')));
    card.append(open,foot);return card;
  }
  function renderDatasets() {
    const visible = datasets.filter(item => (datasetFormat === 'all' || item.format === datasetFormat)
      && `${item.file} ${item.id} ${(item.columns || []).join(' ')}`.toLowerCase().includes(datasetSearch));
    visible.sort((a,b) => datasetSort === 'rows' ? (b.rows || 0) - (a.rows || 0) || a.file.localeCompare(b.file)
      : datasetSort === 'format' ? a.format.localeCompare(b.format) || a.file.localeCompare(b.file) : a.file.localeCompare(b.file));
    $('dataset-count').textContent = `${visible.length} of ${datasets.length} datasets`;
    all('[data-format]').forEach(el => el.setAttribute('aria-pressed', String(el.dataset.format === datasetFormat)));
    const library = $('dataset-library'); library.replaceChildren();
    for (const item of visible) {
      const card = node('article', null, 'dataset-card');
      const top = node('div', null, 'dataset-card-top');
      top.append(node('span', item.format.toUpperCase(), 'file-format format-'+item.format), node('span', item.file.startsWith('synthetic_') ? 'Synthetic finance data' : 'Project dataset', 'dataset-origin'));
      const heading = item.file.replace(/\.[^.]+$/, '').replace(/^synthetic_/, '').replace(/[_-]+/g, ' ');
      card.append(top, node('h3', heading.charAt(0).toUpperCase()+heading.slice(1)), node('p', item.file, 'dataset-filename'));
      const meta = node('div', null, 'dataset-card-meta');
      meta.append(node('span', `${Number(item.rows || 0).toLocaleString('en-GB')} records`), node('span', `${(item.columns || []).length} columns`), node('span', `${Math.max(1, Math.ceil((item.sizeBytes ?? item.size_bytes ?? 0)/1024))} KB`));
      card.append(meta);
      const columns = node('details', null, 'dataset-columns');columns.append(node('summary','Preview columns'));
      columns.append(node('p', (item.columns || []).join(' · ') || 'No readable columns.'));card.append(columns);
      if (!item.supported) card.append(node('p',item.reason || 'This format is not available for analysis.','dataset-warning'));
      const use = button(item.supported ? 'Use dataset →' : 'Not available','use-dataset','primary');use.dataset.datasetId=item.id;use.disabled=!item.supported;card.append(use);library.append(card);
    }
    if (!visible.length) { const box=node('div',null,'empty-state');box.append(node('h3','No datasets match this view.'),node('p','Try another format or search for a different file or column.'),button('Clear filters','clear-dataset-filters'));library.append(box); }
  }
  async function loadCatalog() {
    const status=$('dataset-library-status');status.hidden=true;$('dataset-library').setAttribute('aria-busy','true');
    try { const body=await get('/api/datasets');if(!Array.isArray(body?.datasets))throw Error('Dataset catalog returned an unexpected response.');datasets=body.datasets;renderDatasets(); }
    catch(error){status.hidden=false;status.textContent='Dataset library is unavailable. '+errorText(error)+' Use Refresh library to retry.';if(!datasets.length)$('dataset-library').replaceChildren();}
    finally{$('dataset-library').setAttribute('aria-busy','false');}
  }
  async function loadStarters() {
    try {
      const body=await get('/samples/finance-scenarios.json');starters=body.scenarios || [];
      const target=$('starter-cases');target.replaceChildren();
      starters.forEach((scenario,index)=>{
        const card=node('article',null,'case-card starter-card');const top=node('div',null,'case-top');top.append(node('span',String(index+1).padStart(2,'0'),'sector-icon '+(index===1?'blue':index===2?'lilac':'mint')),node('span',scenario.tag));
        card.append(top,node('h3',scenario.title),node('p',scenario.description),node('span',`${records(scenario.data)} records · ${(scenario.data.sources||[]).length} sources · Synthetic input`,'starter-card-meta'));
        const use=button('Explore scenario →','scenario','scenario-button');use.dataset.scenarioId=scenario.id;card.append(use);target.append(card);
      });
    }catch(error){$('starter-cases').replaceChildren(node('p','The starter cases could not be loaded. Refresh this page to try again.','empty-state'));}
  }
  async function useStarter(id) {
    const scenario=starters.find(item=>item.id===id);if(!scenario)return;
    try {const api=await bridge();navigate('incident-analysis');await api.loadInput(scenario.data,'this synthetic scenario');}
    catch(error){notice(errorText(error),true);}
  }
  async function useDataset(id) {
    try {const api=await bridge();navigate('incident-analysis');await api.loadDataset(id);}
    catch(error){notice(errorText(error),true);}
  }
  function sourceGroups() {
    const groups=new Map();
    const add=(id,name,count,caseId)=>{if(!groups.has(id))groups.set(id,{id,name,count:0,cases:new Set()});const s=groups.get(id);s.count+=count;s.cases.add(caseId);};
    for(const c of cases.values()){for(const s of c.sources||[])add(s.id,s.name||s.id,(s.records||[]).length,c.id);for(const e of c.evidence||[])add(e.source,e.source,1,c.id);}return [...groups.values()];
  }
  function render() {
    const loaded=list(), sources=sourceGroups();
    $('metric-cases').textContent=listReady?String(loaded.length):'—';$('metric-records').textContent=listReady?String(loaded.reduce((sum,c)=>sum+records(c),0)):'—';$('metric-sources').textContent=listReady?String(sources.length):'—';
    $('metric-page-note').textContent=!listReady?'Waiting for the saved-case list':nextCursor?'Loaded cases only · more pages available':'All listed cases loaded';
    $('metric-selected').textContent=selected?.title||'No case selected';$('metric-revision').textContent=selected?'Revision '+selected.revision+' · '+selected.id:'Load a saved case to inspect its revision';
    $('loaded-case-count').textContent=loaded.length;
    const matching=loaded.filter(c=>(c.title+' '+c.id+' '+(c.symptoms||[]).join(' ')).toLowerCase().includes(query)&&(kind==='all'||kind==='sources'&&(c.sources||[]).length||kind==='evidence'&&!(c.sources||[]).length));
    $('case-count').textContent=matching.length;
    for(const [id,items] of [['recent-cases',loaded.slice(0,3)],['case-cards',matching]]){
      const target=$(id);target.replaceChildren(...items.map(card));if(!items.length)target.append(empty(!listReady?'Saved cases are not available yet.':'No matching saved investigations.',listError?'Retry the connection. Cached entries, when present, are not silently replaced with demo data.':'Create a case, load the VIP sample, or choose a dataset to begin.'));
    }
    $('more-cases').hidden=!nextCursor;$('more-cases').disabled=pageLoading;$('case-page-note').textContent=nextCursor?'More cases are available. Counts cover loaded pages only.':listReady?'End of the loaded case list.':'';
    $('source-count').textContent=sources.length+' source labels';$('source-list').replaceChildren(...sources.map(s=>{const row=node('article',null,'source-row');const text=node('div');text.append(node('h3',s.name),node('p',s.count+' records across '+s.cases.size+' loaded cases · source ID '+s.id));row.append(node('span','◇','sector-icon mint'),text,node('span','Stored input','pill green'));return row;}));if(!sources.length)$('source-list').append(empty('No stored sources yet.','Sources appear after a case is saved with evidence or structured records.'));
  }
  async function loadCases(append = false) {
    if(pageLoading)return;pageLoading=true;render();
    try{
      const previous=append?nextCursor:null;let cursor=null;
      const response=await get('/api/incidents'+(previous?'?after='+encodeURIComponent(previous):''),r=>{cursor=r.headers.get('X-Next-Cursor')||null;});
      if(!Array.isArray(response)||response.some(c=>!c||typeof c.id!=='string'||typeof c.title!=='string'||!Number.isInteger(c.revision)))throw Error('The incident API returned an unexpected response.');
      if(cursor&&cursor===previous)throw Error('The incident API repeated the pagination cursor. Refresh the list to continue.');
      if(!append)cases.clear();response.forEach(c=>cases.set(c.id,c));if(selected&&(!cases.has(selected.id)||selected.revision>=cases.get(selected.id).revision))cases.set(selected.id,selected);
      nextCursor=cursor;listReady=true;listError=null;notice('');
    }catch(error){listError=error;notice('Saved cases could not be loaded. '+errorText(error),true);}finally{pageLoading=false;render();}
  }
  async function refreshHealth() {
    const target=$('connection-status');
    try{const health=await get('/api/health/ready');const mode=health.components?.python?.mode;target.classList.remove('unavailable');target.querySelector('span').textContent=health.status!=='UP'?'Services not ready':mode==='live'?'Live analysis service':mode==='mock'?'Mock service · canned results':'Analysis mode unreported';}
    catch{target.classList.add('unavailable');target.querySelector('span').textContent='Services unavailable · retry Refresh';}
  }
  const analysisViews=new Set(['statistics','predictions','incident-analysis']);
  function route(){const hash=location.hash.slice(1);if(names[hash])return hash;return location.pathname.endsWith('/statistics')?'statistics':location.pathname.endsWith('/predictions')?'predictions':names[document.body.dataset.page]?document.body.dataset.page:'overview';}
  function navigate(next, push = true) {
    view=names[next]?next:'overview';
    for(const name of ['overview','investigations','sources'])$(name+'-view').hidden=view!==name;
    $('incident-analysis').hidden=!analysisViews.has(view);
    all('[data-nav]').forEach(el=>{const on=el.dataset.nav===view;el.classList.toggle('active',on);if(on)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current');});
    $('breadcrumb').textContent=names[view];$('page-title').textContent={overview:'Your evidence. A clearer explanation.',investigations:'Saved questions. Traceable answers.',statistics:'Measure the supplied evidence.',predictions:'Compare competing explanations.',sources:'Sources behind your investigations.','incident-analysis':'From an incident to an explanation.'}[view];
    $('page-subtitle').textContent=analysisViews.has(view)?'Load, save and analyze records using the project API. Results are tied to their stored revision.':'Actual saved input from the project backend. Counts cover the loaded pages.';
    $('new-investigation').hidden=false;
    if(push){const path=location.protocol==='file:'?'#'+view:view==='overview'?base:view==='statistics'||view==='predictions'?base+view:base+'#'+view;history.pushState({view},'',path);}
    if(view==='statistics'||view==='predictions'){const heading=$('connected-'+view+'-title');heading?.focus({preventScroll:true});}
  }
  async function bridge(){const api=window.SignalSenseAnalysis;if(!api)throw Error('The analysis interface is not ready. Refresh this page.');await api.ready;return api;}
  async function openCase(id){try{const api=await bridge();navigate('incident-analysis');await api.load(id);}catch(error){notice(errorText(error),true);}}
  async function newCase(){try{const api=await bridge();navigate('incident-analysis');await api.newIncident();}catch(error){notice(errorText(error),true);}}
  function method(){const dialog=$('dialog');$('dialog-content').replaceChildren(node('h2','How this workspace uses your backend'),node('p','Cases and source records come from /api/incidents. Dataset selection and imports are normalized by the analytics service. Statistics and predictions are requested using the saved incident ID.'),node('p','Appending records increments the case revision. Previous analysis is cleared and only results for the current stored revision are shown. Source reliability and prediction accuracy are not invented by the interface.'),node('p','The service mode is reported explicitly. A mock response is a labelled fixture. Optional AI wording does not change the measured verdict.'));$('dialog-content').firstChild.id='dialog-title';dialog.showModal();}
  document.addEventListener('click',event=>{
    const target=event.target.closest('button,a');if(!target)return;
    if(target.dataset.nav){if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;event.preventDefault();navigate(target.dataset.nav);return;}
    if(target.hasAttribute('data-open-incident-analysis')){event.preventDefault();navigate('incident-analysis');return;}
    if(target.dataset.caseId){openCase(target.dataset.caseId);return;}
    const action=target.dataset.action;
    if(target.hasAttribute('data-refresh-cases')||action==='refresh'){loadCases();refreshHealth();loadCatalog();bridge().then(api=>api.refresh()).catch(error=>notice(errorText(error),true));}
    if(action==='new')newCase();
    if(action==='show-starters'){navigate('overview');$('starter-cases').scrollIntoView({behavior:'smooth',block:'center'});}
    if(action==='finance-datasets'){datasetFormat='all';datasetSearch='synthetic_';$('dataset-search').value=datasetSearch;renderDatasets();navigate('sources');}
    if(action==='scenario')useStarter(target.dataset.scenarioId);
    if(action==='use-dataset')useDataset(target.dataset.datasetId);
    if(action==='refresh-datasets')loadCatalog();
    if(action==='clear-dataset-filters'){datasetFormat='all';datasetSearch='';$('dataset-search').value='';renderDatasets();}
    if(target.dataset.format){datasetFormat=target.dataset.format;renderDatasets();}
  });
  $('new-investigation').addEventListener('click',newCase);$('more-cases').addEventListener('click',()=>loadCases(true));
  $('search').addEventListener('input',e=>{query=e.target.value.toLowerCase();render();});$('case-kind').addEventListener('change',e=>{kind=e.target.value;render();});
  $('dataset-search').addEventListener('input',e=>{datasetSearch=e.target.value.toLowerCase();renderDatasets();});
  $('dataset-sort').addEventListener('change',e=>{datasetSort=e.target.value;renderDatasets();});
  $('help').addEventListener('click',method);$('sidebar-method').addEventListener('click',method);document.querySelector('.close-dialog').addEventListener('click',()=>$('dialog').close());
  document.addEventListener('signal:incident',event=>{selected=event.detail.incident||null;if(selected)cases.set(selected.id,selected);render();});
  document.addEventListener('signal:service',event=>{const target=$('connection-status');target.querySelector('span').textContent=event.detail.label;target.classList.toggle('unavailable',!event.detail.ready);});
  window.addEventListener('popstate',()=>navigate(route(),false));window.addEventListener('hashchange',()=>navigate(route(),false));
  $('footer-data-label').textContent='Connected records · analysis mode labelled in results';
  navigate(route(),false);render();
  if(location.protocol==='file:'){notice('Open this workspace through the running Java app (Docker default: http://localhost:18080). A file preview cannot access the project API.');return;}
  loadCases();refreshHealth();loadCatalog();loadStarters();
})();
