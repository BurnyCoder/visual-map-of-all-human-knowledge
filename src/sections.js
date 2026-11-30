// Duplicate heading names have distinct Wikimedia anchors. Keep the map address tied to the same page ID.
import {esc,icon,pathTo,source,wiki} from './ui.js';

export function sectionIndex(article) {
  const seen=new Map(),entries=[];
  for(const heading of article.sections??[]){
    const name=typeof heading==='string'?heading:heading.title??heading.heading??'';
    if(!name)continue;
    const occurrence=(seen.get(name)??0)+1;seen.set(name,occurrence);
    const anchor=(typeof heading==='object'&&heading.anchor)||name.replaceAll(' ','_')+(occurrence>1?'_'+occurrence:'');
    entries.push({name,anchor,occurrence});
  }
  return entries;
}
export function sectionPane(article,key) {
  const sections=sectionIndex(article),index=sections.findIndex(s=>s.anchor===key),section=sections[index];
  const back=`<a class="mini-link" href="${pathTo('article',article.id)}">${icon('back',14)} Back to ${esc(article.title)}</a>`;
  if(!section)return {html:`${back}<h2>Section unavailable</h2><p>Open the article for the headings present in this revision.</p>`};
  const url=wiki(article.title,article.rev)+'#'+encodeURIComponent(section.anchor);
  const siblings=[sections[index-1],sections[index+1]].map((s,i)=>s?`<a class="article-link" href="${pathTo('article',article.id,'section',s.anchor)}">${icon(i?'next':'prev',14)} <span>${esc(s.name)}</span></a>`:'').join('');
  return {section,html:`${back}<p class="eyebrow">WIKIPEDIA SECTION · ${index+1} OF ${sections.length}</p><h2>${esc(section.name)}</h2>
    <div class="reader-actions">${source(url,'Read this section on Wikipedia')}<button data-act="share">${icon('share',14)} Share</button></div>
    <p class="reader-intro" id="section-excerpt" hidden></p>${siblings?`<h3>Adjacent sections</h3><div class="link-list">${siblings}</div>`:''}
    <footer class="attribution">${esc(article.title)} · Wikipedia contributors · Revision ${article.rev} · ${source('https://creativecommons.org/licenses/by-sa/4.0/','CC BY-SA 4.0')}</footer>`};
}
