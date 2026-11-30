"""Extract the preregistered held-out reference labels from fixed Wikipedia revisions."""

import argparse
import gzip
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .pack import DATA_HOME
from .pack_store import encoded

CROSSWALK = Path("docs/vital-crosswalk.json")
API = "https://en.wikipedia.org/w/api.php"
AGENT = "AtlasOfHumanKnowledge/1.0 (https://github.com/BurnyCoder/visual-map-of-all-human-knowledge)"


def source_revision(revision, cache):
    """Use a fixed revision ID; GET parameters follow https://www.mediawiki.org/wiki/API:Revisions ."""
    name = cache / f"{revision}.json"
    if not name.exists():
        args = {"action":"query","format":"json","formatversion":2,"prop":"revisions",
                "rvprop":"ids|timestamp|content","rvslots":"main","revids":revision,"maxlag":5}
        req = urllib.request.Request(API+"?"+urllib.parse.urlencode(args),headers={"User-Agent":AGENT})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req,timeout=35) as response:
                    data = json.load(response)
                page = data["query"]["pages"][0]
                stored = page["revisions"][0]
                if stored["revid"] != revision:
                    raise ValueError("Returned a different revision from the pinned reference")
                temporary = name.with_suffix(".tmp")
                temporary.write_bytes(encoded({"title":page["title"],"revision":revision,
                    "timestamp":stored["timestamp"],"text":stored["slots"]["main"]["content"]}))
                temporary.replace(name)
                break
            except (OSError, KeyError) as error:
                if attempt == 3:
                    raise RuntimeError(f"Could not retrieve held-out revision {revision}") from error
                time.sleep(2**attempt)
    return json.loads(name.read_bytes())


def parse_entries(text, field, rule):
    """Vital lists use numbered article links; record unmatched numbered entries for audit."""
    section, records, misses = "", [], []
    for line in re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines():
        heading = re.match(r"^==([^=].*?)==\s*$", line)
        if heading:
            section = re.sub(r"<[^>]+>|\{\{[^}]+\}\}", "", heading.group(1)).strip()
        if not re.match(r"^#+\s+", line):
            continue
        for target in re.findall(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]", line):
            target = target.split("#",1)[0].removeprefix(":").replace("_"," ").strip()
            if not target or re.match(r"^(?:Wikipedia|File|Template|Category|Help|Special|User|Talk|WP):", target, re.I):
                continue
            accepted = rule.get("sections",{}).get(section,rule["default"])
            records.append({"title":target,"field":field,"section":section,"accepted":accepted,
                            "revision":rule["revision"]})
            break
        else:
            misses.append({"field":field,"section":section,"line":line})
    return records, misses


def prepare(crosswalk, out, cache):
    """Freeze extracted labels and their source links without examining any predictions."""
    table = json.loads(crosswalk.read_bytes())
    cache.mkdir(parents=True,exist_ok=True)
    rows, misses, source_pages = [], [], []
    for field, rule in table["lists"].items():
        page = source_revision(rule["revision"],cache)
        if page["timestamp"] > table["snapshot"]:
            raise ValueError(f"Reference revision for {field} is later than the corpus cutoff")
        found, skipped = parse_entries(page["text"],field,rule)
        if not found:
            raise ValueError(f"No numbered articles parsed in {field}")
        rows.extend(found)
        misses.extend(skipped)
        source_pages.append({"field":field,"title":page["title"],"revision":rule["revision"],
                             "timestamp":page["timestamp"],"records":len(found),"unparsed":len(skipped)})
    payload = {"snapshot":table["snapshot"], "crosswalk_sha256":hashlib.sha256(crosswalk.read_bytes()).hexdigest(),
               "sources":source_pages, "records":rows, "unparsed":misses}
    out.parent.mkdir(parents=True,exist_ok=True)
    temporary = out.with_suffix(".tmp")
    temporary.write_bytes(gzip.compress(encoded(payload),compresslevel=6,mtime=0))
    temporary.replace(out)
    return payload


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crosswalk",type=Path,default=CROSSWALK)
    parser.add_argument("--out",type=Path,default=DATA_HOME/"evaluation"/"reference.json.gz")
    parser.add_argument("--cache",type=Path,default=DATA_HOME/"evaluation"/"sources")
    args=parser.parse_args()
    ref=prepare(args.crosswalk,args.out,args.cache)
    print(f"Extracted {len(ref['records'])} entries from {len(ref['sources'])} fixed revisions; "
          f"{len(ref['unparsed'])} unmatched numbered rows. Written to {args.out}")


if __name__ == "__main__":
    main()
