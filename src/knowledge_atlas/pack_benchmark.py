"""Measure the actual delivery pipeline on a bounded private SSD slice, without scoring placement."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import sqlite3
import tempfile
import time
from contextlib import ExitStack, closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from . import pack
from .corpus import ARTICLE_DDL, REDIRECT_DDL
from .corpus_text import canonical_title
from .pack_cache import RESERVE, file_hash
from .pack_catalog import readonly, target_title
from .pack_preview import prepare_preview
from .pack_store import write_json

PAGE_LIMIT, ALIAS_LIMIT = 15000, 8192
ARTICLE_FIELDS = "id,rev,title,lead,sections,links,topics,domain,why"


def input_slice(source, catalog, scratch):
    """Take an ID-ordered article slice and fixed quotas of real matched and prefix redirects."""
    folder = scratch/"corpus"
    folder.mkdir()
    editorial = prepare_preview(catalog,scratch/"landmarks")/"editorial.sqlite"
    selected = folder/"mechanical.sqlite"
    with closing(readonly(source)) as original, closing(readonly(editorial)) as landmarks, closing(sqlite3.connect(selected)) as target:
        target.execute(ARTICLE_DDL)
        target.execute(REDIRECT_DDL)
        put = "INSERT INTO articles VALUES(?,?,?,?,?,?,?,?,?)"
        target.executemany(put,original.execute("SELECT "+ARTICLE_FIELDS+" FROM articles ORDER BY id LIMIT ?",(PAGE_LIMIT,)))
        raw_count = target.execute("SELECT count(*) FROM articles").fetchone()[0]
        target.executemany(put.replace("INSERT INTO","INSERT OR IGNORE INTO"),landmarks.execute("SELECT "+ARTICLE_FIELDS+" FROM articles"))
        known = {title for title, in target.execute("SELECT title FROM articles")}
        prefix, matched = {}, {}
        for title, destination in original.execute("SELECT title,target FROM redirects ORDER BY title"):
            if title in known:
                continue
            if len(prefix)<ALIAS_LIMIT:
                prefix[title] = destination
            if len(matched)<ALIAS_LIMIT//2:
                literal = target_title(destination)
                if literal in known or canonical_title(literal) in known:
                    matched[title] = destination
            if len(prefix)==ALIAS_LIMIT and len(matched)==ALIAS_LIMIT//2:
                break
        selected_aliases = matched.copy()
        for title,destination in prefix.items():
            if len(selected_aliases)>=ALIAS_LIMIT:
                break
            selected_aliases.setdefault(title,destination)
        target.executemany("INSERT INTO redirects VALUES(?,?)",selected_aliases.items())
        target.executemany("INSERT OR IGNORE INTO redirects VALUES(?,?)",landmarks.execute("SELECT title,target FROM redirects"))
        target.commit()
        count = target.execute("SELECT count(*) FROM articles").fetchone()[0]
        aliases = target.execute("SELECT count(*) FROM redirects").fetchone()[0]
        digest = hashlib.sha256()
        for page_id, in target.execute("SELECT id FROM articles ORDER BY id"):
            digest.update(f"{page_id}\n".encode("ascii"))
    write_json(folder/"corpus-manifest.json",{"snapshot":pack.SNAPSHOT,"kind":"private-mechanical-slice","complete":False,
        "parts":[{"file":selected.name,"articles":count,"redirects":aliases,"sql_id_sha256":digest.hexdigest(),
                  "source_audit_pass":False}]})
    return folder,{"normalizedSourcePages":raw_count,"additionalLandmarks":count-raw_count,
                   "sourceRedirects":len(selected_aliases),"directTargetQuotaFilled":len(matched),
                   "additionalLandmarkRedirects":aliases-len(selected_aliases),"canonicalIdSha256":digest.hexdigest()}


def phase_timer(function, name, results):
    """Wrap each normal top-level call once while preserving its arguments, output and exceptions."""
    def measured(*args,**kwargs):
        wall, cpu = time.perf_counter(),time.process_time()
        try:
            return function(*args,**kwargs)
        finally:
            results[name] = {"wallSeconds":time.perf_counter()-wall,"processCpuSeconds":time.process_time()-cpu}
    return measured


def run(source, expected, scratch_root, out, catalog, territories):
    source, scratch_root = source.resolve(),scratch_root.resolve()
    if os.name=="nt" and source.drive.casefold()!=scratch_root.drive.casefold():
        raise ValueError("The private input image and scratch path must share the chosen SSD")
    scratch_root.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(scratch_root).free < RESERVE+(1<<30):
        raise ValueError("Insufficient SSD capacity for the reserved headroom and this slice")
    if file_hash(source)!=expected:
        raise ValueError("Private input image differs from its verified SHA-256")
    measured_at = datetime.now(timezone.utc).isoformat()
    with tempfile.TemporaryDirectory(dir=scratch_root,prefix="pack-slice-") as location, ExitStack() as contexts:
        scratch = Path(location)
        contexts.enter_context(patch.dict(os.environ,{k:str(scratch) for k in ("TMP","TEMP","TMPDIR","SQLITE_TMPDIR")}))
        contexts.enter_context(patch.object(tempfile,"tempdir",str(scratch)))
        prep_start=time.perf_counter()
        folder, selection=input_slice(source,catalog,scratch)
        preparation=time.perf_counter()-prep_start
        timings={}
        for name in ("verified_inputs","build_catalog","write_indexes","write_tiles","audit","publish_families"):
            contexts.enter_context(patch.object(pack,name,phase_timer(getattr(pack,name),name,timings)))
        wall,cpu=time.perf_counter(),time.process_time()
        release=pack.build_release(folder,territories,scratch/"release",scratch/"work",catalog=catalog,max_zoom=10,
                                   log=lambda message:print(message,flush=True))
        total={"wallSeconds":time.perf_counter()-wall,"processCpuSeconds":time.process_time()-cpu}
        bytes_kept=sum(path.stat().st_size for path in scratch.rglob("*") if path.is_file())
        result={"measuredAt":measured_at,"sourceName":source.name,"sourceSha256":expected,
                "selection":selection,"levelOfDetail":10,"storage":"local SSD input, scratch, sort spill and output",
                "method":"One private run using ascending source IDs, pinned landmarks and a matched/prefix redirect quota.",
                "scope":"Observed mechanical timing on the selected slice with concurrent host activity. Placement scoring is outside this run.",
                "python":platform.python_version(),"sqlite":sqlite3.sqlite_version,"os":platform.system(),
                "processor":platform.processor(),"logicalCpus":os.cpu_count(),"preparationWallSeconds":preparation,
                "total":total,"phases":timings,"counts":release["counts"],"coverage":release["coverage"],
                "releaseVersion":release["version"],"endScratchBytesBeforeCleanup":bytes_kept}
    write_json(out,result)
    print(json.dumps({"selection":selection,"total":total,"phases":timings},indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--source-sha256",required=True)
    p.add_argument("--scratch",type=Path,default=Path("tmp"))
    p.add_argument("--out",type=Path,default=Path("results/pack-mechanical-slice.json"))
    p.add_argument("--catalog",type=Path,default=Path("public/data/catalog.json"))
    p.add_argument("--territories",type=Path,default=Path("public/data/territories.json"))
    args=p.parse_args()
    run(args.source,args.source_sha256,args.scratch,args.out,args.catalog,args.territories)


if __name__=="__main__":
    main()
