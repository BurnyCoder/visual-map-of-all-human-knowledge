// Use explicit Lucide imports so the bundler includes only icons used by the atlas.
import { ArrowDownLeft, ArrowLeft, ArrowRight, ArrowUpRight, Atom, AudioLines, BookOpen, Bookmark, Brain, Check, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, CircuitBoard, Compass, ExternalLink, Eye, FileText, Focus, Globe, GraduationCap, Home, Info, Landmark, Layers, List, Map as MapIcon, MapPin, Menu, Minus, Network, Orbit, PanelLeft, Plus, RotateCcw, Search, Share2, SlidersHorizontal, Sparkles, Telescope, Triangle, Waypoints, X } from 'lucide';

const symbols = {arrow:ArrowRight, back:ArrowLeft, external:ArrowUpRight, down:ChevronDown,prev:ChevronLeft,next:ChevronRight,atom:Atom,'circuit-board':CircuitBoard,column:Landmark,brain:Brain,orbit:Orbit,triangle:Triangle,telescope:Telescope,book:BookOpen,search:Search,menu:Menu,close:X,plus:Plus,minus:Minus,fit:Focus,layers:Layers,map:MapIcon,list:List,globe:Globe,compass:Compass,home:Home,help:CircleHelp,info:Info,pin:MapPin,link:Waypoints,network:Network,share:Share2,reset:RotateCcw,lesson:GraduationCap,check:Check,panel:PanelLeft,sliders:SlidersHorizontal,file:FileText,eye:Eye};
export const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function icon(name,size=18) {
  const list=symbols[name] ?? Compass;
  const nodes=list.map(([tag,attrs])=>`<${tag} ${Object.entries(attrs).map(([k,v])=>`${k}="${esc(v)}"`).join(' ')}/>`).join('');
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${nodes}</svg>`;
}
export function compassRose(size=36) {
  return `<svg class="rose" width="${size}" height="${size}" viewBox="0 0 64 64" aria-hidden="true"><circle cx="32" cy="32" r="23.5" fill="none" stroke="currentColor" stroke-width="1.25"/><circle cx="32" cy="32" r="18" fill="none" stroke="currentColor" stroke-width=".65" stroke-dasharray="1 3"/><g stroke="currentColor" stroke-width="1">${[0,90,180,270].map(a=>`<g transform="rotate(${a} 32 32)"><path d="M32 2 37 27 32 32Z" fill="currentColor"/><path d="M32 2 27 27 32 32Z" fill="#faf7ec"/></g>`).join('')}</g><circle cx="32" cy="32" r="2.4" fill="#f5f0df" stroke="currentColor"/></svg>`;
}
export const wiki = (title,rev) => rev ? `https://en.wikipedia.org/w/index.php?oldid=${Number(rev)}` : `https://en.wikipedia.org/wiki/${encodeURIComponent(title.replaceAll(' ','_'))}`;
export const pathTo = (...parts) => '#/'+parts.filter(p=>p!==undefined && p!=='').map(p=>encodeURIComponent(String(p))).join('/');
export function source(url,label) {
  return `<a class="source-link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} ${icon('external',13)}</a>`;
}
export const countLabel = n => Number(n).toLocaleString('en-US');
