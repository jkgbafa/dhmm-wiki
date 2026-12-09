'use strict';

const $ = id => document.getElementById(id);
const fmt = new Intl.NumberFormat().format;
const labels = ['Machaneh','Bosko','Euaggelizo','Poimano','Qara','Audiobooks','Unclassified'];
const filters = ['search','medium','collection','status','transcript'];
const pageSize = 30;
let page = 0;
let records = [];
let matching = [];
const statusLabel = {Have:'Matched',Review:'Review','No match':'No match',Missing:'Missing'};

function make(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function sourceLink(title, value) {
  const url = new URL(value, location.href);
  if (url.protocol !== 'https:') return make('span', title);
  const a = make('a',title,'result-title');
  a.href = url.href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}

function badge(status) {
  return make('span',statusLabel[status],`pill ${status === 'Have' ? 'have' : status === 'Review' ? 'review' : 'missing'}`);
}

function progress(label, local, total, have, review, suffix) {
  const card = make('article',undefined,'tile');
  const bar = make('div',undefined,'bar');
  bar.setAttribute('role','img');
  bar.setAttribute('aria-label',`${have} matched, ${review} for review, ${total-have-review} with no match or marked missing`);
  for (const value of [have,review]) {
    const segment = make('span');
    segment.style.width = `${total ? value*100/total : 0}%`;
    bar.append(segment);
  }
  card.append(make('h2',label),make('div',fmt(local),'large'),make('div',suffix,'detail'),bar,make('p',`${fmt(have)} of ${fmt(total)} public listings matched · ${fmt(review)} for review`));
  return card;
}

function renderPage() {
  const output = document.createDocumentFragment();
  for (const entry of matching.slice(page*pageSize,(page+1)*pageSize)) {
    const row = make('tr');
    const title = make('td');
    title.append(sourceLink(entry.title,entry.url),make('div',[entry.kind,entry.source,entry.event,entry.details].filter(Boolean).join(' · '),'sub'));
    const field = make('td');
    field.append(badge(entry.status));
    const details = make('details');
    details.append(make('summary','Evidence'),make('div',entry.matchBasis));
    if (entry.candidates.length) {
      const paths = make('ul');
      for (const path of entry.candidates) paths.append(make('li',path));
      details.append(paths);
    }
    field.append(details);
    const transcript = make('td');
    transcript.append(badge(entry.transcript));
    if (entry.wiki) transcript.append(make('br'),sourceLink('Wiki transcript',entry.wiki));
    row.append(title,make('td',entry.collection),field,transcript);
    output.append(row);
  }
  if (!matching.length) {
    const cell = make('td','No listings fit these filters.');
    cell.colSpan = 4;
    const row = make('tr');
    row.append(cell);
    output.append(row);
  }
  $('rows').replaceChildren(output);
  $('page-label').textContent = matching.length ? `${fmt(page*pageSize+1)}–${fmt(Math.min((page+1)*pageSize,matching.length))} of ${fmt(matching.length)}` : '0 results';
  $('prev').disabled = page===0;
  $('next').disabled = (page+1)*pageSize>=matching.length;
}

function filterRecords() {
  const query = $('search').value.toLowerCase().trim();
  matching=records.filter(row => (!query || row.search.includes(query))
    && (!$('medium').value || row.kind===$('medium').value)
    && (!$('collection').value || row.collection===$('collection').value)
    && (!$('status').value || row.status===$('status').value)
    && (!$('transcript').value || row.transcript===$('transcript').value));
  page=0;
  renderPage();
}

function exportResults() {
  function cell(value) {
    const safe = /^[=+@\-\t\r]/.test(value) ? `'${value}` : value;
    return `"${safe.replaceAll('"','""')}"`;
  }
  const lines=[['Title','Medium','Collection','Source URL','Field status','Transcript status','Evidence']];
  for (const r of matching) lines.push([r.title,r.kind,r.collection,r.url,r.status,r.transcript,r.matchBasis]);
  const url=URL.createObjectURL(new Blob(['\ufeff'+lines.map(row=>row.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
  const link=make('a');
  link.href=url;
  link.download='dhmm-catalog.csv';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

async function start() {
  const response=await fetch('catalog.json');
  if (!response.ok) throw new Error('Catalog unavailable');
  const data=await response.json();
  records=data.rows.map(row=>({...row,search:[row.title,...row.events,row.collection,...row.sources,row.details].join(' ').toLowerCase()}));
  $('updated').textContent=`Snapshot · ${new Date(data.updated).toLocaleDateString(undefined,{dateStyle:'long'})}`;
  if (data.scanErrors) $('updated').textContent+=' · Field scan reported skipped paths';
  for (const kind of ['Audio','Video']) {
    const rows=records.filter(r=>r.kind===kind);
    const count=data.counts[kind];
    $('metrics').append(progress(kind,data.fieldCounts[kind]||0,rows.length,count.Have||0,count.Review||0,'Files on The Field'));
  }
  $('metrics').append(progress('Transcripts',data.wikiCount,records.length,records.filter(r=>r.transcript==='Have').length,records.filter(r=>r.transcript==='Review').length,'Wiki transcript documents'));
  for (const label of labels) {
    const rows=records.filter(r=>r.collection===label);
    const summary=make('tr');
    const local=data.fieldCollections[label]||{};
    const name=make('td',label);
    if (label==='Machaneh' || label==='Bosko') {
      const groupEvents=data.events.filter(event=>event.collection===label);
      const matchedEvents=groupEvents.filter(event=>event.matched>0);
      name.append(make('div',`${fmt(groupEvents.length)} events / albums · ${fmt(matchedEvents.length)} with a match`,'sub'));
    }
    summary.append(name,...[rows.filter(r=>r.kind==='Audio').length,rows.filter(r=>r.kind==='Video').length,Object.values(local).reduce((a,b)=>a+b,0),rows.filter(r=>r.status==='Have').length,rows.filter(r=>r.status==='No match').length].map(n=>make('td',fmt(n))));
    $('collections').append(summary);
    $('collection').append(make('option',label));
  }
  for (const item of data.sources) {
    const name=make('td');
    name.append(sourceLink(item.title,item.url));
    const row=make('tr');
    row.append(name,make('td',fmt(item.count)),make('td',item.status));
    $('source-rows').append(row);
  }
  let eventLimit=10;
  const events=[...data.events].sort((a,b)=>b.missing-a.missing || a.title.localeCompare(b.title));
  function renderEvents() {
    const query=$('event-search').value.toLowerCase().trim();
    const results=events.filter(event=>[event.title,event.collection].join(' ').toLowerCase().includes(query));
    const rows=results.slice(0,eventLimit).map(event=>{
      const row=make('tr');
      const name=make('td');
      const link=make('a',event.title,'result-title');
      link.href='#catalog';
      link.addEventListener('click',()=>{
        $('search').value=event.title;
        for (const id of filters.slice(1)) $(id).value='';
        filterRecords();
      });
      name.append(link,make('div',event.collection,'sub'));
      row.append(name,...['audio','video','matched','review','missing','unmatched'].map(key=>make('td',fmt(event[key]))));
      return row;
    });
    $('event-rows').replaceChildren(...rows);
    $('event-count').textContent=`${fmt(Math.min(eventLimit,results.length))} of ${fmt(results.length)} events`;
    $('more-events').disabled=eventLimit>=results.length;
  }
  $('event-search').addEventListener('input',()=>{eventLimit=10;renderEvents();});
  $('more-events').addEventListener('click',()=>{eventLimit+=20;renderEvents();});
  renderEvents();
  for (const id of filters) $(id).addEventListener(id==='search'?'input':'change',filterRecords);
  $('prev').addEventListener('click',()=>{page--;renderPage();});
  $('next').addEventListener('click',()=>{page++;renderPage();});
  $('export').addEventListener('click',exportResults);
  filterRecords();
}

start().catch(error=>{
  $('updated').textContent=error.message;
});
