// The displayed navigation plane is linear in Web Mercator, shared with the
// bulk MVT tiles. D3 supplies one gesture transform for SVG, labels and WebGL.
// https://d3js.org/d3-zoom · https://docs.protomaps.com/pmtiles/maplibre
import {select} from 'd3-selection';
import {zoom, zoomIdentity} from 'd3-zoom';
import 'maplibre-gl/dist/maplibre-gl.css';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import {esc} from './ui.js';
import {buildLandmarks,visibleLandmarks} from './landmarks.js';

const NS='http://www.w3.org/2000/svg';
const plane=([lng,lat])=>[600+lng*4,330-4*Math.asinh(Math.tan(lat*Math.PI/180))*180/Math.PI];
const geographic=([x,y])=>[(x-600)/4,Math.atan(Math.sinh((330-y)*Math.PI/720))*180/Math.PI];
const ringPath=ring=>ring.map((coord,i)=>`${i?'L':'M'}${plane(coord).map(v=>v.toFixed(2)).join(',')}`).join('')+'Z';
const pathOf=f=>f.geometry.coordinates.map(ringPath).join('');
const firstTowns=['Weaving','Art','Historiography','Archaeology','Sociology','Political science','Topography','Cartography','Ethics','Epistemology','Linguistics','Epidemiology','Anatomy','Geometry','Number theory','Physics','Astronomy','Biology','Engineering','Computer science','Sport','Agriculture','Archive','Cognition','Pilgrimage','Meditation'];
const townRank=new Map(firstTowns.map((title,index)=>[title,index]));
const routeKey={reference:'B',culture:'C',geography:'G',health:'H',history:'T','human-activities':'A',mathematics:'M',nature:'N',people:'P',philosophy:'Φ',religion:'R',society:'S',technology:'E'};

function pointsLabel(parent,text,x,y,css,attrs={}) {
  const el=document.createElementNS(NS,'text');
  el.setAttribute('x',x);el.setAttribute('y',y);el.setAttribute('class',css);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
  el.textContent=text;parent.append(el);return el;
}
function collides(box,others) {
  return others.some(b=>box[0]<b[2]&&box[2]>b[0]&&box[1]<b[3]&&box[3]>b[1]);
}
function createMapArt(data) {
  const land=data.territories.features.map(f=>`<path class="region" data-region="${esc(f.properties.id)}" d="${pathOf(f)}" fill="${f.properties.color}" stroke="#677e6d" stroke-width=".8" stroke-linejoin="round" vector-effect="non-scaling-stroke"><title>${esc(f.properties.title)}</title></path>`).join('');
  return `<defs><pattern id="ocean-grid" width="76" height="76" patternUnits="userSpaceOnUse"><path d="M76 0H0V76" fill="none" stroke="#627e75" opacity=".24" stroke-width=".7" stroke-dasharray="1.8 3.5"/><path d="M-3 0H3M0-3V3" stroke="#728a7f" opacity=".45" stroke-width=".9"/></pattern>
    <pattern id="speckle" width="12" height="15" patternUnits="userSpaceOnUse"><circle cx="2" cy="3" r=".6" fill="#465843" opacity=".15"/><circle cx="8" cy="12" r=".5" fill="#8a8461" opacity=".16"/></pattern>
    <clipPath id="coast-clip">${data.land.features.map(f=>`<path d="${pathOf(f)}"/>`).join('')}</clipPath></defs>
    <g class="world-transform"><rect x="-4000" y="-4000" width="9200" height="8750" fill="url(#ocean-grid)" pointer-events="none"/>
    <g class="bathymetry" fill="none">${data.relief.coasts.map((d,i)=>`<path d="${d}" stroke="#799b91" stroke-width="${i===0?1:.7}" opacity="${.36-i*.056}" vector-effect="non-scaling-stroke"/>`).join('')}</g>
    <g class="regions">${land}</g>
    <g class="relief-lines" pointer-events="none" fill="none" stroke="#546b52" stroke-width=".68" opacity=".29">${data.relief.contours.map(d=>`<path d="${d}" vector-effect="non-scaling-stroke"/>`).join('')}</g>
    <rect class="paper-texture" x="0" y="0" width="1200" height="670" fill="url(#speckle)" clip-path="url(#coast-clip)" pointer-events="none"/>
    <g class="routes-overlay" fill="none" stroke="#536e68" stroke-width="1.2" stroke-dasharray="4 5" opacity=".62" pointer-events="none"></g></g>
    <g class="point-overlay"></g><g class="type-overlay"></g>`;
}

export class AtlasMap {
  constructor(host,data,navigate,onPosition) {
    this.host=host;this.data=data;this.navigate=navigate;this.onPosition=onPosition;
    this.svg=host.querySelector('#map-art');
    this.svg.innerHTML=createMapArt(data);
    this.world=this.svg.querySelector('.world-transform');
    this.labels=this.svg.querySelector('.type-overlay');this.points=this.svg.querySelector('.point-overlay');
    this.roads=this.svg.querySelector('.routes-overlay');
    this.regions=new Map(data.territories.features.map(f=>[f.properties.id,f]));
    this.towns=data.catalog.articles.map(a=>({...a,xy:plane([a.lon,a.lat])})).sort((a,b)=>(townRank.get(a.title)??999)-(townRank.get(b.title)??999)||a.title.localeCompare(b.title));
    this.landmarks=buildLandmarks(data.catalog,data.byTitle,plane);
    this.bulkLabels=[];this.bundledIds=new Set(this.towns.map(a=>a.id));
    this.showLinks=true;this.showRelief=true;this.showLabels=true;this.showPoints=true;
    this.transform=zoomIdentity;this.frame=0;
    this.behavior=zoom().scaleExtent([.16,110000]).on('zoom',event=>{
      this.transform=event.transform;
      if(!this.frame)this.frame=requestAnimationFrame(()=>{this.frame=0;this.draw();});
    });
    select(this.svg).call(this.behavior).on('dblclick.zoom',null);
    this.svg.addEventListener('click',e=>{
      if(e.defaultPrevented)return;
      const hit=e.target.closest('[data-article],[data-region],[data-connection],[data-branch]');
      if(hit?.dataset.branch){navigate(...JSON.parse(hit.dataset.branch));return;}
      if(hit?.matches('text[data-article]')){navigate('article',hit.dataset.article);return;}
      if(hit?.dataset.connection){navigate('connection',hit.dataset.connection);return;}
      const articles=this.articlesAt(e.clientX,e.clientY,hit);
      if(articles.length>1){host.dispatchEvent(new CustomEvent('atlas-hits',{detail:articles,bubbles:true}));return;}
      if(articles.length){navigate('article',String(articles[0].id));return;}
      if(hit?.dataset.article){navigate('article',hit.dataset.article);return;}
      if(hit?.dataset.region)navigate('subject',hit.dataset.region);
    });
    this.svg.addEventListener('keydown',e=>{
      const step={ArrowLeft:[70,0],ArrowRight:[-70,0],ArrowUp:[0,70],ArrowDown:[0,-70]}[e.key];
      if(step){e.preventDefault();select(this.svg).call(this.behavior.translateBy,step[0]/this.transform.k,step[1]/this.transform.k);}
      if(['+','=','-','Home'].includes(e.key)){e.preventDefault();e.key==='Home'?this.fit():this.step(e.key==='-'?.65:1.55);}
    });
    this.resize=new ResizeObserver(()=>{this.gl?.resize();if(this.viewportKey==='world'||!this.viewportKey)this.fit();else this.draw();});
    this.resize.observe(host);
    this.fit();
  }
  articlesAt(x,y,hit){
    const found=new Map();
    if(hit?.matches('circle[data-article]')){
      // elementsFromPoint returns every pointer target under the top pin, in paint order.
      // https://drafts.csswg.org/cssom-view/#dom-document-elementsfrompoint
      for(const element of document.elementsFromPoint(x,y)){
        if(!element.matches('.point-overlay circle[data-article]'))continue;
        const id=Number(element.dataset.article);
        const article=this.data.byId.get(id)??this.bulkLabels.find(row=>row.id===id)??(this.selectedId===id?this.selectedArticle:null);
        if(article)found.set(id,{id,title:article.title});
      }
    }
    if(this.gl&&this.showPoints&&this.gl.getZoom()>=3){
      const rect=this.svg.getBoundingClientRect(),px=x-rect.left,py=y-rect.top;
      const nearby=this.gl.queryRenderedFeatures([[px-7,py-7],[px+7,py+7]],{layers:['bulk-articles']});
      for(const feature of nearby){
        const id=Number(feature.properties.id??feature.id);
        found.set(id,{id,title:feature.properties.title});
      }
    }
    return [...found.values()].sort((a,b)=>a.title.localeCompare(b.title)||a.id-b.id);
  }
  get size(){return [this.svg.clientWidth||800,this.svg.clientHeight||550];}
  move(x,y,k) {
    const [w,h]=this.size;
    select(this.svg).call(this.behavior.transform,zoomIdentity.translate(w/2-x*k,h/2-y*k).scale(k));
  }
  fit(){
    const [w,h]=this.size;this.viewportKey='world';this.selectedId=null;
    this.base=Math.max(.15,Math.min((w-30)/1150,(h-80)/620));
    this.move(597,334,this.base);
  }
  step(factor){select(this.svg).call(this.behavior.scaleBy,factor);}
  focusRegion(domain,key=domain,factor=1) {
    const region=this.regions.get(domain);if(!region)return;
    const points=region.geometry.coordinates[0].map(plane),xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
    const b=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
    const [w,h]=this.size,k=Math.min(w*.7/(b[2]-b[0]),h*.62/(b[3]-b[1]));
    this.viewportKey=key;this.selectedId=null;this.move((b[0]+b[2])/2,(b[1]+b[3])/2,Math.max(k*factor,this.base*1.55));
  }
  focusArticle(a){
    this.viewportKey='article';this.selectedId=a.id;this.selectedArticle=a;
    const [x,y]=plane([a.lon,a.lat]);this.move(x,y,Math.max(this.base*7,4));
  }
  focusGroup(items,key,domain) {
    if(!items.length){this.focusRegion(domain,key,1.5);return;}
    const [w,h]=this.size, ps=items.map(a=>plane([a.lon,a.lat])),xs=ps.map(p=>p[0]),ys=ps.map(p=>p[1]);
    const l=Math.min(...xs),r=Math.max(...xs),t=Math.min(...ys),b=Math.max(...ys);
    this.viewportKey=key;this.selectedId=null;
    this.move((l+r)/2,(t+b)/2,Math.max(this.base*1.25,Math.min(w*.75/(r-l||30),h*.62/(b-t||30),this.base*12)));
  }
  setLinks(value){this.showLinks=value;this.draw();}
  draw() {
    const t=this.transform,[w,h]=this.size; const ratio=t.k/(this.base||1);
    this.world.setAttribute('transform',t.toString());
    this.svg.classList.toggle('near',ratio>3);
    this.svg.querySelector('.relief-lines').style.display=this.showRelief?'':'none';
    const taken=[],labels=document.createDocumentFragment(),pts=[];
    const within=([x,y])=>x>-45&&y>-25&&x<w+45&&y<h+25;
    for(const f of this.regions.values()){
      const p=f.properties,[x,y]=t.apply(plane(p.center));
      if(!within([x,y])||!this.showLabels||p.id==='uncertain'&&ratio<2)continue;
      const smallOverview=w<570&&ratio<1.6;
      const name=smallOverview?({culture:'Arts',mathematics:'Maths',nature:'Nature','human-activities':'Activities',reference:'Reference'}[p.id]??p.label):p.label;
      const font=Math.max(11,Math.min(27,(smallOverview?12.5:w<570?16:20)*Math.min(1.25,Math.sqrt(ratio))));
      pointsLabel(labels,name,x,y,'region-title',{fill:p.ink,'font-size':font,'data-region':p.id,'text-anchor':'middle'});
      taken.push([x-name.length*font*.26-3,y-font,x+name.length*font*.26+3,y+5]);
    }
    if(this.showLabels)for(const mark of visibleLandmarks(this.landmarks,this.guideBranch,ratio)){
      const [x,y]=t.apply(mark.xy);if(!within([x,y]))continue;
      const half=mark.name.length*3.7+3;
      for(const delta of [-14,17,-30,33]){
        const line=y+delta,box=[x-half,line-13,x+half,line+2];
        if(collides(box,taken))continue;
        const el=pointsLabel(labels,mark.name,x,line,'branch-label',{'data-branch':JSON.stringify(mark.path),'text-anchor':'middle',fill:this.regions.get(mark.domain)?.properties.ink??'#345448'});
        const title=document.createElementNS(NS,'title');title.textContent=(mark.path.length===3?'Field · ':'Topic family · ')+mark.name;el.append(title);
        taken.push(box);break;
      }
    }
    const selected=this.selectedArticle,locations=ratio>7?[...this.towns,...this.bulkLabels]:this.towns;
    const towns=selected&&this.selectedId?[{...selected,xy:plane([selected.lon,selected.lat])},...locations.filter(town=>town.id!==selected.id)]:locations;
    for(const [i,a] of towns.entries()){
      const [x,y]=t.apply(a.xy);if(!within([x,y])||!this.showPoints)continue;
      const selected=a.id===this.selectedId, ink=this.regions.get(a.domain)?.properties.ink??'#38594f';
      const radius=selected?5:ratio>3?2.9:1.4;
      if(!selected&&ratio<1.5&&i%2===1&&i>30)continue;
      pts.push(`<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${radius}" fill="${ink}" opacity="${selected?1:ratio>2?.76:.54}" pointer-events="none"/>`);
      if(selected)pts.push(`<circle cx="${x}" cy="${y}" r="10" fill="none" stroke="${ink}" stroke-width="1.6"/>`);
      if(!this.showLabels||(!selected&&(w<570&&ratio<1.6||i>(ratio>4?500:ratio>2?95:24))))continue;
      const font=ratio>2?12.5:10.5, label=a.title.length>33?a.title.slice(0,31)+'…':a.title;
      const box=[x+4,y-font,x+8+label.length*font*.52,y+3];
      if(selected||!collides(box,taken)){
        pointsLabel(labels,label,x+6,y-2,selected?'town-label selected-town':'town-label',{'data-article':a.id,'font-size':font});
        taken.push(box);
        pts.push(`<circle cx="${x}" cy="${y}" r="6" fill="transparent" data-article="${Number(a.id)}"/>`);
      } else if(ratio>3){pts.push(`<circle cx="${x}" cy="${y}" r="5" fill="transparent" data-article="${Number(a.id)}"/>`);}
    }
    this.labels.replaceChildren(labels);this.points.innerHTML=pts.join('');
    this.roads.innerHTML=this.showLinks&&ratio<9?(this.data.connections??[]).map(c=>{
      const a=this.data.byTitle.get(c.from),b=this.data.byTitle.get(c.to);
      if(!a||!b)return '';
      const [x,y]=plane([a.lon,a.lat]),[u,v]=plane([b.lon,b.lat]);
      const mid=[(x+u)/2+(v-y)*.12,(v+y)/2-(u-x)*.12];
      const d=`M${x},${y} Q${mid} ${u},${v}`;
      return `<path d="${d}" vector-effect="non-scaling-stroke"/><path d="${d}" data-connection="${esc(c.id)}" pointer-events="stroke" fill="none" stroke="transparent" stroke-width="7" stroke-dasharray="none" vector-effect="non-scaling-stroke"><title>${esc(c.label)}</title></path>`;
    }).join(''):'';
    if(this.gl){
      const center=geographic(t.invert([w/2,h/2]));
      this.gl.jumpTo({center,zoom:Math.log2(t.k*360/128)});
      const visibility=this.showPoints?'visible':'none';
      if(this.gl.getLayoutProperty('bulk-articles','visibility')!==visibility)this.gl.setLayoutProperty('bulk-articles','visibility',visibility);
    }
    this.onPosition?.(ratio);
  }
  async connectBulk(api,onError,onReady) {
    this.bulk=api;
    const generation=(this.mapGeneration??0)+1;this.mapGeneration=generation;
    if(this.tileMap){this.gl=null;this.tileMap.remove();this.tileMap=null;}
    try {
      const [{Map:MapLibreMap,addProtocol,setWorkerUrl},{Protocol}]=await Promise.all([import('maplibre-gl'),import('pmtiles')]);
      if(this.mapGeneration!==generation)return;
      // v6 ships an ESM worker whose shared module must also be bundled for Pages.
      // https://maplibre.org/maplibre-gl-js/docs/#installation
      setWorkerUrl(workerUrl);
      const protocol=new Protocol();addProtocol('pmtiles',protocol.tile);
      const url='pmtiles://'+api.url(api.manifest.tiles);
      const gl=new MapLibreMap({container:this.host.querySelector('#bulk-map'),style:{version:8,sources:{knowledge:{type:'vector',url}},layers:[{id:'bulk-articles',type:'circle',source:'knowledge','source-layer':'articles',minzoom:3,paint:{'circle-color':'#285646','circle-radius':['interpolate',['linear'],['zoom'],3,1,9,3,14,4],'circle-opacity':.78}}]},attributionControl:false,interactive:false,canvasContextAttributes:{antialias:false,alpha:true},renderWorldCopies:false,center:[0,0],zoom:1});
      this.tileMap=gl;
      gl.on('load',()=>{if(this.tileMap===gl){this.gl=gl;this.draw();onReady?.();}});
      gl.on('idle',()=>{
        if(this.gl!==gl||!this.showLabels||!this.showPoints||this.transform.k/this.base<=7)return;
        // Ordinary articles receive readable labels at close zoom even on hosts without a glyph service.
        const visible=new Map();
        for(const feature of gl.queryRenderedFeatures({layers:['bulk-articles']})){
          const {id,title,domain}=feature.properties;
          if(!this.bundledIds.has(id)&&!visible.has(id)){
            visible.set(id,{id,title,domain,xy:plane(feature.geometry.coordinates)});
            if(visible.size>=120)break;
          }
        }
        const candidates=Array.from(visible.values()).sort((a,b)=>a.id-b.id);
        const signature=candidates.map(a=>a.id+'@'+a.xy.join(',')).join('/');
        if(signature!==this.bulkSignature){this.bulkSignature=signature;this.bulkLabels=candidates;this.draw();}
      });
      gl.on('error',e=>{if(this.tileMap===gl&&e.error?.name!=='AbortError')onError?.(e.error);});
    } catch(error){onError?.(error);}
  }
}
