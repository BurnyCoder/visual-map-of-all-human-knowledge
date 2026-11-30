// The Pages release and the live local build expose exactly the same checkpoint schema.
import {countLabel, esc, source} from './ui.js';
import {articleAudit,disagreementList} from './audit-view.js';

const repo='https://github.com/BurnyCoder/visual-map-of-all-human-knowledge';
const percent=value=>Number(value).toLocaleString('en-US',{style:'percent',maximumFractionDigits:1});
const gb=bytes=>(bytes/1e9).toLocaleString('en-US',{maximumFractionDigits:2})+' GB';
const methods={combined:'Outlines, links and topics',topicOnly:'Wikimedia topics only',shuffled:'Shuffled territories'};
const packStages={inputs:'Checking source files',catalog:'Placing articles and resolving redirect titles',
  indexes:'Writing article cards and search indexes',tiles:'Drawing article map tiles',
  audit:'Checking every article against the map, search and cards',families:'Indexing and checking links to topic families',
  repair:'Rebuilding an incomplete local map file',ready:'Local map verified'};

export function packingSection(record) {
  const events=(record?.events??[]).filter(e=>Object.hasOwn(packStages,e.stage)&&Number.isFinite(Date.parse(e.at)));
  if(!events.length)return '';
  const last=events.at(-1);
  const time=event=>`<time datetime="${esc(event.at)}">${esc(new Date(event.at).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'medium',timeZone:'UTC'}))} UTC</time>`;
  return `<section><h2>Snapshot map build</h2><p><strong>${packStages[last.stage]}</strong> · ${time(last)}</p>
    <details class="build-history"><summary>Stage history</summary><dl class="measure-pairs">${events.map(e=>`<dt>${packStages[e.stage]}</dt><dd>${time(e)}</dd>`).join('')}</dl></details></section>`;
}

function sourceProgress(info) {
  if(!info)return '<p>The next build checkpoint will report the source inventory.</p>';
  const share=info.input_bytes?info.acquired_bytes/info.input_bytes:0;
  const parsed=(count,total)=>Number.isFinite(total)?`${countLabel(count)} / ${countLabel(total)}`:countLabel(count);
  return `<div class="measurement"><strong>${gb(info.acquired_bytes)} of ${gb(info.input_bytes)}</strong><span>Source download · ${percent(share)}</span>
    <progress max="1" value="${share}" aria-label="Source bytes acquired"></progress></div>
    <dl class="measure-pairs"><dt>Verified source files</dt><dd>${countLabel(info.verified_files)} / ${countLabel(info.files)}</dd>
    <dt>Wikipedia XML files parsed</dt><dd>${parsed(info.staged_xml,info.xml_files)}</dd>
    <dt>Search shards parsed</dt><dd>${parsed(info.staged_cirrus,info.cirrus_files)}</dd>
    <dt>Article IDs enumerated from XML</dt><dd>${countLabel(info.source_canonical_ids)}</dd>
    ${Number.isFinite(info.source_redirects)?`<dt>Redirect titles enumerated from XML</dt><dd>${countLabel(info.source_redirects)}</dd>`:''}
    ${Number.isFinite(info.joined_articles)?`<dt>Joined articles with verified IDs</dt><dd>${countLabel(info.joined_articles)}</dd>
    <dt>Article groups with verified IDs</dt><dd>${parsed(info.joined_parts,info.xml_files)}</dd>
    <dt>Groups with verified disambiguation revisions</dt><dd>${parsed(info.navigation_parts,info.xml_files)}</dd>`:
    `<dt>Article records with completed source checks</dt><dd>${countLabel(info.published_articles)}</dd>`}</dl>`;
}
export function comparison(view,field,domainLabel=id=>id,available=false) {
  if(!view)return '<p>The held-out comparison runs after every article passes the snapshot coverage checks. The published protocol specifies the baselines, eligible pages and decision rule.</p>';
  const fields=Object.keys(view.perField),selected=fields.includes(field)?field:'';
  const row=selected?view.perField[selected]:view.macro;
  const selector=`<label class="scope-label">Reference field <select id="eval-field"><option value="">All fields · macro average</option>${fields.map(f=>`<option value="${esc(f)}" ${f===selected?'selected':''}>${esc(f)}</option>`).join('')}</select></label>`;
  if(selected&&row.n===0)return selector+'<p>No eligible pages in this reference field.</p>';
  // Each method's interval and the paired change come from the same saved resamples as the report.
  const intervals=selected?row.agreement95:view.macro95;
  const bars=Object.entries(methods).map(([key,name])=>{
    const ci=intervals?.[key];
    const band=ci?`<small>95% interval · ${ci.map(percent).join(' to ')}</small>`:'';
    return `<div><span>${name}</span><meter aria-label="${name}" min="0" max="1" value="${row[key]}"></meter><strong>${percent(row[key])}</strong>${band}</div>`;
  }).join('');
  const paired=selected?row.pairedDifference95:view.pairedDifference95;
  const change=paired?`The paired 95% interval for the change from topics alone to the combined method is ${paired.map(x=>(x*100).toFixed(2)).join(' to ')} percentage points.`:'';
  const decision=selected?'':` The preregistered improvement hypothesis was ${esc(view.decision)} on this reference set.`;
  const n=selected?row.n:view.n;
  return selector+`<div class="comparison-bars">${bars}</div><p>${countLabel(n)} held-out ${n===1?'page':'pages'}. ${change}${decision}</p>`+
    disagreementList(view.disagreementExamples,selected,domainLabel,available);
}

export function mountEvaluation(host,url,publicURL,domainLabel=id=>id,fullEdition=false) {
  const controller=new AbortController();let timer,field='',auditField='lowLink',judgment='',sample;
  function draw() {
    const at=new Date(sample.updated).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'});
    const pub=sample.published;
    const available=fullEdition&&pub?.complete&&pub.version===sample.evaluation?.version;
    host.innerHTML=`<p class="list-meta">${sample.mode==='live'?'Live local build':'Published checkpoint'} · ${esc(at)} UTC</p>
      <section><h2>Article coverage</h2><p>${pub?`<b>${countLabel(pub.articles)}</b> articles verified on the public data host · ${pub.complete?'complete snapshot':'partial edition'}.`:'The public release has not yet been measured.'}</p>${sourceProgress(sample.corpus)}</section>
      ${packingSection(sample.packing)}
      <section><h2>Placement agreement</h2>${comparison(sample.evaluation,field,domainLabel,available)}${source(repo+'/blob/main/reports/preregistration.md','Preregistered analysis')} · ${source(repo+'/blob/157dae7/reports/preregistration-disambiguation.md','Disambiguation rule')}</section>
      ${articleAudit(sample.review,auditField,judgment,domainLabel,available)}
      <section><h2>Reader checks</h2><dl class="measure-pairs">${Object.entries(sample.checks).map(([k,v])=>`<dt>${esc(k)}</dt><dd>${countLabel(v.passed)} / ${countLabel(v.tested)} passed</dd>`).join('')}</dl>
      ${source(repo+'/tree/main/results','Measurements and test cases')}</section>`;
    host.querySelector('#eval-field')?.addEventListener('change',event=>{field=event.target.value;draw();host.querySelector('#eval-field').focus();});
    host.querySelector('#audit-field')?.addEventListener('change',event=>{auditField=event.target.value;draw();host.querySelector('#audit-field').focus();});
    host.querySelector('#audit-judgment')?.addEventListener('change',event=>{judgment=event.target.value;draw();host.querySelector('#audit-judgment').focus();});
  }
  async function load() {
    try {
      const response=await fetch(url,{cache:'no-store',signal:controller.signal});
      if(!response.ok)throw Error('unavailable');
      const local=await response.json();
      if(controller.signal.aborted)return;
      // A temporary outage must preserve a newer checkpoint that the reader already received.
      if(!sample||local.mode==='live'||Date.parse(local.updated)>Date.parse(sample.updated)){
        sample=local;draw();
      }
      if(sample.mode==='live'){timer=setTimeout(load,30000);return;}
      if(publicURL){
        try{
          const remoteURL=new URL(publicURL);remoteURL.searchParams.set('checkpoint',String(Math.floor(Date.now()/60000)));
          const remote=await fetch(remoteURL,{cache:'no-store',signal:controller.signal});
          if(remote.ok){
            const latest=await remote.json();
            if(latest.corpus?.snapshot===sample.corpus?.snapshot&&Date.parse(latest.updated)>Date.parse(sample.updated)){
              sample=latest;if(!controller.signal.aborted)draw();
            }
          }
        }catch{/* The timestamped Pages snapshot stays visible if the data host is offline. */}
        if(!controller.signal.aborted&&(!sample.published?.complete||!sample.review))timer=setTimeout(load,60000);
      }
    }catch{
      if(controller.signal.aborted)return;
      if(!sample)host.textContent='Build measurements could not be loaded.';
      const retry=document.createElement('button');retry.className='primary';retry.textContent='Retry measurements';
      retry.onclick=()=>{retry.remove();load();};host.append(retry);
    }
  }
  load();
  return ()=>{clearTimeout(timer);controller.abort();};
}
