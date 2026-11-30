import test from 'node:test';
import assert from 'node:assert/strict';
import {articlePane} from '../src/reader.js';

test('a disambiguation card cites the navigation guideline and its own revision', () => {
  const article = {id:19, rev:57, title:'Example', domain:'reference', disambiguation:true,
    why:'A disambiguation page lists meanings of the same name.', links:['Example sense']};
  const html = articlePane(article,{connections:[], regions:new Map(), byTitle:new Map()},null,[]);
  assert.match(html,/oldid=1378586404/);
  assert.match(html,/oldid=57/);
  assert.match(html,/Example sense/);
  assert.doesNotMatch(html,/Wikimedia topic model/);
});
