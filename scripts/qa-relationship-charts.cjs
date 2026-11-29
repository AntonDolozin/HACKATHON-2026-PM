/* Verify that chart inputs preserve citations, types and raw values. No network. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const context=vm.createContext({window:{}});vm.runInContext(fs.readFileSync(path.join(__dirname,'../src/main/resources/static/js/relationship-charts.js'),'utf8'),context);
const prepare=context.window.SignalSenseCharts.prepare;
const data={sources:[{id:'table',records:[{id:'a',x:0,y:10,group:'low',code:0},{id:'b',x:-3,y:20,group:'high',code:1},{id:'c',x:50,y:null,group:'high',code:1},{id:'uncited',x:999,y:999,group:'low',code:0}]}]};
const observation={id:'P1',metric:'x~y',description:'Replicated association: x and y (rho=-0.9)',evidenceIds:['a','b','c']};
const original=JSON.stringify({data,observation});let checks=0;
function check(name,fn){fn();checks++;console.log('OK '+name);}
check('Numeric chart keeps zero and negative values',()=>{const m=prepare(observation,data);assert.equal(m.type,'scatter');assert.equal(m.rows[0].x,0);assert.equal(m.rows[1].x,-3);});
check('Only cited usable rows are plotted',()=>assert.equal(prepare(observation,data).rows.map(r=>r.id).join(','),'a,b'));
check('Missing values are never converted to zero',()=>assert.equal(prepare(observation,data).rows.length,2));
check('Missing cited IDs do not pull in other records',()=>assert.equal(prepare({...observation,evidenceIds:['not-here','a']},data),null));
check('Absent evidence produces no fabricated chart',()=>assert.equal(prepare({...observation,evidenceIds:[]},data),null));
check('Malformed pair names are not guessed',()=>assert.equal(prepare({...observation,metric:'x~y~z'},data),null));
check('Mixed categories and values use a distribution chart',()=>assert.equal(prepare({...observation,metric:'group~y',description:'Association (eta(rank)=0.9)'},data).type,'grouped'));
check('Numeric category codes remain categorical for V',()=>{const m=prepare({...observation,metric:'code~group',description:'Association (V=0.9)'},data);assert.equal(m.type,'heatmap');assert.equal(m.xNumeric,false);});
check('Ambiguous numeric category roles are not invented',()=>assert.equal(prepare({...observation,description:'Association (eta(rank)=0.9)'},data),null));
check('Numeric text is not silently cast in raw charts',()=>assert.equal(prepare({...observation,description:'Association (rho=0.9)'},{sources:[{records:[{id:'a',x:'3',y:5},{id:'b',x:'4',y:6}]}]}),null));
check('Friendly metric names resolve camelCase fields',()=>{const m=prepare({...observation,metric:'response time~y'},{sources:[{records:[{id:'a',responseTime:1,y:5},{id:'b',responseTime:2,y:6}]}]});assert.equal(m.rows[0].x,1);});
check('Ambiguous normalized column names are rejected',()=>assert.equal(prepare({...observation,metric:'a b~y'},{sources:[{records:[{id:'a',aB:1,a_b:9,y:5},{id:'b',aB:2,a_b:8,y:6}]}]}),null));
check('Graphs never join values from different records',()=>assert.equal(prepare(observation,{sources:[{records:[{id:'a',x:2},{id:'b',y:8}]}]}),null));
check('Category cardinality is bounded without truncating groups',()=>assert.equal(prepare({...observation,metric:'group~y',description:'Association (eta=0.8)',evidenceIds:Array.from({length:20},(_,i)=>String(i))},{sources:[{records:Array.from({length:20},(_,i)=>({id:String(i),group:'category-'+i,y:i}))}]}),null));
check('Chart preparation does not mutate input or result payloads',()=>assert.equal(JSON.stringify({data,observation}),original));
console.log(JSON.stringify({passed:checks}));
