'use strict';
/* Visualize only backend-selected pairs and their cited, same-record values. */
(() => {
  const normalized = name => String(name).replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/_/g, ' ').trim().replace(/\s+/g, ' ').toLowerCase();
  const numeric = value => typeof value === 'number' && Number.isFinite(value);
  const present = value => value != null && String(value).trim() !== '';
  const format = value => numeric(value) ? new Intl.NumberFormat('en-GB', {maximumSignificantDigits: 4}).format(value) : String(value);
  function field(record, name) {
    if (Object.hasOwn(record, name)) return record[name];
    const keys = Object.keys(record).filter(key => normalized(key) === normalized(name));
    return keys.length === 1 ? record[keys[0]] : undefined;
  }
  function prepare(observation, data) {
    const names = String(observation.metric || '').split('~');
    if (names.length !== 2 || !names.every(Boolean)) return null;
    const cited = new Set(observation.evidenceIds || []);
    if (!cited.size) return null;
    const rows = [];
    for (const source of data?.sources || []) for (const record of source.records || []) {
      if (!cited.has(record.id)) continue;
      const x = field(record, names[0]), y = field(record, names[1]);
      if (present(x) && present(y)) rows.push({id: record.id, source: source.id, x, y});
    }
    if (rows.length < 2) return null;
    // Statistic notation distinguishes category codes from continuous numbers.
    const text = observation.statement || observation.description || '';
    const symbol = text.match(/\((rho|r|eta\(rank\)|eta|V)=/)?.[1];
    let xNumeric = rows.every(row => numeric(row.x)), yNumeric = rows.every(row => numeric(row.y));
    if (symbol === 'V') xNumeric = yNumeric = false;
    if (symbol?.startsWith('eta') && xNumeric === yNumeric) return null; // Numeric category codes are ambiguous here.
    if (['r', 'rho'].includes(symbol) && !(xNumeric && yNumeric)) return null;
    const type = xNumeric && yNumeric ? 'scatter' : xNumeric || yNumeric ? 'grouped' : 'heatmap';
    const xLevels = xNumeric ? [] : [...new Set(rows.map(row => String(row.x)))].sort();
    const yLevels = yNumeric ? [] : [...new Set(rows.map(row => String(row.y)))].sort();
    if (xLevels.length > 12 || yLevels.length > 12) return null;
    return {names, rows, symbol, type, xNumeric, yNumeric, xLevels, yLevels, citedCount: cited.size};
  }
  function node(tag, text, className) {
    const el = document.createElement(tag); if (text != null) el.textContent = text;
    if (className) el.className = className; return el;
  }
  function svgNode(tag, attrs = {}, text) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
    if (text != null) el.textContent = text; return el;
  }
  function scale(values, start, end) {
    const low = Math.min(...values), high = Math.max(...values);
    const unit = Math.max(Math.abs(low), Math.abs(high), 1), a = low/unit, b = high/unit;
    return {low, high, at: value => high === low ? (start+end)/2 : start + ((value/unit-a)/(b-a))*(end-start)};
  }
  function axis(svg, values, levels, isNumeric, horizontal) {
    const start = horizontal ? 68 : 232, end = horizontal ? 478 : 28;
    const range = isNumeric ? scale(values, start, end) : null;
    const at = value => isNumeric ? range.at(value) : start+(levels.indexOf(String(value))+.5)/levels.length*(end-start);
    const ticks = isNumeric ? Array.from({length:5}, (_,i) => range.low*(1-i/4)+range.high*(i/4)) : levels;
    for (const value of ticks) {
      const pos = at(value); const label = isNumeric ? new Intl.NumberFormat('en-GB',{notation:'compact',maximumSignificantDigits:3}).format(value) : format(value), short = label.length > 15 ? label.slice(0,13)+'…' : label;
      if (horizontal) {
        svg.append(svgNode('line',{x1:pos,x2:pos,y1:28,y2:232,class:'chart-grid'}));
        const text=svgNode('text',{x:pos,y:252,'text-anchor':'middle'},short);text.append(svgNode('title',{},label));svg.append(text);
      } else {
        svg.append(svgNode('line',{x1:68,x2:478,y1:pos,y2:pos,class:'chart-grid'}));
        const text=svgNode('text',{x:60,y:pos+4,'text-anchor':'end'},short);text.append(svgNode('title',{},label));svg.append(text);
      }
    }
    return at;
  }
  function chart(model, observation) {
    const figure=node('figure',null,'relationship-figure');figure.dataset.chartType=model.type;
    const caption=node('figcaption');caption.append(node('strong',model.names.join(' ↔ ')));
    const subset=/^P\d+$/.test(observation.id || '')?'Confirmation rows':/^E\d+$/.test(observation.id || '')?'Preliminary · full sample':'Cited records';
    caption.append(node('span',`${subset} · ${model.rows.length} usable rows`,'chart-caption'));
    if(numeric(observation.value))caption.append(node('span',`${model.symbol || 'Reported effect'} = ${format(observation.value)} · not prediction accuracy`,'chart-caption'));
    figure.append(caption);
    const viewport=node('div',null,'chart-viewport');viewport.tabIndex=0;viewport.setAttribute('role','region');viewport.setAttribute('aria-label','Relationship chart; scroll horizontally on narrow screens');
    const svg=svgNode('svg',{viewBox:'0 0 520 292',role:'img','aria-label':`${model.names[0]} versus ${model.names[1]}; ${model.type==='heatmap'?'counts of category combinations':'one dot per plotted record'}`,class:'relationship-chart'});
    svg.append(svgNode('title',{},model.names.join(' versus ')));
    const xAt=axis(svg,model.rows.map(r=>r.x),model.xLevels,model.xNumeric,true);
    const yAt=axis(svg,model.rows.map(r=>r.y),model.yLevels,model.yNumeric,false);
    if(model.type==='heatmap') {
      const counts=new Map();for(const row of model.rows){const key=JSON.stringify([String(row.x),String(row.y)]);counts.set(key,(counts.get(key)||0)+1);}
      const maximum=Math.max(...counts.values());
      for(const x of model.xLevels)for(const y of model.yLevels){const count=counts.get(JSON.stringify([x,y]))||0;
        const width=410/model.xLevels.length,height=204/model.yLevels.length;
        const tile=svgNode('rect',{x:xAt(x)-width/2+1,y:yAt(y)-height/2+1,width:Math.max(1,width-2),height:Math.max(1,height-2),fill:count?'#24664f':'#f0f3ed','fill-opacity':count ? .12+.33*count/maximum : 1});
        tile.append(svgNode('title',{},`${x} / ${y}: ${count} records`));svg.append(tile);
        svg.append(svgNode('text',{x:xAt(x),y:yAt(y)+4,'text-anchor':'middle',class:'chart-cell-count dark'},count));
      }
    } else {
      // Bound SVG size, retaining an even spread; the accessible table keeps every usable cited row.
      const shown=model.rows.length<=400?model.rows:Array.from({length:400},(_,i)=>model.rows[Math.round(i*(model.rows.length-1)/399)]);
      shown.forEach((row,index)=>{const jitter=((index*37)%17-8)*.65;
        const dot=svgNode('circle',{cx:xAt(row.x)+(model.xNumeric?0:jitter),cy:yAt(row.y)+(model.yNumeric?0:jitter),r:3.5,class:'chart-point'});
        dot.append(svgNode('title',{},`${row.id} · ${model.names[0]}: ${format(row.x)} · ${model.names[1]}: ${format(row.y)}`));svg.append(dot);
      });
      if(model.rows.length>400)figure.append(node('p',`Showing 400 of ${model.rows.length} usable cited rows. The table contains all of them.`,'hint'));
    }
    svg.append(svgNode('text',{x:273,y:281,'text-anchor':'middle'},model.names[0].length>48?model.names[0].slice(0,46)+'…':model.names[0]));
    viewport.append(svg);figure.append(node('p',`Vertical axis: ${model.names[1]}`,'chart-axis-label'),viewport,node('p','Scroll ↔ to see the full chart','chart-scroll-hint'));
    figure.append(node('p',model.type==='heatmap'?'Cell numbers show record counts, not probabilities.':'Raw values are shown. The reported association may be rank-based; it is not a fitted prediction line.','hint'));
    if(model.rows.length<model.citedCount)figure.append(node('p',`${model.citedCount-model.rows.length} cited rows could not be plotted from the available structured fields.`,'hint'));
    const details=node('details',null,'result-details chart-data');details.append(node('summary',`View plotted data · ${model.rows.length} rows`));
    const scroll=node('div',null,'chart-table-wrap'),table=node('table');const head=node('tr');
    for(const label of ['Record',model.names[0],model.names[1]]){const cell=node('th',label);cell.setAttribute('scope','col');head.append(cell);}table.append(head);
    for(const row of model.rows){const tr=node('tr');for(const value of [row.id,String(row.x),String(row.y)])tr.append(node('td',value));table.append(tr);}
    scroll.append(table);details.append(scroll);figure.append(details);return figure;
  }
  function render(observations, data) {
    if(!observations?.length)return null;
    const section=node('section',null,'relationship-explorer');section.append(node('h4','Explore a relationship'));
    const label=node('label','Compare columns'),select=node('select');select.setAttribute('aria-label','Choose a measured relationship');
    observations.forEach((item,index)=>{const option=node('option',`${item.metric?.replace('~',' ↔ ') || item.id}${/^E\d+$/.test(item.id || '')?' · preliminary':''}`);option.value=String(index);select.append(option);});
    label.append(select);section.append(label);const output=node('div',null,'chart-output');section.append(output);
    const update=()=>{const item=observations[Number(select.value)||0],model=prepare(item,data);output.replaceChildren();
      if(model)output.append(chart(model,item));
      else output.append(node('p','A chart is unavailable for this pair: its cited structured values are missing, ambiguous or need a different numeric format. The measured result and evidence remain below.','hint'));
    };
    select.addEventListener('change',update);update();return section;
  }
  window.SignalSenseCharts={prepare,render};
})();
