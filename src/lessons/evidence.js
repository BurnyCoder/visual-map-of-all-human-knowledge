// Views of empirical data read versioned static products from lesson_assets.py.
// Hypothetical curves, observed measurements and archived forecasts are labeled
// at the point of use; variable-width plots keep the original units visible.
import { brier, fixed, lightDelay, sample } from './models.js';
import { BLUE, CORAL, GOLD, INK, TEAL, bars, circle, drawing, element, legend, line, lineChart, output, pick, range, textAt, tiles } from './graphics.js';

const percent = n => fixed(n*100,2)+'%';
export const assetBase = () => new URL((import.meta.env?.BASE_URL || './') + 'data/lessons/', document.baseURI);
export const sourceLink=(name,href)=>{
  const link=element('a','',name);link.href=href;link.target='_blank';link.rel='noopener noreferrer';return link;
};

export const evidence = {
  reward:{
    asset:'reward', controls:[pick('timing','Reward delivery',['On time','Late','Omitted'],1)],
    render(s,data){
      const wrap=element('div');
      const values = s.timing===0 ? [0,0,0,0,0] : s.timing===1 ? [0,0,-1,1,0] : [0,0,-1,0,0];
      wrap.append(lineChart({label:'Idealized event-time prediction errors',x:[0,4],y:[-1,1],xlabel:'Time after cue (discrete steps)',ylabel:'Signed reward error (model units)',marker:2,
        series:[{name:'Model error',data:values.map((v,i)=>[i,v]),dots:true}]}));
      const detail=element('details','lesson-disclosure'),sum=element('summary','','Compare the mouse recordings');
      // Figure 3 shows recorded axonal GCaMP signals and measured licking. The
      // comparison is qualitative because fluorescence has different units and kinetics.
      const fig=element('figure','lesson-record'),img=element('img');
      img.src=new URL(data.figure,assetBase()).href;img.alt='Published figure showing dopamine axon fluorescence and anticipatory licking in mice during odor–reward learning across training days.';img.loading='lazy';
      const capt=element('figcaption','','Recorded axonal calcium fluorescence during odor–water learning in mice. Panels A and B compare predicted and unexpected reward in ventral and posterior striatum. Shading shows SEM. ');
      capt.append(sourceLink(data.credit,data.url),' · ',sourceLink('License','https://creativecommons.org/licenses/by/4.0/'));
      fig.append(img,capt);detail.append(sum,fig);wrap.append(detail);
      const labels=['Expected delivery gives zero error','A late reward gives a dip, then a rise','Omission gives a negative error'];
      return output(wrap,labels[s.timing],'The model expects a unit reward at step 2. Open the recording below the model chart to examine the biological measurement.');
    }
  },
  induction:{
    asset:'induction', controls:[pick('case','Repeated sequence',['Colors','Animals','Numbers']),pick('condition','Intervention',['Intact','Induction head off','Control head off'])],
    render(s,data){
      const c=data.cases[s.case],key=['intact','induction','control'][s.condition],record=c.responses[key],wrap=element('div');
      const prompt=element('div','lesson-tokens');
      [...c.sequence,...c.sequence.slice(0,c.query+1)].forEach((v,i)=>{
        const token=element('span','lesson-token',v);if(i>=c.sequence.length)token.classList.add('lesson-repeated');prompt.append(token);
      });
      prompt.append(element('span','lesson-token lesson-unknown','?'));wrap.append(prompt);
      const items=[['Full model','intact'],['Head 1.'+data.selectionHead+' off','induction'],['Head 1.'+data.controlHead+' off','control']];
      wrap.append(bars(items.map(([name,id],i)=>({name:name+(id===key?' · selected':''),value:c.responses[id].targetProbability,color:[TEAL,CORAL,BLUE][i]})),1,'Probability of the repeated continuation',percent));
      return output(wrap,percent(record.targetProbability)+' for “'+c.target+'”','The top next token is '+JSON.stringify(record.winningText)+' ('+percent(record.winningProbability)+'). The experiment uses a frozen checkpoint.');
    }
  },
  ligo:{
    asset:'ligo', controls:[pick('detector','Detector',['Both','Hanford','Livingston']),pick('window','Time interval',['Event ±0.12 s','Before event','After event','Full second'])],
    render(s,data){
      const windows=[[-.12,.12],[-.48,-.24],[.2,.44],[-.50,.50]],dx=windows[s.window];
      const keys=s.detector===0?['H1','L1']:s.detector===1?['H1']:['L1'];
      const all=['H1','L1'].map(key=>data.traces[key].map((v,i)=>[data.start+i/data.rate,v]));
      const max=Math.ceil(10*Math.max(...all.flatMap(points=>points.filter(([t])=>t>=dx[0]&&t<=dx[1]).map(p=>Math.abs(p[1])))))/10||1;
      const series=keys.map(key=>({name:key==='H1'?'Hanford H1':'Livingston L1',color:key==='H1'?TEAL:CORAL,data:all[key==='H1'?0:1],width:1.55}));
      return output(lineChart({label:'Filtered detector strain around GW150914',x:dx,y:[-max,max],xlabel:'Seconds relative to event',ylabel:'Filtered strain (×10⁻²¹)',series,marker:0}),
        data.rate+' samples per second','Reference GPS '+data.gps+'. Time is shared across the detectors. The chart shows the bandpassed, resampled measurements.');
    }
  },
  forecast:{
    asset:'forecast', controls:[pick('case','Archived question',['Six-party talks','WTO accession','Nikkei threshold']),range('p','Your probability of yes',0,100,1,50,'%')],
    render(s,data,change){
      const c=data.cases[s.case],wrap=element('div'),when=element('p','lesson-note','Archive issue date '+c.issued+' · '+c.count+' contributing forecasts');
      const q=element('p','lesson-case-question',c.question);
      const rule=element('details','lesson-disclosure');rule.append(element('summary','','Original resolution rule'),element('p','',c.rule));
      wrap.append(when,q,rule,bars([{name:'Archived mean probability',value:c.p},{name:'Your probability',value:s.p/100}],1,'Probabilities before outcome reveal',percent));
      const revealed=s.revealed===s.case;
      if(!revealed){
        const button=element('button','lesson-button','Reveal the archived outcome');button.type='button';button.addEventListener('click',()=>change({revealed:s.case}));wrap.append(button);
        return output(wrap,'Outcome hidden','Record a probability, then compare the two scores.');
      }
      return output(wrap,(c.outcome?'Yes':'No')+' · archived closure '+c.closed,
        'Your binary Brier score '+fixed(brier(s.p/100,c.outcome),4)+' · archived aggregate '+fixed(brier(c.p,c.outcome),4)+'.');
    }
  },
  pathways:{
    asset:'pathways', controls:[pick('v','Quantity',['CO₂ emissions','Primary energy']),pick('year','Reference year',['2020','2030','2050','2100'],2)],
    render(s,data){
      const name=s.v?'Primary Energy':'Emissions|CO2',year=[2020,2030,2050,2100][s.year];
      const factor=s.v?1:.001,unit=s.v?'EJ/year':'Gt CO₂/year';
      const series=data.scenarios.map((sc,i)=>({name:sc.name.replace('EN_',''),data:sc.series[name].points.filter(p=>p[0]>=2020).map(([a,b])=>[a,b*factor]),color:[TEAL,CORAL,BLUE][i],dots:true,width:2}));
      const vals=series.flatMap(item=>item.data.map(p=>p[1])),min=Math.min(0,...vals),max=Math.max(...vals),span=max-min;
      const wrap=element('div');
      wrap.append(lineChart({label:'Published AR6 world pathways under three scenario settings',x:[2020,2100],y:[min-.04*span,max+.04*span],marker:year,xlabel:'Scenario year',ylabel:name+' ('+unit+')',series,digits:1}),
        tiles(series.map(item=>({label:item.name,value:fixed(item.data.find(p=>p[0]===year)[1],1),note:unit,color:item.color}))));
      return output(wrap,'World in '+year,'Model '+data.scenarios[0].model+'. NPi and INDC scenarios instantiate different near-term policy assumptions and long-run carbon budgets. Horizon 2100.');
    }
  },
  'light-delay':{
    controls:[range('distance','Separation',1,50,.5,4.5,' ly'),pick('trip','Signal journey',['One way','Immediate reply'])],
    render(s){
      const time=lightDelay(s.distance,s.trip),g=drawing('Space–time path of a radio signal',195),x1=64,x2=390,y0=150,y1=s.trip?90:32;
      g.append(line(x1,20,x1,y0,{stroke:'#a4b3ab','stroke-dasharray':'4 4'}),line(x2,20,x2,y0,{stroke:'#a4b3ab','stroke-dasharray':'4 4'}),
        line(x1,y0,x2,y1,{stroke:TEAL,'stroke-width':3}),circle(x1,y0,5,TEAL),circle(x2,y1,5,TEAL));
      if(s.trip)g.append(line(x2,y1,x1,30,{stroke:CORAL,'stroke-width':3}),circle(x1,30,5,CORAL));
      g.append(textAt(64,173,'Sender',{'text-anchor':'middle'}),textAt(390,173,'Receiver',{'text-anchor':'middle'}),
        textAt(225,191,'Distance '+fixed(s.distance)+' ly   ·   time runs upward',{'text-anchor':'middle','font-size':12}));
      return output(g,fixed(time)+' years of travel time','In this frame the receiver first sees the message after '+fixed(s.distance)+' years.');
    }
  }
};
