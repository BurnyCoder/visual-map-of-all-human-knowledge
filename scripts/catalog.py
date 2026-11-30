"""Build the locally available editorial routes from revision-pinned encyclopedia records.

Each title is resolved separately because MediaWiki accepts rvstart on a single
page only. The fetched revision is cached, so interrupted builds resume. Article
text is shortened from that revision and retains its source and attribution.
https://www.mediawiki.org/wiki/API:Revisions
"""
import argparse
import concurrent.futures
import hashlib
import json
import math
import os
import random
import re
import threading
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

import mwparserfromhell as mw
import requests
import yaml
from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public" / "data"
CACHE = Path(os.getenv("ATLAS_DATA_DIR", "D:/AI/knowledge-atlas-20261101")) / "editorial-revisions"
AGENT = "KnowledgeAtlas/1.0 (https://github.com/BurnyCoder/visual-map-of-all-human-knowledge)"
DATE = "2026-11-01T00:00:00Z"
LOCK = threading.Lock()
NEXT = 0.0


def plain(raw):
    """Remove footnotes, infoboxes and markup before collecting complete lead sentences."""
    code = mw.parse(raw)
    for t in reversed(code.filter_tags(recursive=True)):
        if str(t.tag).lower() in {"ref","gallery","table","math","score","timeline","mapframe"}:
            try: code.remove(t)
            except ValueError: pass
    for link in reversed(code.filter_wikilinks(recursive=True)):
        if str(link.title).split(":")[0].lower() in {"file","image","category"}:
            try: code.remove(link)
            except ValueError: pass
    for temp in reversed(code.filter_templates(recursive=True)):
        name = str(temp.name).strip().lower()
        if name in {"lang","transl","transliteration","mvar","math","nowrap","small","langx"}:
            args = [str(p.value) for p in temp.params if str(p.name).strip().isdigit()]
            if args:
                try: code.replace(temp,args[-1])
                except ValueError: pass
    return re.sub(r"[ \t]+"," ",code.strip_code(normalize=True,collapse=True)).strip()


def extract(title, pageid, revision):
    """Keep a source-grounded introduction, headings, and links from encyclopedic prose."""
    raw = revision["slots"]["main"]["content"]
    redir = re.match(r"\s*#redirect\s*\[\[([^]|#]+)",raw,re.I)
    if redir:
        return {"redirect":redir[1].strip()}
    doc = mw.parse(raw)
    headings = [plain(str(h.title)).strip() for h in doc.filter_headings()]
    leadtext = str(doc.get_sections(include_lead=True,include_headings=False,flat=True)[0])
    paragraphs = [line.strip() for line in plain(leadtext).splitlines() if len(line.strip())>55 and line.strip()[0] not in "|*<>!{"]
    lead = paragraphs[0] if paragraphs else ""
    if len(lead)>750:
        stop = max(lead[:745].rfind(". "),lead[:745].rfind("? "))
        lead = lead[:stop+1] if stop>100 else lead[:730].rsplit(" ",1)[0]+"…"
    lead = re.sub(r"\s+([,.;])",r"\1",re.sub(r"\(\s*[,; ]*\)","",lead))
    lead = re.sub(r"[,;]\s*\)",")",re.sub(r" {2,}"," ",lead))
    links = []
    for link in mw.parse(leadtext).filter_wikilinks():
        target = str(link.title).split("#")[0].strip()
        if target and ":" not in target and target != title and target not in links:
            links.append(target)
    return dict(id=pageid,rev=revision["revid"],title=title,lead=lead,sections=[h for h in headings if h],links=links[:24])


def fetch(title, redirects=0):
    global NEXT
    key = CACHE/(hashlib.sha256(title.encode()).hexdigest()+".json")
    if key.exists():
        return json.loads(key.read_text(encoding="utf-8"))
    params = dict(action="query",format="json",formatversion=2,prop="revisions",titles=title,rvstart=DATE,rvlimit=1,rvprop="ids|timestamp|content",rvslots="main",maxlag=5)
    for attempt in range(6):
        with LOCK:
            time.sleep(max(0,NEXT-time.monotonic()))
            NEXT = time.monotonic()+.37
        try:
            res = requests.get("https://en.wikipedia.org/w/api.php",params=params,headers={"User-Agent":AGENT},timeout=35)
            if res.status_code==429:
                time.sleep(min(90,int(res.headers.get("Retry-After","10"))))
            res.raise_for_status()
            payload = res.json()
            if "error" in payload: raise ValueError(payload["error"]["code"])
            page = payload["query"]["pages"][0]
            if not page.get("revisions"):
                rec = {"missing":title}
            else:
                rec = extract(page["title"],page["pageid"],page["revisions"][0])
                if "redirect" in rec:
                    rec = fetch(rec["redirect"],redirects+1) if redirects<5 else {"missing":title}
            key.write_text(json.dumps(rec,ensure_ascii=False),encoding="utf-8")
            return rec
        except (requests.RequestException,ValueError) as exc:
            if attempt==5: raise
            print(f"{time.strftime('%H:%M:%S')} retry {title} {type(exc).__name__}",flush=True)
            time.sleep(min(30,2**attempt))


def location(geometry, seed, near=None):
    """Deterministic locations inside the correct region, clustered around the primary field."""
    rng = random.Random(int.from_bytes(hashlib.sha256(str(seed).encode()).digest()[:8]))
    x0,y0,x1,y1 = geometry.bounds
    for i in range(2000):
        if near and i<200:
            x,y = rng.gauss(near[0],(x1-x0)*.10),rng.gauss(near[1],(y1-y0)*.10)
        else:
            x,y = rng.uniform(x0,x1),rng.uniform(y0,y1)
        if geometry.contains(Point(x,y)):
            return [round(x,6),round(y,6)]
    p=geometry.representative_point()
    return [p.x,p.y]


def build():
    CACHE.mkdir(parents=True,exist_ok=True)
    editorial=yaml.safe_load((ROOT/"data/editorial.yml").read_text(encoding="utf-8"))
    territories=json.loads((PUBLIC/"territories.json").read_text())["features"]
    geometries={f["properties"]["id"]:shape(f["geometry"]) for f in territories}
    memberships=defaultdict(list)
    for kind in ("subjects","routes"):
        for key,item in editorial[kind].items():
            domain=item.get("domain",key)
            memberships[item["wiki"]].append([kind,key,"","",domain])
            for field, families in item["fields"].items():
                for family,titles in families.items():
                    for title in titles:
                        memberships[title].append([kind,key,field,family,domain])
    print(f"{time.strftime('%H:%M:%S')} acquiring {len(memberships)} distinct editorial titles",flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        records=dict(zip(memberships,pool.map(fetch,memberships)))
    by_id, aliases, missing = {},{},[]
    for title,r in records.items():
        if "id" not in r:
            missing.append(title)
            continue
        aliases[title]=r["id"]
        if r["id"] in by_id:
            by_id[r["id"]]["paths"]+=memberships[title]
            continue
        paths=memberships[title]
        kind, key, field, family, dom=paths[0]
        geom=geometries[dom]
        center=location(geom,f"{dom}/{field}")
        lon,lat=location(geom,r["id"],center)
        trail=" › ".join(p for p in (field,family) if p)
        why=f"The editorial outline places this article in {trail}." if trail else "This article introduces an atlas territory or specialist route."
        by_id[r["id"]]=dict(**r,domain=dom,paths=paths,why=why,lon=lon,lat=lat)
    catalog={"snapshot":DATE[:10],"license":"CC BY-SA 4.0","articles":list(by_id.values()),"aliases":aliases,"missing":missing,**editorial}
    PUBLIC.mkdir(parents=True,exist_ok=True)
    target=PUBLIC/"catalog.json"
    temporary=target.with_suffix(".tmp")
    temporary.write_text(json.dumps(catalog,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    for attempt in range(6):
        try:
            temporary.replace(target)
            break
        except PermissionError:
            # Windows file viewers can briefly hold the old catalog during its atomic replacement.
            if attempt == 5:
                raise
            time.sleep(0.2 * (attempt + 1))
    print(f"{time.strftime('%H:%M:%S')} {len(by_id)} canonical records, unresolved editorial titles {missing}",flush=True)


if __name__=="__main__":
    build()
