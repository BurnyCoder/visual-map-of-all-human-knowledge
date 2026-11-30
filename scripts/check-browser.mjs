/** End-to-end tests use the deployed interface, keyboard, URL history and a failed data request. */
import assert from 'node:assert/strict';
import {mkdir, writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {chromium} from 'playwright';

const target=process.argv[2]||'http://127.0.0.1:4174/';
const browser=await chromium.launch({headless:true,...(process.env.ATLAS_CHROMIUM?{executablePath:process.env.ATLAS_CHROMIUM}:{})});
const cases=[],errors=[];
const evidence=resolve(process.env.ATLAS_QA_FIGURES||'docs/figures');
await mkdir(evidence,{recursive:true});
const stamp=()=>new Date().toISOString();

async function check(label,fn,width){
  try{await fn();cases.push({label,width,status:'pass'});}
  catch(error){cases.push({label,width,status:'fail',message:error.message.split('\n')[0]});throw error;}
}
try{
  for(const [width,height] of [[1420,860],[390,844]]){
    const context=await browser.newContext({viewport:{width,height},deviceScaleFactor:1,isMobile:width<500,hasTouch:width<500});
    const page=await context.newPage();
    page.on('pageerror',error=>errors.push({width,message:error.message}));
    await page.goto(target);
    await page.locator('.region-title').first().waitFor();
    await page.evaluate(()=>document.fonts.ready);
    const root=()=>page.getByRole('link',{name:'Knowledge Atlas, home'}).click();
    await check('Accessible overview and responsive world map',async()=>{
      assert.equal(await page.locator('.region').count(),14);
      assert.ok(await page.locator('.region-title').count()>=13);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await page.screenshot({path:resolve(evidence,width<500?'atlas-phone.png':'atlas-world.png')});
    },width);
    await check('All seven specialist entry points lead to article families',async()=>{
      for(const key of ['stem','ai','philosophy','intelligence','physics','mathematics','futurology']){
        await root();await page.locator(`#guide a[href="#/route/${key}"]`).click();
        await page.locator('#guide .branch-rows a').first().click();
        await page.locator('#guide .branch-rows a').first().click();
        await page.locator('#guide .branch-rows a[href^="#/article/"]').first().click();
        await page.locator('#reader a[href*="oldid="]').first().waitFor();
      }
    },width);
    await check('Culture to Twill and back through browser history',async()=>{
      await root();await page.locator('.region-title[data-region="culture"]').click();
      await page.locator('#guide a[href$="Textile%20arts"]').click();
      await page.locator('#guide a[href$="/Weaving"]').click();
      await page.locator('#guide').getByRole('link',{name:'Twill',exact:true}).click();
      await page.locator('#reader').getByRole('heading',{name:'Twill',exact:true}).waitFor();
      assert.match(await page.locator('#reader').innerText(),/diagonal ribs/i);
      assert.match(await page.locator('#reader a[href*="oldid="]').first().getAttribute('href'),/oldid=\d+/);
      await page.goBack();await page.locator('#guide h1').getByText('Weaving',{exact:true}).waitFor();
    },width);
    await check('Zoomed map labels open fields and topic families',async()=>{
      await page.goto(new URL('#/subject/culture',target).href);
      if(width<500)await page.getByRole('button',{name:'Return to map'}).click();
      await page.locator('text.branch-label').filter({hasText:'Textile arts'}).click();
      await page.locator('#guide h1').getByText('Textile arts',{exact:true}).waitFor();
      if(width<500)await page.getByRole('button',{name:'Return to map'}).click();
      if(width>500)await page.screenshot({path:resolve(evidence,'atlas-textiles.png')});
      await page.locator('text.branch-label').filter({hasText:'Weaving'}).click();
      await page.locator('#guide').getByRole('link',{name:'Twill',exact:true}).waitFor();
      await page.locator('#guide').getByRole('link',{name:'Articles linking to this family'}).click();
      await page.locator('#linked-index .reverse-link').first().waitFor();
      assert.match(await page.locator('#linked-index .reverse-link a[href*="oldid="]').first().getAttribute('href'),/oldid=\d+/);
    },width);
    await check('Find an article and inspect a sourced cross-field connection',async()=>{
      await root();await page.locator('[data-act="search"]').click();
      await page.getByRole('searchbox').fill('Fourier analysis');
      await page.locator('#search-results').getByRole('link',{name:/Fourier analysis/i}).first().click();
      await page.locator('#reader a[href="#/connection/fourier-ligo"]').click();
      await page.locator('#reader a[href*="gwosc.org"]').waitFor();
      await page.locator('#reader').getByRole('link',{name:'First observation of gravitational waves',exact:true}).click();
      await page.locator('#reader h2').getByText('First observation of gravitational waves',{exact:true}).waitFor();
      const deep=page.url();await page.reload();await page.locator('#reader h2').waitFor();
      assert.equal(page.url(),deep);
    },width);
    await check('A redirect title opens its canonical article',async()=>{
      await root();await page.locator('[data-act="search"]').click();
      await page.getByRole('searchbox').fill('Moral philosophy');
      await page.locator('#search-results').getByRole('link',{name:/Ethics.*Moral philosophy/i}).first().click();
      await page.locator('#reader').getByRole('heading',{name:'Ethics',exact:true}).waitFor();
    },width);
    await check('Map controls and keyboard zoom',async()=>{
      await root();await page.locator('[data-act="layers"]').click();
      await page.getByLabel('Terrain contours').uncheck();
      assert.equal(await page.locator('.relief-lines').isVisible(),false);
      await page.getByLabel('Terrain contours').check();await page.locator('[data-act="layers"]').click();
      const initial=Number(await page.locator('.canvas-area').getAttribute('data-scale'));
      await page.locator('[data-act="zoom-in"]').click();
      await page.waitForFunction(v=>Number(document.querySelector('.canvas-area').dataset.scale)>v,initial);
      await page.locator('#map-art').focus();await page.keyboard.press('Home');
      await page.waitForFunction(()=>Number(document.querySelector('.canvas-area').dataset.scale)===1);
    },width);
    await check(width<500?'Two-finger map zoom':'Mouse-wheel map zoom',async()=>{
      const art=page.locator('#map-art'),rect=await art.boundingBox();
      const x=Math.round(rect.x+rect.width*.5),y=Math.round(rect.y+rect.height*.52);
      if(width<500){
        const input=await context.newCDPSession(page);
        const fingers=d=>[{x:x-d,y,id:1},{x:x+d,y,id:2}];
        await input.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:fingers(25)});
        await input.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:fingers(47)});
        await input.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:fingers(68)});
        await input.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]});
        await input.detach();
      }else{
        await page.mouse.move(x,y);await page.mouse.wheel(0,-230);
      }
      await page.waitForFunction(()=>Number(document.querySelector('.canvas-area').dataset.scale)>1);
      await art.focus();await page.keyboard.press('Home');
    },width);
    await check('Keyboard outline and citation access',async()=>{
      await page.getByRole('navigation',{name:'Main navigation'}).getByRole('link',{name:'Outline'}).click();
      for(const label of ['Culture and the arts','Textile arts','Weaving']){
        // A focused HTML disclosure toggles on Enter just as it does for readers of the outline.
        const summary=page.locator('#page summary:visible').filter({hasText:new RegExp('^'+label+'$')});
        await summary.focus();await page.keyboard.press('Enter');
      }
      await page.locator('.outline-territory[open]').getByRole('link',{name:'Twill',exact:true}).focus();await page.keyboard.press('Enter');
      await page.locator('#reader h2').getByText('Twill',{exact:true}).waitFor();
    },width);
    await check('Shareable article section and revision passage',async()=>{
      await page.locator('#reader summary').filter({hasText:'Wikipedia sections'}).click();
      await page.locator('#reader').getByRole('link',{name:'Structure',exact:true}).click();
      await page.locator('#reader').getByRole('heading',{name:'Structure',exact:true}).waitFor();
      assert.match(page.url(),/article\/703078\/section\/Structure/);
      assert.match(await page.locator('#reader a[href*="oldid="]').first().getAttribute('href'),/oldid=1346590391#Structure$/);
      await page.reload();await page.locator('#reader').getByRole('heading',{name:'Structure',exact:true}).waitFor();
      await page.locator('#section-excerpt').getByText(/diagonal lines/).waitFor();
      await page.locator('#reader').getByRole('link',{name:'Back to Twill',exact:true}).click();
    },width);
    await check('Measured release status',async()=>{
      await page.goto(new URL('#/evaluation',target).href);
      await page.locator('#evaluation-data').getByText('Article coverage',{exact:true}).waitFor();
      assert.ok(await page.locator('#evaluation-data progress').getAttribute('aria-label'));
      const pointer=await (await page.request.get(new URL('data/release.json',target).href)).json();
      const status=await (await page.request.get(new URL('data/build-status.json',target).href)).json();
      if(Number.isFinite(status.corpus?.joined_articles)){
        const values=page.locator('#evaluation-data .measure-pairs');
        const measured=await values.getByText('Joined articles with verified IDs',{exact:true}).locator('+ dd').innerText();
        // A newer public checkpoint may arrive between the bundled status and the assertion.
        assert.ok(Number(measured.replaceAll(',',''))>=status.corpus.joined_articles);
        await values.getByText('Groups with verified disambiguation revisions',{exact:true}).waitFor();
      }
      if(pointer.state==='snapshot'){
        // Compare an actual field selection with the numbers shipped in the edition's frozen status.
        const [field,stats]=Object.entries(status.evaluation.perField).find(([,group])=>group.n>0);
        await page.locator('#eval-field').selectOption(field);
        const evidence=page.locator('#evaluation-data');
        const paired=stats.pairedDifference95.map(value=>(100*value).toFixed(2)).join(' to ');
        await evidence.getByText(paired+' percentage points.',{exact:false}).waitFor();
        assert.equal(await evidence.locator('.comparison-bars small').count(),3);
      }
      await page.goto(new URL('#/article/703078',target).href);
      await page.locator('#reader h2').getByText('Twill',{exact:true}).waitFor();
    },width);
    await check('Bundled cards survive data-host interruption',async()=>{
      await page.route('https://huggingface.co/**',route=>route.abort());
      await page.reload();await page.locator('#reader h2').getByText('Twill',{exact:true}).waitFor();
      await page.goto(new URL('#/article/99999999999',target).href);
      await page.getByText('Article could not load',{exact:true}).waitFor();
      await page.unroute('https://huggingface.co/**');
      await page.getByRole('button',{name:'Retry article'}).click();
      await page.getByText('Article unavailable',{exact:true}).waitFor();
    },width);
    await context.close();
  }
}finally{
  await browser.close();await mkdir('results',{recursive:true});
  const report={recorded:stamp(),target,cases,errors};
  await writeFile(process.env.ATLAS_QA_RESULT||'results/atlas-browser.json',JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify({target,passed:cases.filter(c=>c.status==='pass').length,failed:cases.filter(c=>c.status==='fail').length,errors}));
}
assert.equal(errors.length,0);
