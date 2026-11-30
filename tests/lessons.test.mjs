import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { bayes, interference, equilibrium, inheritance, feedback, descent, attention, astar, euler, fourier, vortex, orbit, chsh, brier, lightDelay, syllogism } from '../src/lessons/models.js';
import { LESSONS } from '../src/lessons/catalog.js';

// These are analytical invariants or independently enumerable control cases.
const close = (value, expected, tolerance = 1e-9) => assert.ok(Math.abs(value - expected) <= tolerance, `${value} vs ${expected}`);
test('the seven collections have 24 unique sourced lessons', () => {
  assert.equal(new Set(LESSONS.map(lesson => lesson.id)).size, 24);
  assert.equal(new Set(LESSONS.map(lesson => lesson.route)).size, 7);
  for (const item of LESSONS) assert.ok(item.question && item.article && item.sources.length > 0 && item.technical && item.limit);
});
test('Bayes, interference, equilibrium, inheritance and feedback match reference cases', () => {
  close(bayes(.5, .8, .2), .8);
  close(interference(Math.PI / 2, Math.PI), 0);
  const state = equilibrium(3, 2);
  close(state.a + 2 * state.b, 3); close(state.b / (state.a * state.a), 2);
  assert.deepEqual(inheritance('Aa', 'Aa'), ['AA', 'Aa', 'Aa', 'aa']);
  close(feedback(1.5, 3).at(-1), 1.125);
});
test('search, differentiation and attention are computed from the inputs', () => {
  assert.equal(astar(false).path.length - 1, astar(true).path.length - 1);
  close(descent(.5, 4, 2).at(-1), 0);
  const result = attention(0); close(result.weights.reduce((a, b) => a + b, 0), 1);
  close(result.y, (1 + 3 + 7) / 3);
});
test('topological, dynamical, probabilistic and physical invariants', () => {
  assert.equal(euler('sphere', 4).chi, 2); assert.equal(euler('torus', 4).chi, 0);
  close(fourier(Math.PI, 12), 0); close(vortex(0, 0, 0, .2).u, 0);
  close(orbit(1, 1).radius, 1); close(chsh(22.5), Math.sqrt(8));
  close(brier(.8, 1), .04); close(lightDelay(4, true), 8);
});

test('reasoning countermodel satisfies both premises and falsifies the conclusion', () => {
  assert.equal(syllogism(0), null); assert.equal(syllogism(2), null);
  const objects = syllogism(1);
  assert.ok(objects.every(([a,b,c]) => (!a || b) && (!c || b)));
  assert.ok(objects.some(([a,,c]) => a && !c));
});

const assetURL = name => new URL('../public/data/lessons/' + name, import.meta.url);
const jsonAsset = async name => JSON.parse(await readFile(assetURL(name + '.json'), 'utf8'));
test('every source article is pinned on or before the edition cutoff', async () => {
  const sources = await jsonAsset('wikipedia');
  for (const {id} of LESSONS) {
    const source = sources[id];
    assert.ok(source.id > 0 && source.revision > 0 && source.timestamp <= '2026-11-01T00:00:00Z');
    assert.equal(new URL(source.url).searchParams.get('oldid'), String(source.revision));
  }
});
test('empirical records preserve clocks, horizons, units and source files', async () => {
  const [strain, forecast, ar6, reward] = await Promise.all(['ligo','forecast','pathways','reward'].map(jsonAsset));
  assert.equal(strain.traces.H1.length, strain.rate + 1);
  assert.equal(strain.traces.L1.length, strain.traces.H1.length);
  assert.notDeepEqual(strain.traces.H1, strain.traces.L1);
  for (const trace of Object.values(strain.traces)) assert.ok(trace.every(Number.isFinite));
  for (const row of forecast.cases) assert.ok(row.issued < row.closed && row.count > 0 && row.p >= 0 && row.p <= 1 && [0,1].includes(row.outcome));
  assert.deepEqual(new Set(forecast.cases.map(c => c.outcome)), new Set([0,1]));
  for (const pathway of ar6.scenarios) {
    assert.equal(pathway.series['Emissions|CO2'].unit,'Mt CO2/yr');
    assert.equal(pathway.series['Primary Energy'].unit,'EJ/yr');
    for (const series of Object.values(pathway.series)) {
      const years = series.points.map(([year]) => year);
      assert.deepEqual(years, [...new Set(years)].sort((a,b)=>a-b));
      assert.ok([2020,2030,2050,2100].every(year => years.includes(year)));
    }
  }
  const img = await readFile(assetURL(reward.figure));
  assert.equal(createHash('sha256').update(img).digest('hex'), reward.sources[1].sha256);
});
test('the archived intervention uses the specified final-block selection rule', async () => {
  const r = await jsonAsset('induction'), scores = r.calibrationScores;
  assert.equal(r.selectionHead, scores.indexOf(Math.max(...scores)));
  assert.equal(r.controlHead, scores.indexOf(Math.min(...scores)));
  assert.notEqual(r.selectionHead, r.controlHead);
  for (const item of r.cases) {
    assert.equal(item.target,item.sequence[item.query+1]);
    assert.equal(item.promptTokenIds.length, 1+item.sequence.length+item.query+1);
    assert.deepEqual(Object.keys(item.responses).sort(), ['control','induction','intact']);
    for (const row of Object.values(item.responses)) {
      assert.ok(row.targetProbability >= 0 && row.targetProbability <= row.winningProbability + 1e-7);
      assert.ok(row.winningProbability <= 1);
    }
  }
});
