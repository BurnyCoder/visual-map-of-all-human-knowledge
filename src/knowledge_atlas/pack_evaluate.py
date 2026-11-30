"""Score the preregistered placement comparison only after a complete audited release."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import heapq
import json
import random
import re
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

import numpy as np

from .corpus_classify import classifier_domain, topic_scores
from .corpus_text import canonical_title
from .pack import DATA_HOME, source_inventory
from .pack_cache import check_authorities, verified_inputs
from .pack_catalog import alternate_domains, applicable_topics, is_disambiguation, readonly
from .pack_reference import CROSSWALK
from .pack_store import encoded, write_json

SEED, DRAWS = 20261101, 2000
METHODS = ("combined","topicOnly","shuffled")


def method_intervals(draws):
    """Percentile intervals across the same paired resamples used for the primary difference."""
    intervals = np.quantile(draws,[0.025,0.975],axis=0).T
    return {method:list(map(float,bounds)) for method,bounds in zip(METHODS,intervals)}


def reference_cases(reference, catalog_db, anchors):
    """Join editorial labels to canonical IDs, excluding every direct layout seed."""
    cases, exclusions = {}, []
    for row in reference["records"]:
        name = canonical_title(row["title"])
        article = catalog_db.execute("SELECT id,title,domain,seeded FROM pages WHERE title=?", (name,)).fetchone()
        if article is None:
            article = catalog_db.execute("""SELECT p.id,p.title,p.domain,p.seeded FROM aliases a JOIN pages p
                                            ON a.id=p.id WHERE a.title=?""",(name,)).fetchone()
        reason = None
        if article is None:
            reason = "unresolved title"
        elif article["seeded"] or name in anchors or article["title"] in anchors:
            reason = "layout seed"
        if reason:
            exclusions.append({"title":name,"source":row["revision"],"reason":reason})
            continue
        page_id = article["id"]
        case = cases.setdefault(page_id, {"id":page_id,"title":article["title"],"fields":set(),
                    "accepted":set(),"references":[],"combined":article["domain"]})
        case["accepted"].update(row["accepted"])
        case["fields"].add(row["field"])
        case["references"].append([row["revision"],row["section"]])
    for c in cases.values():
        c["fields"] = sorted(c["fields"])
        c["field"] = c["fields"][0]
        c["accepted"] = sorted(c["accepted"])
    return cases, exclusions


def add_topic_baseline(cases, parts):
    ordered = sorted(cases)
    for path, _ in parts:
        with closing(readonly(path)) as db:
            for start in range(0,len(ordered),500):
                group = ordered[start:start+500]
                sql = "SELECT id,rev,topics,why FROM articles WHERE id IN (" + ",".join("?" for _ in group) + ")"
                for page_id, rev, topics, why in db.execute(sql,group):
                    cases[page_id]["rev"] = rev
                    cases[page_id]["disambiguation"] = is_disambiguation(why)
                    cases[page_id]["topicOnly"] = classifier_domain(applicable_topics(why,topics))
    if any("topicOnly" not in r for r in cases.values()):
        raise ValueError("Reference ID missing from committed source partitions")


def calculate(rows, all_fields):
    """Bootstrap whole paired page outcomes, stratifying by the reference source list.

    Drawing counts of the eight paired (0/1)^3 outcome patterns with a multinomial is
    exactly the same empirical bootstrap law as resampling individual rows with replacement.
    """
    if not rows:
        raise ValueError("The held-out comparison has no eligible rows")
    rows.sort(key=lambda r:r["id"])
    shuffled = [r["combined"] for r in rows]
    random.Random(SEED).shuffle(shuffled)
    groups = defaultdict(list)
    for row, shuffled_domain in zip(rows,shuffled):
        row["shuffled"] = shuffled_domain
        row["correct"] = {k: row[k] in row["accepted"] and row[k] != "uncertain" for k in METHODS}
        groups[row["field"]].append([int(row["correct"][k]) for k in METHODS])
    rng = np.random.default_rng(SEED)
    per_field, bootstrap, individual = {}, [], []
    for field in sorted(all_fields):
        values = np.asarray(groups[field], dtype=int)
        n = len(values)
        if not n:
            per_field[field] = {"n":0, **{k:None for k in METHODS},
                                "agreement95":dict.fromkeys(METHODS),"pairedDifference95":None}
            continue
        probabilities = values.mean(axis=0)
        per_field[field] = {"n":n,**dict(zip(METHODS,map(float,probabilities)))}
        patterns, counts = np.unique(values,axis=0,return_counts=True)
        draws = rng.multinomial(n,counts/n,size=DRAWS) @ patterns / n
        per_field[field]["agreement95"] = method_intervals(draws)
        per_field[field]["pairedDifference95"] = list(map(float,np.quantile(draws[:,0]-draws[:,1],[0.025,0.975])))
        bootstrap.append(draws)
        individual.append(values)
    macro_boot = np.mean(bootstrap,axis=0)
    field_means = [[v[k] for k in METHODS] for v in per_field.values() if v["n"]]
    macro = np.mean(field_means,axis=0)
    difference = float(macro[0]-macro[1])
    interval = list(map(float,np.quantile(macro_boot[:,0]-macro_boot[:,1],[0.025,0.975])))
    decision = "supported" if interval[0]>0 else ("falsified" if interval[1]<=0 else "inconclusive")
    return {"n":len(rows),"macro":dict(zip(METHODS,map(float,macro))),"macro95":method_intervals(macro_boot),
            "pageWeighted":dict(zip(METHODS,map(float,np.concatenate(individual).mean(axis=0)))),
            "perField":per_field,"combinedMinusTopicOnly":difference,
            "pairedDifference95":interval,"decision":decision,"seed":SEED,"bootstrapDraws":DRAWS}


def disagreement_examples(rows):
    """Count both directions of disagreement and select examples by ascending page ID."""
    overall,fields={},{}
    for row in sorted(rows,key=lambda case:case['id']):
        combined,topic=row['correct']['combined'],row['correct']['topicOnly']
        if combined==topic:
            continue
        method='combined' if combined else 'topicOnly'
        for group in (overall,fields.setdefault(row['field'],{})):
            if method not in group:
                article={k:row[k] for k in ('id','rev','title','accepted','combined','topicOnly','references')}
                group[method]={'count':0,'article':article}
            group[method]['count']+=1
    return {'overall':overall,'perField':fields}


def audit_sample(parts, released, outlines):
    """Sample low-link and multi-domain pages with bounded reservoirs of fixed random priorities."""
    heaps, totals = defaultdict(list), Counter()
    for path, _ in parts:
        with closing(readonly(path)) as db:
            for r in db.execute("SELECT id,rev,title,domain,why,links,topics FROM articles"):
                links, domains = json.loads(r["links"] or "[]"), topic_scores(applicable_topics(r["why"],r["topics"]))
                strata = []
                if len(links)<=2:
                    strata.append("lowLink")
                if len(domains)>=2:
                    strata.append("multiDomain")
                for stratum in strata:
                    totals[stratum]+=1
                    raw = f"{SEED}/{stratum}/{r['id']}".encode()
                    priority = int.from_bytes(hashlib.blake2b(raw,digest_size=16).digest(),"big")
                    heap = heaps[stratum]
                    if len(heap)>=30 and priority >= -heap[0][0]:
                        continue
                    item = {"id":r["id"],"title":r["title"],"revision":r["rev"],"domain":r["domain"],
                            "why":r["why"],"evidenceDomains":sorted(domains),"links":links,
                            "disambiguation":is_disambiguation(r["why"]),
                            "source":f"https://en.wikipedia.org/w/index.php?oldid={r['rev']}"}
                    entry = (-priority,r["id"],item)
                    if len(heap)<30:
                        heapq.heappush(heap,entry)
                    else:
                        heapq.heapreplace(heap,entry)
    selected = {key:{"eligible":totals[key],"cases":[x[2] for x in sorted(heaps[key],reverse=True)]}
                for key in ("lowLink","multiDomain")}
    held = defaultdict(list)
    for stratum in selected.values():
        for record in stratum["cases"]:
            held[record["id"]].append(record)
    if held:
        ids = sorted(held)
        placeholders = ",".join("?" for _ in ids)
        homes = {r["id"]:(r["domain"],r["why"]) for r in released.execute(
            "SELECT id,domain,why FROM pages WHERE id IN (" + placeholders + ")",ids)}
        query = "SELECT id,lead,sections,topics,why FROM articles WHERE id IN (" + placeholders + ")"
        for path, _ in parts:
            with closing(readonly(path)) as db:
                for page_id, lead, headings, raw_topics, why in db.execute(query,ids):
                    topics = applicable_topics(why,raw_topics)
                    for record in held[page_id]:
                        record["lead"] = lead
                        record["firstHeadings"] = json.loads(headings or "[]")[:5]
                        record["domain"],record["why"] = homes[page_id]
                        record["alternateDomains"] = alternate_domains(record["title"],record["domain"],topics,outlines)
                        record["topicOnly"] = classifier_domain(topics)
                        record["placementSources"] = [f"https://en.wikipedia.org/w/index.php?oldid={rev}"
                            for rev in re.findall(r"Wikipedia revision (\d+)",record["why"])]
    return selected


def evaluate(corpus, release, work, reference_path, out, crosswalk=CROSSWALK, *, read_cache=None):
    manifest = json.loads((release/"manifest.json").read_bytes())
    if not manifest.get("complete"):
        raise ValueError("Preregistration requires a complete, inventory-audited snapshot for this comparison")
    source, originals = source_inventory(corpus)
    if not source.get("complete"):
        raise ValueError("The current source inventory is partial")
    provenance = json.loads((release/manifest["dataRoot"]/"provenance.json").read_bytes())
    expected = {row[0]:row[1] for row in provenance["sources"]}
    parts,_,authorities = verified_inputs(originals,work/"input-checksums.json",read_cache,expected=expected)
    reference = json.loads(gzip.decompress(reference_path.read_bytes()))
    if hashlib.sha256(crosswalk.read_bytes()).hexdigest() != reference["crosswalk_sha256"]:
        raise ValueError("Reference labels predate the frozen heading mapping")
    anchor_file = corpus/"outline-anchors.json"
    anchors = json.loads(anchor_file.read_bytes())["anchors"]
    with closing(readonly(work/manifest["version"]/"catalog.sqlite")) as db:
        cases, exclusions = reference_cases(reference,db,anchors)
    add_topic_baseline(cases,parts)
    rows = list(cases.values())
    summary = calculate(rows, json.loads(crosswalk.read_bytes())["lists"])
    summary['disagreementExamples']=disagreement_examples(rows)
    summary.update({"version":manifest["version"],"referenceEntries":len(reference["records"]),
                    "topicOnlyAbstainedDisambiguations":sum(r["disambiguation"] and r["topicOnly"]=="uncertain" for r in rows),
                    "multipleSourceMemberships":sum(len(r["fields"])>1 for r in rows),
                    "exclusions":dict(Counter(r["reason"] for r in exclusions)),
                    "unparsedNumberedItems":len(reference["unparsed"]),
                    "referenceSources":reference["sources"],"crosswalk_sha256":reference["crosswalk_sha256"]})
    with closing(readonly(work/manifest["version"]/"catalog.sqlite")) as db:
        sample = audit_sample(parts,db,anchors)
    _,final_parts = source_inventory(corpus)
    check_authorities(final_parts,authorities)
    out.mkdir(parents=True,exist_ok=True)
    (out/"placement-cases.json.gz").write_bytes(gzip.compress(encoded(rows),mtime=0))
    write_json(out/"placement-exclusions.json",exclusions)
    write_json(out/"placement.json",summary)
    write_json(out/"qualitative-sample.json",sample)
    print(json.dumps({k:summary[k] for k in ("n","macro","pairedDifference95","decision")}))
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--corpus",type=Path,default=DATA_HOME/"derived"/"corpus")
    p.add_argument("--release",type=Path,default=DATA_HOME/"release")
    p.add_argument("--work",type=Path,default=DATA_HOME/"pack-work")
    p.add_argument("--read-cache",type=Path,help="Optional verified source mirror directory used by the pack build")
    p.add_argument("--reference",type=Path,default=DATA_HOME/"evaluation"/"reference.json.gz")
    p.add_argument("--out",type=Path,default=Path("results"))
    args=p.parse_args()
    evaluate(args.corpus,args.release,args.work,args.reference,args.out,read_cache=args.read_cache)


if __name__ == "__main__":
    main()
