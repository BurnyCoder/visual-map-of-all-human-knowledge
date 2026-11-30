/** Browser reader for immutable atlas range packs. See docs/data-format.md. */
const utf8 = new TextEncoder();
const decoder = new TextDecoder();

/** Keep storage and browser prefixes identical for accents, underscores and Unicode case. */
export function normalizeAtlasTitle(title) {
  const decomposed = title.replaceAll("_", " ").normalize("NFKD").toLowerCase();
  const clean = value => value.trim().replace(/\s+/gu, " ");
  return clean(decomposed.replace(/\p{M}/gu, "")) || clean(decomposed);
}

function compare(a, b) {
  if (typeof a === "number") return a - b;
  // UTF-8 preserves Unicode codepoint ordering. JS's UTF-16 comparison differs for astral names.
  const left = utf8.encode(a), right = utf8.encode(b);
  for (let i = 0; i < Math.min(left.length, right.length); i++) {
    if (left[i] !== right[i]) return left[i] - right[i];
  }
  return left.length - right.length;
}

function lowerPage(pages, key) {
  let start = 0, end = pages.length;
  while (start < end) {
    const middle = (start + end) >>> 1;
    if (compare(pages[middle][1], key) < 0) start = middle + 1;
    else end = middle;
  }
  return start;
}

async function readJSON(url, signal) {
  const result = await fetch(url, {signal});
  if (!result.ok) throw new Error(`Atlas data request returned HTTP ${result.status}`);
  return result.json();
}

/** Resolve and validate a manifest before exposing any record from its release. */
export async function openAtlas(baseURL, {signal} = {}) {
  const root = new URL(baseURL, globalThis.location?.href);
  if (!root.pathname.endsWith("/")) root.pathname += "/";
  const manifest = await readJSON(new URL("manifest.json", root), signal);
  if (manifest.format !== 1) throw new Error("Unsupported atlas data format");
  const base = new URL(manifest.dataRoot || "./", root);
  const cache = new Map();
  function remember(key, value) {
    cache.set(key, value);
    if (cache.size > 32) cache.delete(cache.keys().next().value);
    return value;
  }
  async function directory(kind, bucket, signal) {
    if (!Object.hasOwn(manifest.buckets[kind] ?? {}, bucket)) return {total: 0, pages: []};
    const key = `index/${kind}/${bucket}.json`;
    return cache.get(key) || remember(key, await readJSON(new URL(key, base), signal));
  }
  async function block(kind, descriptor, signal) {
    const [, , serial, offset, length, count] = descriptor;
    const file = `packs/${kind}-${String(serial).padStart(4,"0")}.bin`;
    const key = `${file}@${offset}+${length}`;
    if (cache.has(key)) return cache.get(key);
    const url = new URL(file, base);
    // Keep range-specific signed redirects isolated in intermediary caches.
    url.searchParams.set("atlas_range", `${offset}-${length}`);
    const response = await fetch(url, {signal, headers: {Range: `bytes=${offset}-${offset+length-1}`}});
    if (!response.ok) throw new Error(`Atlas range returned HTTP ${response.status}`);
    let bytes;
    if (response.status === 206) {
      const range = response.headers.get("Content-Range");
      if (range && !range.startsWith(`bytes ${offset}-${offset+length-1}/`)) {
        throw new Error("Atlas data host returned a different byte range");
      }
      bytes = await response.arrayBuffer();
    } else {
      // Small local previews also run on basic servers that lack HTTP Range support.
      const size = Number(response.headers.get("Content-Length"));
      if (!size || size > 4*1024*1024) {
        await response.body?.cancel();
        throw new Error("The atlas data host must support byte-range requests for large files");
      }
      const whole = await response.arrayBuffer();
      bytes = whole.slice(offset, offset + length);
    }
    if (bytes.byteLength !== length) throw new Error("Incomplete atlas data block");
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    const records = JSON.parse(decoder.decode(await new Response(stream).arrayBuffer()));
    if (records.length !== count) throw new Error("Atlas block has an incorrect record count");
    return remember(key, records);
  }
  async function search(query, {limit = 15, signal} = {}) {
    const spelling = String(query ?? "").replaceAll("_"," ").normalize("NFC").trim().replace(/\s+/gu," ");
    const raw = spelling.toLowerCase(), key = normalizeAtlasTitle(spelling);
    if (!key || limit <= 0) return [];
    const first = String.fromCodePoint(spelling.codePointAt(0));
    const firstUpper = first.toUpperCase() + spelling.slice(first.length);
    const bucket = utf8.encode(key)[0].toString(16).padStart(2, "0");
    const {pages} = await directory("search", bucket, signal);
    const found = new Map();
    const results = () => [...found.values()].sort((a,b) => a.rank - b.rank)
      .slice(0,limit).map(({rank,...entry}) => entry);
    for (let i = lowerPage(pages,key); i < pages.length; i++) {
      if (compare(pages[i][0], key)>0 && !pages[i][0].startsWith(key)) break;
      for (const [norm,matched,id,canonical,domain] of await block("search",pages[i],signal)) {
        if (compare(norm,key) < 0) continue;
        if (!norm.startsWith(key)) return results();
        // Exact original spellings survive a crowded accent-insensitive key such as A / Å / Ā.
        // Finish the exact-key group even when an earlier spelling has filled the visible list.
        if (norm !== key && found.size >= limit) return results();
        const candidate = matched.normalize("NFC");
        const exact = candidate.toLowerCase() === raw;
        const spellingRank = candidate === spelling ? 0 : candidate === firstUpper ? 1 : 2;
        const rank = exact ? spellingRank*2 + Number(canonical !== null) : (norm === key ? 6 : 7);
        const before = found.get(id);
        if ((!before && (exact || found.size < limit)) || (before && rank < before.rank)) {
          found.set(id,{id,title:canonical ?? matched,matched,domain,rank});
        }
      }
    }
    return results();
  }
  async function article(id, {signal} = {}) {
    const number = Number(id);
    if (!Number.isSafeInteger(number) || number < 1) return null;
    const {pages} = await directory("cards", String(Math.floor(number / 1048576)), signal);
    const page = pages[lowerPage(pages, number)];
    if (!page || page[0] > number) return null;
    return (await block("cards", page, signal)).find(row => row.id === number) ?? null;
  }
  async function pageOf(kind, bucket, {page = 0, signal} = {}) {
    const {total, pages} = await directory(kind, bucket, signal);
    if (!Number.isInteger(page) || page < 0 || page >= pages.length) {
      return {items:[], page, pages:pages.length, total};
    }
    const records = await block(kind, pages[page], signal);
    const items = kind === "families"
      ? records.map(([id,title,rev,matched,memberId,member]) => ({id,title,rev,matched,memberId,member}))
      : records.map(([title,id]) => ({id,title,domain:bucket}));
    return {items,page,pages:pages.length,total};
  }
  return {manifest, search, article, browse:(domain,options)=>pageOf("browse",domain,options),
    family:(bucket,options)=>pageOf("families",bucket,options),url: file => new URL(file, base).href};
}
