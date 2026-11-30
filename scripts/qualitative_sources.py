"""Reopen the fixed audit sample's exact article and outline revisions for an individual reading.

The public receipt contains IDs, URLs and returned-content hashes. The local reading
cache can be reconstructed from the cited revisions. MediaWiki documents oldid at
https://www.mediawiki.org/wiki/API:Parsing_wikitext .
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time

from bs4 import BeautifulSoup
import requests

from knowledge_atlas.corpus_fetch import now
from knowledge_atlas.corpus_text import REFERENCE_LEAD
from knowledge_atlas.pack_store import write_json


def fetch_revision(record, cache):
    domain, revision, page_id, role = record
    address = f"https://{domain}.wikimedia.org" if domain == "meta" else "https://en.wikipedia.org"
    url = f"{address}/w/index.php?oldid={revision}"
    local = cache / f"{domain}-{revision}.json"
    if not local.exists():
        for attempt in range(3):
            try:
                reply = requests.get(address + "/w/api.php", params={"action":"parse", "oldid":revision,
                    "prop":"text|revid", "format":"json", "formatversion":2},
                    headers={"User-Agent":"KnowledgeAtlas/1.0 (https://github.com/BurnyCoder/visual-map-of-all-human-knowledge)"},timeout=45)
                reply.raise_for_status()
                parsed = reply.json()["parse"]
                break
            except (requests.RequestException, ValueError, KeyError):
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
        write_json(local, parsed)
    parsed = json.loads(local.read_bytes())
    if parsed["revid"] != revision or (page_id is not None and parsed["pageid"] != page_id):
        raise ValueError(f"Historical article identity differs at {url}")
    return {"role":role, "source":url, "title":parsed["title"], "id":parsed["pageid"], "revision":revision,
            "htmlSHA256":hashlib.sha256(parsed["text"].encode("utf-8")).hexdigest()}


def passages(parsed):
    """Provide navigational context as well as prose for disambiguation and list pages."""
    doc = BeautifulSoup(parsed["text"], "html.parser")
    for node in doc.select("table,figure,style,script,sup.reference,.metadata,.hatnote,.navbox,.reflist"):
        node.decompose()
    paragraphs = [p.get_text(" ",strip=True) for p in doc.select("p")]
    items = [li.get_text(" ",strip=True) for li in doc.select("li")]
    return [s[:440] for s in paragraphs if s][:3], [s[:125] for s in items if s][:5]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,default=Path("tmp/qualitative-sources"))
    parser.add_argument("--sample",type=Path,default=Path("results/qualitative-sample.json"))
    parser.add_argument("--out",type=Path,default=Path("results/qualitative-source-checks.json"))
    parser.add_argument("--read",choices=("lowLink","multiDomain"),help="Print source context for the selected stratum")
    parser.add_argument("--start",type=int,default=0)
    parser.add_argument("--limit",type=int,default=10)
    args = parser.parse_args()
    sample_bytes = args.sample.read_bytes()
    sample = json.loads(sample_bytes)
    if args.read:
        for entry in sample[args.read]["cases"][args.start:args.start+args.limit]:
            parsed = json.loads((args.cache/f"en-{entry['revision']}.json").read_bytes())
            print(entry["id"],entry["title"],"|",entry["domain"],"|",entry["source"])
            if entry["lead"] == REFERENCE_LEAD:
                print(entry["lead"])
            else:
                paras, items = passages(parsed)
                print(" ".join(paras)[:530])
                if entry["disambiguation"] or not paras:
                    print("Index entries", " / ".join(items))
            print("Evidence",[(item["domain"],item["label"]) for item in entry["alternateDomains"]], entry["why"])
        return
    requests_to_make = {}
    for stratum in sample.values():
        for page in stratum["cases"]:
            requests_to_make["en",page["revision"]] = ("en",page["revision"],page["id"],"article")
            for url in page["placementSources"]:
                rev = int(re.search(r"oldid=(\d+)",url)[1])
                requests_to_make["en",rev] = ("en",rev,None,"outline")
    requests_to_make["meta",30923401] = ("meta",30923401,None,"model card")
    requests_to_make["en",1378586404] = ("en",1378586404,None,"disambiguation guideline")
    args.cache.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        checked = list(pool.map(lambda row:fetch_revision(row,args.cache),requests_to_make.values()))
    write_json(args.out,{"checkedAt":now(),"sampleSHA256":hashlib.sha256(sample_bytes).hexdigest(),"sources":checked})
    print(f"{now()} Reopened {len(checked)} pinned source revisions")


if __name__ == "__main__":
    main()
