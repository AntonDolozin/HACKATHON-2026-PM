/* Run only against an isolated QA stack; creates three synthetic incidents. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
async function main(){
 const base=process.env.BASE_URL||'http://127.0.0.1:28580';
 const output=path.resolve(process.env.OUTPUT_DIR||'test-results/small-samples');
 await fs.mkdir(output,{recursive:true});const browser=await chromium.launch();
 const report={cases:[],errors:[]};
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  page.on('pageerror',error=>report.errors.push(error.message));
  await page.goto(base+'/predictions',{waitUntil:'networkidle'});
  await page.waitForFunction(()=>!document.getElementById('sample').disabled);
  await page.locator('#sample').click();
  await page.waitForFunction(()=>document.getElementById('title').value&&!document.getElementById('analyze').disabled);
  await page.locator('details').first().locator('summary').click();
  for(const n of [5,40,3]){
   const rows=Array.from({length:n},(_,i)=>{const x=n===40?Math.sin(i)*.3+i*.013:i+1;return{id:`ROW-${i}`,timestamp:'2026-01-01T00:00:00Z',signal:x,price:x*2};});
   const payload={data:{title:`Small sample ${n} rows`,symptoms:['Explore the measured relationship'],sources:[{id:'small',description:`dataset:small;rows=${n}/${n};target=price;target_kind=numeric;timestamp=synthetic`,records:rows}]}};
   await page.locator('#payload').fill(JSON.stringify(payload));
   await page.locator('#analyze').click();
   await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('Analysis saved')&&!document.getElementById('analyze').disabled,null,{timeout:75000});
   const id=(await page.locator('#revision').innerText()).split(' · ')[0];
   const stored=await(await page.request.get(`${base}/api/incidents/${id}/analysis`)).json();
   assert.equal(stored.statistics.dataQuality.inputCount,n);
   assert(await page.locator('#diagnosis .result-warning').isVisible());
   const pairs=stored.statistics.observations.filter(item=>/^E\d+$/.test(item.id));
   if(n>=5){
    assert(pairs.length);assert(pairs.every(item=>item.description.includes('no independent confirmation')));
    const section=page.locator('#statistics > details').filter({has:page.locator('summary',{hasText:'Preliminary relationships'})});
    assert(await section.evaluate(element=>element.open));
    if(n===5){
     assert.equal(stored.diagnosis.status,'insufficient_data');assert.equal(stored.diagnosis.rootCause,null);
     assert.match(await page.locator('#diagnosis .summary').innerText(),/Preliminary finding/);
     assert.match(stored.diagnosis.hypotheses[0].rationale,/exact permutation/);
     await page.locator('#diagnosis').screenshot({path:path.join(output,'five-row-diagnosis.png')});
    }
   }else{
    assert.equal(pairs.length,0);assert.equal(stored.diagnosis.hypotheses.length,0);
    assert.match(await page.locator('#statistics').innerText(),/At least 5/);
   }
   report.cases.push({rows:n,additionalPreliminaryPairs:pairs.length,status:stored.diagnosis.status,savedToRedis:true});
  }
  await page.setViewportSize({width:390,height:844});await page.locator('#diagnosis').scrollIntoViewIfNeeded();
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:path.join(output,'mobile.png')});
  assert.deepEqual(report.errors,[]);report.passed=true;
 }finally{await browser.close();await fs.writeFile(path.join(output,'report.json'),JSON.stringify(report,null,2));}
 console.log(JSON.stringify(report,null,2));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
