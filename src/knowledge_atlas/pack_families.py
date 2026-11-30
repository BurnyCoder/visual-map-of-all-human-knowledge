"""Index literal outgoing links to editorial family members, independently of map placement."""

import hashlib
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from itertools import zip_longest

from .corpus_text import canonical_title
from .pack_catalog import readonly
from .pack_store import PackWriter, encoded, normalized_key, read_blocks


class Families:
    """Resolve an editorial path to current canonical targets and their snapshot redirect aliases."""

    def __init__(self, catalog, database):
        self.paths = {}
        self.members = {}
        self.names = {}
        self.targets = {}
        if not catalog or not catalog.exists():
            return
        data = json.loads(catalog.read_bytes())
        editorial = {article["title"]:article["id"] for article in data["articles"]}
        editorial.update(data.get("aliases",{}))
        member_paths = defaultdict(set)
        for section, kind in (("subjects","subject"),("routes","route")):
            for key, item in data.get(section,{}).items():
                for field, families in item.get("fields",{}).items():
                    for family, titles in families.items():
                        path = [kind,key,field,family]
                        # The opaque key remains valid if other families are added or reordered.
                        bucket = "f-" + hashlib.sha256(encoded(path)).hexdigest()[:20]
                        if bucket in self.paths:
                            raise ValueError(f"Duplicate editorial family bucket for {path}")
                        self.paths[bucket] = path
                        for title in titles:
                            if title in editorial:
                                member_paths[editorial[title]].add(bucket)
        if not member_paths:
            return
        # SQLite filters the full alias table once for this small collection of authored IDs.
        # json_each avoids a database-specific maximum number of bound SQL parameters.
        members = json.dumps(sorted(member_paths))
        subset = " WHERE id IN (SELECT value FROM json_each(?))"
        for page_id,title in database.execute("SELECT id,title FROM pages"+subset,(members,)):
            self.members[page_id] = title
            self.targets[page_id] = tuple(sorted(member_paths[page_id]))
            self.names[title] = page_id
        for page_id,alias in database.execute("SELECT id,title FROM aliases"+subset,(members,)):
            if page_id in self.members:
                self.names[alias] = page_id

    def matches(self, page_id, links):
        """Retain the first literal target in article order for each family's inbound listing."""
        own = self.targets.get(page_id,())
        found = {}
        for literal in links:
            target = self.names.get(literal)
            if target is None and literal and (literal[0].islower() or "_" in literal or "#" in literal):
                # Editorial cards may retain wikitext spelling. Ordinary source rows already
                # use the normalized MediaWiki link destination described in Help:Links.
                target = self.names.get(canonical_title(literal))
            if target is not None:
                for bucket in self.targets[target]:
                    if bucket not in own and bucket not in found:
                        found[bucket] = (literal,target)
        return found


def stage_postings(path, parts, families, log):
    """External-sort source-derived memberships on the bulk volume; commit only a finished stage."""
    temporary = path.with_suffix(".building")
    spool = path.with_suffix(".spool")
    temporary.unlink(missing_ok=True)
    spool.unlink(missing_ok=True)
    with closing(sqlite3.connect(temporary)) as stage:
        stage.execute("ATTACH DATABASE ? AS spool",(str(spool),))
        stage.executescript("""PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;
            PRAGMA spool.journal_mode=OFF; PRAGMA spool.synchronous=OFF;
            PRAGMA temp_store=FILE; PRAGMA cache_size=-131072;
            PRAGMA spool.cache_size=-65536; PRAGMA temp.cache_size=-65536;
            CREATE TABLE spool.unordered(bucket TEXT,key TEXT,id INTEGER,title TEXT,rev INTEGER,matched TEXT,member INTEGER);
            CREATE TABLE posts(bucket TEXT,key TEXT,id INTEGER,title TEXT,rev INTEGER,matched TEXT,member INTEGER,
                               PRIMARY KEY(bucket,key,title,id)) WITHOUT ROWID;""")
        pending = []
        if families.names:
            for part, _ in parts:
                with closing(readonly(part)) as source:
                    for page_id, title, revision, links in source.execute("SELECT id,title,rev,links FROM articles"):
                        found = families.matches(page_id,json.loads(links or "[]"))
                        if found:
                            key = normalized_key(title)
                            pending.extend((bucket,key,page_id,title,revision,literal,member)
                                           for bucket,(literal,member) in found.items())
                        if len(pending) >= 8192:
                            stage.executemany("INSERT INTO spool.unordered VALUES(?,?,?,?,?,?,?)",pending)
                            pending.clear()
                log(f"Collected literal family links from {part.name}")
        stage.executemany("INSERT INTO spool.unordered VALUES(?,?,?,?,?,?,?)",pending)
        # Sort the append-only spool once. A WITHOUT ROWID table stores each evidence
        # payload alongside its unique ordering key, so both subsequent passes scan it
        # sequentially. https://www.sqlite.org/withoutrowid.html
        stage.execute("""INSERT INTO posts SELECT bucket,key,id,title,rev,matched,member
                         FROM spool.unordered ORDER BY bucket,key,title,id""")
        stage.commit()
    temporary.replace(path)
    spool.unlink()


def source_rows(stage, families):
    """Produce each expected family, sort key and transport record in public alphabetical order."""
    sql = "SELECT bucket,key,id,title,rev,matched,member FROM posts ORDER BY bucket,key,title,id"
    for bucket, key, page_id, title, rev, literal, target in stage.execute(sql):
        yield bucket, key, [page_id,title,rev,literal,target,families.members[target]]


def write_families(stage, families, base):
    writer = PackWriter(base,"families",128)
    for bucket, key, record in source_rows(stage,families):
        writer.add(bucket,key,record)
    return writer.finish()


def check_families(stage, families, base, buckets):
    """Read every published posting and compare its exact tuple to the source-derived sorting table."""
    expected = ((bucket,record) for bucket,_,record in source_rows(stage,families))
    actual = ((bucket,record) for bucket,block in read_blocks(base,"families",dict(sorted(buckets.items())))
              for record in block)
    count = 0
    for supplied, stored in zip_longest(expected,actual):
        if supplied != stored:
            raise ValueError("A published family posting differs from its revision's retained outgoing link")
        count += 1
    return {"verified":True,"postings":count,"families":len(families.paths)}


def publish_families(catalog, db, parts, base, scratch, cached, log):
    """Keep family validation and cached repairs independent from primary ID coverage and placement."""
    families = Families(catalog,db)
    if not families.paths:
        return [],{},{"verified":True,"postings":0,"families":0}
    path = scratch/"family-postings.sqlite"
    if not path.is_file():
        stage_postings(path,parts,families,log)
    with closing(readonly(path)) as stage:
        buckets = cached if cached is not None else write_families(stage,families,base)
        try:
            audit = check_families(stage,families,base,buckets)
        except (OSError,EOFError,ValueError,KeyError,IndexError) as error:
            if cached is None:
                raise
            log(f"Repairing the supplemental family index: {error}")
            buckets = write_families(stage,families,base)
            audit = check_families(stage,families,base,buckets)
    manifest = [{"path":path,"bucket":bucket,"count":buckets.get(bucket,0)}
                for bucket,path in sorted(families.paths.items(),key=lambda entry:entry[1])]
    return manifest,buckets,audit
