import test from 'node:test';
import assert from 'node:assert/strict';
import {comparison,packingSection} from '../src/evaluation.js';

test('only recorded map stages appear, with local verification identified separately',()=>{
  assert.equal(packingSection(null),'');
  const starts=[{stage:'inputs',at:'2026-11-30T17:00:00Z'},{stage:'tiles',at:'2026-11-30T17:40:00Z'}];
  const active=packingSection({events:starts});
  assert.match(active,/Drawing article map tiles/);
  assert.match(active,/datetime="2026-11-30T17:40:00Z"/);
  assert.doesNotMatch(active,/Local map verified/);
  assert.match(packingSection({events:[...starts,{stage:'ready',at:'2026-11-30T18:00:00Z'}]}),/Local map verified/);
});

test('field selection shows its paired interval and its own number of pages', () => {
  const macro = {combined:0.7, topicOnly:0.6, shuffled:0.2};
  const field = {n:8, combined:0.5, topicOnly:0.625, shuffled:0.25,
    agreement95:{combined:[0.25,0.75]}, pairedDifference95:[-0.25,0]};
  const empty = {n:0, combined:null, topicOnly:null, shuffled:null, pairedDifference95:null};
  const view = {n:42, macro, macro95:{combined:[0.65,0.75]}, perField:{Example:field, Empty:empty},
    pairedDifference95:[0.03,0.16], decision:'supported'};

  const selected = comparison(view,'Example');
  assert.match(selected,/8 held-out pages/);
  assert.match(selected,/-25.00 to 0.00 percentage points/);
  assert.match(selected,/25% to 75%/);
  assert.doesNotMatch(selected,/hypothesis was supported/);
  assert.match(comparison(view,''),/3.00 to 16.00 percentage points/);
  assert.match(comparison(view,'Empty'),/No eligible pages/);
});
