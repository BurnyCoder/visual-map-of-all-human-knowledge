import test from 'node:test';
import assert from 'node:assert/strict';
import { bayes, interference, equilibrium, inheritance, feedback, descent, attention, astar, euler, fourier, vortex, orbit, chsh, brier, lightDelay } from '../src/lessons/models.js';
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
