/** Keep every discipline and topic-family label anchored to a canonical article.
 * Cross-listed topics can occur on many routes. Anchor labels inside the route's
 * home territory when possible, using the closest actual article to its mean.
 */
export function buildLandmarks(catalog,byTitle,project) {
  const output=[];
  function landmark(path,titles,domain) {
    const all=Array.from(new Map(titles.map(t=>byTitle.get(t)).filter(Boolean).map(a=>[a.id,a])).values());
    const local=all.filter(a=>a.domain===domain);
    const candidates=(local.length?local:all).map(a=>({id:a.id,xy:project([a.lon,a.lat])}));
    if(!candidates.length)return;
    const mean=candidates.reduce(([x,y],a)=>[x+a.xy[0]/candidates.length,y+a.xy[1]/candidates.length],[0,0]);
    const distance=a=>(a.xy[0]-mean[0])**2+(a.xy[1]-mean[1])**2;
    candidates.sort((a,b)=>distance(a)-distance(b)||a.id-b.id);
    output.push({path,name:path.at(-1),domain,xy:candidates[0].xy});
  }
  for(const [dataKey,kind] of [['subjects','subject'],['routes','route']]){
    for(const [key,item] of Object.entries(catalog[dataKey])){
      const domain=kind==='subject'?key:item.domain;
      for(const [field,families] of Object.entries(item.fields)){
        landmark([kind,key,field],Object.values(families).flat(),domain);
        for(const [name,titles] of Object.entries(families))landmark([kind,key,field,name],titles,domain);
      }
    }
  }
  return output;
}

export function visibleLandmarks(landmarks,branch,ratio) {
  if(ratio<1.65||ratio>18)return [];
  const inRoute=branch?.[0]==='route',focusedField=branch?.[2];
  const familyLevel=Boolean(focusedField)||ratio>=4.8;
  return landmarks.filter(({path})=>{
    if(path[0]!== (inRoute?'route':'subject') || inRoute&&path[1]!==branch[1])return false;
    if(focusedField&&(path[1]!==branch[1]||path[2]!==focusedField))return false;
    return path.length===(familyLevel?4:3);
  });
}
