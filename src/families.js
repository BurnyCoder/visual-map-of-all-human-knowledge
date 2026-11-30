// A reverse link records an observed link in a retained source revision. It can
// connect a specialist family to an article with a different home on the map.
import {countLabel,esc,icon,pathTo,source,wiki} from './ui.js';

export function familyMembers(data,path) {
  const [kind,key,field,family]=path;
  const collection=kind==='route'?'routes':kind==='subject'?'subjects':null;
  return collection?data.catalog[collection]?.[key]?.fields?.[field]?.[family]:null;
}

export function bundledLinks(data,members,pageNumber) {
  const ids=new Set(members.map(t=>data.byTitle.get(t)?.id).filter(Boolean));
  const items=[];
  for(const article of data.catalog.articles){
    if(ids.has(article.id))continue;
    const matched=article.links?.find(t=>ids.has(data.byTitle.get(t)?.id));
    if(matched){
      const member=data.byTitle.get(matched);
      items.push({id:article.id,title:article.title,rev:article.rev,matched,member:member.title,memberId:member.id});
    }
  }
  items.sort((a,b)=>a.title.localeCompare(b.title));
  const size=40,total=items.length;
  return {items:items.slice(pageNumber*size,(pageNumber+1)*size),total,pages:Math.ceil(total/size)};
}

export async function showFamilyLinks(host,data,path,n,connection) {
  const page=Math.max(0,(Number.parseInt(n)||1)-1),members=familyMembers(data,path);
  let index,scope='Bundled field guide';
  if(data.release.url){
    try{
      const api=await connection;
      if(!api?.family||!api.manifest.linkedFamilies)throw Error('unavailable');
      const facet=api.manifest.linkedFamilies.find(f=>f.path.every((x,i)=>x===path[i]));
      index=facet?await api.family(facet.bucket,{page}):{items:[],total:0,pages:0};
      scope=api.manifest.complete?'Full snapshot':'Published subset';
    }catch{if(data.release.state!=='editorial')scope='Remote index unavailable · bundled field guide';}
  }
  index??=bundledLinks(data,members,page);
  if(!host.isConnected)return;
  const row=a=>`<div class="reverse-link"><a class="article-link" href="${pathTo('article',a.id)}">${icon('file',15)}<span>${esc(a.title)}</span>${icon('next',14)}</a><div>Links to ${a.memberId?`<a href="${pathTo('article',a.memberId)}">${esc(a.matched)}</a>`:esc(a.matched)}${a.member&&a.member!==a.matched?` (redirect to ${esc(a.member)})`:''} · ${source(wiki(a.title,a.rev),'Source revision')}</div></div>`;
  const turn=(p,label)=>`<a class="mini-link" href="${pathTo('linked',...path,p+1)}">${esc(label)} ${icon('arrow',13)}</a>`;
  host.innerHTML=`<a class="mini-link" href="${pathTo(...path)}">${icon('back',14)} Back to ${esc(path[3])}</a>
    <p class="list-meta">${esc(scope)} · ${countLabel(index.total)} articles · Page ${page+1} of ${Math.max(1,index.pages)}</p>
    <div class="index-items">${index.items.map(row).join('')||'<p>No matching articles on this page of the index.</p>'}</div>
    <div class="pager">${page>0?turn(page-1,'Previous page'):''}${page+1<index.pages?turn(page+1,'Next page'):''}</div>`;
}
