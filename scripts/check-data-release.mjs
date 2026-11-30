/** Probe the actual anonymous Pages → Hugging Face → PMTiles path and save measured receipts. */
import fs from "node:fs/promises";
import path from "node:path";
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
              "Physics","Fourier analysis","Futures studies","Twill"];
const cases=[];
for (const query of probes) {
  const matches=await api.search(query);
  const hit=matches.find(x=>x.matched.toLowerCase()===query.toLowerCase());
  if (!hit) throw new Error(`No exact route from search to ${query}`);
  const card=await api.article(hit.id);
  const zoom=api.manifest.maxZoom;
  const x=Math.floor((card.lon+180)/360*2**zoom);
  const y=Math.floor((1-Math.asinh(Math.tan(card.lat*Math.PI/180))/Math.PI)/2*2**zoom);
  const response=await archive.getZxy(zoom,x,y);
  const tileContainsTitle=response && Buffer.from(response.data).includes(Buffer.from(card.title,"utf8"));
  if (!tileContainsTitle || !card.rev || !card.lead) throw new Error(`Incomplete public path for ${query}`);
  cases.push({query,id:hit.id,title:card.title,revision:card.rev,domain:card.domain,
    location:[card.lon,card.lat],tile:[zoom,x,y],tileContainsTitle,source:card.source});
}
const manifest=api.manifest;
const record={checkedAt:new Date().toISOString(),origin,base:pointer.url,version:manifest.version,
              snapshot:manifest.snapshot,complete:manifest.complete,inventory:manifest.counts.articles,
              cases,rangeCount:ranges.length,ranges};
await fs.mkdir(path.dirname(out),{recursive:true});
await fs.writeFile(out,JSON.stringify(record,null,2)+"\n");
console.log(`Verified ${cases.length} public search/card/tile paths and ${ranges.length} CORS range responses · ${out}`);
