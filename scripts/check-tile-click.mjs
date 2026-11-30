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
try{
  for(const [width,height] of [[1420,860],[390,844]]){
    const page=await browser.newPage({viewport:{width,height},hasTouch:width<500,isMobile:width<500});
    const workers=[],issues=[];let held,rangeCount=0;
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
      catalog.articles=catalog.articles.filter(a=>a.id!==held.id);
      await route.fulfill({response:original,json:catalog});
    });
    await page.goto(new URL('#/subject/culture/Textile%20arts',target).href);
    await page.locator('#bulk-map canvas').waitFor();
    if(width<500)await page.getByRole('button',{name:'Return to map'}).click();
    // Center close-up zoom on the section of the territory containing the original canonical position.
    const xy=await page.evaluate(({lon,lat})=>{
      const transform=document.querySelector('.world-transform').getScreenCTM();
      const p=new DOMPoint(600+lon*4,330-4*Math.asinh(Math.tan(lat*Math.PI/180))*180/Math.PI).matrixTransform(transform);
      return {x:p.x,y:p.y};
    },held);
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
    assert.deepEqual(issues,[]);
    cases.push({width,input:'held out of bundled catalog',id:held.id,rev:held.rev,title:held.title,
                worker:workers[0],tileRangeResponses:rangeCount,zoomSteps,citation,status:'pass'});
    await page.close();
  }
}finally{await browser.close();}
await mkdir(dirname(output),{recursive:true});
await writeFile(output,JSON.stringify({checkedAt:new Date().toISOString(),target,cases},null,2)+'\n');
console.log('Verified '+cases.length+' real tile-only journeys at '+target);
