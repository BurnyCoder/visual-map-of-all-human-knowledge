// Scientific demonstrations use direct equations (models.js); measured strain
// is handled separately in evidence.js to keep simulations visibly identified.
import { chsh, euler, fixed, fourier, orbit, rad, sample, vortex } from './models.js';
import { BLUE, CORAL, GOLD, INK, TEAL, circle, drawing, line, lineChart, output, pick, polyline, range, textAt } from './graphics.js';
export const physicsMath = {
  orbit:{
    controls:[range('speed','Speed relative to circular orbit',.55,1.30,.05,1),range('angle','True anomaly',0,360,5,50,'°')],
    render(s){
      const points=sample(241,i=>orbit(s.speed,2*Math.PI*i/240)),far=Math.max(...points.map(p=>p.radius)),scale=86/Math.max(1,far),g=drawing('Newtonian orbit with star at its focus',220);
      const ox=p=>230+p.x*scale,oy=p=>105-p.y*scale;
      g.append(line(25,105,435,105,{stroke:'#cbd3c8','stroke-dasharray':'3 5'}),circle(230,105,scale,'none',{stroke:'#a9b7ac','stroke-dasharray':'4 4'}),polyline(points.map(p=>[ox(p),oy(p)]),TEAL,3));
      const now=orbit(s.speed,rad(s.angle));
      g.append(circle(230,105,5,GOLD),circle(ox(now),oy(now),5,BLUE),textAt(230,208,'Dotted circle = 1 AU     •     Gold = star     •     Blue = orbiting body',{'font-size':11,'text-anchor':'middle'}));
      return output(g,fixed(now.radius,3)+' AU from the star','Semimajor axis '+fixed(1/(2-s.speed**2),3)+' AU. The reference circle supplies the scale as the orbit changes.');
    }
  },
  bell:{
    controls:[range('angle','Bob’s analyzer angle β',0,45,.5,22.5,'°')],
    render(s){
      const val=chsh(s.angle);
      return output(lineChart({label:'Predicted CHSH value against analyzer angle',x:[0,45],y:[0,3],marker:s.angle,xlabel:'β (degrees)',ylabel:'CHSH S',
        series:[{name:'Ideal photon state',data:sample(91,i=>[i/2,chsh(i/2)])},{name:'Local upper bound',color:CORAL,dash:'5 4',data:[[0,2],[45,2]]}]}),
        'S = '+fixed(val,3),'Margin above the positive local bound = '+fixed(val-2,3)+'.');
    }
  },
  euler:{
    controls:[pick('surface','Closed surface',['Sphere (bipyramid)','Torus']),range('n','Mesh divisions',3,12,1,6),range('angle','Viewing angle',0,180,5,35,'°')],
    render(s){
      const mesh=euler(s.surface?'torus':'sphere',s.n),g=drawing('Wireframe of the triangulated surface',195),theta=rad(s.angle);
      const points=mesh.vertices.map(([x,y,z])=>{const rx=x*Math.cos(theta)-y*Math.sin(theta),ry=x*Math.sin(theta)+y*Math.cos(theta);return [230+83*rx,89+58*ry-63*z];});
      for(const [a,b] of mesh.edges)g.append(line(...points[a],...points[b],{stroke:TEAL,'stroke-opacity':.66,'stroke-width':1.6}));
      for(const p of points)g.append(circle(...p,2.25,CORAL));
      return output(g,mesh.vertices.length+' − '+mesh.edges.length+' + '+mesh.faces.length+' = '+mesh.chi,'Count each shared edge once. Vertices − edges + faces is the Euler characteristic.');
    }
  },
  fourier:{
    controls:[range('terms','Odd harmonics',1,24,1,4)],
    render(s){
      const grid=sample(601,i=>(i/600*2-1)*Math.PI),sum=grid.map(x=>[x,fourier(x,s.terms)]);
      return output(lineChart({label:'Square wave and Fourier partial sum',x:[-Math.PI,Math.PI],y:[-1.5,1.5],xlabel:'Phase (radians)',ylabel:'Amplitude',
        series:[{name:'Target',color:CORAL,dash:'5 4',data:[[-Math.PI,-1],[0,-1],[0,1],[Math.PI,1]]},{name:'Partial sum',data:sum}]}),
        'Highest harmonic '+(2*s.terms-1),'Largest value on the displayed grid is '+fixed(Math.max(...sum.map(p=>p[1])),3)+'.');
    }
  },
  fluid:{
    controls:[range('viscosity','Kinematic viscosity ν',.02,.5,.02,.10),range('time','Dimensionless time',0,8,.25,2)],
    render(s){
      const g=drawing('Velocity arrows on a periodic two-dimensional domain',221);
      // Equal length and direction scales in both dimensions; the arrows
      // retain a common reference length as viscosity and time change.
      for(let iy=0;iy<11;iy++) for(let ix=0;ix<11;ix++){
        const x=(ix+.5)*2*Math.PI/11, y=(iy+.5)*2*Math.PI/11, v=vortex(x,y,s.time,s.viscosity);
        const px=141+ix*18,py=190-iy*17,ex=px+12*v.u,ey=py-12*v.v;
        g.append(line(px,py,ex,ey,{stroke:TEAL,'stroke-width':1.8}),circle(ex,ey,1.5,BLUE));
      }
      g.append(textAt(230,214,'Periodic domain [0, 2π]²   ·   dots mark arrow tips',{'font-size':11,'text-anchor':'middle'}));
      return output(g,fixed(100*Math.exp(-4*s.viscosity*s.time),1)+'% of initial kinetic energy','The velocity magnitude decays by the common factor '+fixed(Math.exp(-2*s.viscosity*s.time),3)+'.');
    }
  }
};
