"""Build a scratch SQLite index that joins all source partitions, aliases, and map points."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path

import shapely

from .corpus_classify import topic_region
from .corpus_text import canonical_title
from .pack_geometry import earliest_zoom, world_pixel
from .pack_store import normalized_key

MODEL_SOURCE = "https://meta.wikimedia.org/w/index.php?oldid=30923401"
NAVIGATION_PREFIX = "Disambiguation page."


def is_disambiguation(why):
    """The certified corpus producer writes this fixed prefix for revision-checked navigation pages."""
    return (why or "").startswith(NAVIGATION_PREFIX)


def applicable_topics(why, raw):
    """The pinned Wikimedia model card excludes concept-navigation pages from its intended scope."""
    return [] if is_disambiguation(why) else json.loads(raw or "[]")


def readonly(path: Path, *, cache_mib=None):
    """Open a committed immutable source without creating journals or altering its timestamps."""
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    if cache_mib is not None:
        db.execute(f"PRAGMA cache_size=-{int(cache_mib)*1024}")
    return db


def target_title(title):
    """Preserve the export's title spelling before trying the first-letter fallback."""
    return unicodedata.normalize("NFC", title.split("#",1)[0].replace("_"," ").strip().removeprefix(":").strip())


def alias_row(row):
    raw = target_title(row["target"])
    first_letter = canonical_title(raw)
    return row["title"], normalized_key(row["title"]), raw, first_letter if first_letter != raw else None


def anchor_records(path):
    if not path or not path.exists():
        return {}
    raw = json.loads(path.read_bytes())
    return {int(item["id"]): item for item in raw["articles"] if item.get("id") and item.get("rev")}


def region_labels(tokens):
    """Retain the strongest supported topic per atlas field, breaking ties by source label."""
    strongest = {}
    for token in tokens:
        label, _, raw_score = token.rpartition("|")
        if not raw_score.isdecimal() or int(raw_score) < 500:
            continue
        domain = topic_region(label)
        if domain:
            candidate = (-int(raw_score),label)
            if domain not in strongest or candidate < strongest[domain]:
                strongest[domain] = candidate
    return strongest


def alternate_domains(title, home, topics, outlines):
    """Keep alternate memberships and distinguish an editor's listing from a model inference."""
    options = {}
    for domain, (neg_score,label) in region_labels(topics).items():
        if domain != home:
            options[domain] = {"domain":domain,"basis":"topic","label":label,
                               "score":-neg_score/1000,"source":MODEL_SOURCE}
    if outlines:
        for domain, (page,revision) in outlines.get(canonical_title(title),{}).items():
            if domain != home:
                options[domain] = {"domain":domain,"basis":"outline","label":page,
                                   "source":f"https://en.wikipedia.org/w/index.php?oldid={revision}"}
    return sorted(options.values(),key=lambda choice:(choice["basis"]!="outline",choice["domain"]))


def article_position(row, atlas, anchors, outlines):
    """Respect matching editorial revisions and retain a truthful fallback for unmatched labels."""
    domain = row["domain"] if row["domain"] in atlas.regions else "uncertain"
    navigation = is_disambiguation(row["why"])
    anchor = anchors.get(row["id"])
    if anchor and int(anchor["rev"]) == row["rev"] and all(k in anchor for k in ("lon", "lat", "domain")):
        domain = anchor["domain"]
        lon, lat = float(anchor["lon"]), float(anchor["lat"])
        if domain not in atlas.regions or not shapely.intersects_xy(atlas.regions[domain].geometry, lon, lat):
            raise ValueError(f"Catalog point {row['id']} is outside its declared {domain!r} territory")
        why = anchor.get("why") or "Placed on the curated subject route."
        if navigation and not is_disambiguation(why):
            why = f"{NAVIGATION_PREFIX} {why}"
        return domain, lon, lat, why, True, "landmark" if navigation else ""
    if navigation:
        direct = outlines.get(canonical_title(row["title"]),{})
        if direct:
            domain = min(direct)
            page,revision = direct[domain]
            why = f"{NAVIGATION_PREFIX} Listed in {page} (Wikipedia revision {revision})."
            placement = "outline"
        else:
            domain = "reference"
            why = f"{NAVIGATION_PREFIX} General reference collects navigation pages that distinguish the senses of a shared title."
            placement = "general-reference"
        # Both the territory decision and its local coordinates are independent of upstream topic scores.
        lon, lat = atlas.locate(row["id"],domain)
        return domain,lon,lat,why,False,placement
    # Cirrus weighted_tags has no ranking contract. Pick the strongest supported
    # subject within the assigned field; alphabetical order breaks confidence ties.
    family = region_labels(json.loads(row["topics"] or "[]")).get(domain,(0,""))[1]
    lon, lat = atlas.locate(row["id"], domain, family)
    why = row["why"] or "The source inventory gives no confident subject assignment."
    return domain, lon, lat, why, False, ""


def resolve_redirect_chains(db, log=None):
    """Follow just the residual aliases after the ordered direct-target pass."""
    # A single sequential scan identifies the residual set. Its first lookup visits
    # original title-index keys in order. Later hops stay in this compact temporary table.
    db.executescript("""
        CREATE TEMP TABLE residual_aliases(source_rowid INTEGER,title TEXT,target TEXT,id INTEGER);
        INSERT INTO residual_aliases(source_rowid,title,target)
            SELECT rowid,title,target FROM main.aliases NOT INDEXED WHERE id IS NULL ORDER BY target;
        UPDATE residual_aliases SET id=(
            SELECT a.id FROM main.aliases a WHERE a.title=residual_aliases.target);
        CREATE UNIQUE INDEX temp.residual_title ON residual_aliases(title);
    """)
    if log:
        remaining = db.execute("SELECT count(*) FROM residual_aliases").fetchone()[0]
        log(f"Checking redirect chains among {remaining:,} remaining titles")
    while True:
        step = db.execute("""UPDATE residual_aliases AS a SET id=b.id FROM residual_aliases AS b
                             WHERE a.id IS NULL AND b.id IS NOT NULL AND a.target=b.title""")
        if not step.rowcount:
            break
    db.executescript("""
        UPDATE main.aliases SET id=r.id FROM residual_aliases r
            WHERE r.id IS NOT NULL AND aliases.rowid=r.source_rowid;
        DROP TABLE temp.residual_aliases;
    """)


def build_catalog(path, parts, atlas, anchors, outlines, max_zoom, log):
    """Validate each XML-qualified ID inventory before resolving cross-partition redirect chains."""
    stage = path.with_suffix(".building.sqlite")
    if stage.exists():
        stage.unlink()
    counts = {"articles": 0, "redirects": 0, "anchors": 0,
              "modelExcludedDisambiguations":0,"disambiguationsWithStoredTopics":0}
    audits = []
    # SQLite pragmas apply only to replaceable scratch data. Source databases are read-only.
    with closing(sqlite3.connect(stage)) as db:
        db.executescript("""
            PRAGMA journal_mode=OFF;
            PRAGMA synchronous=OFF;
            PRAGMA temp_store=FILE;
            PRAGMA cache_size=-524288;
            PRAGMA temp.cache_size=-131072;
            CREATE TABLE pages(
                id INTEGER PRIMARY KEY, rev INTEGER NOT NULL, title TEXT NOT NULL, key TEXT NOT NULL,
                domain TEXT NOT NULL, lon REAL NOT NULL, lat REAL NOT NULL,
                wx INTEGER NOT NULL, wy INTEGER NOT NULL, minzoom INTEGER NOT NULL,
                seeded INTEGER NOT NULL, why TEXT NOT NULL, navigation TEXT NOT NULL
            );
            CREATE TABLE aliases(title TEXT NOT NULL, key TEXT NOT NULL, target TEXT NOT NULL,
                                 first_letter TEXT, id INTEGER);
        """)
        for srcpath, info in parts:
            digest = hashlib.sha256()
            navigation_ids = hashlib.sha256()
            count = 0
            navigation_count = 0
            with closing(readonly(srcpath)) as source:
                cur = source.execute("SELECT id,rev,title,domain,why,topics FROM articles ORDER BY id")
                while rows := cur.fetchmany(4096):
                    insert = []
                    for row in rows:
                        page_id = row["id"]
                        if not isinstance(page_id, int) or page_id < 1 or not isinstance(row["rev"], int) or row["rev"] < 1:
                            raise ValueError(f"Missing page ID or revision in {srcpath.name}")
                        domain, lon, lat, why, seeded, navigation = article_position(row, atlas, anchors, outlines)
                        wx, wy = world_pixel(lon, lat)
                        minzoom = min(3, max_zoom) if seeded else earliest_zoom(page_id, max_zoom, min(3, max_zoom))
                        insert.append((page_id, row["rev"],row["title"], normalized_key(row["title"]), domain,
                                       lon, lat, wx, wy, minzoom, int(seeded), why, navigation))
                        digest.update(f"{page_id}\n".encode("ascii"))
                        counts["anchors"] += seeded
                        if navigation:
                            navigation_count += 1
                            navigation_ids.update(f"{page_id}\t{row['rev']}\n".encode("ascii"))
                            counts["disambiguationsWithStoredTopics"] += bool(json.loads(row["topics"] or "[]"))
                    db.executemany("INSERT INTO pages VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", insert)
                    count += len(rows)
                cur = source.execute("SELECT title,target FROM redirects")
                while rows := cur.fetchmany(4096):
                    db.executemany("INSERT INTO aliases(title,key,target,first_letter) VALUES(?,?,?,?)",
                                   (alias_row(r) for r in rows))
                    counts["redirects"] += len(rows)
            observed = digest.hexdigest()
            source_hash = info.get("source_id_sha256")
            sql_hash = info.get("sql_id_sha256")
            if info.get("articles") is not None and int(info["articles"]) != count:
                raise ValueError(f"Canonical row count differs from source manifest for {srcpath.name}")
            if "disambiguations" in info and navigation_count != info["disambiguations"]:
                raise ValueError(f"Disambiguation count differs from source receipt for {srcpath.name}")
            expected_pairs = info.get("navigation_expected_pairs_sha256")
            emitted_pairs = info.get("navigation_emitted_pairs_sha256")
            pair_hash = navigation_ids.hexdigest()
            verified = info.get("navigation_exact_set_verified") is True
            if verified and (expected_pairs != pair_hash or emitted_pairs != pair_hash or
                    info.get("navigation_expected_count") != navigation_count or
                    info.get("navigation_emitted_count") != navigation_count):
                raise ValueError(f"Certified navigation pair digest or count differs from {srcpath.name} source rows")
            if (source_hash and observed != source_hash) or (sql_hash and observed != sql_hash):
                raise ValueError(f"Article ID digest disagrees with {srcpath.name} source manifest")
            audits.append({"part": srcpath.name, "count": count, "sql_sha256": observed,
                            "source_sha256": source_hash,
                            "navigationCount":navigation_count,"navigationReadPairsSha256":pair_hash,
                            "navigationExpectedPairsSha256":expected_pairs,"navigationEmittedPairsSha256":emitted_pairs,
                            "navigationExactSetVerified":verified,
                            "sourceVerified": bool(info.get("source_audit_pass") and source_hash == observed == sql_hash)})
            counts["articles"] += count
            counts["modelExcludedDisambiguations"] += navigation_count
            db.commit()
            log(f"Indexed {count:,} canonical pages from {srcpath.name}")
        if not counts["articles"]:
            raise ValueError("No canonical articles are available to publish")
        # Each source partition has its own alphabetic redirect B-tree. Append the
        # partition scans and bulk-build a globally unique title index before resolving
        # any links. Its BINARY comparison preserves case-distinct MediaWiki titles.
        # https://www.sqlite.org/lang_createindex.html
        db.executescript("""
            CREATE UNIQUE INDEX canonical_title ON pages(title);
            CREATE INDEX canonical_key ON pages(key,title,domain);
            CREATE INDEX territory_browse ON pages(domain,key,title);
            CREATE UNIQUE INDEX alias_title ON aliases(title);
            CREATE INDEX alias_target ON aliases(target);
            UPDATE aliases SET target=first_letter WHERE first_letter IS NOT NULL
                AND NOT EXISTS(SELECT 1 FROM pages p WHERE p.title=aliases.target)
                AND NOT EXISTS(SELECT 1 FROM aliases b WHERE b.title=aliases.target);
            UPDATE aliases SET id=pages.id FROM pages WHERE pages.title=aliases.target;
        """)
        resolve_redirect_chains(db,log)
        # Resolution is complete before indexing its result. Each canonical ID's aliases
        # can now be read consecutively without fetching display spellings from the table.
        db.execute("CREATE INDEX alias_resolved ON aliases(id,key,title) WHERE id IS NOT NULL")
        counts["aliasesResolved"] = db.execute("SELECT COUNT(*) FROM aliases WHERE id IS NOT NULL").fetchone()[0]
        counts["aliasesUnresolved"] = counts["redirects"] - counts["aliasesResolved"]
        db.commit()
    stage.replace(path)
    return counts, audits
