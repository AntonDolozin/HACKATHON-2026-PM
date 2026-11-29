/* Dedicated QA stack only: creates a synthetic incident. */
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
async function main() {
  const base = process.env.BASE_URL || 'http://127.0.0.1:28580';
  const output = path.resolve(process.env.OUTPUT_DIR || 'test-results/pairwise');
  await fs.mkdir(output,{recursive:true});
  const browser = await chromium.launch();
  const report = { errors: [] };
  try {
    const page = await browser.newPage({viewport:{width:1440,height:1000}});
    page.on('pageerror',e=>report.errors.push(e.message));
    await page.goto(base+'/predictions',{waitUntil:'networkidle'});
    await page.waitForFunction(()=>!document.getElementById('sample').disabled);
    await page.locator('#sample').click();
    await page.waitForFunction(()=>document.getElementById('title').value && !document.getElementById('analyze').disabled);
    let seed=321;
    const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return (seed+1)/4294967297;};
    const normal=()=>Math.sqrt(-2*Math.log(random()))*Math.cos(2*Math.PI*random());
    const records=Array.from({length:400},(_,i)=>{const age=normal(),height=normal();return {id:`PAIR-${i}`,timestamp:'2026-01-01T00:00:00Z',age,income:10*age+.2*normal(),height,weight:5*height+.3*normal(),colour:['red','blue','green'][Math.floor(random()*3)]};});
    const payload={data:{title:'Synthetic independent relationship checks',symptoms:['Find relationships beyond income'],sources:[{id:'table',description:'dataset:synthetic;rows=400/400;target=income;target_kind=numeric;timestamp=synthetic',records}]}};
    await page.locator('details').first().locator('summary').click();
    await page.locator('#payload').fill(JSON.stringify(payload));
    await page.locator('#analyze').click();
    await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('Analysis saved'),null,{timeout:75000});
    const id=(await page.locator('#revision').innerText()).split(' · ')[0];
    const snapshot=await(await page.request.get(`${base}/api/incidents/${id}/analysis`)).json();
    const relationships=snapshot.statistics.observations.filter(item=>/^P\d+$/.test(item.id));
    assert(relationships.some(item=>item.metric==='height~weight'));
    assert(relationships.some(item=>item.metric==='age~income'));
    assert(!relationships.some(item=>item.metric.includes('colour')));
    assert.match(snapshot.diagnosis.rootCause,/age/);
    const section=page.locator('#statistics > details').filter({has:page.locator('summary',{hasText:'Relationships between columns'})});
    assert(await section.evaluate(element=>element.open));
    assert.match(await section.innerText(),/do not establish a cause/);
    await section.scrollIntoViewIfNeeded();
    await page.screenshot({path:path.join(output,'desktop.png')});
    await page.setViewportSize({width:390,height:844});
    await section.scrollIntoViewIfNeeded();
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.screenshot({path:path.join(output,'mobile.png')});
    report.pairs=relationships.map(item=>item.metric);
    report.rootCause=snapshot.diagnosis.rootCause;
    report.unrelatedColourRejected=true;
    report.savedToRedis=true;
    report.mobileOverflow=false;
    assert.deepEqual(report.errors,[]);
    report.passed=true;
  } finally {
    await browser.close();
    await fs.writeFile(path.join(output,'report.json'),JSON.stringify(report,null,2));
  }
  console.log(JSON.stringify(report,null,2));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
