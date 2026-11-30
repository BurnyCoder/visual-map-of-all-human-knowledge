"""Build the revision-cited article inventory and compare output IDs to source IDs.

XML establishes names, revisions and redirects. Independent Cirrus shards add
rendered lead text and topic predictions only when both article and revision
match. Files are staged and replaced atomically, so completed work survives
interruptions. Run after starting corpus_fetch.py; this command watches its
verified shards and processes each one as soon as it becomes available.
"""

from __future__ import annotations

import argparse
from array import array
from bisect import bisect_right
import bz2
from concurrent.futures import ProcessPoolExecutor, as_completed, wait, FIRST_COMPLETED
from contextlib import ExitStack, closing
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import struct
import sys
import time
import xml.etree.ElementTree as ET

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from knowledge_atlas.corpus_classify import ROOT_OUTLINE, REGIONS, build_anchors, place
from knowledge_atlas.corpus_fetch import DEFAULT_ROOT, SNAPSHOT, atomic_json, now
from knowledge_atlas.corpus_navigation_sql import PREFIX as NAVIGATION_PREFIX, install_index
from knowledge_atlas.corpus_text import AMBIGUOUS, SENSITIVE, canonical_title, display_fields, wiki_fields


CUTOFF = SNAPSHOT + "T00:00:00Z"
TOPIC_PREFIX = "classification.prediction.articletopic/"
ARTICLE_DDL = """CREATE TABLE articles(id INTEGER PRIMARY KEY,rev INTEGER NOT NULL,title TEXT NOT NULL,lead TEXT NOT NULL,sections TEXT NOT NULL,links TEXT NOT NULL,topics TEXT NOT NULL,domain TEXT NOT NULL,why TEXT NOT NULL)"""
REDIRECT_DDL = "CREATE TABLE redirects(title TEXT PRIMARY KEY,target TEXT NOT NULL) WITHOUT ROWID"


def packed(value) -> str:
    """Compact JSON keeps localized card and cross-link records portable."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def part_number(name: str) -> int:
    """The first page ID in an XML shard is Wikimedia's stable partition boundary."""
    return int(re.search(r"-p(\d+)p", name)[1])


def stage_dir(root: Path) -> Path:
    return root / "stage"


def result_dir(root: Path) -> Path:
    return root / "derived" / "corpus"


def part_name(number: int) -> str:
    return f"part-{number:09d}.sqlite"


def new_db(path: Path) -> sqlite3.Connection:
    """The destination is private until rename, so an interrupted write is rebuilt."""
    if path.exists():
        path.unlink()
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA journal_mode=OFF")
    connection.execute("PRAGMA synchronous=OFF")
    connection.execute("PRAGMA temp_store=MEMORY")
    connection.execute("PRAGMA cache_size=-32768")
    return connection


def id_digest(ids) -> str:
    """Hash newline-separated decimal IDs; the caller supplies numeric ascending order."""
    h = hashlib.sha256()
    for page_id in ids:
        h.update(str(page_id).encode("ascii") + b"\n")
    return h.hexdigest()


def stage_xml(source: str, root_name: str) -> dict:
    """Stream one authoritative shard, counting every eligible ID before transformation."""
    path, root = Path(source), Path(root_name)
    folder = stage_dir(root) / "xml"
    folder.mkdir(parents=True, exist_ok=True)
    number = part_number(path.name)
    target = folder / part_name(number)
    stats = target.with_suffix(".json")
    if stats.is_file() and target.is_file():
        return json.loads(stats.read_text(encoding="utf-8"))
    partial = target.with_suffix(".building")
    ids = array("Q")
    aliases = 0
    outlines = 0
    future = 0
    missing = 0
    with closing(new_db(partial)) as conn:
        conn.execute("CREATE TABLE source(id INTEGER PRIMARY KEY,rev INTEGER,title TEXT,lead TEXT,sections TEXT,links TEXT,disamb INTEGER,sensitive INTEGER)")
        conn.execute(REDIRECT_DDL)
        conn.execute("CREATE TABLE outlines(title TEXT PRIMARY KEY,rev INTEGER,markup TEXT) WITHOUT ROWID")
        # iterparse releases each completed page. Only compressed source and extracted
        # records persist on disk. https://docs.python.org/3/library/xml.etree.elementtree.html
        with bz2.open(path, "rb") as stream:
            events = iter(ET.iterparse(stream, events=("start", "end")))
            _, doc = next(events)
            namespace = doc.tag.partition("}")[0] + "}" if "}" in doc.tag else ""
            page_tag = namespace+"page"
            for event, page in events:
                if event != "end" or page.tag != page_tag:
                    continue
                ns = page.findtext(namespace+"ns")
                title = page.findtext(namespace+"title", "")
                is_outline = (
                    (ns == "4" and (title == ROOT_OUTLINE or title.startswith(ROOT_OUTLINE+"/")))
                    or (ns == "0" and title.startswith("Outline of "))
                )
                if ns != "0" and not is_outline:
                    doc.clear()
                    continue
                revision = page.find(namespace+"revision")
                if revision is None:
                    raise ValueError(f"Missing revision for {title}")
                timestamp = revision.findtext(namespace+"timestamp", "")
                if timestamp and timestamp > CUTOFF:
                    # Future metadata in a fixed snapshot is an integrity error rather
                    # than a reason to misattribute text to an earlier version.
                    future += 1
                    doc.clear()
                    continue
                rev = int(revision.findtext(namespace+"id"))
                redirect = page.find(namespace+"redirect")
                if redirect is not None:
                    if ns == "0":
                        conn.execute("INSERT INTO redirects VALUES (?,?)", (title, redirect.get("title", "")))
                        aliases += 1
                else:
                    text = revision.findtext(namespace+"text")
                    if text is None:
                        # Export 0.11 can put the main slot inside a content element.
                        text = revision.findtext(".//"+namespace+"text", "")
                    if is_outline:
                        conn.execute("INSERT INTO outlines VALUES (?,?,?)", (title, rev, text))
                        outlines += 1
                    if ns == "0":
                        page_id = int(page.findtext(namespace+"id"))
                        ids.append(page_id)
                        lead, sections, links = wiki_fields(text)
                        disamb = "(disambiguation)" in title.casefold() or bool(AMBIGUOUS.search(text))
                        sensitive = bool(SENSITIVE.search(title) or SENSITIVE.search(lead))
                        conn.execute("INSERT INTO source VALUES (?,?,?,?,?,?,?,?)", (page_id,rev,title,lead,packed(sections),packed(links),int(disamb),int(sensitive)))
                        if not lead:
                            missing += 1
                doc.clear()
        conn.commit()
    os.replace(partial, target)
    result = dict(input=path.name, number=number, namespace_zero=len(ids)+aliases, articles=len(ids), redirects=aliases, source_id_sha256=id_digest(sorted(ids)), future_revisions=future, missing_raw_leads=missing, outlines=outlines)
    atomic_json(stats, result)
    return result


def stage_cirrus(source: str, root_name: str, ranges: list[int]) -> dict:
    """Split one search shard by XML ID range, keeping only the enrichment columns."""
    path, root = Path(source), Path(root_name)
    target = stage_dir(root) / "cirrus" / path.name
    target.mkdir(parents=True, exist_ok=True)
    stamp = target / "meta.json"
    if stamp.exists():
        return json.loads(stamp.read_text(encoding="utf-8"))
    # A partial folder belongs to this shard's worker. Only its final stamp exposes it.
    for stale in target.glob("p*.gz"):
        stale.unlink()
    counts = dict(primary=0, empty_lead=0, topics=0, redirects=0)
    navigation = stage_dir(root) / "navigation"
    navigation.mkdir(parents=True,exist_ok=True)
    flags = navigation/(path.name+".ids")
    flags_tmp = navigation/(path.name+f".{os.getpid()}.building")
    with ExitStack() as stack:
        stream = stack.enter_context(bz2.open(path, "rb"))
        marked = stack.enter_context(flags_tmp.open("wb"))
        buckets = {}
        while action := stream.readline():
            if not action.strip():
                continue
            payload = stream.readline()
            if not payload:
                raise ValueError(f"Truncated Cirrus record in {path.name}")
            row = json.loads(payload)
            if row.get("namespace") != 0 or row.get("page_type") == "redirect" or row.get("redirect_target"):
                counts["redirects"] += 1
                continue
            pid, rev = int(row["page_id"]), int(row["version"])
            if "All disambiguation pages" in row.get("category",[]):
                marked.write(struct.pack(">QQ",pid,rev))
            i = bisect_right(ranges, pid) - 1
            if i < 0:
                continue
            low = ranges[i]
            if low not in buckets:
                buckets[low] = stack.enter_context(gzip.open(target / f"p{low}.gz", "wt", compresslevel=1, encoding="utf-8", newline="\n"))
            topics = [v[len(TOPIC_PREFIX):] for v in row.get("weighted_tags", []) if isinstance(v, str) and v.startswith(TOPIC_PREFIX)]
            lead = row.get("opening_text", "") or ""
            if isinstance(lead, list):
                lead = " ".join(lead)
            # XML prose links have article-level context; template/navbox links in
            # Cirrus.outgoing_link are intentionally omitted from semantic voting.
            sensitive = any(SENSITIVE.search(str(t)) for t in row.get("category", []))
            buckets[low].write(packed([pid, rev, lead[:1200], topics, int(sensitive)])+"\n")
            counts["primary"] += 1
            counts["empty_lead"] += not bool(lead)
            counts["topics"] += bool(topics)
    result = dict(input=path.name, **counts)
    os.replace(flags_tmp,flags)
    atomic_json(stamp, result)
    return result


def finish_part(number: int, root_name: str, anchors: dict, cirrus_names: list[str], *, memory_join: bool = False) -> dict:
    """Join exact revisions, apply navigational placement, and independently audit IDs."""
    root = Path(root_name)
    folder = result_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    base = stage_dir(root) / "xml" / part_name(number)
    source = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
    target = folder / part_name(number)
    stamp = target.with_suffix(".json")
    if stamp.is_file() and target.is_file():
        return json.loads(stamp.read_text(encoding="utf-8"))
    partial = target.with_suffix(".building")
    matched = missing = disambs = uncertain = rendered = 0
    with closing(new_db(partial)) as conn:
        conn.execute(ARTICLE_DDL)
        conn.execute(REDIRECT_DDL)
        conn.execute("ATTACH DATABASE ? AS raw", (str(base),))
        conn.execute("INSERT INTO redirects SELECT * FROM raw.redirects")
        # Concurrent importers spill to disk. A single workspace-assisted worker
        # can hold its bounded partition's revision lookup in SQLite memory.
        conn.execute("PRAGMA temp_store=MEMORY" if memory_join else "PRAGMA temp_store=FILE")
        conn.execute("CREATE TEMP TABLE extras(id INTEGER,rev INTEGER,lead TEXT,topics TEXT,sensitive INTEGER,PRIMARY KEY(id,rev)) WITHOUT ROWID")
        for name in cirrus_names:
            path = stage_dir(root) / "cirrus" / name / f"p{number}.gz"
            if not path.is_file():
                continue
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                def entries():
                    for line in handle:
                        pid, rev, lead, topics, sensitive = json.loads(line)
                        yield pid, rev, lead, packed(topics), sensitive
                conn.executemany("INSERT OR IGNORE INTO extras VALUES (?,?,?,?,?)", entries())
        cursor = conn.execute("""SELECT s.id,s.rev,s.title,s.lead,s.sections,s.links,s.disamb,s.sensitive,
                                  e.id,e.lead,e.topics,e.sensitive FROM raw.source s
                                  LEFT JOIN extras e ON (e.id=s.id AND e.rev=s.rev) ORDER BY s.id""")
        for pid, rev, title, fallback, sections, raw_links, disamb, raw_sensitive, eid, extracted, tag_json, entry_sensitive in cursor:
            topics = json.loads(tag_json) if tag_json else []
            links = json.loads(raw_links)
            sections = json.loads(sections)
            home, reason = place(title, topics, links, anchors)
            if disamb:
                reason = NAVIGATION_PREFIX + " " + reason
            raw_lead = extracted or fallback
            lead, sections, links = display_fields(title, raw_lead, sections, links, ["weapon"] if raw_sensitive or entry_sensitive else [])
            if not lead:
                if disamb:
                    lead = "Wikipedia uses this page to distinguish subjects with similar names."
                elif sections:
                    lead = "This Wikipedia entry includes sections on " + ", ".join(sections[:3]) + "."
                else:
                    lead = "The cited Wikipedia revision identifies this entry. Its snapshot contains no extractable introductory paragraph."
            conn.execute("INSERT INTO articles VALUES (?,?,?,?,?,?,?,?,?)", (pid,rev,title,lead,packed(sections),packed(links),packed(topics),home,reason))
            matched += eid is not None
            rendered += bool(extracted)
            missing += not bool(raw_lead)
            disambs += bool(disamb)
            uncertain += home == "uncertain"
        if memory_join:
            install_index(conn)
        conn.commit()
        count = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        aliases = conn.execute("SELECT COUNT(*) FROM redirects").fetchone()[0]
        audit = id_digest(row[0] for row in conn.execute("SELECT id FROM articles ORDER BY id"))
    accepted = count == source["articles"] and aliases == source["redirects"] and audit == source["source_id_sha256"] and not source["future_revisions"]
    if not accepted:
        raise ValueError(f"Inventory discrepancy in {target.name}: {count} rows, {aliases} redirects, digest {audit}")
    os.replace(partial, target)
    result = dict(file=target.name, **source, sql_id_sha256=audit, source_audit_pass=accepted, revision_matched=matched, rendered_leads=rendered, missing_leads=missing, disambiguations=disambs, uncertain=uncertain)
    result.update(publisher_navigation_checked=False, navigation_exact_set_verified=False)
    atomic_json(stamp, result)
    return result


def log(root: Path, name: str, **fields) -> None:
    """One coordinator writes append-only progress, including subprocess failures."""
    line = packed(dict(at=now(), event=name, **fields))
    with (root / "logs" / "corpus.jsonl").open("a", encoding="utf-8") as f:
        f.write(line+"\n")
    print(line, flush=True)


def join_receipt(root: Path, source: dict) -> dict | None:
    """Recognize a durable join only when its ID audit agrees with its XML input."""
    target = result_dir(root)/part_name(source["number"])
    receipt_path = target.with_suffix(".json")
    if not receipt_path.is_file() or not target.is_file() or target.with_suffix(".building").exists():
        return None
    receipt = json.loads(receipt_path.read_bytes())
    identity = ("input", "number", "articles", "redirects", "source_id_sha256")
    if (receipt.get("source_audit_pass") is not True or receipt.get("file") != target.name
            or not source.get("source_id_sha256") or receipt.get("sql_id_sha256") != source["source_id_sha256"]
            or any(receipt.get(field) != source.get(field) for field in identity)):
        return None
    return receipt


def status(root: Path) -> dict:
    """Report measured bytes and completed stages without waiting or changing the build."""
    entries = json.loads((root / "sources.json").read_text(encoding="utf-8"))["files"]
    total = verified = acquired = files_done = 0
    for entry in entries:
        path = root / "raw" / entry["kind"] / entry["name"]
        total += entry["size"]
        if path.is_file() and path.with_suffix(path.suffix+".sha256.json").is_file():
            files_done += 1
            verified += entry["size"]
            acquired += entry["size"]
        else:
            partials = [p.stat().st_size for p in (path, path.with_suffix(path.suffix+".partial"), path.with_suffix(path.suffix+".assistant.partial")) if p.is_file()]
            acquired += min(entry["size"], max(partials, default=0))
    xml = [json.loads(path.read_bytes()) for path in (stage_dir(root)/"xml").glob("part-*.json")]
    cirrus = list((stage_dir(root)/"cirrus").glob("*/meta.json"))
    manifest = result_dir(root)/"corpus-manifest.json"
    release = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
    source_names = {item["name"] for item in entries if item["kind"] == "xml"}
    joins = [receipt for source in xml if source.get("input") in source_names and (receipt := join_receipt(root, source))]
    navigation = sum(row.get("publisher_navigation_checked") is True and row.get("navigation_exact_set_verified") is True for row in joins)
    return dict(at=now(), snapshot=SNAPSHOT, input_bytes=total, acquired_bytes=acquired, verified_bytes=verified,
                files=len(entries), verified_files=files_done, staged_xml=len(xml), staged_cirrus=len(cirrus),
                xml_files=sum(item["kind"]=="xml" for item in entries), cirrus_files=sum(item["kind"]=="cirrus" for item in entries),
                source_canonical_ids=sum(part["articles"] for part in xml), source_redirects=sum(part["redirects"] for part in xml),
                published_partitions=len(release.get("parts", [])), published_articles=release.get("articles", 0), complete=release.get("complete", False),
                joined_parts=len(joins), joined_articles=sum(row["articles"] for row in joins), navigation_parts=navigation)


def source_provenance(root: Path) -> Path:
    """Combine the official XML hashes and the observed search-shard hashes for replay."""
    inventory=json.loads((root/"sources.json").read_text(encoding="utf-8"))
    records=[]
    for item in inventory["files"]:
        path=root/"raw"/item["kind"]/item["name"]
        proof=json.loads(path.with_suffix(path.suffix+".sha256.json").read_text(encoding="utf-8"))
        if proof["bytes"]!=item["size"] or (item["sha256"] and proof["sha256"]!=item["sha256"]):
            raise ValueError(f"Input checksum ledger differs from the source inventory: {item['name']}")
        records.append(dict(kind=item["kind"],file=item["name"],url=item["url"],bytes=proof["bytes"],
                            sha256=proof["sha256"],publisher_sha256=item["sha256"]))
    path=result_dir(root)/"source-manifest.json"
    atomic_json(path,dict(snapshot=SNAPSHOT,cutoff_utc=CUTOFF,
                          xml_manifest=inventory["xml_manifest"],search_completion_marker=inventory["cirrus_marker"],inputs=records))
    return path


def workspace_outputs(root: Path, scratch: Path, ranges: list[int]):
    """Acknowledge audited partitions immediately and finish missing ranges on the workspace drive."""
    from knowledge_atlas.corpus_local_join import assist_partition
    pending = {number: json.loads((stage_dir(root)/"xml"/part_name(number)).with_suffix(".json").read_bytes()) for number in ranges}
    while pending:
        for number in list(pending):
            receipt = join_receipt(root, pending[number])
            if receipt:
                del pending[number]
                yield receipt
        if pending:
            number = next(iter(pending))
            outcome = assist_partition(root, scratch, number, recover_incomplete=True)["outcome"]
            if outcome == "busy":
                time.sleep(1)
            elif not join_receipt(root, pending[number]):
                raise ValueError(f"Workspace output failed its source receipt check for partition {number}")


def orchestrate(root: Path, jobs: int, interval: float, join_scratch: Path | None = None) -> None:
    """Pipeline valid shards immediately, then publish the complete inventory manifest."""
    folder = result_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    (root / "logs").mkdir(parents=True, exist_ok=True)
    # The user's data volume also holds SQLite temporary stores for range joins.
    scratch = root / "stage" / "tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    os.environ.update(TMP=str(scratch), TEMP=str(scratch), SQLITE_TMPDIR=str(scratch))
    files = json.loads((root / "sources.json").read_text(encoding="utf-8"))["files"]
    ranges = sorted(part_number(f["name"]) for f in files if f["kind"] == "xml")
    cirrus = [f["name"] for f in files if f["kind"] == "cirrus"]
    done = set()
    pending = {}
    last_report = 0
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        while len(done) < len(files):
            for f in files:
                key, kind = f["name"], f["kind"]
                if key in done or key in pending.values() or len(pending) == jobs:
                    continue
                raw = root / "raw" / kind / key
                if not raw.with_suffix(raw.suffix+".sha256.json").exists():
                    continue
                if kind == "xml":
                    job = pool.submit(stage_xml, str(raw), str(root))
                else:
                    job = pool.submit(stage_cirrus, str(raw), str(root), ranges)
                pending[job] = key
            finished = wait(pending, timeout=interval, return_when=FIRST_COMPLETED)[0] if pending else set()
            for job in finished:
                item = pending.pop(job)
                report = job.result()
                done.add(item)
                log(root, "staged", input=item, finished=len(done), summary=report)
            if time.monotonic() - last_report > 180:
                log(root, "staging_progress", staged=len(done), total=len(files), active=list(pending.values()))
                last_report = time.monotonic()
            if not pending and not finished and len(done) < len(files):
                time.sleep(interval)
        source_provenance(root)
        outlines = []
        for num in ranges:
            with closing(sqlite3.connect(stage_dir(root) / "xml" / part_name(num))) as conn:
                outlines.extend(conn.execute("SELECT title,rev,markup FROM outlines"))
        anchors = build_anchors(outlines)
        found = {k for regions in anchors.values() for k in regions}
        if found != set(REGIONS.values()):
            raise ValueError(f"Missing sourced outline regions: {set(REGIONS.values())-found}")
        atomic_json(folder/"outline-anchors.json", dict(source=ROOT_OUTLINE, title_normalization="MediaWiki spaces and first-letter case", anchors=anchors))
        log(root, "anchors", anchors=len(anchors), regions=sorted(found))
        if join_scratch is None:
            jobs_to_finish = [pool.submit(finish_part, num, str(root), anchors, cirrus) for num in ranges]
            completed = (job.result() for job in as_completed(jobs_to_finish))
        else:
            completed = workspace_outputs(root, join_scratch, ranges)
        results = []
        for receipt in completed:
            results.append(receipt)
            results.sort(key=lambda p: p["number"])
            complete = len(results) == len(ranges)
            doc = dict(snapshot=SNAPSHOT, complete=complete, publisher_navigation_checked=False, navigation_exact_set_verified=False, source_provenance="source-manifest.json", parts=results, expected_parts=len(ranges), articles=sum(r["articles"] for r in results), redirects=sum(r["redirects"] for r in results), updated=now())
            atomic_json(folder/"corpus-manifest.json", doc)
            log(root, "published", partitions=len(results), complete=complete, articles=doc["articles"])
    from knowledge_atlas.corpus_navigation_exact import verify
    if not verify(root, min(jobs, 2)):
        raise ValueError("The complete source inventory lacks exact navigation certification")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--join-scratch", type=Path, help="Finish one partition at a time using temporary space on a second drive")
    parser.add_argument("--poll-seconds", type=float, default=12)
    parser.add_argument("--status", action="store_true", help="Print current measured counts without running workers.")
    args = parser.parse_args()
    if args.status:
        print(json.dumps(status(args.root), indent=2))
    else:
        # A coordinator is the sole writer of the combined source manifest. SQLite releases
        # this lock even on a process crash. https://sqlite.org/lockingv3.html
        stage_dir(args.root).mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(stage_dir(args.root)/"corpus-coordinator.sqlite", timeout=0)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            orchestrate(args.root, args.jobs, args.poll_seconds, args.join_scratch)


if __name__ == "__main__":
    main()
