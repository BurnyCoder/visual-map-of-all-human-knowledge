// Pure computational models for the Atlas lessons. The individual lesson records
// in catalog.js cite the reference for each expression and its assumptions.
export const sample = (n, fn) => Array.from({ length: n }, (_, index) => fn(index));
export const rad = degrees => degrees * Math.PI / 180;
export const fixed = (value, places = 2) => Number(value.toFixed(places)).toLocaleString('en-US', { maximumFractionDigits: places });

// Conditional probability given one observed bead of the selected color.
export function bayes(prior, likelihoodA, likelihoodB) {
  const evidence = prior * likelihoodA + (1 - prior) * likelihoodB;
  return prior * likelihoodA / evidence;
}
export const interference = (time, phase) => Math.sin(time) + Math.sin(time + phase);

// Ideal-solution 2A ⇌ B. A and B are concentrations divided by the standard
// concentration. The rationalized positive quadratic root avoids cancellation.
export function equilibrium(total, constant) {
  const a = 2 * total / (1 + Math.sqrt(1 + 8 * constant * total));
  return { a, b: constant * a * a };
}
export function inheritance(first, second) {
  return [...first].flatMap(a => [...second].map(b => [a, b].sort().join('')));
}
export const feedback = (target, gain) => sample(101, i => target * gain / (1 + gain) * (1 - Math.exp(-(1 + gain) * i * 0.08)));
export const descent = (rate, initial, steps) => sample(steps + 1, k => initial * (1 - 2 * rate) ** k);
export function attention(query) {
  const logits = [-query, 0, query];
  const exponentials = logits.map(x => Math.exp(x - Math.max(...logits)));
  const weights = exponentials.map(x => x / exponentials.reduce((sum, e) => sum + e));
  return { weights, y: weights[0] + 3 * weights[1] + 7 * weights[2] };
}

// Unit-cost four-neighbor A*. Setting h=0 gives the uniform-cost control.
export function astar(heuristic = true, gate = false) {
  const w = 8, h = 5, start = 8, goal = 15;
  const walls = new Set([3, 11, 19, ...(gate ? [] : [27]), 21, 29]);
  const cost = new Map([[start, 0]]), parent = new Map(), visited = [], open = [start];
  const estimate = cell => heuristic ? Math.abs(cell % w - goal % w) + Math.abs(Math.floor(cell / w) - Math.floor(goal / w)) : 0;
  while (open.length) {
    open.sort((a, b) => cost.get(a) + estimate(a) - cost.get(b) - estimate(b) || estimate(a) - estimate(b) || a - b);
    const cell = open.shift();
    visited.push(cell);
    if (cell === goal) break;
    const x = cell % w, y = Math.floor(cell / w);
    for (const [cx, cy] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]]) {
      const neighbor = cy * w + cx;
      if (cx < 0 || cx >= w || cy < 0 || cy >= h || walls.has(neighbor)) continue;
      const next = cost.get(cell) + 1;
      if (next >= (cost.get(neighbor) ?? Infinity)) continue;
      cost.set(neighbor, next);
      parent.set(neighbor, cell);
      if (!open.includes(neighbor)) open.push(neighbor);
    }
  }
  const path = [];
  if (cost.has(goal)) for (let n = goal; n !== undefined; n = parent.get(n)) path.unshift(n);
  return { w, h, start, goal, walls, visited, path };
}

// Evaluate categorical syllogisms by looking exhaustively for a finite
// countermodel. These three fixed forms have counterexamples on ≤2 objects
// whenever invalid. A is glassware, B is fragile objects, C is blue objects.
export const syllogisms = [
  { text: ['Every A is B.', 'Every B is C.', 'Therefore every A is C.'], form: 'Barbara' },
  { text: ['Every A is B.', 'Every C is B.', 'Therefore every A is C.'], form: 'Undistributed middle' },
  { text: ['Some A are B.', 'No B is C.', 'Therefore some A are outside C.'], form: 'Ferio' }
];
export function syllogism(index) {
  for (let x = 0; x < 8; x++) for (let y = x; y < 8; y++) {
    const objects = [x, y].map(bits => [Boolean(bits & 1), Boolean(bits & 2), Boolean(bits & 4)]);
    const every = (f, t) => objects.every(obj => !obj[f] || obj[t]);
    const premise1 = index === 2 ? objects.some(o => o[0] && o[1]) : every(0, 1);
    const premise2 = [every(1, 2), every(2, 1), objects.every(o => !(o[1] && o[2]))][index];
    const conclusion = index === 2 ? objects.some(o => o[0] && !o[2]) : every(0, 2);
    if (premise1 && premise2 && !conclusion) return objects;
  }
  return null;
}

// r is in initial orbital radii and speed is relative to the circular speed.
// Sampling by true anomaly describes the orbit's geometry, not equal time.
export function orbit(speed, angle) {
  const radius = speed * speed / (1 + (speed * speed - 1) * Math.cos(angle));
  return { radius, x: radius * Math.cos(angle), y: radius * Math.sin(angle) };
}
export function chsh(angle) {
  const corr = (a, b) => Math.cos(2 * rad(a - b));
  return corr(0, angle) + corr(0, -angle) + corr(45, angle) - corr(45, -angle);
}

// Construct genuine closed triangular meshes, then count their unique undirected edges.
export function euler(surface, n) {
  const vertices = [], faces = [];
  if (surface === 'sphere') {
    for (let j = 0; j < n; j++) { const a = 2 * Math.PI * j / n; vertices.push([Math.cos(a), Math.sin(a), 0]); }
    vertices.push([0, 0, 1], [0, 0, -1]);
    for (let j = 0; j < n; j++) faces.push([n, j, (j + 1) % n], [n + 1, (j + 1) % n, j]);
  } else {
    const index = (a, b) => (a % n) * n + (b % n);
    for (let a = 0; a < n; a++) for (let b = 0; b < n; b++) {
      const angle = 2 * Math.PI * a / n, ring = 2 * Math.PI * b / n;
      const r = .8 + .32 * Math.cos(ring);
      vertices.push([r * Math.cos(angle), r * Math.sin(angle), .32 * Math.sin(ring)]);
      const p = index(a, b), q = index(a + 1, b), s = index(a, b + 1), t = index(a + 1, b + 1);
      faces.push([p, q, t], [p, t, s]);
    }
  }
  const edges = new Map();
  for (const [a, b, c] of faces) for (const [u, v] of [[a, b], [b, c], [c, a]]) {
    edges.set([Math.min(u, v), Math.max(u, v)].join(','), [u, v]);
  }
  return { vertices, faces, edges: [...edges.values()], chi: vertices.length - edges.size + faces.length };
}
export function fourier(x, terms) {
  let value = 0;
  for (let k = 1; k < 2 * terms; k += 2) value += Math.sin(k * x) / k;
  return 4 * value / Math.PI;
}
export function vortex(x, y, t, viscosity) {
  const scale = Math.exp(-2 * viscosity * t);
  return { u: scale * Math.sin(x) * Math.cos(y), v: -scale * Math.cos(x) * Math.sin(y) };
}
export const brier = (p, observed) => (p - observed) ** 2;
export const lightDelay = (lightYears, roundTrip) => lightYears * (roundTrip ? 2 : 1);
