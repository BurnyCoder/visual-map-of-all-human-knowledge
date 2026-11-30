// Read only the data needed for a selected page. All source-derived strings are
// escaped before they enter HTML. Wikipedia revision links preserve attribution.
import {esc,icon,pathTo,source,wiki} from './ui.js';
import {sectionIndex} from './sections.js';

export function evidencePane(edge,data) {
  const cited=data.byTitle.get(edge.articleSource);
  const url=cited?wiki(cited.title,cited.rev):edge.source;
  return `<span class="eyebrow">${icon('link',14)} ${esc(edge.relation)}</span>
    <h2>${esc(edge.label)}</h2><p class="reader-intro">${esc(edge.evidence)}</p>
    <h3>Connected articles</h3><div class="link-list">${[edge.from,edge.to].map(t=>articleLink(t,data)).join('')}</div>
    <h3>Supporting source</h3>${source(url,edge.sourceTitle??cited?.title??'Source')}`;
}
export function articleLink(title,data) {
  const a=data.byTitle.get(title);
  return a?`<a class="article-link" href="${pathTo('article',a.id)}">${icon('file',15)}<span>${esc(title)}</span>${icon('next',14)}</a>`:
    `<button type="button" class="article-link" data-find="${esc(title)}">${icon('search',15)}<span>${esc(title)}</span>${icon('next',14)}</button>`;
}
export function articlePane(a,data,region,lessons) {
  const wp=wiki(a.title,a.rev),related=(a.links??[]).slice(0,14);
  const edges=data.connections.filter(c=>a.title===c.from||a.title===c.to);
  const units=lessons.filter(l=>data.byTitle.get(l.article)?.id===a.id||l.article===a.title);
  const path=(a.paths??[])[0];
  const branchSource=path&&data.byTitle.get(data.catalog[path[0]]?.[path[1]]?.wiki);
  const why=esc(a.why).replace(/Wikipedia revision (\d+)/gi,(_,n)=>source(wiki('',n),'Wikipedia revision '+n));
  // Cite the rule that actually supplied the placement of this kind of page.
  const placementSource=a.disambiguation
    ? source('https://en.wikipedia.org/w/index.php?oldid=1378586404','Wikipedia disambiguation guideline')
    : path?'':source('https://meta.wikimedia.org/w/index.php?oldid=30923401','Wikimedia topic model');
  const dom=region?.properties??{id:a.domain,label:a.domain??'Unplaced',color:'#bbb'};
  const sections=sectionIndex(a).map(s=>`<a href="${pathTo('article',a.id,'section',s.anchor)}">${esc(s.name)} ${icon('next',12)}</a>`);
  const alternates=(a.alternateDomains??[]).filter(x=>data.regions.has(x.domain)).map(x=>{
    const name=data.regions.get(x.domain).properties.title;
    const evidence=x.basis==='outline'?x.label:`${x.label} · model score ${Number(x.score).toFixed(2)}`;
    return `<li><a class="mini-link" href="${pathTo('subject',x.domain)}">${esc(name)}</a> · ${source(x.source,evidence)}</li>`;
  });
  return `<span class="eyebrow"><i class="dot" style="--tone:${esc(dom.color)}"></i>${esc(dom.label)}</span>
    <h2>${esc(a.title)}</h2><div class="reader-actions">${source(wp,'Wikipedia revision')}<button data-act="share">${icon('share',14)} Share</button></div>
    <p class="reader-intro">${esc(a.lead||'This entry is indexed from the cited Wikipedia revision. The source page gives its available description and navigation.')}</p>
    ${a.introKind==='description'?'<div class="archived-overview"><button class="mini-link" type="button">Look for a Wikipedia overview</button><p class="attribution" role="status" hidden></p></div>':''}
    ${units.length?`<h3>Interactive lessons</h3><div class="link-list">${units.map(l=>`<a class="article-link" href="${pathTo('lesson',l.id)}">${icon('lesson',16)}<span>${esc(l.title)}</span>${icon('next',14)}</a>`).join('')}</div>`:''}
    <details class="reader-section" open><summary>Why here? ${icon('down',14)}</summary><p>${why}</p>${placementSource}${path?`<a class="mini-link" href="${pathTo(path[0]==='routes'?'route':'subject',path[1],path[2],path[3])}">Explore this branch ${icon('arrow',13)}</a>`:''}${(a.paths?.length??0)>1?`<div class="path-chips">${a.paths.slice(1,7).map(([kind,k,f,fam])=>`<a href="${pathTo(kind==='routes'?'route':'subject',k,f,fam)}">${esc(fam||f||k)}</a>`).join('')}</div>`:''}</details>
    ${branchSource?`<div class="attribution">Branch context · ${source(wiki(branchSource.title,branchSource.rev),branchSource.title)}</div>`:''}
    ${alternates.length?`<details class="reader-section" open><summary>Other subject memberships ${icon('down',14)}</summary><ul>${alternates.join('')}</ul></details>`:''}
    ${edges.length?`<h3>Cited connections</h3>${edges.map(c=>`<a class="article-link" href="${pathTo('connection',c.id)}">${icon('link',16)}<span>${esc(c.label)}</span>${icon('next',14)}</a>`).join('')}`:''}
    ${sections.length?`<details class="reader-section"><summary>Wikipedia sections <span>${sections.length} ${icon('down',14)}</span></summary><div class="section-list">${sections.join('')}</div></details>`:''}
    ${related.length?`<details class="reader-section"><summary>Links from the article ${icon('down',14)}</summary><div class="link-list">${related.map(t=>articleLink(t,data)).join('')}</div></details>`:''}
    <footer class="attribution">${a.introKind==='reference'||a.introKind==='description'?'Source for this card':'Introduction shortened or adapted from'} ${source(wp,a.title)} by Wikipedia contributors. ${source('https://creativecommons.org/licenses/by-sa/4.0/','CC BY-SA 4.0')} · Revision ${Number(a.rev)}.</footer>`;
}
