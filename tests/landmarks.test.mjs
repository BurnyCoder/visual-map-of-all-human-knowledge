import test from 'node:test';
import assert from 'node:assert/strict';
import {buildLandmarks,visibleLandmarks} from '../src/landmarks.js';

test('stable field and family destinations retain a shared canonical article',()=>{
  const a={id:8,domain:'culture',lon:5,lat:3},b={id:10,domain:'technology',lon:50,lat:29};
  const entry={domain:'technology',fields:{Fabric:{Weaving:['Twill','Loom']}}};
  const catalog={subjects:{culture:entry},routes:{engineering:entry}};
  const points=buildLandmarks(catalog,new Map([['Twill',a],['Loom',b]]),x=>x);
  assert.deepEqual(visibleLandmarks(points,null,1),[]);
  assert.deepEqual(visibleLandmarks(points,null,2)[0].xy,[5,3]);
  assert.deepEqual(visibleLandmarks(points,['route','engineering','Fabric'],3)[0].path,['route','engineering','Fabric','Weaving']);
  assert.deepEqual(visibleLandmarks(points,['route','engineering'],7)[0].xy,[50,29]);
});
