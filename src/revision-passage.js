// Read an optional historical overview only when the snapshot card has an atlas description.
// MediaWiki identifies revisions with oldid and allows anonymous CORS reads with origin=*.
// https://www.mediawiki.org/wiki/API:Parsing_wikitext · https://www.mediawiki.org/wiki/API:Cross-site_requests
import {source,wiki} from './ui.js';

const overviewHeading=/^(overview|description|general description|definition|general information|geography|biography)$/i;

export async function parseRevision(article,prop,section,fetcher=fetch) {
  const url=new URL('https://en.wikipedia.org/w/api.php');
  url.search=new URLSearchParams({action:'parse',format:'json',formatversion:'2',origin:'*',
    oldid:String(article.rev),prop:'revid|'+prop});
  if(section!==undefined)url.searchParams.set('section',section);
  const response=await fetcher(url,{credentials:'omit',signal:AbortSignal.timeout(15000)});
  if(!response.ok)throw Error('Wikipedia could not return this revision');
  const {parse}=await response.json();
  if(parse?.pageid!==article.id||parse.revid!==article.rev)throw Error('Wikipedia revision identity differs from this article');
  return parse;
}

function paragraph(html) {
  // Template contents remain detached. Only their paragraph text ever reaches the reader.
  // https://developer.mozilla.org/en-US/docs/Web/HTML/Element/template
  const template=document.createElement('template');
  template.innerHTML=html??'';
  const fragment=template.content;
  fragment.querySelectorAll('table,figure,style,script,aside,.hatnote,.metadata,.shortdescription,.reference,sup.reference').forEach(node=>node.remove());
  for(const p of fragment.querySelectorAll('p')){
    const text=p.textContent.replace(/\s+/g,' ').trim();
    if(text.length<18)continue;
    if(text.length<=420)return text;
    const prefix=text.slice(0,420),sentence=prefix.match(/^.{55,}[.!?](?=\s)/u);
    return sentence?sentence[0]:prefix.replace(/\s+\S*$/u,'')+'…';
  }
  return '';
}

export async function historicalOverview(article,read=parseRevision,extract=paragraph) {
  if(article.introKind!=='description')return null;
  const intro=extract((await read(article,'text','0')).text);
  if(intro)return {text:intro,label:'Introduction',anchor:''};
  const metadata=await read(article,'sections');
  const heading=metadata.sections?.find(item=>overviewHeading.test(item.line)&&/^\d+$/.test(item.index));
  if(!heading)return null;
  const text=extract((await read(article,'text',heading.index)).text);
  return text?{text,label:heading.line,anchor:heading.anchor}:null;
}

export function mountHistoricalOverview(host,article) {
  const button=host.querySelector('button'),status=host.querySelector('[role="status"]');
  button.addEventListener('click',async()=>{
    button.disabled=true;
    status.hidden=false;
    status.textContent='Checking the cited Wikipedia revision…';
    try{
      const result=await historicalOverview(article);
      // Navigation replaces this element, so a slow response cannot populate a different card.
      if(!host.isConnected)return;
      if(result){
        const excerpt=document.createElement('p');
        excerpt.className='reader-intro';excerpt.textContent=result.text;
        const target=wiki(article.title,article.rev)+(result.anchor?'#'+encodeURIComponent(result.anchor):'');
        status.innerHTML=source(target,'From Wikipedia · '+result.label);
        const summary=host.previousElementSibling;
        if(summary?.classList.contains('reader-intro'))summary.hidden=true;
        host.insertBefore(excerpt,status);
      }else status.textContent='The sections checked yielded no overview paragraph.';
      button.remove();
    }catch{
      if(!host.isConnected)return;
      status.textContent='The archived passage could not be loaded.';
      button.textContent='Retry Wikipedia';button.disabled=false;
    }
  });
}
