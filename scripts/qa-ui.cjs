async function verifyMichaelaUi(fs, vm, root) {
  const results=[];
  const landing=await fs.readFile(root+'/src/main/resources/static/js/app.js','utf8');
  const analysis=await fs.readFile(root+'/src/main/resources/static/js/analysis.js','utf8');
  function assert(name,condition){if(!condition)throw Error(name);results.push(name);}
  for(const scenario of ['live','mock','unknown','down','offline']){
    const node={textContent:''};let finished;
    const context=vm.createContext({document:{getElementById(){return node;}},
      AbortController:class{constructor(){this.signal={};}abort(){}},
      setTimeout(){return 1;},clearTimeout(){finished=true;},
      fetch:async()=>{if(scenario==='offline')throw Error('offline');return {ok:scenario!=='down',json:async()=>({status:scenario==='down'?'DOWN':'UP',components:{python:{mode:scenario}}})};}});
    vm.runInContext(landing,context);
    for(let i=0;i<15&&!finished;i++)await Promise.resolve();
    assert('Homepage handles '+scenario+' without claiming the dashboard is computed',node.textContent.includes('illustrative')&&
      (scenario!=='mock'||node.textContent.includes('mock mode'))&&
      (scenario!=='unknown'||node.textContent.includes('not reported'))&&
      (scenario!=='offline'||node.textContent.includes('could not be checked')));
  }
  const nodes=new Map();
  function element(id){if(!nodes.has(id))nodes.set(id,{textContent:'',value:'',hidden:false,children:[],append(...v){this.children.push(...v);},replaceChildren(...v){this.children=[...v];},addEventListener(){},add(){}});return nodes.get(id);}
  const sandbox={document:{getElementById:element,createElement:tag=>({tag,textContent:'',children:[],append(...v){this.children.push(...v);}}),querySelectorAll(){return [];}},
    AbortController:class{constructor(){this.signal={};}abort(){}},setTimeout(){return 1;},clearTimeout(){},Option:class{},
    localStorage:{getItem(){throw Error('denied');},setItem(){throw Error('denied');}},
    fetch:async path=>{if(path==='/api/health/ready')throw Error('offline');return {ok:true,json:async()=>[]};}};
  const context=vm.createContext(sandbox);
  const marker=analysis.lastIndexOf('  task(async () => {');
  const exported=analysis.slice(0,marker)+'globalThis.ui={renderStatistics,renderDiagnosis,clearResults,storage};\nglobalThis.startup='+analysis.slice(marker).trimStart();
  vm.runInContext(exported,context);await context.startup;
  const ui=context.ui;
  assert('Unready services replace the loading indicator',element('service-state').textContent==='Services not ready');
  assert('Readiness errors remain visible while incident-list loading is attempted',element('notice').textContent.includes('Readiness check failed'));
  assert('Unavailable browser storage does not interrupt server saving',ui.storage.get()===null&&ui.storage.set('INC-1')===undefined);
  ui.clearResults();ui.renderDiagnosis({status:'insufficient_data',meta:{mode:'mock'},hypotheses:[]});
  assert('A diagnosis-only mock response is clearly labelled',element('mode').textContent==='Demo · canned response');
  ui.clearResults();ui.renderDiagnosis({status:'insufficient_data',meta:{mode:'live'},hypotheses:[]});
  assert('A diagnosis-only live response is explicitly labelled',element('mode').textContent==='Computed · transparent rules');
  ui.clearResults();ui.renderDiagnosis({status:'insufficient_data',hypotheses:[]});
  assert('Missing mode metadata is never presented as live',element('mode').textContent==='Analysis mode not reported');
  ui.clearResults();ui.renderStatistics({meta:{mode:'live'},observations:[],timeline:[]});ui.renderDiagnosis({status:'insufficient_data',meta:{mode:'mock'},hypotheses:[]});
  assert('Mixed-mode results trigger a warning',element('mode').textContent.includes('Mixed analysis modes'));
  ui.clearResults();
  assert('Clearing or editing input clears all result sections and mode state',element('mode').textContent==='No analysis yet'&&['statistics','diagnosis','timeline'].every(id=>element(id).children.length===1));
  return {passed:results.length,checks:results};
}
module.exports = verifyMichaelaUi;
if (require.main === module) {
  verifyMichaelaUi(require('node:fs/promises'), require('node:vm'), require('node:path').resolve(__dirname, '..'))
    .then(result => console.log(JSON.stringify(result, null, 2)))
    .catch(error => { console.error(error.message); process.exitCode = 1; });
}