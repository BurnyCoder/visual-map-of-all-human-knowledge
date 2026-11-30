/** Probe the actual anonymous Pages → Hugging Face → PMTiles path and save measured receipts. */
import fs from "node:fs/promises";
import path from "node:path";
import {VectorTile} from "@mapbox/vector-tile";
import {PbfReader} from "pbf";
import {PMTiles} from "pmtiles";
import {openAtlas} from "../public/atlas-data.js";

const pointerPath = process.argv[2] ?? "public/data/release.json";
const out = process.argv[3] ?? "results/release-http.json";
const pointer = JSON.parse(await fs.readFile(pointerPath,"utf8"));
if (!pointer.url) throw new Error("The public data pointer has not been published");
const origin = "https://burnycoder.github.io";
const originalFetch = globalThis.fetch;
const ranges = [];
globalThis.fetch = async (input,options={}) => {
  const headers = new Headers(options.headers ?? (input instanceof Request ? input.headers : undefined));
  headers.set("Origin",origin);
  const response = await originalFetch(input,{...options,headers});
  if (headers.has("Range")) {
    const cors = response.headers.get("Access-Control-Allow-Origin");
    const contentRange=response.headers.get("Content-Range");
    if (response.status !== 206 || ![origin,"*"].includes(cors) || !contentRange) {
      throw new Error(`Public data host rejected a cross-origin range: ${response.status}, ${cors}, ${contentRange}`);
    }
    ranges.push({status:response.status,cors,contentRange});
  }
  return response;
};
const api=await openAtlas(pointer.url);
const archive=new PMTiles(api.url(api.manifest.tiles));
const header=await archive.getHeader();
if (header.maxZoom !== api.manifest.maxZoom) throw new Error("Manifest and archive zoom limits differ");
const probes=["Bayes' theorem","Artificial intelligence","Gettier problem","Cognitive science",
              "Physics","Fourier analysis","Futures studies","Twill"].map(query=>({query,kind:"route"}));
probes.push({query:"Moral philosophy",kind:"redirect",expectedId:9258});
// On the completed corpus exercise ordinary cards from across the entire territory outline.
// Fixed midpoints keep this small deployment check repeatable, without a title popularity filter.
if (api.manifest.complete) {
  // The original revisions identify the named senses and an article-namespace list.
  // https://en.wikipedia.org/w/index.php?oldid=1380113383 and https://en.wikipedia.org/w/index.php?oldid=1377683963
  probes.push({query:"Mercury",kind:"disambiguation",expectedId:19007,expectedRevision:1380113383},
              {query:"List of chemical elements",kind:"list",expectedId:2152181,expectedRevision:1377683963});
  for (const domain of Object.keys(api.manifest.buckets.browse).sort()) {
    const first=await api.browse(domain);
    const middle=first.pages>1 ? await api.browse(domain,{page:Math.floor(first.pages/2)}) : first;
    const choice=middle.items[Math.floor(middle.items.length/2)];
    if (!choice) throw new Error(`Missing browse path in ${domain}`);
    probes.push({query:choice.title,kind:"territory",expectedId:choice.id});
  }
}
const cases=[];
for (const {query,kind,expectedId,expectedRevision} of probes) {
  const matches=await api.search(query);
  const hit=matches.find(x=>x.matched===query && (!expectedId || x.id===expectedId));
  if (!hit) throw new Error(`No exact route from search to ${query}`);
  if (kind==="redirect" && hit.title===hit.matched) throw new Error(`Expected a redirect for ${query}`);
  const card=await api.article(hit.id);
  if (expectedRevision && card.rev!==expectedRevision) throw new Error(`Wrong snapshot revision for ${query}`);
  let navigation;
  if (kind==="disambiguation") {
    const senses=["Mercury (planet)","Mercury (element)","Mercury (mythology)"];
    if (!card.disambiguation || !["general-reference","outline","landmark"].includes(card.navigationPlacement) ||
        card.topics.length || card.alternateDomains.some(a=>a.basis!=="outline") ||
        !senses.every(title=>card.links.includes(title))) throw new Error("Mercury lacks its audited navigation evidence");
    navigation={placement:card.navigationPlacement,senses};
  }
  const zoom=api.manifest.maxZoom;
  const px=(card.lon+180)/360*2**zoom;
  const py=(1-Math.asinh(Math.tan(card.lat*Math.PI/180))/Math.PI)/2*2**zoom;
  const x=Math.floor(px),y=Math.floor(py);
  const response=await archive.getZxy(zoom,x,y);
  if (!response) throw new Error(`No public map tile for ${query}`);
  // Decode the point and its feature-level attributes with the public Mapbox specification.
  // https://github.com/mapbox/vector-tile-js and https://mapbox.github.io/vector-tile-spec/
  const layer=new VectorTile(new PbfReader(new Uint8Array(response.data))).layers[api.manifest.layer];
  let expectedPoint;
  for (let index=0;index<layer.length;index++) {
    const feature=layer.feature(index);
    if (feature.id!==card.id) continue;
    const {id,title,domain}=feature.properties;
    const geometry=feature.loadGeometry();
    const point=geometry[0]?.[0];
    if (id===card.id && title===card.title && domain===card.domain && feature.type===1 &&
        geometry.length===1 && geometry[0].length===1 && point.x===Math.floor((px-x)*layer.extent) &&
        point.y===Math.floor((py-y)*layer.extent)) expectedPoint=[point.x,point.y];
  }
  if (!expectedPoint || !card.rev || !card.lead) throw new Error(`Incomplete public path for ${query}`);
  cases.push({query,kind,id:hit.id,title:card.title,revision:card.rev,domain:card.domain,
    location:[card.lon,card.lat],tile:[zoom,x,y],tileContainsTitle:true,featureId:card.id,
    featurePoint:expectedPoint,extent:layer.extent,source:card.source,...(navigation?{navigation}:{})});
}
const manifest=api.manifest;
const familyCases=[];
if (manifest.linkedFamilies?.length) {
  const chosen=new Map();
  const weave=manifest.linkedFamilies.find(f=>f.path.join("/")==="subject/culture/Textile arts/Weaving");
  if (weave?.count) chosen.set("weaving",weave);
  for (const entry of manifest.linkedFamilies) {
    if (entry.path[0]==="route" && entry.count && !chosen.has(entry.path[1])) chosen.set(entry.path[1],entry);
  }
  for (const {path:familyPath,bucket,count} of chosen.values()) {
    const listing=await api.family(bucket);
    const item=listing.items[0];
    if (!item || listing.total!==count) throw new Error(`Unavailable live family ${familyPath.join("/")}`);
    const linking=await api.article(item.id),member=await api.article(item.memberId);
    const resolution=await api.search(item.matched);
    if (linking?.rev!==item.rev || linking.title!==item.title || !linking.links.includes(item.matched) ||
        member?.title!==item.member || !resolution.some(hit=>hit.id===item.memberId)) {
      throw new Error(`Public family link evidence does not match the source and target cards for ${item.title}`);
    }
    familyCases.push({path:familyPath,id:item.id,title:item.title,revision:item.rev,
      matched:item.matched,memberId:item.memberId,member:item.member,source:linking.source});
  }
}
const record={checkedAt:new Date().toISOString(),origin,base:pointer.url,version:manifest.version,
              snapshot:manifest.snapshot,complete:manifest.complete,inventory:manifest.counts.articles,
              cases,familyCases,rangeCount:ranges.length,ranges};
await fs.mkdir(path.dirname(out),{recursive:true});
await fs.writeFile(out,JSON.stringify(record,null,2)+"\n");
console.log(`Verified ${cases.length} public search/card/tile paths, ${familyCases.length} family links and ${ranges.length} CORS range responses · ${out}`);
