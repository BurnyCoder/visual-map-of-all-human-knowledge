// Accessible SVG plots and HTML controls shared by the teaching figures.
// SVG elements come from the browser DOM and all data labels use textContent.
import { fixed } from './models.js';

export const INK = '#253c3b', TEAL = '#1d7669', CORAL = '#ba593c', GOLD = '#b88329', BLUE = '#476aa1', VIOLET = '#82569a';
export const palette = [TEAL, CORAL, BLUE, VIOLET];
export function element(tag, className = '', value = '') {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (value !== '') el.textContent = value;
  return el;
}
export function svg(tag, attrs = {}, value) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, val] of Object.entries(attrs)) el.setAttribute(key, String(val));
  if (value !== undefined) el.textContent = value;
  return el;
}
export function drawing(name, height = 205) {
  const el = svg('svg', { viewBox: '0 0 460 ' + height, role: 'img', 'aria-label': name, class: 'lesson-svg' });
  el.append(svg('title', {}, name));
  return el;
}
export const textAt = (x, y, value, opts = {}) => svg('text', { x, y, fill: INK, 'font-size': 13, ...opts }, value);
export const line = (x1, y1, x2, y2, opts = {}) => svg('line', { x1, y1, x2, y2, stroke: INK, ...opts });
export const box = (x, y, width, height, fill, opts = {}) => svg('rect', { x, y, width, height, fill, ...opts });
export const circle = (cx, cy, r, fill, opts = {}) => svg('circle', { cx, cy, r, fill, ...opts });
export function polyline(points, color, width = 2.5, opts = {}) {
  const values = points.map(p => p.map(v => Number(v.toFixed(3))).join(',')).join(' ');
  return svg('polyline', { points: values, fill: 'none', stroke: color, 'stroke-width': width,
    'stroke-linejoin': 'round', 'stroke-linecap': 'round', ...opts });
}
export function legend(items) {
  const list = element('div', 'lesson-legend');
  for (const [label, color] of items) {
    const item = element('span'), dot = element('i');
    dot.style.backgroundColor = color;
    item.append(dot, document.createTextNode(label));
    list.append(item);
  }
  return list;
}

// Each series contains actual x/y pairs. Dimensional axis captions and a zero
// reference (where visible) accompany the bounded, responsive plot.
export function lineChart({ series, x, y, xlabel, ylabel, label, marker, digits = 2 }) {
  const frame = element('div', 'lesson-chart'), graph = drawing(label, 218);
  const left = 54, right = 444, top = 26, bottom = 175;
  const ox = v => left + (v - x[0]) / (x[1] - x[0]) * (right - left);
  const oy = v => bottom - (v - y[0]) / (y[1] - y[0]) * (bottom - top);
  for (let i = 0; i <= 4; i++) {
    const value = y[0] + i * (y[1] - y[0]) / 4;
    graph.append(line(left, oy(value), right, oy(value), { stroke: '#d9e1d9', 'stroke-dasharray': '3 4' }),
      textAt(left - 7, oy(value) + 4, fixed(value, digits), { 'text-anchor': 'end', 'font-size': 11 }));
  }
  for (let i = 0; i <= 4; i++) {
    const value = x[0] + i * (x[1] - x[0]) / 4;
    const label = Math.abs(value) >= 1000 ? Math.round(value).toString() : fixed(value, digits);
    graph.append(textAt(ox(value), bottom + 17, label, { 'text-anchor': 'middle', 'font-size': 11 }));
  }
  graph.append(textAt(left, 14, ylabel, { 'font-size': 11 }), textAt((right + left) / 2, 212, xlabel, { 'text-anchor': 'middle', 'font-size': 11 }));
  if (y[0] <= 0 && y[1] >= 0) graph.append(line(left, oy(0), right, oy(0), { stroke: '#9baaa1' }));
  for (const [i, item] of series.entries()) {
    const points = item.data.filter(([a,b]) => a >= x[0] && a <= x[1] && Number.isFinite(b));
    graph.append(polyline(points.map(([a,b]) => [ox(a), oy(b)]), item.color || palette[i], item.width || 2.5, item.dash ? { 'stroke-dasharray': item.dash } : {}));
    if (item.dots) for (const [a,b] of points) graph.append(circle(ox(a), oy(b), 3, item.color || palette[i]));
  }
  if (marker !== undefined && marker >= x[0] && marker <= x[1]) {
    graph.append(line(ox(marker), top, ox(marker), bottom, { stroke: INK, 'stroke-dasharray':'3 3' }));
  }
  frame.append(graph, legend(series.map((item, i) => [item.name, item.color || palette[i]])));
  return frame;
}

export function bars(items, scale, label, format = n => fixed(n)) {
  const list = element('div', 'lesson-bars');
  list.setAttribute('role', 'group'); list.setAttribute('aria-label', label);
  for (const [i, item] of items.entries()) {
    const row = element('div', 'lesson-bar'), top = element('div', 'lesson-bar-title');
    top.append(element('span', '', item.name), element('b', '', format(item.value)));
    const track = element('div', 'lesson-track'), fill = element('div', 'lesson-fill');
    fill.style.width = Math.max(0, Math.min(100, item.value / scale * 100)) + '%';
    fill.style.background = item.color || palette[i % palette.length];
    track.append(fill); row.append(top, track); list.append(row);
  }
  return list;
}
export function tiles(items) {
  const list = element('div', 'lesson-tiles');
  for (const item of items) {
    const cell = element('div', 'lesson-tile');
    cell.style.setProperty('--lesson-tone', item.color || TEAL);
    cell.append(element('small', '', item.label), element('strong', '', item.value), element('span', '', item.note || ''));
    list.append(cell);
  }
  return list;
}
export function paragraphs(...lines) {
  const result = element('div', 'lesson-prose');
  for (const text of lines) result.append(element('p', '', text));
  return result;
}
export const output = (figure, value, meaning) => ({ figure, value, meaning });
export const range = (key, label, min, max, step, initial, unit = '') => ({ type: 'range', key, label, min, max, step, initial, unit });
export const pick = (key, label, options, initial = 0) => ({ type: 'pick', key, label, options, initial });
