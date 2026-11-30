// Examples and qualitative readings come from the saved article-level evaluation records.
import {countLabel,esc,pathTo,source,wiki} from './ui.js';

const strata={lowLink:'Few outgoing links',multiDomain:'Evidence for multiple fields'};
const judgments={supported:'Supported',plausible:'Plausible',misplaced:'Misplaced',abstained:'Abstained','insufficient-evidence':'Insufficient evidence'};
const options=(labels,value)=>Object.entries(labels).map(([key,label])=>`<option value="${esc(key)}" ${key===value?'selected':''}>${esc(label)}</option>`).join('');
const mapLink=(article,available)=>available?`<a class="mini-link" href="${pathTo('article',article.id)}">Find on the map</a>`:'';

export function disagreementList(data,field,domainLabel,available) {
  if(!data)return '';
  const chosen=field?data.perField[field]??{}:data.overall;
  const labels={combined:'Only the combined method matched',topicOnly:'Only the topic baseline matched'};
  const rows=Object.entries(labels).filter(([key])=>chosen[key]).map(([key,label])=>{
    const {count,article}=chosen[key];
    const refs=article.references.map(([revision,section])=>source(wiki('',revision),section?'Reference list · '+section:'Reference list'));
    return `<li><b>${label}</b> · ${countLabel(count)} ${count===1?'article':'articles'}<br><strong>${esc(article.title)}</strong>
      <dl class="measure-pairs"><dt>Accepted homes</dt><dd>${esc(article.accepted.map(domainLabel).join(', '))}</dd>
      <dt>Combined method</dt><dd>${esc(domainLabel(article.combined))}</dd><dt>Topic baseline</dt><dd>${esc(domainLabel(article.topicOnly))}</dd></dl>
      <div class="audit-sources">${mapLink(article,available)}${source(wiki('',article.rev),'Article revision')}${[...new Set(refs)].join('')}</div></li>`;
  });
  return `<details class="build-history"><summary>Where the methods differed</summary>${rows.length?
    `<p>Each example has the lowest page ID among articles with that outcome in the selected group.</p><ul class="audit-examples">${rows.join('')}</ul>`:
    '<p>No page in this group matched an accepted home with only one of the two methods.</p>'}</details>`;
}

export function articleAudit(review,field='lowLink',judgment='',domainLabel=id=>id,available=false) {
  if(!review)return '';
  const group=review.strata[field];
  if(!group)return '';
  const cases=review.cases.filter(c=>c.stratum===field&&(!judgment||c.judgment===judgment));
  const entries=cases.map(c=>{
    const extra=[...(c.placementSources??[]),...(c.additionalSources??[])].filter(url=>typeof url==='string'&&/^https?:\/\//i.test(url));
    const links=[...new Set(extra)].filter(url=>url!==c.source).map((url,i)=>source(url,`Supporting source ${i+1}`));
    return `<details class="audit-entry"><summary><strong>${esc(c.title)}</strong> · ${esc(judgments[c.judgment])}</summary>
      <p>Atlas home · ${esc(domainLabel(c.domain))}${c.alternateHome?' · Suggested home · '+esc(domainLabel(c.alternateHome)):''}</p>
      <p>${esc(c.evidence)}</p>${c.unsupportedRelation?`<p>Unsupported relationship · ${esc(c.unsupportedRelation)}</p>`:''}
      ${c.missingSource?'<p>The reviewer identified a missing source.</p>':''}
      <div class="audit-sources">${mapLink(c,available)}${source(wiki('',c.revision),'Article revision')}${links.join('')}</div></details>`;
  });
  return `<section><h2>Article-level review</h2><p>The reviewer checked individual Wikipedia revisions for articles with few links and for articles with evidence in several fields. The judgments describe the sampled pages.</p>
    <div class="audit-selectors"><label class="scope-label">Sample <select id="audit-field">${options(strata,field)}</select></label>
    <label class="scope-label">Assessment <select id="audit-judgment">${options({'':'All assessments',...judgments},judgment)}</select></label></div>
    <p>${countLabel(cases.length)} of ${countLabel(group.sampled)} sampled entries shown · ${countLabel(group.eligible)} eligible articles in this group.</p>
    ${entries.join('')}${source('https://github.com/BurnyCoder/visual-map-of-all-human-knowledge/blob/main/reports/experiments/placement/qualitative.md','Full review and source records')}</section>`;
}
