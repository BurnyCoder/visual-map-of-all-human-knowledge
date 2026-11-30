import test from 'node:test';
import assert from 'node:assert/strict';
import {bundledLinks,familyMembers} from '../src/families.js';

test('reverse links identify the actual source, its revision and the retained alias',()=>{
  const landmark={id:7,title:'Weaving'};
  const source={id:12,rev:91,title:'A textile',links:['Old name','Weaving']};
  const data={byTitle:new Map([['Weaving',landmark],['Old name',landmark]]),
    catalog:{articles:[landmark,source],routes:{},subjects:{culture:{fields:{Textiles:{Fabric:['Weaving']}}}}}};
  const members=familyMembers(data,['subject','culture','Textiles','Fabric']);
  assert.deepEqual(bundledLinks(data,members,0),{items:[{id:12,title:'A textile',rev:91,matched:'Old name',member:'Weaving',memberId:7}],total:1,pages:1});
});
