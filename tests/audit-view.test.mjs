import test from 'node:test';
import assert from 'node:assert/strict';
import {articleAudit,disagreementList} from '../src/audit-view.js';

test('discordant examples use the selected field and both historical citations',()=>{
  const article={id:13,rev:94,title:'Example & study',accepted:['nature'],combined:'history',topicOnly:'nature',references:[[95,'Science']]};
  const data={overall:{topicOnly:{count:5,article}},perField:{Science:{topicOnly:{count:2,article}}}};
  const html=disagreementList(data,'Science',id=>id==='nature'?'Natural sciences':id,true);
  assert.match(html,/2 articles/);assert.match(html,/Natural sciences/);assert.match(html,/Example &amp; study/);
  for(const link of ['#/article/13','oldid=94','oldid=95'])assert.ok(html.includes(link));
  assert.doesNotMatch(disagreementList(data,'',id=>id,false),/#\/article\//);
  assert.match(disagreementList(data,'Empty',id=>id,true),/No page in this group/);
});

test('filtering the source readings preserves missing sources, concrete objections and canonical IDs',()=>{
  const page={id:12,revision:88,title:'Shared & cited',domain:'culture',alternateHome:'history',judgment:'misplaced',
    evidence:'The opening section describes an event.',unsupportedRelation:'An unrelated association.',missingSource:true,
    source:'https://en.wikipedia.org/w/index.php?oldid=88',placementSources:[],additionalSources:[]};
  const review={strata:{lowLink:{sampled:1,eligible:50},multiDomain:{sampled:1,eligible:26}},
    cases:[{...page,stratum:'lowLink'},{...page,stratum:'multiDomain',judgment:'plausible'}]};
  const html=articleAudit(review,'lowLink','misplaced',id=>id,true);
  assert.match(html,/1 of 1 sampled entries shown/);assert.match(html,/50 eligible articles/);
  assert.match(html,/Shared &amp; cited/);assert.match(html,/An unrelated association/);assert.match(html,/missing source/);
  assert.match(html,/#\/article\/12/);assert.match(html,/oldid=88/);
  assert.doesNotMatch(articleAudit(review,'multiDomain','misplaced',id=>id,true),/#\/article\/12/);
  assert.doesNotMatch(articleAudit(review,'multiDomain','plausible',id=>id,false),/#\/article\/12/);
});
