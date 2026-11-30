import {test} from 'node:test';
import assert from 'node:assert/strict';
import {historicalOverview,parseRevision} from '../src/revision-passage.js';

const glacier={id:71354624,rev:1362433278,title:'Sermeq Konrad Steffen',introKind:'description'};

test('a missing lead can use an explicitly identified descriptive section of the same revision',async()=>{
  const requests=[];
  const read=async(article,prop,section)=>{
    requests.push([prop,section]);
    if(prop==='sections')return {sections:[{line:'Gallery',anchor:'Gallery',index:'2'},
      {line:'Description',anchor:'Description',index:'1'}]};
    return {text:section==='0'?'':'A grounded description from the selected section.'};
  };
  const view=await historicalOverview(glacier,read,text=>text);
  assert.deepEqual(requests,[['text','0'],['sections',undefined],['text','1']]);
  assert.equal(view.anchor,'Description');
  assert.equal(view.label,'Description');
  assert.match(view.text,/grounded description/);
});

test('published excerpts and overview-only records issue no supplemental requests',async()=>{
  for(const introKind of ['excerpt','reference',undefined]){
    assert.equal(await historicalOverview({...glacier,introKind},()=>assert.fail()),null);
  }
});

test('the historical parse checks both identities before using returned text',async()=>{
  const fetcher=async url=>{
    assert.equal(url.searchParams.get('oldid'),String(glacier.rev));
    assert.equal(url.searchParams.get('origin'),'*');
    return {ok:true,json:async()=>({parse:{pageid:glacier.id+1,revid:glacier.rev,text:'different page'}})};
  };
  await assert.rejects(parseRevision(glacier,'text','0',fetcher),/identity/);
});
