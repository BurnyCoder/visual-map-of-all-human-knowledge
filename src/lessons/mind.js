// Argument maps and an in-browser color naming experiment. The deliberately
// bounded session never sends responses or timing data to a server.
import { fixed, rad, syllogism, syllogisms } from './models.js';
import { BLUE, CORAL, INK, TEAL, VIOLET, circle, drawing, element, line, output, pick, range, textAt, tiles } from './graphics.js';

export const thought = {
  gettier: {
    controls:[pick('mechanism','Clock mechanism',['Working','Stopped at two'],1), pick('time','Actual hour',['Two','Four'])],
    render(s) {
      const actual=s.time===0?2:4, read=s.mechanism===0?actual:2, accurate=actual===read;
      const wrap=element('div'), g=drawing('Clock face showing '+read+' o’clock',157);
      const x=230,y=74,r=59;
      g.append(circle(x,y,r,'#f1eadd',{stroke:INK,'stroke-width':2}));
      for(let i=0;i<12;i++){
        const a=rad(i*30-90);
        g.append(line(x+(r-7)*Math.cos(a),y+(r-7)*Math.sin(a),x+(r-3)*Math.cos(a),y+(r-3)*Math.sin(a),{stroke:INK}));
      }
      const a=rad(30*read-90);
      g.append(line(x,y,x+35*Math.cos(a),y+35*Math.sin(a),{stroke:TEAL,'stroke-width':5}),line(x,y,x,y-45,{stroke:INK,'stroke-width':3}),circle(x,y,4,INK));
      wrap.append(g,tiles([{label:'Belief',value:read+' o’clock'},{label:'Truth',value:accurate?'True':'False',color:accurate?TEAL:CORAL},{label:'Evidence',value:'Clock face',color:BLUE}]));
      const judgment=s.mechanism===0?'Ordinary clock knowledge':accurate?'A lucky true belief':'A justified but false belief';
      return output(wrap,judgment,s.mechanism===1&&accurate?'The visitor’s evidence looks ordinary, while the exact match depends on arrival time.':'The clock’s reliability and the truth of this reading are visible separately.');
    }
  },
  syllogism: {
    controls:[pick('type','Argument form',syllogisms.map(x=>x.form))],
    render(s){
      const counter=syllogism(s.type), form=syllogisms[s.type];
      const wrap=element('div','lesson-argument');
      form.text.forEach((statement,i)=>{
        const row=element('div','lesson-statement');
        row.append(element('small','',i<2?'Premise '+(i+1):'Conclusion'),element('strong','',statement));wrap.append(row);
      });
      if(counter)wrap.append(tiles(counter.map((flags,i)=>({label:'Object '+(i+1),color:CORAL,value:flags.map((f,j)=>f?'ABC'[j]:'').join(', ')||'Outside A, B, C'}))));
      return output(wrap,counter?'Counterexample found':'Valid by set inclusion',counter?'Both premises hold for these memberships and the conclusion fails.':'The technical note gives a proof that covers every domain size.');
    }
  },
  veil: {
    controls:[range('floor','Lowest allocation in society A',5,45,1,15),pick('rule','Decision rule',['Maximin','Equal-chance mean'])],
    render(s){
      const a=[s.floor,55,100],b=[30,38,45],stat=x=>s.rule?(x[0]+x[1]+x[2])/3:x[0];
      const sa=stat(a),sb=stat(b),rank=sa===sb?'The rule gives a tie':sa>sb?'The rule selects society A':'The rule selects society B';
      return output(tiles([{label:'Society A · three positions',value:a.join(' / '),note:'Rule value '+fixed(sa)},{label:'Society B · three positions',value:b.join(' / '),note:'Rule value '+fixed(sb),color:VIOLET}]),rank,s.rule?'All positions receive equal weight.':'Only the lowest allocation enters this comparison.');
    }
  }
};

const inks=[['Red','#a92f3f'],['Green','#1c7251'],['Blue','#315fa2']];
function shuffledTrials(){
  const trials=[];
  for(let ink=0;ink<3;ink++){
    trials.push({ink,word:ink},{ink,word:ink},{ink,word:(ink+1)%3},{ink,word:(ink+2)%3});
  }
  for(let i=trials.length-1;i>0;i--){
    const j=Math.floor(Math.random()*(i+1));[trials[i],trials[j]]=[trials[j],trials[i]];
  }
  return trials;
}
function median(values){
  if(!values.length)return '—';
  values.sort((a,b)=>a-b);
  return Math.round((values[Math.floor((values.length-1)/2)]+values[Math.floor(values.length/2)])/2)+' ms';
}

export function stroopSession(host) {
  let trials=[],answers=[],begin=0,active=false,ready=false,raf=0;
  function start(){trials=shuffledTrials();answers=[];active=true;render();}
  function answer(index){
    if(!active||!ready||document.hidden)return;
    ready=false;
    const trial=trials[answers.length];
    answers.push({...trial,correct:index===trial.ink,elapsed:performance.now()-begin});
    if(answers.length===trials.length)active=false;
    render();
  }
  function button(caption,fn){
    const el=element('button','lesson-button',caption);el.type='button';el.addEventListener('click',fn);return el;
  }
  function render(){
    ready=false;cancelAnimationFrame(raf);host.replaceChildren();
    if(active){
      const t=trials[answers.length],stim=element('div','lesson-word',inks[t.word][0].toUpperCase());
      stim.style.color=inks[t.ink][1];
      host.append(element('small','lesson-trial-count','Trial '+(answers.length+1)+' of '+trials.length),stim);
      const group=element('div','lesson-actions');
      inks.forEach(([label],i)=>group.append(button((i+1)+' · '+label,()=>answer(i))));
      host.append(group,element('p','lesson-note','Name the ink using a button or the 1, 2 and 3 keys.'));
      host.focus({preventScroll:true});
      raf=requestAnimationFrame(()=>{begin=performance.now();ready=!document.hidden;});
    }else{
      if(answers.length){
        const stats=[true,false].map(congruent=>{
          const rows=answers.filter(t=>(t.ink===t.word)===congruent),correct=rows.filter(t=>t.correct);
          return {label:congruent?'Congruent · median':'Incongruent · median',value:median(correct.map(t=>t.elapsed)),note:correct.length+' / '+rows.length+' correct',color:congruent?TEAL:CORAL};
        });
        host.append(tiles(stats));
      }
      host.append(button(answers.length?'Run a new session':'Start 12 trials',start));
    }
  }
  const onKey=e=>{if(active&&!e.repeat&&['1','2','3'].includes(e.key)){e.preventDefault();answer(Number(e.key)-1);}};
  const visibility=()=>{if(active&&!document.hidden)render();else ready=false;};
  host.tabIndex=-1;host.addEventListener('keydown',onKey);document.addEventListener('visibilitychange',visibility);
  render();
  return ()=>{cancelAnimationFrame(raf);host.removeEventListener('keydown',onKey);document.removeEventListener('visibilitychange',visibility);};
}
