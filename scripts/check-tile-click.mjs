/** Verify a genuine tile-only article. Holding one item out of the bundled catalog
 * exercises the same source path as an ordinary, unbundled snapshot article.
 * The tile, canonical article, source revision and records stay on the real Hub.
 */
import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
import {dirname} from 'node:path';
import {chromium} from 'playwright';

const target=process.argv[2]??'http://127.0.0.1:4174/';
const output=process.argv[3]??'results/tile-browser.json';
const browser=await chromium.launch({headless:true,...(process.env.ATLAS_CHROMIUM?{executablePath:process.env.ATLAS_CHROMIUM}:{})});
const cases=[];

function screenPoint(page, article){
  return page.evaluate(({lon,lat})=>{
    const matrix=document.querySelector('.world-transform').getScreenCTM();
    const point=new DOMPoint(600+lon*4,330-4*Math.asinh(Math.tan(lat*Math.PI/180))*180/Math.PI).matrixTransform(matrix);
    return {x:point.x,y:point.y,scale:matrix.a};
  },article);
}

async function chooseOverlappingPoint(page,width,articles){
  // Begin this independent gesture with a fresh map and a settled reference viewport.
  await page.goto('about:blank');
  await page.goto(new URL('#/subject/reference',target).href);
  await page.locator('#guide a[href="#/browse/reference/1"]').waitFor({state:'attached'});
  if(width<500)await page.getByRole('button',{name:'Return to map'}).click();
  const view=await page.locator('#map-art').boundingBox();
  const pinch=await screenPoint(page,articles[0]);
  await page.mouse.move(view.x+view.width/2,view.y+view.height/2);
  // Set a common screen scale where these two real editorial points overlap on both devices.
  await page.mouse.wheel(0,-Math.log2(4.4/pinch.scale)/.002);
  await page.waitForFunction(()=>Math.abs(document.querySelector('.world-transform').getScreenCTM().a-4.4)<.06);
  const ids=articles.map(a=>String(a.id));
  const hit=await page.evaluate(ids=>{
    const circles=ids.map(id=>document.querySelector(`.point-overlay circle[data-article="${id}"]`).getBoundingClientRect());
    for(let x=Math.ceil(Math.max(...circles.map(c=>c.left)));x<=Math.min(...circles.map(c=>c.right));x++){
      for(let y=Math.ceil(Math.max(...circles.map(c=>c.top)));y<=Math.min(...circles.map(c=>c.bottom));y++){
        const stack=document.elementsFromPoint(x,y);
        const pins=stack.filter(el=>el.matches('.point-overlay circle[data-article]')).map(el=>el.dataset.article);
        if(stack[0]?.matches('.point-overlay circle[data-article]')&&ids.every(id=>pins.includes(id)))return {x,y,top:pins[0]};
      }
    }
  },ids);
  assert.ok(hit,'two different atlas article pins share an actual hit-tested screen position');
  if(width<500)await page.touchscreen.tap(hit.x,hit.y);else await page.mouse.click(hit.x,hit.y);
  const dialog=page.getByRole('dialog');
  await dialog.getByRole('heading',{name:'Articles at this point'}).waitFor({timeout:8000});
  for(const id of ids)await dialog.locator(`a[href="#/article/${id}"]`).waitFor();
  const selected=articles.find(a=>String(a.id)!==hit.top);
  await dialog.locator(`a[href="#/article/${selected.id}"]`).click();
  await page.locator('#reader').getByRole('heading',{name:selected.title,exact:true}).waitFor();
  return {ids:articles.map(a=>a.id),top:Number(hit.top),selected:selected.id,title:selected.title};
}

try{
  for(const [width,height] of [[1420,860],[390,844]]){
    const page=await browser.newPage({viewport:{width,height},hasTouch:width<500,isMobile:width<500});
    const workers=[],issues=[];let held,neighbors,rangeCount=0;
    page.on('worker',worker=>workers.push(new URL(worker.url()).pathname.split('/').at(-1)));
    page.on('pageerror',error=>issues.push(error.message));
    page.on('response',response=>{
      if(response.status()!==206)return;
      for(let request=response.request();request;request=request.redirectedFrom()){
        if(new URL(request.url()).pathname.endsWith('articles.pmtiles')){rangeCount++;break;}
      }
    });
    // The starting view is located by the surrounding articles still present in the cartography.
    await page.route('**/data/catalog.json',async route=>{
      const original=await route.fetch(),catalog=await original.json();
      held=catalog.articles.find(a=>a.title==='Twill');
      neighbors=['Dictionary','Atlas'].map(title=>catalog.articles.find(a=>a.title===title));
      catalog.articles=catalog.articles.filter(a=>a.id!==held.id);
      await route.fulfill({response:original,json:catalog});
    });
    await page.goto(new URL('#/subject/culture/Textile%20arts',target).href);
    await page.locator('#bulk-map canvas').waitFor();
    if(width<500)await page.getByRole('button',{name:'Return to map'}).click();
    // Center close-up zoom on the section of the territory containing the original canonical position.
    const xy=await screenPoint(page,held);
    const bounds=await page.locator('#map-art').boundingBox();
    assert.ok(xy.x>=bounds.x&&xy.x<bounds.x+bounds.width&&xy.y>=bounds.y&&xy.y<bounds.y+bounds.height,'held position is in the visible territory');
    await page.mouse.move(xy.x,xy.y);
    const label=page.locator(`.town-label[data-article="${held.id}"]`).first();
    // A populous territory can have more candidate labels than fit on one screen.
    // Magnify around the same map landmark until its archived label becomes visible.
    let zoomSteps=0;
    while(zoomSteps<7){
      await page.mouse.wheel(0,-500);
      zoomSteps++;
      try{
        await label.waitFor({state:'visible',timeout:2500});
        break;
      }catch(error){
        if(error.name!=='TimeoutError')throw error;
      }
    }
    await label.waitFor({timeout:20000});
    await label.click();
    await page.locator('#reader').getByRole('heading',{name:held.title,exact:true}).waitFor();
    const citation=await page.locator('#reader a[href*="oldid="]').first().getAttribute('href');
    assert.match(citation,new RegExp('oldid='+held.rev+'$'));
    assert.ok(rangeCount>0&&workers.length>0,'browser fetched a tile range and started the map worker');
    const overlap=await chooseOverlappingPoint(page,width,neighbors);
    assert.deepEqual(issues,[]);
    cases.push({width,input:'held out of bundled catalog',id:held.id,rev:held.rev,title:held.title,
                worker:workers[0],tileRangeResponses:rangeCount,zoomSteps,citation,overlap,status:'pass'});
    await page.close();
  }
}finally{await browser.close();}
await mkdir(dirname(output),{recursive:true});
await writeFile(output,JSON.stringify({checkedAt:new Date().toISOString(),target,cases},null,2)+'\n');
console.log('Verified '+cases.length+' real tile-only journeys at '+target);
