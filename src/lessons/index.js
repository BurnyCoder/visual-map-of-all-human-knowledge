import './style.css';
import { LESSONS } from './catalog.js';
import { stemAI } from './stem-ai.js';
import { thought, stroopSession } from './mind.js';
import { physicsMath } from './physics-math.js';
import { assetBase, evidence, sourceLink } from './evidence.js';
import { element } from './graphics.js';

export { LESSONS };
const views = {...stemAI,...thought,...physicsMath,...evidence};
const cache = new Map();
let nextInstance = 0;

// Failed network requests stay retryable. Multiple open readers share immutable
// successful records, while each mounted instance owns its own transient state.
async function asset(name) {
  if (!cache.has(name)) {
    const job = fetch(new URL(name+'.json',assetBase())).then(response => {
      if (!response.ok) throw new Error('HTTP '+response.status);
      return response.json();
    }).catch(error=>{cache.delete(name);throw error;});
    cache.set(name,job);
  }
  return cache.get(name);
}

function control(spec, state, id, update) {
  const root=element('div','lesson-control'), label=element('label','',spec.label);
  const fieldId=id+'-'+spec.key; label.htmlFor=fieldId;
  const header=element('div','lesson-control-label');header.append(label);root.append(header);
  if(spec.type==='pick'){
    const input=element('select');input.id=fieldId;
    spec.options.forEach((name,index)=>{const option=element('option','',name);option.value=String(index);input.append(option);});
    input.value=String(state[spec.key]);
    input.addEventListener('change',()=>update({[spec.key]:Number(input.value)},spec.key));root.append(input);
  }else{
    const input=element('input'),value=element('output','',state[spec.key]+spec.unit);
    input.type='range';input.id=fieldId;input.min=spec.min;input.max=spec.max;input.step=spec.step;input.value=String(state[spec.key]);
    value.htmlFor=fieldId;header.append(value);
    input.addEventListener('input',()=>{value.textContent=input.value+spec.unit;update({[spec.key]:Number(input.value)},spec.key);});
    root.append(input);
  }
  return root;
}

/** Mount one accessible interactive lesson and return its cleanup function. */
export function mountLesson(container,id) {
  const lesson=LESSONS.find(l=>l.id===id);
  if(!lesson)throw new RangeError('Unknown atlas lesson '+id);
  const instance='lesson-'+(++nextInstance), view=views[id];
  let alive=true,loaded=null,dispose=()=>{};
  const root=element('article','lesson'), h=element('h2','lesson-heading',lesson.title);
  h.id=instance;root.setAttribute('aria-labelledby',h.id);
  const question=element('p','lesson-question',lesson.question), intro=element('p','lesson-intro',lesson.intro);
  const controls=element('div','lesson-controls'),stage=element('div','lesson-stage');
  const note=element('details','lesson-disclosure lesson-technical');note.append(element('summary','','How it works'),element('p','',lesson.technical),element('p','lesson-assumption',lesson.limit));
  const citations=element('div','lesson-citations');citations.append(element('strong','','Sources'));
  const links=lesson.sources.map(([name,href])=>sourceLink(name,href));
  citations.append(...links);
  root.append(h,question,intro,controls,stage,note,citations);container.replaceChildren(root);
  asset('wikipedia').then(records=>{
    if(!alive||!records[id])return;
    links[0].href=records[id].url;
    links[0].title='Revision '+records[id].revision+' · '+records[id].timestamp;
  }).catch(()=>{ /* The canonical article link stays usable if its local revision index is unavailable. */ });
  if(id==='stroop')dispose=stroopSession(stage);
  else {
    const state=Object.fromEntries(view.controls.map(c=>[c.key,c.initial]));
    const change=(patch,key)=>{
      if(!alive)return;
      if(id==='forecast'&&key==='case')state.revealed=undefined;
      Object.assign(state,patch);render();
    };
    function render() {
      if(view.asset&&!loaded)return;
      const {figure,value,meaning}=view.render(state,loaded,change);
      const caption=element('div','lesson-reading');
      caption.setAttribute('aria-live','polite');
      caption.append(element('strong','',value),element('p','',meaning));
      stage.replaceChildren(figure,caption);
    }
    controls.append(...view.controls.map(c=>control(c,state,instance,change)));
    async function load(){
      stage.replaceChildren(element('p','lesson-note','Loading the source records…'));
      try{const result=await asset(view.asset);if(!alive)return;loaded=result;render();}
      catch(error){
        if(!alive)return;
        const retry=element('button','lesson-button','Retry source records');retry.type='button';retry.addEventListener('click',load);
        stage.replaceChildren(element('p','lesson-note','The source records could not be loaded. '+error.message),retry);
      }
    }
    if(view.asset)load();else render();
  }
  return ()=>{alive=false;dispose();if(root.parentElement===container)root.remove();};
}
