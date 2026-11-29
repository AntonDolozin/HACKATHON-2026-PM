/* Dedicated QA stack only; imports an archived-schema regression fixture. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
async function main(){
 const base=process.env.BASE_URL||'http://127.0.0.1:28580';
 const output=path.resolve(process.env.OUTPUT_DIR||'test-results/feature-roles');
 await fs.mkdir(output,{recursive:true});
 const browser=await chromium.launch();const report={errors:[]};
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  page.on('pageerror',e=>report.errors.push(e.message));
  await page.goto(base+'/predictions',{waitUntil:'networkidle'});
  await page.waitForFunction(()=>!document.getElementById('sample').disabled);
  const fixture=JSON.parse(await fs.readFile(path.join(__dirname,'../services/python-analytics/tests/fixtures/aviation-incidents.json'),'utf8'));
  await page.locator('#sample').click();
  await page.waitForFunction(()=>document.getElementById('title').value&&!document.getElementById('analyze').disabled);
  await page.locator('details').first().locator('summary').click();
  await page.locator('#payload').fill(JSON.stringify(fixture));
  await page.locator('#analyze').click();
  await page.waitForFunction(()=>document.getElementById('notice').textContent.includes('Analysis saved'),null,{timeout:75000});
  const id=(await page.locator('#revision').innerText()).split(' · ')[0];
  const stored=await(await page.request.get(`${base}/api/incidents/${id}/analysis`)).json();
  assert.equal(stored.diagnosis.status,'insufficient_data');
  assert.equal(stored.diagnosis.rootCause,null);
  assert.equal(stored.diagnosis.hypotheses.length,0);
  const text=await page.locator('#diagnosis').innerText();
  assert.doesNotMatch(text,/year is associated|fatalities is associated/);
  assert.match(text,/29 of 40 recorded incidents/);
  assert.match(text,/11 were non-fatal/);
  assert.match(text,/not fatality risk per flight/);
  assert.match(await page.locator('#diagnosis .summary').innerText(),/no independent explanatory factor/);
  assert(await page.locator('#diagnosis .explanation-copy').isVisible());
  const input=JSON.parse(await page.locator('#payload').inputValue());
  assert(input.data.sources[0].records.every(row=>'year'in row&&'fatalities'in row));
  await page.locator('#diagnosis').scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(output,'desktop.png')});
  await page.setViewportSize({width:390,height:844});
  await page.locator('#diagnosis').scrollIntoViewIfNeeded();
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await page.screenshot({path:path.join(output,'mobile.png')});
  report.summary='29/40 fatal, 11/40 non-fatal; no independent explanatory signal';
  report.circularHypothesesRemoved=true;report.calendarRetainedAsContext=true;report.originalFieldsIntact=true;
  assert.deepEqual(report.errors,[]);report.passed=true;
 }finally{await browser.close();await fs.writeFile(path.join(output,'report.json'),JSON.stringify(report,null,2));}
 console.log(JSON.stringify(report,null,2));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
