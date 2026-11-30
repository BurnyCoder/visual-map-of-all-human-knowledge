// Diagram controls call the same pure models that the analytical tests exercise.
import { sample, fixed, rad, bayes, interference, equilibrium, inheritance, feedback, astar, descent, attention } from './models.js';
import { TEAL, CORAL, BLUE, GOLD, INK, VIOLET, bars, box, circle, drawing, element, legend, line, lineChart, output, pick, range, textAt } from './graphics.js';
const percent = n => fixed(n * 100, 1) + '%';

export const stemAI = {
  bayes: {
    controls: [range('prior','Prior chance of bag A',5,95,5,50,'%'),pick('color','Observed bead',['Red','White'])],
    render(s) {
      const prior = s.prior / 100, a = s.color ? .2 : .8, b = 1 - a;
      const figure = bars([{ name:'Bag A and observed color',value:prior * a },{ name:'Bag B and observed color',value:(1-prior)*b }],1,'Joint probabilities',percent);
      return output(figure, percent(bayes(prior, a, b)) + ' chance of bag A', 'Divide the first bar by the sum of both bars.');
    }
  },
  waves: {
    controls: [range('phase','Phase difference',0,360,5,75,'°')],
    render(s) {
      const phase = rad(s.phase), grid = sample(241,i => i * 2 * Math.PI / 240);
      return output(lineChart({ label:'Two component waves and their sum', x:[0, 360],y:[-2,2],xlabel:'Position within one wavelength (degrees)',ylabel:'Displacement (relative units)',
        series:[{name:'Wave A',color:BLUE,data:grid.map(x => [x*180/Math.PI,Math.sin(x)]),width:1.5,dash:'3 3'},
          {name:'Wave B',color:CORAL,data:grid.map(x => [x*180/Math.PI,Math.sin(x+phase)]),width:1.5,dash:'6 3'},
          {name:'Sum',color:TEAL,data:grid.map(x => [x*180/Math.PI,interference(x,phase)])}] }),
        fixed(2 * Math.abs(Math.cos(phase/2))) + ' peak amplitude', 'The two components each have peak amplitude 1.');
    }
  },
  equilibrium: {
    controls: [range('total','Total A units',.5,5,.25,2),range('constant','Equilibrium constant K',.25,5,.25,1)],
    render(s) {
      const {a,b} = equilibrium(s.total,s.constant);
      return output(bars([{name:'Free A units',value:a},{name:'A units bound in B',value:2*b}],s.total,'Partition of the material'),
        fixed(b,3) + ' normalized concentration of B', 'The bars add to ' + fixed(s.total) + ' units. Every B pair contains two A units.');
    }
  },
  inheritance: {
    controls: [pick('p','First parent',['AA','Aa','aa'],1),pick('q','Second parent',['AA','Aa','aa'],1)],
    render(s) {
      const genotypes = ['AA','Aa','aa'], a = genotypes[s.p],b=genotypes[s.q], children=inheritance(a,b);
      const g=drawing('Punnett square for '+a+' crossed with '+b,190);
      [...a].forEach((allele,i) => g.append(textAt(160+i*87,27,allele,{ 'text-anchor':'middle' })));
      [...b].forEach((allele,i) => g.append(textAt(96,76+i*63,allele,{ 'text-anchor':'middle' })));
      children.forEach((value,i) => {
        const col=Math.floor(i/2), row=i%2, x=118+col*87,y=40+row*63;
        g.append(box(x,y,82,56,value==='aa'?'#ecd6c4':'#cce2d8',{rx:5}),textAt(x+41,y+36,value,{'text-anchor':'middle','font-size':21, 'font-weight':650}));
      });
      return output(g,percent(children.filter(x=>x==='aa').length / 4)+' recessive phenotype','Each of the four pairings has probability ¼.');
    }
  },
  plates: {
    controls:[pick('kind','Type of motion',['Divergent','Convergent','Transform']),range('speed','Relative speed',1,10,1,4,' cm/year'),range('time','Elapsed time',0,10,.5,2,' Myr')],
    render(s){
      const km=s.speed*s.time*10, g=drawing('Two plate markers, plan view',175);
      const f=km/1000, split=230;
      g.append(box(24,21,205,118,'#d4e6d9',{rx:10}),box(231,21,205,118,'#ead4bb',{rx:10}));
      g.append(line(split,23,split,139,{stroke:INK,'stroke-dasharray':'6 4'}),textAt(120,48,'Plate A'),textAt(322,48,'Plate B'));
      const dir = s.kind===0 ? -1 : s.kind===1 ? 1 : 0;
      for(const [x,k] of [[155,1],[305,-1]]) {
        const targetX=x+k*dir*f*60, targetY=92+(s.kind===2?k*f*34:0);
        g.append(circle(x,92,5,'none',{stroke:INK,'stroke-dasharray':'2 2'}),line(x,92,targetX,targetY,{stroke:INK,'stroke-width':2}),circle(targetX,targetY,6,k===1?TEAL:CORAL));
      }
      g.append(textAt(230,164,'Dotted ring = initial marker     •     Filled circle = current marker',{'text-anchor':'middle','font-size':11}));
      return output(g,fixed(km)+' km of relative motion','Each marker moves '+fixed(km/2)+' km in the chosen symmetric reference frame.');
    }
  },
  feedback: {
    controls:[range('gain','Proportional gain',0,8,.25,2), range('target','Target level',.25,2,.25,1)],
    render(s){
      const response=feedback(s.target,s.gain),last=response.at(-1), steady=s.gain*s.target/(1+s.gain);
      return output(lineChart({label:'Output compared with a step target',x:[0,8],y:[0,2.1],xlabel:'Time (plant time constants)',ylabel:'Output level',
        series:[{name:'Target',color:CORAL,dash:'6 4',data:[[0,s.target],[8,s.target]]},{name:'Response',color:TEAL,data:response.map((v,i)=>[i*.08,v])}]}),
        fixed(steady,3)+' steady output', 'At time 8 the output is '+fixed(last,3)+'. The limiting error is '+fixed(s.target-steady,3)+'.');
    }
  },
  astar: {
    controls:[pick('guide','Queue priority',['A* · g + h','Uniform cost · g']),pick('gate','Lower passage',['Closed','Open']),range('step','Queue removals',0,40,1,10)],
    render(s){
      const board=astar(s.guide===0,s.gate===1),seen=new Set(board.visited.slice(0,s.step)),found=seen.has(board.goal),path=new Set(found?board.path:[]);
      const wrap=element('div'),g=drawing('Grid with obstacles, expanded cells and discovered goal path',206);
      for(let n=0;n<board.w*board.h;n++){
        const x=89+(n%board.w)*35,y=13+Math.floor(n/board.w)*35;
        const color=board.walls.has(n)?'#52615d':path.has(n)?GOLD:seen.has(n)?'#9bc9b7':'#e6ece6';
        g.append(box(x,y,31,31,color,{rx:4}));
        if(n===board.start||n===board.goal)g.append(textAt(x+15.5,y+21,n===board.start?'S':'G',{'text-anchor':'middle','font-weight':750}));
      }
      wrap.append(g,legend([['Expanded','#9bc9b7'],['Wall','#52615d'],['Returned path',GOLD]]));
      return output(wrap,found?(board.path.length-1)+' moves on the returned path':seen.size+' cells removed from the queue',
        found?'The goal has been removed after '+board.visited.length+' expansions.':'Advance the step control until the search removes the goal.');
    }
  },
  descent: {
    controls:[range('step','Learning rate η',.05,1.25,.05,.3),range('count','Steps',1,12,1,6)],
    render(s){
      const values=descent(s.step,1,s.count),m=Math.max(1,...values.map(Math.abs));
      return output(lineChart({label:'Position after each gradient step',x:[0,s.count],y:[-m,m],xlabel:'Step number',ylabel:'Position x',
        series:[{name:'Position',data:values.map((v,i)=>[i,v]),dots:true}]}),
        'Loss '+fixed(values.at(-1)**2,5),'Final x = '+fixed(values.at(-1),5)+'. Each step multiplies x by '+fixed(1-2*s.step)+'.');
    }
  },
  attention: {
    controls:[range('q','Query',-4,4,.25,.75)],
    render(s){
      const {weights,y}=attention(s.q);
      return output(bars(weights.map((value,i)=>({name:'Token '+['A   ·   key −1, value 1','B   ·   key 0, value 3','C   ·   key +1, value 7'][i],value})),1,'Attention weights',percent),
        fixed(y,3)+' weighted output','All attention weights sum to one.');
    }
  }
};
