/* Dedicated QA stack only. Creates synthetic test cases; LLM_PROVIDER must be stub. */
const {chromium}=require('playwright'),AxeBuilder=require('@axe-core/playwright').default;
const assert=require('node:assert/strict'),fs=require('node:fs/promises'),path=require('node:path');
async function main(){
 const base=process.env.BASE_URL||'http://127.0.0.1:28580',output=path.resolve(process.env.OUTPUT_DIR||'test-results/charts');await fs.mkdir(output,{recursive:true});
 const browser=await chromium.launch();const report={errors:[],charts:[]};
 try{
 const context=await browser.newContext({viewport:{width:1440,height:1000}});const page=await context.newPage();page.on('pageerror',e=>report.errors.push(e.message));
 for(let attempt=0;attempt<40;attempt++){
  try{const health=await(await page.request.get(base+'/api/health/ready')).json();if(health.status==='UP')break;}catch{}
  if(attempt===39)throw Error('QA services did not become ready');await new Promise(resolve=>setTimeout(resolve,500));
 }
 for(const route of ['/analysis','/statistics','/predictions','/#incident-analysis','/#statistics','/#predictions']){
  await page.goto(base+route,{waitUntil:'networkidle'});
  assert.equal(await page.locator('.sidebar [data-nav="analysis"]').count(),1);
  assert.equal(await page.locator('.sidebar [data-nav="statistics"],.sidebar [data-nav="predictions"]').count(),0);
  assert.equal(await page.locator('.sidebar [aria-current="page"]').getAttribute('data-nav'),'analysis');
 }
 await page.goto(base+'/analysis',{waitUntil:'networkidle'});await page.waitForFunction(()=>!document.getElementById('sample').disabled);
 let seed=294;const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
 const source=(id,target,records)=>({id,description:`dataset:synthetic-chart-check;target=${target};timestamp=synthetic`,records});
 const numerical=Array.from({length:160},(_,i)=>{const x=random()*50;return {id:'N'+i,timestamp:'2026-01-01T00:00:00Z',x,y:3*x+random()*4};});
 const grouped=Array.from({length:160},(_,i)=>({id:'G'+i,timestamp:'2026-01-01T00:00:00Z',segment:i%2?'A':'B',amount:(i%2?100:10)+random()*10}));
 const categorical=Array.from({length:160},(_,i)=>({id:'C'+i,timestamp:'2026-01-01T00:00:00Z',measurement:random(),plan:i%2?'premium':'basic',renewal:(i%2===0)!==(i%7===0)?'cancelled':'renewed'}));
 const data={title:'Chart integration checks',symptoms:['Compare numeric, mixed and categorical relationships'],sources:[source('numeric','y',numerical),source('grouped','amount',grouped),source('categories','renewal',categorical)]};
 await page.evaluate(data=>window.SignalSenseAnalysis.loadInput(data,'test data'),data);await page.locator('#analyze').click();
 await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('Analysis saved'),null,{timeout:75000});
 const id=(await page.locator('#revision').innerText()).split(' · ')[0];const snapshot=await(await page.request.get(`${base}/api/incidents/${id}/analysis`)).json();
 const gallery=page.locator('.relationship-explorer').first(), select=gallery.locator('select');
 const options=await select.locator('option').allTextContents();assert(options.length>=3);
 const types=new Set();
 for(let index=0;index<options.length;index++){
  await select.selectOption(String(index));const figure=gallery.locator('figure');if(!await figure.count())continue;
  const type=await figure.getAttribute('data-chart-type');types.add(type);
  const tableRows=await figure.locator('table tr').count()-1;assert(tableRows>0);
  const pair=options[index].split(' · ')[0].replace(' ↔ ','~');const observation=snapshot.statistics.observations.find(o=>o.metric===pair&&/^[PE]\d+$/.test(o.id));assert(observation);
  const plottedIds=await figure.locator('table tr td:first-child').allTextContents();assert(plottedIds.every(id=>observation.evidenceIds.includes(id)));
  assert(await figure.locator('svg').getAttribute('aria-label'));const bounds=await figure.locator('svg').boundingBox();assert(bounds.height>=150,'Chart must not inherit the 18px icon height');assert(!await figure.locator('svg path').count());
  report.charts.push({pair,type,plottedRows:tableRows,citedRows:observation.evidenceIds.length});
  await figure.scrollIntoViewIfNeeded();await figure.screenshot({path:path.join(output,type+'-desktop.png')});
 }
 assert.deepEqual([...types].sort(),['grouped','heatmap','scatter']);
 assert(await page.locator('#diagnosis .prediction-takeaway').isVisible());assert.match(await page.locator('#diagnosis .prediction-takeaway').innerText(),/What this means/);
 assert.match(await page.locator('#diagnosis').innerText(),/not prediction accuracy/);
 assert(await page.locator('#view-results').isEnabled());await page.locator('#view-results').click();
 assert(await page.locator('#analysis-results').evaluate(e=>e===document.activeElement));
 const alt=page.locator('#diagnosis .prediction-alternatives');if(await alt.count())assert.equal(await alt.evaluate(e=>e.open),false);
 const exported=await page.locator('#payload').inputValue();assert.equal(JSON.parse(exported).data.sources[0].records[0].x,numerical[0].x);
 for(const viewport of [{width:1440,height:1000},{width:390,height:844}]){
  await page.setViewportSize(viewport);
  const inputBounds=await page.locator('#analysis-input').boundingBox(),resultBounds=await page.locator('#analysis-results').boundingBox();
  assert(resultBounds.y>=inputBounds.y+inputBounds.height,'Results must start below the input');
  assert(Math.abs(resultBounds.x-inputBounds.x)<2&&Math.abs(resultBounds.width-inputBounds.width)<2,'Input and results must use the same full width');
  await page.locator('#analysis-input').screenshot({path:path.join(output,viewport.width>500?'input-desktop.png':'input-mobile.png')});
  await gallery.scrollIntoViewIfNeeded();assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  const axe=await new AxeBuilder({page}).analyze();assert.deepEqual(axe.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)})),[]);
  await page.locator('#diagnosis').screenshot({path:path.join(output,viewport.width>500?'predictions-desktop.png':'predictions-mobile.png')});
  if(viewport.width<500)await gallery.screenshot({path:path.join(output,'charts-mobile.png')});
 }
 // A short sample stays preliminary and never becomes a confirmed forecast through presentation.
 const small={title:'Small-sample chart check',sources:[source('small','y',numerical.slice(0,16))]};page.on('dialog',d=>d.accept());
 await page.evaluate(data=>window.SignalSenseAnalysis.loadInput(data,'small test input'),small);await page.locator('#analyze').click();
 await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('Analysis saved'),null,{timeout:75000});
 assert.match(await page.locator('#statistics').innerText(),/Preliminary relationships/);assert.match(await page.locator('figcaption').first().innerText(),/Preliminary/);
 assert.match(await page.locator('#diagnosis .prediction-status').innerText(),/Preliminary result/i);
 report.preliminaryLabelPreserved=true;report.unifiedNavigation=true;report.inputAboveFullWidthResults=true;report.oldLinksWork=true;assert.deepEqual(report.errors,[]);report.passed=true;
 }finally{await browser.close();await fs.writeFile(path.join(output,'report.json'),JSON.stringify(report,null,2));}
 console.log(JSON.stringify(report,null,2));
}
main().catch(e=>{console.error(e);process.exitCode=1;});
