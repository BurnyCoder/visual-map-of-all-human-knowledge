"""Prepare and audit an immutable web release from the public Wikipedia source partitions."""

from __future__ import annotations

import argparse
import hashlib
import heapq
import importlib.metadata
import json
import logging
import os
import platform
import sqlite3
import time
from contextlib import ExitStack, closing
from pathlib import Path
from google.protobuf.message import DecodeError

from .corpus_fetch import DEFAULT_ROOT, now
from .corpus_text import REFERENCE_LEAD
from .pack_audit import audit
from .pack_cache import RESERVE, check_authorities, file_hash, verified_inputs
from .pack_catalog import alternate_domains, anchor_records, build_catalog, readonly
from .pack_families import publish_families
from .pack_geometry import TerritoryMap
from .pack_store import PackWriter, encoded, search_bucket, write_json
from .pack_tiles import write_tiles

LOG = logging.getLogger("atlas.pack")
SNAPSHOT = "2026-11-01"
DATA_HOME = DEFAULT_ROOT
SOURCE_COUNTS = {"revisionMatches":"revision_matched","renderedIntroductions":"rendered_leads",
                 "missingSourceIntroductions":"missing_leads","disambiguations":"disambiguations"}
NAVIGATION_RECEIPT = ("publisher_navigation_checked","navigation_exact_set_verified","navigation_expected_count",
                      "navigation_emitted_count","navigation_expected_pairs_sha256","navigation_emitted_pairs_sha256")
CANONICAL_SEARCH_SQL = "SELECT key,title,id,NULL,domain FROM pages ORDER BY key,title"
# The pages table is clustered on its numeric primary key. CROSS JOIN fixes it as the
# outer scan; its aliases follow in the same ID order in a covering index. One final
# external sort restores the public lexical order.
# https://sqlite.org/optoverview.html#manual_control_of_query_plans_using_cross_join
ALIAS_SEARCH_SQL = """SELECT a.key,a.title,p.id,p.title,p.domain
                     FROM pages AS p NOT INDEXED CROSS JOIN aliases AS a INDEXED BY alias_resolved
                     WHERE a.id=p.id AND a.id IS NOT NULL ORDER BY a.key,a.title"""


def publisher_ready(source):
    """Start the official build after all partitions certify their exact navigation ID/revision sets."""
    parts = source.get("parts",[])
    return (bool(source.get("complete")) and len(parts)==source.get("expected_parts")
            and source.get("publisher_navigation_checked") is True and source.get("navigation_exact_set_verified") is True
            and all(part.get("publisher_navigation_checked") is True and part.get("navigation_exact_set_verified") is True
                    for part in parts))


def source_inventory(corpus):
    source = json.loads((corpus / "corpus-manifest.json").read_bytes())
    if source.get("snapshot") != SNAPSHOT:
        raise ValueError(f"Corpus manifest does not identify the pinned snapshot {SNAPSHOT}")
    if not source.get("parts"):
        raise ValueError("The source manifest has no finished corpus partitions")
    parts = []
    seen = set()
    for info in source["parts"]:
        path = (corpus / info["file"]).resolve()
        if not path.is_relative_to(corpus.resolve()) or path in seen or not path.is_file():
            raise ValueError(f"Invalid or duplicate source partition {info['file']!r}")
        parts.append((path, info))
        seen.add(path)
    if source.get("complete") and len(parts) != source.get("expected_parts"):
        raise ValueError("Completed inventory does not include its declared number of partitions")
    if source.get("complete") and not publisher_ready(source):
        raise ValueError("Complete source inventory is awaiting its published navigation check")
    return source, sorted(parts, key=lambda item: item[0].name)


def release_identity(source, parts, territories, catalog, outlines, hashes, maximum):
    """Name versions using authoritative inputs independently of their actual local read locations."""
    inputs = []
    for path, info in parts:
        inputs.append([path.name, hashes[path.name], info.get("source_id_sha256"), info.get("sql_id_sha256"),
                       info.get("articles"), info.get("source_audit_pass"),
                       {key:info[key] for key in (*SOURCE_COUNTS.values(),*NAVIGATION_RECEIPT) if key in info}])
    names = ("pack.py","pack_audit.py","pack_cache.py","pack_catalog.py","pack_families.py","pack_geometry.py","pack_store.py","pack_tiles.py",
             "corpus_classify.py","corpus_text.py")
    files = [Path(__file__).parent / name for name in names]
    fingerprint = {"format": 1, "snapshot": SNAPSHOT, "sourceComplete": bool(source.get("complete")),
                   "publisherNavigationChecked": source.get("publisher_navigation_checked"),
                   "navigationExactSetVerified": source.get("navigation_exact_set_verified"),
                   "sources": inputs, "territories": file_hash(territories), "maxZoom": maximum,
                   "editorial": file_hash(catalog) if catalog and catalog.exists() else None,
                   "outlines": file_hash(outlines) if outlines.exists() else None,
                   "runtime": {"python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
                               **{p:importlib.metadata.version(p) for p in ("pmtiles","mapbox-vector-tile","shapely","protobuf")}},
                   "code": [[p.name,file_hash(p)] for p in files]}
    return hashlib.sha256(encoded(fingerprint)).hexdigest()[:20], fingerprint


def write_indexes(db, parts, base, outlines, log):
    cards = PackWriter(base, "cards", 256)
    fallback_leads = 0
    reference_only = 0
    with ExitStack() as stack:
        sources = [stack.enter_context(closing(readonly(path))) for path, _ in parts]
        cursors = [s.execute("SELECT id,rev,title,lead,sections,links,topics FROM articles ORDER BY id")
                   for s in sources]
        ordered = heapq.merge(*cursors, key=lambda row: row["id"])
        positions = db.execute("SELECT id,domain,lon,lat,why,navigation FROM pages ORDER BY id")
        for row, location in zip(ordered, positions, strict=True):
            page_id, domain, lon, lat, why, navigation = location
            if row["id"] != page_id:
                raise ValueError("Source revision and catalog page identity differ")
            lead = row["lead"] or ""
            if not lead.strip():
                fallback_leads += 1
                lead = f'The English Wikipedia snapshot lists “{row["title"]}”. This revision has no extracted introduction.'
            kind = "excerpt"
            if lead == REFERENCE_LEAD:
                kind = "reference"
                reference_only += 1
            elif lead.startswith(("This Wikipedia entry includes sections on ", "The cited Wikipedia revision identifies this entry.",
                                  "Wikipedia uses this page to distinguish subjects with similar names.", "The English Wikipedia snapshot lists “")):
                kind = "description"
            topics = [] if navigation else json.loads(row["topics"] or "[]")
            card = {"id": page_id, "rev": row["rev"], "title": row["title"], "lead": lead,
                    "sections": json.loads(row["sections"] or "[]"), "links": json.loads(row["links"] or "[]"),
                    "introKind": kind, "topics": topics, "domain": domain, "why": why,
                    "alternateDomains": alternate_domains(row["title"],domain,topics,outlines),
                    "lon": lon, "lat": lat, "source": f"https://en.wikipedia.org/w/index.php?oldid={row['rev']}"}
            if navigation:
                card.update(disambiguation=True,navigationPlacement=navigation)
            cards.add(str(page_id//1048576), page_id, card)
    buckets = {"cards": cards.finish()}
    log("Encoded revision-cited cards; indexing canonical titles and redirect aliases")
    search = PackWriter(base, "search", 1024)
    db.execute("PRAGMA temp_store=FILE")
    db.execute("PRAGMA temp.cache_size=-131072")
    canonical = db.execute(CANONICAL_SEARCH_SQL)
    aliases = db.execute(ALIAS_SEARCH_SQL)
    for raw in heapq.merge(canonical, aliases, key=lambda row: (row[0], row[1])):
        row = list(raw)
        search.add(search_bucket(row[0]), row[0], row)
    buckets["search"] = search.finish()
    browse = PackWriter(base, "browse", 128)
    for domain, key, title, page_id in db.execute("SELECT domain,key,title,id FROM pages ORDER BY domain,key,title"):
        browse.add(domain, key, [title,page_id])
    buckets["browse"] = browse.finish()
    return buckets, fallback_leads, reference_only


def build_release(corpus, territories, output, work, *, max_zoom=10, catalog=None, read_cache=None,
                  cache_reserve=RESERVE, log=LOG.info):
    """Build on an isolated version path, atomically promoting only after end-to-end verification."""
    corpus, territories, output, work = map(Path, (corpus, territories, output, work))
    catalog = Path(catalog) if catalog else None
    if not 0 <= max_zoom <= 16:
        raise ValueError("Maximum zoom must be between 0 and 16")
    work.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    source, originals = source_inventory(corpus)
    outlines_file = corpus / "outline-anchors.json"
    if source.get("complete") and source.get("expected_parts") and not outlines_file.exists():
        raise ValueError("The full corpus must include its revision-cited outline memberships")
    outlines = json.loads(outlines_file.read_bytes())["anchors"] if outlines_file.exists() else {}
    # SQLite's process lock is automatically released after a crash or OS restart.
    with closing(sqlite3.connect(work / "pack-lock.sqlite", timeout=0)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        progress = {"snapshot":SNAPSHOT,"sourceComplete":bool(source.get("complete")),"version":None,"events":[]}

        def begin(stage):
            # A timestamp records the start of real work. Only the final event follows manifest promotion.
            progress["events"].append({"stage":stage,"at":now()})
            try:
                write_json(work/"build-progress.json",progress)
            except OSError as error:
                LOG.warning("Could not save the optional dashboard checkpoint: %s",error)

        begin("inputs")
        parts, hashes, authorities = verified_inputs(originals,work/"input-checksums.json",
            read_cache if publisher_ready(source) else None,cache_reserve,log=log)
        version, inputs = release_identity(source, originals, territories, catalog, outlines_file, hashes, max_zoom)
        progress["version"] = version
        relative = f"versions/{version}/"
        base, scratch = output / relative, work / version
        base.mkdir(parents=True, exist_ok=True)
        scratch.mkdir(parents=True, exist_ok=True)
        catalog_db, state_path = scratch / "catalog.sqlite", scratch / "stages.json"
        state = json.loads(state_path.read_bytes()) if state_path.exists() else {}
        if "counts" not in state or not catalog_db.exists():
            begin("catalog")
            counts, audits = build_catalog(catalog_db, parts, TerritoryMap(territories), anchor_records(catalog), outlines,
                                           max_zoom, log)
            state.update(counts=counts, partitions=audits)
            write_json(state_path, state)
        with closing(readonly(catalog_db,cache_mib=256)) as db:
            prior_cached = "buckets" in state or (base / "articles.pmtiles").is_file()
            if "buckets" not in state or not (base / "index").exists():
                begin("indexes")
                state["buckets"], state["fallbackIntroductions"], state["referenceOnly"] = write_indexes(db, parts, base, outlines, log)
                write_json(state_path, state)
            if not (base / "articles.pmtiles").is_file():
                begin("tiles")
                log("Computing article tile memberships")
                write_tiles(db, base / "articles.pmtiles", scratch, max_zoom, log)
            try:
                begin("audit")
                coverage = audit(db, base, state["buckets"], max_zoom, log)
                if not coverage["artifactPass"] and prior_cached:
                    raise ValueError("Cached ID or coordinate fingerprints disagree")
            except (OSError, ValueError, EOFError, DecodeError, IndexError, KeyError) as error:
                if not prior_cached:
                    raise
                # A prior export can lose or truncate a file. Regenerate its fixed version
                # atomically instead of repeatedly failing on a stale checkpoint.
                log(f"Repairing cached data after integrity error: {error}")
                begin("repair")
                state["buckets"], state["fallbackIntroductions"], state["referenceOnly"] = write_indexes(db, parts, base, outlines, log)
                write_tiles(db, base/"articles.pmtiles", scratch, max_zoom, log)
                write_json(state_path,state)
                begin("audit")
                coverage = audit(db,base,state["buckets"],max_zoom,log)
        write_json(scratch / "coverage.json", coverage)
        if not coverage["artifactPass"]:
            raise ValueError(f"Published-artifact ID audit failed. See {scratch / 'coverage.json'}")
        # Preserve the primary coverage gate and build the separately verified reader index afterwards.
        begin("families")
        with closing(readonly(catalog_db)) as db:
            linked_families, family_buckets, family_audit = publish_families(
                catalog,db,parts,base,scratch,state.get("familyBuckets"),log)
        coverage["familyLinks"] = family_audit
        state["familyBuckets"] = family_buckets
        write_json(state_path,state)
        write_json(scratch / "coverage.json",coverage)
        source_pass = all(part["sourceVerified"] for part in state["partitions"])
        counts = {**state["counts"],"fallbackIntroductions":state["fallbackIntroductions"],"referenceOnlyIntroductions":state["referenceOnly"],
                  "uncertainPlacements":state["buckets"]["browse"].get("uncertain",0)}
        for published, original in SOURCE_COUNTS.items():
            if all(original in part for _,part in parts):
                counts[published] = sum(part[original] for _,part in parts)
        if "renderedIntroductions" in counts and "missingSourceIntroductions" in counts:
            counts["xmlIntroductions"] = counts["articles"] - counts["renderedIntroductions"] - counts["missingSourceIntroductions"]
        manifest = {"format": 1, "snapshot": SNAPSHOT, "version": version, "dataRoot": relative,
                    "sourceComplete": bool(source.get("complete")), "sourceAuditPass": source_pass,
                    "publisherNavigationChecked": source.get("publisher_navigation_checked"),
                    "navigationExactSetVerified": source.get("navigation_exact_set_verified"),
                    "complete": bool(source.get("complete")) and source_pass and coverage["artifactPass"],
                    "counts": counts,
                    "buckets": {**state["buckets"],"families":family_buckets}, "linkedFamilies":linked_families,
                    "minZoom": min(3,max_zoom), "maxZoom": max_zoom,
                    "tiles": "articles.pmtiles", "layer": "articles", "coverage": coverage,
                    "parts": state["partitions"]}
        final_source, final_parts = source_inventory(corpus)
        if source.get("complete")!=final_source.get("complete") or publisher_ready(source)!=publisher_ready(final_source):
            raise ValueError("Publisher completion status changed during the build")
        check_authorities(final_parts,authorities)
        write_json(base / "provenance.json", inputs)
        write_json(base / "manifest.json", {**manifest, "dataRoot": "./"})
        write_json(output / "manifest.json", manifest)
        begin("ready")
        log(f"Published version {version}: {coverage['expected']:,} article IDs, full snapshot={manifest['complete']}")
        return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DATA_HOME/"derived"/"corpus")
    parser.add_argument("--territories", type=Path, default=Path("public/data/territories.json"))
    parser.add_argument("--catalog", type=Path, default=Path("public/data/catalog.json"))
    parser.add_argument("--out", type=Path, default=DATA_HOME/"release")
    parser.add_argument("--work", type=Path, default=DATA_HOME/"pack-work")
    parser.add_argument("--read-cache",type=Path,help="Optional local SSD directory for verified sealed source mirrors")
    parser.add_argument("--max-zoom", type=int, default=10)
    parser.add_argument("--wait-complete",action="store_true",
                        help="Wait for all authoritative input partitions before beginning the full release")
    args = parser.parse_args()
    # SQLite's external sorts and the PMTiles writer can exceed the system drive's spare space.
    temporary = (args.work/"sqlite-tmp").resolve()
    temporary.mkdir(parents=True,exist_ok=True)
    os.environ.update(TMP=str(temporary),TEMP=str(temporary),TMPDIR=str(temporary),SQLITE_TMPDIR=str(temporary))
    logs = Path("logs")
    logs.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(logs/"packing.log", encoding="utf8")])
    if args.wait_complete:
        manifest_path = args.corpus/"corpus-manifest.json"
        previous = None
        while True:
            state = json.loads(manifest_path.read_bytes()) if manifest_path.is_file() else {}
            if publisher_ready(state):
                break
            available = len(state.get("parts", []))
            if available != previous:
                LOG.info("Waiting for the source inventory; %s complete output partitions available.", available)
                previous = available
            time.sleep(30)
    build_release(args.corpus, args.territories, args.out, args.work, catalog=args.catalog,
                  max_zoom=args.max_zoom,read_cache=args.read_cache)


if __name__ == "__main__":
    main()
