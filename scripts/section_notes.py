"""Pin brief section excerpts for the bundled field guide to its existing revision IDs.

The Action API accepts explicit revids. Sections from one page can share a heading,
so preserve their order within each article. The reader always links the original.
https://www.mediawiki.org/wiki/API:Revisions
"""
import json
from pathlib import Path
import re
import time

import mwparserfromhell as mw
import requests

from catalog import AGENT, CACHE, PUBLIC, plain
from knowledge_atlas.corpus_text import SENSITIVE
from knowledge_atlas.pack_store import write_json


def excerpts(raw, title):
    """Return the first paragraph of prose in each named section when extractable."""
    if SENSITIVE.search(title):
        return []
    sections = []
    for section in mw.parse(raw).get_sections(flat=True, include_lead=False):
        nodes = section.filter_headings(recursive=False)
        if not nodes:
            continue
        heading = plain(str(nodes[0].title)).strip()
        if not heading:
            continue
        section.remove(nodes[0])
        text = ""
        if heading.casefold() not in {"see also","references","external links","sources","notes","further reading","bibliography"}:
            for line in str(section).splitlines():
                if len(line) < 55 or line.lstrip()[:1] in "{|!*[#:;<":
                    continue
                paragraph = re.sub(r"\s+", " ", plain(line)).strip()
                if len(paragraph)>55 and not SENSITIVE.search(heading+" "+paragraph):
                    text = paragraph
                    break
        if len(text)>560:
            stop = max(text[:560].rfind(". "), text[:560].rfind("? "))
            text = text[:stop+1] if stop>90 else text[:550].rsplit(" ",1)[0]+"…"
        sections.append([heading,text])
    return sections


def main():
    catalog = json.loads((PUBLIC/"catalog.json").read_bytes())
    cache = CACHE.parent/"section-revisions"
    cache.mkdir(exist_ok=True)
    articles = {a["rev"]:a for a in catalog["articles"]}
    missing = [rev for rev in articles if not (cache/f"{rev}.json").is_file()]
    session = requests.Session()
    session.headers.update({"User-Agent": AGENT})
    for start in range(0,len(missing),8):
        revisions = missing[start:start+8]
        params = dict(action="query",format="json",formatversion=2,prop="revisions",
                      revids="|".join(map(str,revisions)),rvslots="main",rvprop="ids|content",maxlag=5)
        for attempt in range(6):
            try:
                response = session.get("https://en.wikipedia.org/w/api.php",params=params,timeout=75)
                response.raise_for_status()
                payload = response.json()
                if "error" in payload:
                    raise ValueError(payload["error"].get("code"))
                for page in payload["query"]["pages"]:
                    for r in page.get("revisions",[]):
                        a = articles[r["revid"]]
                        if page["pageid"] != a["id"]:
                            raise ValueError(f"Page identity mismatch for {a['title']}")
                        notes = excerpts(r["slots"]["main"].get("content",""),a["title"])
                        write_json(cache/f"{r['revid']}.json",notes)
                break
            except (requests.RequestException, ValueError, KeyError):
                if attempt==5:
                    raise
                time.sleep(min(45,2**attempt))
        time.sleep(.5)
    notes = {str(rev):json.loads((cache/f"{rev}.json").read_bytes()) for rev in articles if (cache/f"{rev}.json").is_file()}
    write_json(PUBLIC/"section-notes.json",notes)
    print(f"{time.strftime('%H:%M:%S')} Cached {sum(bool(v) for noteset in notes.values() for _,v in noteset)} section excerpts across {len(notes)} pinned revisions")


if __name__=="__main__":
    main()
