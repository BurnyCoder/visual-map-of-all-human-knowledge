import '@fontsource-variable/dm-sans';
import '@fontsource/instrument-serif/latin-400.css';
import '@fontsource/instrument-serif/latin-400-italic.css';
import './style.css';
import {AtlasMap} from './map.js';
import {mountEvaluation} from './evaluation.js';
import {sectionPane} from './sections.js';
import {mountHistoricalOverview} from './revision-passage.js';
import {familyMembers,showFamilyLinks} from './families.js';
import {articleLink,articlePane,evidencePane} from './reader.js';
import {LESSONS,mountLesson} from './lessons/index.js';
import {compassRose,countLabel,esc,icon,pathTo,source,wiki} from './ui.js';

const repo='https://github.com/BurnyCoder/visual-map-of-all-human-knowledge';
const $=selector=>document.querySelector(selector);
const base=new URL(import.meta.env.BASE_URL,document.baseURI);
const local=name=>new URL(name,base);
const get=async name=>{const response=await fetch(local('data/'+name+'.json'));if(!response.ok)throw Error(name+' could not be loaded');return response.json();};
const parseRoute=()=>location.hash.replace(/^#\/?/,'').split('/').filter(Boolean).map(s=>{try{return decodeURIComponent(s);}catch{return s;}});
const go=(...parts)=>{const url=pathTo(...parts);if(location.hash===url){render();}else{location.hash=url;}};
const tone=(color,bits)=>`<span class="tone-icon" style="--tone:${esc(color)}">${bits}</span>`;
const hintBtn=(label,act,symbol)=>`<button class="icon-button" data-act="${act}" title="${esc(label)}" aria-label="${esc(label)}">${icon(symbol,17)}</button>`;
const returnToMap=`<button class="guide-map-return" data-act="mobile-guide" aria-label="Return to map">${icon('map',15)} Map ${icon('close',13)}</button>`;
const link=(parts,label,sub='',mark='',css='')=>`<a class="list-row ${css}" href="${pathTo(...parts)}">${mark}<span><strong>${esc(label)}</strong>${sub?`<small>${esc(sub)}</small>`:''}</span>${icon('next',15)}</a>`;
const state={data:null,map:null,api:null,apiError:false,tab:'routes',panel:null,reader:null,cleanup:null,epoch:0,searchEpoch:0,searchTimer:0,layerOpen:false,returnFocus:null,sideOpen:false,lastBranch:null,dialogView:'',renderParts:[],bulkCache:new Map()};

function shell() {
  $('#app').innerHTML=`<header class="masthead">
    <a class="brand" href="#/" aria-label="Knowledge Atlas, home">${compassRose(39)}<span>Knowledge <i>Atlas</i></span></a>
    <nav class="main-nav" aria-label="Main navigation"><a href="#/" data-nav="map">${icon('map',16)} Map</a><a href="#/outline" data-nav="outline">${icon('list',16)} Outline</a><a href="#/lessons" data-nav="lessons">${icon('book',16)} Lessons</a></nav>
    <div class="header-tools"><button class="search-trigger" data-act="search">${icon('search',16)} <span>Find a topic</span><kbd>/</kbd></button>${hintBtn('About the atlas','about','info')}</div></header>
    <main id="content" class="workspace" tabindex="-1"><aside id="guide" aria-label="Field guide"></aside>
    <section class="canvas-area" aria-label="Knowledge atlas"><div id="map-area"><svg id="map-art" role="group" aria-label="Interactive knowledge map. Use arrow keys to pan and plus or minus to zoom." tabindex="0"></svg><div id="bulk-map" aria-hidden="true"></div></div>
    <div class="map-tools-top"><div class="map-location"><button data-act="mobile-guide" class="mobile-guide" aria-label="Open field guide">${icon('panel',16)}</button><button data-act="home" title="Return to world view">${icon('globe',15)}<span>World atlas</span></button><span id="location-detail"></span></div><button class="layer-button" data-act="layers" aria-expanded="false">${icon('layers',16)} <span>Layers</span></button></div>
    <div id="layer-menu" hidden></div><div id="tile-status" role="status" hidden>Article tiles could not load. <button data-act="retry-tiles">Retry tiles</button> <a href="#/outline">Open outline</a></div><div class="north-rose" aria-hidden="true"><span>N</span>${compassRose(64)}</div>
    <div class="map-tools-bottom"><div class="cartouche"><span class="map-edition">WIKIPEDIA EDITION</span><span class="edition-date">November 2026</span></div><div class="map-key"><span><i class="key-territory"></i>Territory</span><span><i class="key-place"></i>Article</span><span><i class="key-line"></i>Connection</span></div><div class="zoom-tools">${hintBtn('Zoom in','zoom-in','plus')}${hintBtn('Zoom out','zoom-out','minus')}<i></i>${hintBtn('Fit world map','fit','fit')}</div></div>
    <div id="reader" class="reader" hidden></div><div id="page" class="page-view" hidden></div>
    </section></main>
    <footer class="status"><span><i class="status-dot"></i><span id="available">Reading atlas</span></span><span id="status-middle">English Wikipedia · 1 Nov 2026</span><button data-act="about">Sources & coverage ${icon('external',12)}</button></footer>
    <dialog id="dialog" aria-label="Atlas tools"><div id="dialog-content"></div></dialog><div id="toast" class="toast" role="status"></div>`;
}
function toast(message){const el=$('#toast');el.textContent=message;el.classList.add('visible');clearTimeout(toast.timer);toast.timer=setTimeout(()=>el.classList.remove('visible'),3500);}
function showGuide(value){state.sideOpen=value;$('.workspace').classList.toggle('guide-open',value);}
function region(id){return state.data.regions.get(id)?.properties;}
function guideHome(){
  const {catalog,territories}=state.data;
  const routeRows=Object.entries(catalog.routes).map(([id,r])=>link(['route',id],r.title,r.subtitle,tone(r.color,icon(r.icon,19)))).join('');
  const subjectRows=territories.features.filter(f=>f.properties.id!=='uncertain').map(({properties:p})=>link(['subject',p.id],p.title,'',tone(p.color,'<i class="mini-dot"></i>'),'compact')).join('');
  $('#guide').innerHTML=`${returnToMap}<div class="guide-heading"><div class="eyebrow"><span class="rule"></span> FIELD GUIDE</div><h1>Explore the atlas<span>.</span></h1><p>Trace an idea across fields, from the big picture to a single article.</p></div>
    <div class="switch-tabs" role="group" aria-label="Browse by"><button data-tab="routes" aria-pressed="${state.tab==='routes'}">Specialist routes</button><button data-tab="subjects" aria-pressed="${state.tab==='subjects'}">Territories</button></div>
    <div class="guide-list">${state.tab==='routes'?routeRows:subjectRows}</div>
    <div class="guide-footer"><button data-act="help">${icon('compass',17)} How to read the map ${icon('arrow',15)}</button></div>`;
}
function routeLessons(key){return LESSONS.filter(l=>l.route===key);}
function titleId(t){return state.data.byTitle.get(t)?.id;}
function branchView(kind,key,field,family) {
  const isRoute=kind==='route', item=state.data.catalog[isRoute?'routes':'subjects'][key];
  if(!item)return false;
  const dom=isRoute?item.domain:key, p=region(dom), name=isRoute?item.title:p.title;
  if(field&&!Object.hasOwn(item.fields,field))return false;
  if(family&&!Object.hasOwn(item.fields[field],family))return false;
  const path=[kind,key,field,family].filter(Boolean);
  state.map.guideBranch=path;
  const prev=path.slice(0,-1), title=family||field||name;
  let list='',caption='',extra='',digest=[];
  if(family){
    const titles=item.fields[field][family];digest=titles.map(t=>state.data.byTitle.get(t)).filter(Boolean);
    caption='Articles';list=titles.map(t=>articleLink(t,state.data)).join('');
  }else if(field){
    const families=item.fields[field];
    digest=Object.values(families).flat().map(t=>state.data.byTitle.get(t)).filter(Boolean);
    caption='Topic families';list=Object.entries(families).map(([fam,items])=>link([...path,fam],fam,`${items.length} articles`,tone(p.ink,icon('network',17)))).join('');
  }else{
    caption='Fields to explore';list=Object.entries(item.fields).map(([f,g])=>link([...path,f],f,Object.keys(g).join(' · '),tone(p.ink,icon('layers',16)))).join('');
    const id=titleId(item.wiki);
    if(id)extra=`<a class="mini-link" href="${pathTo('article',id)}">Read the overview ${icon('arrow',13)}</a>`;
  }
  const lessons=isRoute&&!field?routeLessons(key):[];
  $('#guide').innerHTML=`${returnToMap}<div class="branch-top"><a class="mini-link" href="${prev.length===1?'#/':pathTo(...prev)}">${icon('back',15)} ${esc(family?field:field?name:'Field guide')}</a><span class="route-symbol" style="--tone:${isRoute?esc(item.color):p.ink}">${icon(isRoute?item.icon:'globe',23)}</span><div class="eyebrow">${esc(family?'TOPIC FAMILY':field?'FIELD':isRoute?'SPECIALIST ROUTE':'TERRITORY')}</div><h1>${esc(title)}</h1>${!field?`<p>${esc(item.intro)}</p>${extra}`:''}</div>
    <div class="branch-scroll"><div class="section-label">${caption}</div><div class="branch-rows">${list}</div>
    ${lessons.length?`<div class="section-label">Interactive lessons</div>${lessons.map(l=>link(['lesson',l.id],l.title,'',icon('lesson',16),'compact')).join('')}`:''}
    ${family?`<a class="browse-all" href="${pathTo('linked',...path,1)}">${icon('link',15)} Articles linking to this family ${icon('arrow',14)}</a>`:''}
    ${!isRoute&&!field?`<a class="browse-all" href="${pathTo('browse',key,1)}">${icon('list',15)} Browse indexed articles ${icon('arrow',14)}</a>`:''}</div>`;
  state.lastBranch=path;
  history.replaceState({...history.state,atlasBranch:path},'');
  if(field)state.map.focusGroup(digest,path.join('/'),dom);else state.map.focusRegion(dom,path.join('/'));
  locationText(title);return true;
}
function locationText(text=''){$('#location-detail').innerHTML=text?`${icon('next',13)} ${esc(text)}`:'';}
function dismissReader(){state.reader=null;$('#reader').hidden=true;}
function fillReader(content){
  const el=$('#reader');el.hidden=false;
  el.innerHTML=`<div class="reader-toolbar"><span>${icon('book',14)} Field notes</span>${hintBtn('Close field notes','close-reader','close')}</div><div class="reader-body">${content}</div>`;
  el.querySelector('.reader-body').scrollTop=0;showGuide(false);
}
function localSearch(query,limit=18){
  const normal=t=>t.toLowerCase().normalize('NFKD').replace(/\p{M}/gu,'').replaceAll('_',' ');
  const needle=normal(query.trim());if(!needle)return [];
  const hits=new Map();
  for(const [title,a] of state.data.byTitle){
    const key=normal(title), i=key.indexOf(needle);if(i<0)continue;
    const rank=key===needle?0:i===0?1:2+i*.001;
    if(!hits.has(a.id)||rank<hits.get(a.id).rank)hits.set(a.id,{...a,rank,matched:title});
  }
  return [...hits.values()].sort((a,b)=>a.rank-b.rank||a.title.localeCompare(b.title)).slice(0,limit);
}
async function openArticle(id,epoch,section){
  const cached=state.bulkCache.get(id),bundled=state.data.byId.get(id);
  if(cached){presentArticle(cached,section,epoch);return;}
  if(bundled){
    presentArticle(bundled,section,epoch);
    // The editorial preview and its local twin carry the same records. In a larger
    // edition retrieve authoritative revisions, additional topics and alias evidence.
    if(state.data.release.state==='editorial')return;
  }else{fillReader('<p class="inline-state">Loading the cited article…</p>');}
  try{
    const api=state.api??await state.bulkReady;if(!api)throw Error('data');
    const rec=await api.article(id);
    if(epoch!==state.epoch)return;
    if(!rec){
      if(!bundled||api.manifest.complete)fillReader('<h2>Article unavailable</h2><p>This page ID is outside the currently published index.</p>');
      return;
    }
    const record=bundled?{...rec,paths:bundled.paths}:rec;
    state.bulkCache.set(id,record);presentArticle(record,section,epoch);
  }catch{if(epoch===state.epoch&&!bundled)fillReader('<h2>Article could not load</h2><p>The data host could not be reached. You can retry this article or continue browsing the local field guide.</p><button class="primary" data-act="retry-page">Retry article</button>');}
}
function presentArticle(a,section,epoch){
  state.reader=a;state.map.focusArticle(a);locationText(a.title);
  if(section!==undefined){
    const view=sectionPane(a,section);fillReader(view.html);
    document.title=(view.section?.name??'Section')+' · '+a.title+' · Knowledge Atlas';
    if(view.section&&state.data.byId.get(a.id)?.rev===a.rev){
      state.sectionNotes??=get('section-notes').catch(()=>{state.sectionNotes=null;return {};});
      state.sectionNotes.then(notes=>{
        if(epoch!==state.epoch)return;
        const excerpt=(notes[a.rev]??[]).filter(([name])=>name===view.section.name)[view.section.occurrence-1]?.[1];
        if(excerpt){const p=$('#section-excerpt');if(p){p.textContent=excerpt;p.hidden=false;}}
      });
    }
    return;
  }
  fillReader(articlePane(a,state.data,state.data.regions.get(a.domain),LESSONS));
  const archived=$('#reader .archived-overview');
  if(archived)mountHistoricalOverview(archived,a);
  document.title=a.title+' · Knowledge Atlas';
}
function page(content){
  $('#page').hidden=false;$('#page').innerHTML=content;$('#page').scrollTop=0;
  dismissReader();showGuide(false);
}
function listingHeader(kicker,title,desc){return `<div class="page-head"><span class="eyebrow"><span class="rule"></span>${esc(kicker)}</span><h1>${esc(title)}</h1><p>${esc(desc)}</p></div>`;}
function lessonsPage(){
  const choices=Object.entries(state.data.catalog.routes).map(([id,r])=>`<section class="lesson-group" style="--tone:${r.color}"><h2>${tone(r.color,icon(r.icon))}${esc(r.title)}</h2>${routeLessons(id).map(l=>link(['lesson',l.id],l.title,l.question,icon('book',16))).join('')}</section>`).join('');
  page(listingHeader('LEARNING LIBRARY','Interactive lessons','Change a variable, examine the result, and follow the evidence behind it.')+`<div class="page-grid">${choices}</div>`);
}
function outlinePage(){
  const sections=state.data.territories.features.filter(f=>f.properties.id!=='uncertain').map(({properties:p})=>{
    const item=state.data.catalog.subjects[p.id];
    const fields=Object.entries(item.fields).map(([f,families])=>`<details><summary>${esc(f)}</summary>${Object.entries(families).map(([name,titles])=>`<details><summary>${esc(name)}</summary><div class="outline-leaves">${titles.map(t=>articleLink(t,state.data)).join('')}</div></details>`).join('')}</details>`).join('');
    return `<details class="outline-territory" style="--tone:${p.ink}"><summary><i class="dot" style="--tone:${p.color}"></i><strong>${esc(p.title)}</strong></summary><p>${esc(item.intro)}</p>${fields}<a class="mini-link" href="${pathTo('browse',p.id,1)}">Every indexed article in this territory ${icon('arrow',13)}</a></details>`;
  }).join('');
  page(listingHeader('SUBJECT INDEX','The atlas outline','Expand a territory, field, and topic family to reach an article. The territory index also includes the published snapshot records.')+`<div class="outline-list">${sections}<a class="browse-all" href="#/browse/uncertain/1">Articles with uncertain placement ${icon('arrow',13)}</a></div>`);
}
async function browsePage(domain,n,epoch){
  const p=region(domain);if(!p){notFound();return;}
  const current=Math.max(1,Number.parseInt(n)||1);
  page(listingHeader('TERRITORY INDEX',p.title,'Articles ordered by title in this edition.')+'<div id="browse-results">Loading index…</div>');
  async function show(){
    let items,pages,total,error=false;
    try{
      const api=state.api??await state.bulkReady;
      if(!api)throw Error('offline');const data=await api.browse(domain,{page:current-1});
      items=data.items;pages=data.pages;total=data.total;
    }catch{
      const localItems=state.data.catalog.articles.filter(a=>a.domain===domain).sort((a,b)=>a.title.localeCompare(b.title));
      total=localItems.length;pages=Math.ceil(total/40);items=localItems.slice((current-1)*40,current*40);error=true;
    }
    if(epoch!==state.epoch||!$('#browse-results'))return;
    $('#browse-results').innerHTML=`${error?`<p class="data-warning">The remote index is unavailable. Showing locally bundled articles. <button data-act="retry-page">Retry</button></p>`:''}<p class="list-meta">${countLabel(total)} articles · Page ${current} of ${Math.max(pages,1)}</p><div class="index-items">${items.map(a=>link(['article',a.id],a.title,'',icon('file',14),'compact')).join('')||'<p>No articles on this page.</p>'}</div><div class="pager">${current>1?link(['browse',domain,current-1],'Previous page'):''}${current<pages?link(['browse',domain,current+1],'Next page'):''}</div>`;
  } await show();
}
function notFound(){page(listingHeader('NAVIGATION','This destination is unavailable','Open the world map or use the topic index to locate the article.')+'<a class="primary" href="#/">Open the map</a>');}
async function render(){
  if(!state.data)return;
  const epoch=++state.epoch;state.cleanup?.();state.cleanup=null;
  const parts=parseRoute();state.renderParts=parts;const [kind,key,field,family]=parts;
  state.map.guideBranch=null;
  $('.workspace').classList.toggle('world-home',!kind||kind==='content');
  if(kind!=='article'&&kind!=='connection')state.lastBranch=null;
  dismissReader();$('#page').hidden=true;$('#page').replaceChildren();
  $('#layer-menu').hidden=true;state.layerOpen=false;$('.layer-button').setAttribute('aria-expanded','false');
  const tab=kind==='lesson'||kind==='lessons'?'lessons':['outline','browse','linked'].includes(kind)?'outline':'map';
  document.querySelectorAll('[data-nav]').forEach(el=>{if(el.dataset.nav===tab)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current');});
  document.title='Knowledge Atlas · '+(tab==='map'?'The world map':tab);
  guideHome();locationText();showGuide(false);
  if(!kind||kind==='content'){state.map.fit();return;}
  if(kind==='subject'&&key==='uncertain'){state.map.focusRegion(key);await browsePage(key,1,epoch);return;}
  if(kind==='route'||kind==='subject'){
    if(!branchView(kind,key,field,family)){notFound();return;}
    if(innerWidth<800)showGuide(true);
    return;
  }
  if(kind==='article'||kind==='connection'){
    const branch=history.state?.atlasBranch??state.lastBranch;
    if(branch)branchView(...branch);
    if(kind==='article'){await openArticle(Number(key),epoch,field==='section'?family:undefined);return;}
    const edge=state.data.connections.find(c=>c.id===key);
    if(!edge){notFound();return;}
    state.map.focusGroup([state.data.byTitle.get(edge.from),state.data.byTitle.get(edge.to)].filter(Boolean),'connection','nature');
    locationText('Connection');fillReader(evidencePane(edge,state.data));return;
  }
  if(kind==='outline'){outlinePage();return;}
  if(kind==='browse'){await browsePage(key,field,epoch);return;}
  if(kind==='linked'){
    const branch=parts.slice(1,5);
    if(!familyMembers(state.data,branch)){notFound();return;}
    page(listingHeader('TOPIC FAMILY',branch[3]+' in other articles','These articles link to a member of the topic family. Each row names a link retained from its cited Wikipedia revision.')+'<div id="linked-index">Reading article links…</div>');
    await showFamilyLinks($('#linked-index'),state.data,branch,parts[5],state.bulkReady);
    return;
  }
  if(kind==='lessons'){lessonsPage();return;}
  if(kind==='evaluation'){
    page(listingHeader('RESEARCH RECORD','Coverage & evaluation','Follow the Wikipedia inventory, public release checks, and held-out placement comparison.')+'<div class="evaluation-view" id="evaluation-data">Reading build measurements…</div>');
    const published=location.hostname==='burnycoder.github.io'?state.data.release.dataset+'/resolve/main/status/build.json':null;
    state.cleanup=mountEvaluation($('#evaluation-data'),local('data/build-status.json'),published,id=>region(id)?.title??id,state.data.release.state==='snapshot');document.title='Coverage & evaluation · Knowledge Atlas';return;
  }
  if(kind==='lesson'){
    const l=LESSONS.find(l=>l.id===key);if(!l){notFound();return;}
    page(`<div class="lesson-nav"><a href="#/lessons" class="mini-link">${icon('back',15)} All lessons</a><a class="mini-link" href="${pathTo('route',l.route)}">${esc(state.data.catalog.routes[l.route].title)} ${icon('arrow',13)}</a></div><div id="lesson-app"></div>`);
    state.cleanup=mountLesson($('#lesson-app'),key);document.title=l.title+' · Knowledge Atlas';return;
  }
  if(kind==='coverage'){openDialog('about');state.map.fit();return;}
  notFound();
}
function openDialog(which,query=''){
  const dialog=$('#dialog');state.dialogView=which;state.returnFocus=document.activeElement;
  const c=$('#dialog-content');c.innerHTML=`<div class="dialog-bar"><span class="eyebrow">${icon(which==='search'?'search':'compass',14)} ${which==='search'?'TOPIC SEARCH':'FIELD GUIDE'}</span>${hintBtn('Close dialog','close-dialog','close')}</div>`;
  if(which==='search'){
    c.insertAdjacentHTML('beforeend',`<div class="search-box">${icon('search',20)}<input id="topic-query" type="search" aria-label="Search articles, routes and lessons" placeholder="Search articles, routes, and lessons" autocomplete="off"></div><div id="search-results" aria-live="polite"></div>`);
    $('#topic-query').value=query;
    $('#topic-query').addEventListener('input',e=>searchResults(e.target.value));
    $('#topic-query').addEventListener('keydown',e=>{if(e.key==='ArrowDown'){e.preventDefault();$('#search-results a')?.focus();}});
  }else if(which==='help'){
    c.insertAdjacentHTML('beforeend',`<h2>How to read the map</h2><p>Colors mark subject territories. Dots locate individual articles. Select a dotted connection to see the relationship and its source.</p><p>Scroll or pinch to zoom. Drag to pan. With the map focused, use the arrow keys, +, −, and Home. The outline offers a text route to every destination.</p><a class="primary" href="#/outline">Open the outline ${icon('arrow',15)}</a>`);
  }else {
    const manifest=state.api?.manifest,available=manifest?.counts?.articles??state.data.catalog.articles.length;
    const content=manifest?.coverage?.content;
    c.insertAdjacentHTML('beforeend',`<h2>About the atlas</h2><p>A visual geography of the English Wikipedia edition dated November 1, 2026. The shapes and distances guide navigation. Open an article’s field notes for the evidence behind its placement.</p>
      <div class="coverage-count"><strong>${countLabel(available)}</strong><span>available articles · ${manifest?.complete?'verified snapshot':'partial edition'}</span></div>
      <p>The full edition counts each public, non-redirect article-namespace page once. Redirects act as alternative search titles. Edition status tracks the published inventory.</p>
      ${content?`<p>${countLabel(content.introductions.excerpt)} cards open with a Wikipedia excerpt. ${countLabel(content.introductions.description)} use an atlas description and ${countLabel(content.introductions.reference)} give a brief reference note. Across the map, ${countLabel(content.cardsWithSections)} articles link to their Wikipedia sections.</p>`:''}
      <a class="primary" href="#/evaluation">View coverage and evaluation ${icon('arrow',15)}</a><div class="dialog-sources">${source(state.data.release.dataset,'Hugging Face dataset')}${source(repo,'Source code and research')}${source('https://en.wikipedia.org/wiki/Wikipedia:Contents/Outlines','Wikipedia subject outlines')}${source('https://creativecommons.org/licenses/by-sa/4.0/','Wikipedia text attribution and license')}</div>`);
  }
  if(!dialog.open)dialog.showModal();
  if(which==='search'){$('#topic-query').focus();searchResults(query);}
}
function closeDialog(){if($('#dialog').open)$('#dialog').close();}
async function followRelated(title) {
  const epoch=state.epoch;
  try {
    const api=state.api??await state.bulkReady;
    if(api){
      const hits=await api.search(title,{limit:8});
      if(epoch!==state.epoch)return;
      const normalize=value=>value.replaceAll('_',' ').normalize('NFC').toLowerCase();
      const hit=hits.find(a=>normalize(a.matched??a.title)===normalize(title));
      if(hit){go('article',hit.id);return;}
    }
  }catch{/* The bundled title finder remains available when the public index is offline. */}
  if(epoch===state.epoch)openDialog('search',title);
}
function searchResults(value){
  const epoch=++state.searchEpoch,q=value.trim(),box=$('#search-results');if(!box)return;
  clearTimeout(state.searchTimer);
  const routes=Object.entries(state.data.catalog.routes).filter(([,r])=>q&&r.title.toLowerCase().includes(q.toLowerCase()));
  const lessons=LESSONS.filter(l=>q&&(l.title+' '+l.article).toLowerCase().includes(q.toLowerCase())).slice(0,4);
  const localHits=localSearch(q);
  function display(hits,note='',retry=false){
    if(epoch!==state.searchEpoch||!$('#search-results'))return;
    const articles=hits.map(a=>link(['article',a.id],a.title,a.matched&&a.matched!==a.title?'Alias · '+a.matched:region(a.domain)?.label??'Article',icon('file',16),'search-row')).join('');
    const message=note||(!hits.length&&!routes.length&&!lessons.length?'No matching topics in the available edition.':'');
    box.innerHTML=q?`${routes.map(([id,r])=>link(['route',id],r.title,'Specialist route',tone(r.color,icon(r.icon,16)),'search-row')).join('')}${articles}${lessons.map(l=>link(['lesson',l.id],l.title,'Interactive lesson',icon('lesson',15),'search-row')).join('')}${message?`<p class="list-meta">${esc(message)}</p>`:''}${retry?'<button type="button" class="mini-link" data-act="retry-search">Retry search</button>':''}`:
      `<div class="section-label">Start exploring</div>${['Twill','Fourier analysis','Gettier problem','Artificial intelligence','Gravitational wave'].map(t=>articleLink(t,state.data)).join('')}`;
  }
  // Most snapshot titles require a network lookup. Local matches can appear while that request runs.
  display(localHits,q&&state.data.release.url?'Searching the article index…':'');
  if(q&&state.data.release.url){state.searchTimer=setTimeout(async()=>{
    try {
      const api=state.api??await state.bulkReady;if(!api)throw Error('offline');
      const remote=await api.search(q,{limit:22});
      const byId=new Map([...localHits,...remote].map(a=>[a.id,a]));
      const combined=[...byId.values()].sort((a,b)=>Number(b.title.toLowerCase()===q.toLowerCase())-Number(a.title.toLowerCase()===q.toLowerCase()));
      display(combined.slice(0,24));
    }catch{display(localHits,'The article index is temporarily unavailable.',true);}
  },170);}
}
function layers(){
  state.layerOpen=!state.layerOpen;const el=$('#layer-menu');el.hidden=!state.layerOpen;
  $('.layer-button').setAttribute('aria-expanded',String(state.layerOpen));
  if(!state.layerOpen)return;
  el.innerHTML=`<strong>Map layers</strong>${[['showLabels','Place names'],['showPoints','Article locations'],['showLinks','Connections'],['showRelief','Terrain contours']].map(([key,name])=>`<label><input type="checkbox" data-layer="${key}" ${state.map[key]?'checked':''}> ${name}</label>`).join('')}`;
}
async function share(){
  try{await navigator.clipboard.writeText(location.href);toast('Link copied');}
  catch{toast('Copy the article address from your browser.');}
}
function actions(){
  document.addEventListener('atlas-hits',e=>{
    const dialog=$('#dialog');state.dialogView='map-hits';state.returnFocus=document.activeElement;
    $('#dialog-content').innerHTML=`<div class="dialog-bar"><span class="eyebrow">MAP LOCATIONS</span>${hintBtn('Close dialog','close-dialog','close')}</div><h2>Articles at this point</h2>${e.detail.map(a=>link(['article',a.id],a.title,'',icon('pin',15),'compact')).join('')}`;
    if(!dialog.open)dialog.showModal();
  });
  document.addEventListener('click',e=>{
    const anchor=e.target.closest('a');if(anchor?.getAttribute('href')?.startsWith('#/')){
      if(anchor.href===location.href){e.preventDefault();render();}
      if($('#dialog').open)closeDialog();
      if(anchor.hash.startsWith('#/article')&&state.lastBranch){
        const branch=state.lastBranch; e.preventDefault();history.pushState({atlasBranch:branch},'',anchor.hash);render();return;
      }
    }
    const find=e.target.closest('[data-find]');if(find){followRelated(find.dataset.find);return;}
    const tab=e.target.closest('[data-tab]');if(tab){state.tab=tab.dataset.tab;guideHome();return;}
    const act=e.target.closest('[data-act]')?.dataset.act;
    if(act==='home'){go();return;}if(act==='fit'){state.map.fit();return;}
    if(act==='zoom-in'||act==='zoom-out'){state.map.step(act==='zoom-in'?1.65:1/1.65);return;}
    if(act==='layers'){layers();return;}
    if(act==='share'){share();return;}
    if(act==='search'||act==='help'||act==='about'){openDialog(act);return;}
    if(act==='mobile-guide'){showGuide(!state.sideOpen);return;}
    if(act==='close-dialog'){closeDialog();return;}
    if(act==='close-reader'){const last=history.state?.atlasBranch??state.lastBranch;last?go(...last):go();return;}
    if(act==='retry-search'){if(!state.api)state.bulkReady=connectBulk();searchResults($('#topic-query').value);return;}
    if(act==='retry-page'){if(!state.api)state.bulkReady=connectBulk();render();}
    if(act==='retry-tiles'){if(state.api)attachBulkMap(state.api);else state.bulkReady=connectBulk();}
  });
  document.addEventListener('change',e=>{const k=e.target.dataset.layer;if(k){state.map[k]=e.target.checked;state.map.draw();}});
  document.addEventListener('keydown',e=>{
    if((e.key==='/'||((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'))&&!['INPUT','TEXTAREA'].includes(e.target.tagName)){e.preventDefault();openDialog('search');}
    if(e.key==='Escape'&&!$('#dialog').open){if(!$('#reader').hidden){go(...(state.lastBranch??[]));}else if(state.sideOpen){showGuide(false);}else if(state.layerOpen){layers();}}
  });
  $('#dialog').addEventListener('click',e=>{if(e.target===$('#dialog')){const b=$('#dialog').getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)closeDialog();}});
  $('#dialog').addEventListener('close',()=>{state.searchEpoch++;state.returnFocus?.focus?.();});
  window.addEventListener('hashchange',()=>{closeDialog();render();});
}
function attachBulkMap(api){
  $('#tile-status').hidden=true;
  state.map.connectBulk(api,()=>{$('#tile-status').hidden=false;},()=>{$('#tile-status').hidden=true;});
}
async function connectBulk(){
  const f=state.data.release;if(!f.url)return null;
  try{
    // Public adapter also ships with the Python-generated data packages.
    const mod=await import(/* @vite-ignore */ local('atlas-data.js').href);
    const api=await mod.openAtlas(f.url);state.api=api;state.apiError=false;
    $('#available').textContent=countLabel(api.manifest.counts.articles)+' articles · '+(api.manifest.complete?'full edition':'preview');
    attachBulkMap(api);return api;
  }catch{state.apiError=true;$('#tile-status').hidden=false;return null;}
}
async function start(){
  shell();
  const initialControls=[...$('#app').querySelectorAll('button[data-act]:enabled')];
  initialControls.forEach(control=>{control.disabled=true;});
  try{
    const [catalog,territories,land,relief,release,connections]=await Promise.all(['catalog','territories','land','relief','release','connections'].map(get));
    const byId=new Map(catalog.articles.map(a=>[a.id,a])),byTitle=new Map(catalog.articles.map(a=>[a.title,a]));
    for(const [t,n] of Object.entries(catalog.aliases))if(byId.has(n))byTitle.set(t,byId.get(n));
    state.data={catalog,territories,land,relief,release,connections,byId,byTitle,regions:new Map(territories.features.map(f=>[f.properties.id,f]))};
    state.map=new AtlasMap($('#map-area'),state.data,go,ratio=>{$('.canvas-area').dataset.scale=Math.round(ratio*10)/10;});
    actions();initialControls.forEach(control=>{control.disabled=false;});
    $('#available').textContent=countLabel(catalog.articles.length)+' local articles';
    state.bulkReady=connectBulk();await render();
  }catch(error){
    console.error(error);$('#guide').innerHTML='<div class="guide-heading"><h1>Atlas data unavailable</h1><p>Check your connection, then reload the local map data.</p><button class="primary" id="reload-atlas">Reload atlas</button></div>';$('#reload-atlas').onclick=()=>location.reload();
  }
}
start();
