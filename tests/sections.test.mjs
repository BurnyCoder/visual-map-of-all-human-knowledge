import test from 'node:test';
import assert from 'node:assert/strict';
import {sectionIndex,sectionPane} from '../src/sections.js';

test('plain, duplicate, and explicitly anchored headings have distinct stable addresses',()=>{
  const article={id:17,rev:42,title:'Example',sections:['One heading','One heading',{title:'Next',anchor:'Source_anchor'}]};
  assert.deepEqual(sectionIndex(article).map(s=>s.anchor),['One_heading','One_heading_2','Source_anchor']);
  assert.match(sectionPane(article,'One_heading_2').html,/oldid=42#One_heading_2/);
  assert.match(sectionPane(article,'missing').html,/Section unavailable/);
});
