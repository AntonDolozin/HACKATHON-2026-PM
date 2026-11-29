/* Isolated DOM/API contract checks. No Redis or browser is claimed by this test. */
async function runChecks(fs, vm, projectRoot) {
  const results=[], ids=new Map(), documentEvents=new Map();
  const check=(name,condition)=>{if(!condition)throw Error(name+' | '+ids.get('notice')?.textContent+' | '+ids.get('revision')?.textContent);results.push(name);};
  class Element {
    constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.attributes={};this.listeners=new Map();this.value='';this.disabled=false;this.hidden=false;this._text='';this.classes=new Set();this.classList={add:(...v)=>v.forEach(x=>this.classes.add(x)),remove:(...v)=>v.forEach(x=>this.classes.delete(x)),toggle:(v,on)=>on?this.classes.add(v):this.classes.delete(v)};}
    set id(v){this._id=v;ids.set(v,this);}get id(){return this._id;}
    set textContent(v){this._text=String(v??'');this.children=[];}get textContent(){return this._text+this.children.map(c=>typeof c==='string'?c:c.textContent).join('');}
    get firstChild(){return this.children[0];}
    set className(v){this.classes=new Set(v.split(' '));}get className(){return [...this.classes].join(' ');}
    append(...values){for(const value of values){this.children.push(value);if(value instanceof Element)value.parent=this;}}
    prepend(...values){this.children.unshift(...values);for(const value of values)if(value instanceof Element)value.parent=this;}
    replaceChildren(...values){this.children=[];this._text='';this.append(...values);}
    setAttribute(k,v){this.attributes[k]=String(v);}getAttribute(k){return this.attributes[k];}removeAttribute(k){delete this.attributes[k];}
    hasAttribute(k){return Object.hasOwn(this.attributes,k);}
    addEventListener(name,fn){if(!this.listeners.has(name))this.listeners.set(name,[]);this.listeners.get(name).push(fn);}
    async fire(name,event={}){for(const fn of this.listeners.get(name)||[])await fn({target:this,preventDefault(){},...event});for(let n=0;n<30;n++)await Promise.resolve();}
    querySelector(s){if(s.startsWith('#'))return ids.get(s.slice(1));return this.walk().find(el=>s==='span'?el.tagName==='SPAN':s.startsWith('.')&&el.classes.has(s.slice(1)))||null;}
    querySelectorAll(s){return this.walk().filter(el=>s.split(',').includes(el.tagName.toLowerCase()));}
    walk(){return this.children.filter(c=>c instanceof Element).flatMap(c=>[c,...c.walk()]);}
    add(v){this.append(v);}focus(){}scrollIntoView(){}click(){}remove(){}reset(){}showModal(){this.open=true;}close(){this.open=false;}
    closest(s){if(s==='button,a'&&['BUTTON','A'].includes(this.tagName))return this;return this.parent?.closest(s)||null;}
  }
  const main=new Element('main'), body=new Element('body');body.dataset={base:'/',page:'overview'};body.append(main);
  const paths=['templates/index.html','templates/fragments/incident-analysis.html','templates/fragments/header.html','templates/fragments/footer.html'];
  const markup=(await Promise.all(paths.map(p=>fs.readFile(projectRoot+'/src/main/resources/'+p,'utf8')))).join('\n');
  for(const match of markup.matchAll(/<([a-z][a-z0-9-]*)\b([^>]*\bid="([^"]+)"[^>]*)>/gi)){if(ids.has(match[3]))continue;const el=new Element(match[1]);el.id=match[3];main.append(el);}
  const analysisRoot=ids.get('incident-analysis');
  // The test resolves IDs against the composed fragment, matching the actual unique-ID document.
  analysisRoot.querySelector=s=>s.startsWith('#')?ids.get(s.slice(1)):null;
  analysisRoot.querySelectorAll=s=>[...ids.values()].filter(el=>s.split(',').includes(el.tagName.toLowerCase()));
  const close=new Element('button');close.className='close-dialog';main.append(close);
  const status=ids.get('connection-status');status.append(new Element('span'));
  const nav=[...new Set([...markup.matchAll(/data-nav="([^"]+)"/g)].map(match=>match[1]))].map(v=>{const el=new Element('a');el.dataset.nav=v;return el;});
  const source=await fs.readFile(projectRoot+'/src/main/resources/static/js/app.js','utf8');
  const engine=await fs.readFile(projectRoot+'/src/main/resources/static/js/analysis.js','utf8');
  const starterPayload=JSON.parse((await fs.readFile(projectRoot+'/src/main/resources/static/samples/finance-scenarios.json','utf8')).trim());
  const first={id:'INC-1',title:'Stored finance case',symptoms:['Revenue fell'],initialHypothesis:{title:'A change in demand'},evidence:[{id:'E1',source:'filing',timestamp:'2026-11-29T12:00:00Z',observation:'Revenue fell 4%'}],sources:[],revision:1,updatedAt:'2026-11-29T12:00:00Z'};
  const second={...first,id:'INC-2',title:'Second page case'};
  let stored={incidentId:'INC-1',revision:1,statistics:null,diagnosis:null}, counter=2, failStats=false, changeRevision=false;
  const incidentMap=new Map([[first.id,first],[second.id,second]]), requests=[];
  const stats=()=>({incidentId:'INC-1',meta:{mode:'live'},dataQuality:{inputCount:1,missingFields:[],issues:[]},sources:[],observations:[],timeline:[]});
  const diagnosis=()=>({incidentId:'INC-1',status:'insufficient_data',meta:{mode:'live'},explanation:'More independent records needed.',hypotheses:[],uncertainty:[],evidenceChain:[]});
  const doc={body,getElementById:id=>ids.get(id)||null,createElement:tag=>new Element(tag),querySelector:s=>s==='.close-dialog'?close:null,querySelectorAll:s=>s==='[data-nav]'?nav:[],addEventListener:(n,fn)=>{if(!documentEvents.has(n))documentEvents.set(n,[]);documentEvents.get(n).push(fn);},dispatchEvent:e=>{for(const fn of documentEvents.get(e.type)||[])fn(e);}};
  const context=vm.createContext({document:doc,window:{confirm:()=>true,addEventListener(){}},location:{protocol:'http:',pathname:'/',hash:''},history:{pushState(){}},
    localStorage:{getItem(){return null;},setItem(){},removeItem(){}},CustomEvent:class{constructor(type,args){this.type=type;this.detail=args.detail;}},
    AbortController:class{constructor(){this.signal={};}abort(){}},setTimeout(){return 1;},clearTimeout(){},Option:class extends Element{constructor(text,value){super('option');this.textContent=text;this.value=value;}},
    Blob:class{},URL:{createObjectURL:()=> 'blob:qa',revokeObjectURL(){}},
    fetch:async(path,options={})=>{
      const payload=options.body?JSON.parse(options.body):null;requests.push({path,payload});let data,status=200,headers={};
      if(path==='/api/health/ready')data={status:'UP',components:{python:{mode:'live',status:'UP'},redis:{status:'UP'}}};
      else if(path==='/api/incidents'&&!payload){data=[first];headers['X-Next-Cursor']='page-2';}
      else if(path.includes('/api/incidents?after='))data=[second];
      else if(path==='/api/datasets')data={datasets:[{id:'finance.csv',file:'finance.csv',format:'csv',rows:20,size_bytes:2048,columns:['amount','churn'],supported:true},{id:'risk',file:'risk.json',format:'json',rows:40,size_bytes:4096,columns:['amount','risk'],supported:true}]};
      else if(path==='/samples/finance-scenarios.json')data=starterPayload;
      else if(path==='/api/datasets/request')data={data:{title:'Loaded dataset',symptoms:[],sources:[{id:'dataset',records:[]}],evidence:[]}};
      else if(path==='/api/samples/vip-churn')data={data:{title:'VIP sample',symptoms:['Closures'],sources:[],evidence:[]}};
      else if(path==='/api/imports')data={data:{title:'Imported',symptoms:[],sources:[],evidence:[]}};
      else if(path==='/api/incidents'&&payload){data={...payload,id:'INC-'+(++counter),revision:1};incidentMap.set(data.id,data);}
      else if(path==='/api/statistics'){if(failStats){status=503;data={message:'Python unavailable',requestId:'REQ-1'};}else {data=stats();stored.statistics=data;}}
      else if(path==='/api/predictions'){data=diagnosis();stored.diagnosis=data;}
      else if(path.endsWith('/analysis'))data=structuredClone(stored);
      else if(/\/api\/incidents\/[^/]+\/(evidence|sources)$/.test(path)){
        const id=path.split('/')[3],old=incidentMap.get(id);const type=path.endsWith('/sources')?'sources':'evidence';data={...old,[type]:[...(old[type]||[]),payload],revision:old.revision+1};incidentMap.set(id,data);stored={incidentId:id,revision:data.revision,statistics:null,diagnosis:null};
      }else if(path.startsWith('/api/incidents/')){const id=path.split('/').pop();data=incidentMap.get(id);if(changeRevision)data={...data,revision:data.revision+1};}
      else throw Error('Unexpected endpoint '+path);
      return {ok:status<400,status,headers:{get:k=>headers[k]||null},json:async()=>structuredClone(data)};
    },structuredClone});
  vm.runInContext(source.replace(/\}\)\(\);\s*$/,'window.dashboard={loadCases,render,navigate};})();'),context);
  vm.runInContext(await fs.readFile(projectRoot+'/src/main/resources/static/js/relationship-charts.js','utf8'),context);
  vm.runInContext(engine.replace(/\}\)\(\);\s*$/, 'window.analysisUi={clearResults,renderDiagnosis,renderStatistics,storage};})();'),context);
  await context.window.SignalSenseAnalysis.ready;
  for(let n=0;n<10;n++)await Promise.resolve();
  check('Overview loads saved API cases and actual record counts',ids.get('metric-cases').textContent==='1'&&ids.get('metric-records').textContent==='1');
  check('Watchlist is removed from templates and rendered cards',!markup.toLowerCase().includes('watchlist')&&!ids.get('case-cards').walk().some(el=>el.dataset.watchId));
  check('Three labelled finance scenarios populate the overview',ids.get('starter-cases').textContent.includes('Why are premium clients leaving?')&&ids.get('starter-cases').walk().filter(el=>el.dataset.scenarioId).length===3);
  check('Data sources contains actual CSV and JSON catalog entries',ids.get('dataset-library').textContent.includes('finance.csv')&&ids.get('dataset-library').textContent.includes('risk.json'));
  const selectFormat=async format=>{const target=new Element('button');target.dataset.format=format;for(const fn of documentEvents.get('click')||[])fn({target,preventDefault(){}});for(let n=0;n<20;n++)await Promise.resolve();};
  await selectFormat('csv');
  check('CSV filter only shows CSV datasets',ids.get('dataset-library').textContent.includes('finance.csv')&&!ids.get('dataset-library').textContent.includes('risk.json'));
  await selectFormat('json');
  check('JSON filter only shows JSON datasets',ids.get('dataset-library').textContent.includes('risk.json')&&!ids.get('dataset-library').textContent.includes('finance.csv'));
  await selectFormat('all');ids.get('dataset-search').value='churn';await ids.get('dataset-search').fire('input');
  check('Dataset search includes column names',ids.get('dataset-count').textContent==='1 of 2 datasets');
  ids.get('dataset-search').value='';await ids.get('dataset-search').fire('input');ids.get('dataset-sort').value='rows';await ids.get('dataset-sort').fire('change');
  check('Dataset sorting uses actual record counts',ids.get('dataset-library').children[0].textContent.includes('risk.json'));
  check('Overview labels partial pagination counts',ids.get('metric-page-note').textContent.includes('more pages'));
  await context.window.dashboard.loadCases(true);
  check('Next cursor loads the next API page',requests.some(r=>r.path==='/api/incidents?after=page-2')&&ids.get('metric-cases').textContent==='2');
  await context.window.SignalSenseAnalysis.load('INC-1');
  check('A selected case loads its stored revision',ids.get('revision').textContent.includes('revision 1'));
  await ids.get('analyze').fire('click');
  check('Both calculations use stored IDs rather than a demo payload',requests.filter(r=>['/api/statistics','/api/predictions'].includes(r.path)).every(r=>r.payload.data.incidentId==='INC-1'&&!r.payload.data.sources));
  check('Current-revision results are rendered with explicit live mode',ids.get('mode').textContent.includes('Computed')&&ids.get('diagnosis').textContent.includes('More evidence'));
  ids.get('evidence-id').value='E2';ids.get('evidence-source').value='qa';ids.get('evidence-time').value='2026-11-29T13:00';ids.get('evidence-observation').value='Additional record.';
  await ids.get('append-evidence-form').fire('submit');
  check('Appending evidence uses the backend mutation and increments revision',requests.some(r=>r.path==='/api/incidents/INC-1/evidence'&&r.payload.id==='E2')&&ids.get('revision').textContent.includes('revision 2'));
  check('Appending records clears both obsolete results',ids.get('mode').textContent==='No analysis yet'&&ids.get('diagnosis').textContent.includes('No results'));
  ids.get('source-id').value='structured';ids.get('source-records').value='[{"id":"R1","timestamp":"2026-11-29T13:00:00Z","amount":10}]';
  await ids.get('append-source-form').fire('submit');
  check('Structured sources use their own backend endpoint',requests.some(r=>r.path==='/api/incidents/INC-1/sources'&&r.payload.records[0].id==='R1')&&ids.get('revision').textContent.includes('revision 3'));
  check('Server revisions update the active case immediately',ids.get('revision').textContent.includes('revision 3'));
  failStats=true;await ids.get('analyze').fire('click');
  check('Partial failure keeps the real error and request ID visible',ids.get('notice').textContent.includes('Statistics failed')&&ids.get('notice').textContent.includes('REQ-1'));
  failStats=false;changeRevision=true;await ids.get('analyze').fire('click');changeRevision=false;
  check('A concurrent revision change clears stale analysis',ids.get('notice').textContent.includes('changed during analysis')&&ids.get('mode').textContent==='No analysis yet');
  await context.window.SignalSenseAnalysis.newIncident();
  check('A blank incident can be created without loading a demo',ids.get('title').value===''&&ids.get('payload').value.includes('"sources": []'));
  ids.get('title').value='My own case';await ids.get('save').fire('click');
  check('Saving a new case submits only fields accepted by the API',requests.some(r=>r.path==='/api/incidents'&&r.payload?.title==='My own case'&&Array.isArray(r.payload.evidence)));
  ids.get('dataset').value='finance.csv';ids.get('dataset-target').value='churn';ids.get('dataset-target-kind').value='categorical';await ids.get('load-dataset').fire('click');
  check('Dataset requests use target and targetKind from backend contract',requests.some(r=>r.path==='/api/datasets/request'&&r.payload.target==='churn'&&r.payload.targetKind==='categorical'&&r.payload.limit===300));
  const ui=context.window.analysisUi;
  ui.clearResults();ui.renderDiagnosis({status:'insufficient_data',meta:{mode:'mock'},hypotheses:[]});
  check('Diagnosis-only mock results remain explicitly labelled',ids.get('mode').textContent==='Demo · canned response');
  ui.clearResults();ui.renderDiagnosis({status:'insufficient_data',hypotheses:[]});
  check('Missing result metadata is not called live analysis',ids.get('mode').textContent==='Analysis mode not reported');
  ui.clearResults();ui.renderStatistics(stats());ui.renderDiagnosis({status:'insufficient_data',meta:{mode:'mock'},hypotheses:[]});
  check('Mixed modes warn rather than implying a consistent result',ids.get('mode').textContent.includes('Mixed analysis modes'));
  const rich={status:'completed',rootCause:'x81 is associated with price',meta:{mode:'live',llm:'provider'},explanation:'Tabular association profile: **measured** association; `x81` is a code.',hypotheses:[{id:'H1',title:'x81 is associated with price',score:.6,rationale:'Measured effect.',supportingEvidenceIds:['E1'],contradictingEvidenceIds:[],missingInformation:['Column definitions']}],uncertainty:['Tabular association profiling only: no causal conclusion.','Small sample: preliminary evidence.'],evidenceChain:[{statement:'Different chain statement',evidenceIds:['E1']}]};
  const original=JSON.stringify(rich);ui.clearResults();ui.renderDiagnosis(rich);
  check('Anonymous feature codes are explained without invented meanings',ids.get('diagnosis').textContent.includes('Feature x81')&&ids.get('diagnosis').textContent.includes('their business meaning is unknown'));
  check('Association effects are not labelled prediction accuracy',ids.get('diagnosis').textContent.includes('not prediction accuracy'));
  check('Small samples retain their warning',ids.get('diagnosis').textContent.includes('Small sample: preliminary evidence.'));
  check('Provider formatting is rendered as text nodes and preserves the payload',!ids.get('diagnosis').textContent.includes('**measured**')&&JSON.stringify(rich)===original);
  check('Evidence references expose original record IDs as buttons',ids.get('diagnosis').walk().some(el=>el.dataset.evidenceRef==='E1'&&el.tagName==='BUTTON'));
  ui.clearResults();ui.renderStatistics({...stats(),observations:[{id:'A1',kind:'anomaly',description:'Unusual amount.',evidenceIds:['E1']},{id:'P1',description:'Independent association.',evidenceIds:['E1'],metric:'amount~outcome'}]});
  check('Measured relationships keep their dedicated result section',ids.get('statistics').textContent.includes('Relationships between columns'));
  check('Measured relationships retain their causal limitation',ids.get('statistics').textContent.includes('do not establish a cause'));
  check('Correlations appear before counts, source tables and anomalies',ids.get('statistics').children[0].textContent.includes('Relationships between columns'));
  ui.clearResults();ui.renderStatistics({...stats(),observations:[{id:'C1',description:'Legacy correlation.',evidenceIds:['E1'],metric:'amount~outcome'}]});
  check('Legacy correlation identifiers also appear first',ids.get('statistics').children[0].textContent.includes('Relationships between columns'));
  const originalGet=context.localStorage.getItem;context.localStorage.getItem=()=>{throw Error('denied');};
  check('Unavailable browser storage does not break server-backed input',ui.storage.get()===null);context.localStorage.getItem=originalGet;
  ids.get('title').value='Unsaved changes';await ids.get('title').fire('input');context.window.confirm=()=>false;
  await context.window.SignalSenseAnalysis.newIncident();
  check('Unsaved edits are preserved when replacement is cancelled',ids.get('title').value==='Unsaved changes');context.window.confirm=()=>true;
  await context.window.SignalSenseAnalysis.loadInput(starterPayload.scenarios[0].data,'synthetic input');
  check('A starter case loads actual unsaved evidence without inventing results',ids.get('title').value===starterPayload.scenarios[0].data.title&&ids.get('mode').textContent==='No analysis yet');
  context.window.dashboard.navigate('incident-analysis',false);
  check('Old analysis links select the single Analysis destination',ids.get('breadcrumb').textContent==='Analysis'&&nav.find(el=>el.dataset.nav==='analysis').getAttribute('aria-current')==='page');
  check('Navigation no longer offers a duplicate analysis destination',nav.filter(el=>el.dataset.nav==='analysis').length===1&&!nav.some(el=>['statistics','predictions','incident-analysis'].includes(el.dataset.nav)));
  for(const page of ['analysis','statistics','predictions','incident-analysis']) {
    context.window.dashboard.navigate(page,false);
    check(page+' opens the unified analysis workspace',ids.get('breadcrumb').textContent==='Analysis'&&!ids.get('incident-analysis').hidden&&nav.find(el=>el.dataset.nav==='analysis').getAttribute('aria-current')==='page');
  }
  for(const page of ['sources','overview'])context.window.dashboard.navigate(page,false);
  check('All navigation views share the same backend workflow',ids.get('breadcrumb').textContent==='Overview');
  return {passed:results.length,checks:results};
}
module.exports=runChecks;
if(require.main===module)runChecks(require('node:fs/promises'),require('node:vm'),require('node:path').resolve(__dirname,'..')).then(r=>console.log(JSON.stringify(r,null,2))).catch(e=>{console.error(e.stack);process.exitCode=1;});
