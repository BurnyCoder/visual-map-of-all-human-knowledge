"""Publish a clearly partial, small version for the editorial paths while the bulk build runs."""

import argparse
import hashlib
import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path

from .pack import DATA_HOME, SNAPSHOT, build_release, file_hash
from .pack_store import write_json


def prepare_preview(catalog, directory):
    """Reuse the pinned editorial revisions as an explicit independent preview corpus."""
    raw = json.loads(catalog.read_bytes())
    source = directory / file_hash(catalog)[:16]
    source.mkdir(parents=True, exist_ok=True)
    if (source / "corpus-manifest.json").exists():
        return source
    target = source / "editorial.sqlite"
    staging = source / "editorial.building"
    if staging.exists():
        staging.unlink()
    articles = sorted(raw["articles"], key=lambda row: row["id"])
    by_id = {r["id"]: r["title"] for r in articles}
    canonical = set(by_id.values())
    aliases = [(name, by_id[page_id]) for name, page_id in raw.get("aliases", {}).items()
               if page_id in by_id and name not in canonical]
    with closing(sqlite3.connect(staging)) as db, db:
        db.executescript("""CREATE TABLE articles(id INTEGER PRIMARY KEY,rev INTEGER,title TEXT,lead TEXT,
                  sections TEXT,links TEXT,topics TEXT,domain TEXT,why TEXT);
                  CREATE TABLE redirects(title TEXT PRIMARY KEY,target TEXT);""")
        db.executemany("INSERT INTO articles VALUES(?,?,?,?,?,?,?,?,?)",
            ((r["id"],r["rev"],r["title"],r["lead"],json.dumps(r["sections"]),json.dumps(r["links"]),
              "[]",r["domain"],r["why"]) for r in articles))
        db.executemany("INSERT INTO redirects VALUES(?,?)", aliases)
    staging.replace(target)
    digest = hashlib.sha256("".join(f"{r['id']}\n" for r in articles).encode()).hexdigest()
    write_json(source/"corpus-manifest.json", {"complete": False, "snapshot": SNAPSHOT,
                "kind": "selected-editorial-revisions", "parts": [{"file":target.name, "articles":len(articles),
                "sql_id_sha256":digest, "source_audit_pass":False}]})
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog",type=Path,default=Path("public/data/catalog.json"))
    parser.add_argument("--territories",type=Path,default=Path("public/data/territories.json"))
    parser.add_argument("--work",type=Path,default=DATA_HOME/"preview-work")
    parser.add_argument("--out",type=Path,default=DATA_HOME/"preview-release")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    source = prepare_preview(args.catalog, args.work/"source")
    build_release(source,args.territories,args.out,args.work/"packing",catalog=args.catalog,max_zoom=7)


if __name__ == "__main__":
    main()
