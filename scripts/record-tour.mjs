/** Film a short tour through the real reader. The MP4 includes a selectable English caption track. */
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {spawnSync} from 'node:child_process';
import {chromium} from 'playwright';

const site=process.argv[2]??'https://burnycoder.github.io/visual-map-of-all-human-knowledge/';
const scratch=resolve('tmp/tour'),media=resolve('public/media');
await Promise.all([mkdir(scratch,{recursive:true}),mkdir(media,{recursive:true})]);
const browser=await chromium.launch({headless:true,...(process.env.ATLAS_CHROMIUM?{executablePath:process.env.ATLAS_CHROMIUM}:{})});
const context=await browser.newContext({viewport:{width:1200,height:720},recordVideo:{dir:scratch,size:{width:1200,height:720}}});
const started=performance.now(),captions=[];
const page=await context.newPage(),video=page.video();
async function hold(text,ms=1900) {
  const start=(performance.now()-started)/1000;
  await page.waitForTimeout(ms);
  captions.push({start,end:(performance.now()-started)/1000,text});
}
function time(seconds) {
  const millis=Math.floor(Math.max(0,seconds)*1000);
  return new Date(millis).toISOString().slice(11,23);
}
try{
  await page.goto(site);await page.locator('#map-art .region-title').first().waitFor();
  await page.evaluate(()=>document.fonts.ready);
  await hold('The world map opens on Wikipedia’s subject territories.');
  await page.locator('.region-title[data-region="culture"]').click();
  await page.locator('.branch-label').filter({hasText:'Textile arts'}).waitFor();
  await hold('Arts & Culture contains the Textile arts field.');
  await page.locator('.branch-label').filter({hasText:'Textile arts'}).click();
  await page.locator('#guide h1').getByText('Textile arts',{exact:true}).waitFor();
  await hold('At a closer scale, the Weaving and Fiber crafts topic families appear.');
  await page.locator('.branch-label').filter({hasText:'Weaving'}).click();
  await page.locator('#guide').getByRole('link',{name:'Twill',exact:true}).waitFor();
  await hold('A topic family lists its articles and links to other articles that cite them.');
  await page.locator('#guide').getByRole('link',{name:'Twill',exact:true}).click();
  await page.locator('#reader h2').getByText('Twill',{exact:true}).waitFor();
  await hold('Twill has a permanent article ID, a map location, and a revision-cited introduction.',2400);
  await page.locator('#reader summary').filter({hasText:'Wikipedia sections'}).click();
  await page.locator('#reader').getByRole('link',{name:'Structure',exact:true}).click();
  await page.locator('#section-excerpt').waitFor();
  await hold('A shareable section explains how the weave produces diagonal lines.',2300);
  await page.getByRole('navigation',{name:'Main navigation'}).getByRole('link',{name:'Lessons'}).click();
  await page.locator('.lesson-group').first().waitFor();
  await hold('The lesson library connects seven specialist routes to worked examples.',1500);
  await page.locator('.lesson-group a[href="#/lesson/ligo"]').click();
  await page.locator('.lesson-reading strong').waitFor();
  await hold('The GW150914 lesson displays measurements from the Hanford and Livingston detectors.',2600);
}finally{await context.close();await browser.close();}

const raw=await video.path(),trim=captions[0].start,end=captions.at(-1).end;
const track=captions.map((c,i)=>`${i+1}\n${time(c.start-trim)} --> ${time(c.end-trim)}\n${c.text}\n`).join('\n');
const vtt=resolve(scratch,'chapters.vtt');await writeFile(vtt,'WEBVTT\n\n'+track);
const encoding=spawnSync('ffmpeg',['-hide_banner','-loglevel','error','-y','-ss',trim.toFixed(3),'-i',raw,'-i',vtt,
  '-t',(end-trim).toFixed(3),'-map','0:v:0','-map','1:0','-c:v','libx264','-crf','23','-pix_fmt','yuv420p',
  '-c:s','mov_text','-metadata:s:s:0','language=eng','-disposition:s:0','default','-movflags','+faststart',resolve(media,'atlas-tour.mp4')],{encoding:'utf8'});
if(encoding.error||encoding.status!==0)throw Error(encoding.error?.message||encoding.stderr);
console.log(`Recorded ${captions.length} chapters from ${site}`);
