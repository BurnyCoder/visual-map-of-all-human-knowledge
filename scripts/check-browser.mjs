/** End-to-end tests use the deployed interface, keyboard, URL history and a failed data request. */
import assert from 'node:assert/strict';
import {mkdir, writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {chromium} from 'playwright';

const target=process.argv[2]||'http://127.0.0.1:4174/';
const browser=await chromium.launch({headless:true,...(process.env.ATLAS_CHROMIUM?{executablePath:process.env.ATLAS_CHROMIUM}:{})});
const cases=[],errors=[];
let testedEdition;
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
    const pointer=await (await page.request.get(new URL('data/release.json',target).href)).json();
    if(testedEdition)assert.deepEqual(pointer,testedEdition,'Test viewports must observe the same public edition');
    testedEdition=pointer;
    const root=()=>page.getByRole('link',{name:'Knowledge Atlas, home'}).click();
    await check('Accessible overview and responsive world map',async()=>{
      if(pointer.state==='snapshot')await page.locator('#available').filter({hasText:'full edition'}).waitFor();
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
        if(status.evaluation.disagreementExamples){
          await evidence.getByText('Where the methods differed',{exact:true}).click();
          const examples=status.evaluation.disagreementExamples.perField[field]??{};
          for(const {article} of Object.values(examples)){
            await evidence.locator(`.audit-examples a[href="#/article/${article.id}"]`).waitFor();
            await evidence.locator(`.audit-examples a[href*="oldid=${article.rev}"]`).first().waitFor();
          }
        }
        if(status.review?.cases.length){
          const example=status.review.cases.find(row=>row.judgment==='misplaced')??status.review.cases[0];
          await evidence.locator('#audit-field').selectOption(example.stratum);
          await evidence.locator('#audit-judgment').selectOption(example.judgment);
          const entry=evidence.locator('.audit-entry').filter({has:page.locator(`a[href="#/article/${example.id}"]`)});
          await entry.locator('summary').click();
          await entry.getByText(example.title,{exact:true}).waitFor();
          await entry.getByText(example.evidence,{exact:true}).waitFor();
          await entry.locator(`a[href="#/article/${example.id}"]`).waitFor();
          await entry.locator(`a[href*="oldid=${example.revision}"]`).first().waitFor();
        }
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
    await check('A delayed title search waits for the index and opens a remote-only card',async()=>{
      // Withhold one real article from the bundled shortcuts. Its public index and card still answer normally.
      const catalogURL=url=>url.pathname.endsWith('/data/catalog.json');
      await page.route(catalogURL,async route=>{
        const response=await route.fetch(),catalog=await response.json();
        catalog.articles=catalog.articles.filter(article=>article.id!==703078);
        await route.fulfill({response,json:catalog});
      });
      const titleDirectory=url=>url.pathname.endsWith('/index/search/74.json');
      let resume;
      const held=new Promise(done=>{resume=done;});
      await page.route(titleDirectory,async route=>{await held;await route.continue();});
      try{
        await page.reload();
        await page.locator('.region-title').first().waitFor();
        await page.locator('[data-act="search"]').click();
        const input=page.getByRole('searchbox'),results=page.locator('#search-results');
        await Promise.all([page.waitForRequest(req=>titleDirectory(new URL(req.url()))),input.fill('Twill')]);
        assert.equal(await results.getByText('No matching topics in the available edition.',{exact:true}).count(),0,
          'The reader declared no match while the remote title directory was still pending');
        await results.getByText('Searching the article index…',{exact:true}).waitFor();
        resume();
        await results.locator('a[href="#/article/703078"]').click();
        await page.locator('#reader').getByRole('heading',{name:'Twill',exact:true}).waitFor();
        assert.match(await page.locator('#reader a[href*="oldid="]').first().getAttribute('href'),/oldid=1346590391/);
        await page.locator('[data-act="search"]').click();
        await input.fill('twill 61423895 missing atlas title');
        await results.getByText('No matching topics in the available edition.',{exact:true}).waitFor();
        const weaveDirectory=url=>url.pathname.endsWith('/index/search/77.json');
        await page.route(weaveDirectory,route=>route.abort());
        await input.fill('Weaving');
        const retry=results.getByRole('button',{name:'Retry search'});
        await retry.waitFor();
        assert.equal(await input.inputValue(),'Weaving');
        assert.equal(await results.getByText('No matching topics in the available edition.',{exact:true}).count(),0);
        await page.unroute(weaveDirectory);
        await Promise.all([page.waitForRequest(req=>weaveDirectory(new URL(req.url()))),retry.click()]);
        await results.getByText('Searching the article index…',{exact:true}).waitFor({state:'hidden'});
        assert.equal(await retry.count(),0);
        assert.ok(await results.getByRole('link',{name:/^Weaving\b/}).count()>0);
      }finally{
        resume();await page.unroute(titleDirectory);await page.unroute(catalogURL);
      }
    },width);
    if(pointer.state==='snapshot'){
      await check('A card with a heading-only summary recovers an overview from its pinned revision',async()=>{
        // The glacier's snapshot begins its prose under Description.
        // https://en.wikipedia.org/w/index.php?oldid=1362433278#Description
        await page.goto(new URL('#/article/71354624',target).href);
        const reader=page.locator('#reader');
        await reader.getByRole('heading',{name:'Sermeq Konrad Steffen',exact:true}).waitFor();
        const archive=url=>url.hostname==='en.wikipedia.org'&&url.pathname==='/w/api.php';
        await page.route(archive,route=>route.abort());
        try{
          await reader.getByRole('button',{name:'Look for a Wikipedia overview'}).click();
          await reader.getByRole('button',{name:'Retry Wikipedia'}).waitFor();
        }finally{await page.unroute(archive);}
        await reader.getByRole('button',{name:'Retry Wikipedia'}).click();
        const citation=reader.getByRole('link',{name:'From Wikipedia · Description'});
        await citation.waitFor({timeout:55000});
        assert.match(await citation.getAttribute('href'),/oldid=1362433278#Description$/);
        assert.match(await reader.locator('.archived-overview .reader-intro').textContent(),/tidewater/i);
      },width);
      await check('A snapshot disambiguation page opens a named sense and a list opens its cited section',async()=>{
        // Both pages are outside the field guide. These headings and senses come from the pinned revisions.
        // https://en.wikipedia.org/w/index.php?oldid=1380113383 and https://en.wikipedia.org/w/index.php?oldid=1377683963
        await page.goto('about:blank');await page.goto(new URL('#/article/19007',target).href);
        const reader=page.locator('#reader');
        await reader.getByRole('heading',{name:'Mercury',exact:true}).waitFor();
        await reader.getByRole('link',{name:'Wikipedia disambiguation guideline',exact:true}).waitFor();
        assert.match(await reader.getByRole('link',{name:'Wikipedia revision',exact:true}).getAttribute('href'),/oldid=1380113383$/);
        await reader.locator('summary').filter({hasText:'Links from the article'}).click();
        await reader.getByText('Mercury (planet)',{exact:true}).click();
        await reader.getByRole('heading',{name:'Mercury (planet)',exact:true}).waitFor();
        await page.goBack();await reader.getByRole('heading',{name:'Mercury',exact:true}).waitFor();
        await page.goto(new URL('#/article/2152181',target).href);
        await reader.getByRole('heading',{name:'List of chemical elements',exact:true}).waitFor();
        await reader.locator('summary').filter({hasText:'Wikipedia sections'}).click();
        await reader.getByRole('link',{name:'List',exact:true}).click();
        await page.reload();await reader.getByRole('heading',{name:'List',exact:true}).waitFor();
        assert.match(await reader.getByRole('link',{name:'Read this section on Wikipedia'}).getAttribute('href'),/oldid=1377683963#List$/);
      },width);
    }
    await context.close();
  }
}finally{
  await browser.close();await mkdir('results',{recursive:true});
  const report={recorded:stamp(),target,edition:testedEdition,cases,errors};
  await writeFile(process.env.ATLAS_QA_RESULT||'results/atlas-browser.json',JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify({target,passed:cases.filter(c=>c.status==='pass').length,failed:cases.filter(c=>c.status==='fail').length,errors}));
}
assert.equal(errors.length,0);
