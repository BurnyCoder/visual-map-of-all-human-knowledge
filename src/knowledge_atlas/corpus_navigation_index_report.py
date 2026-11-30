"""Render the navigation-index experiment and its field readbacks from saved measurements."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median


def capture_bulk(project: Path, bulk: Path) -> int:
    """Archive actual indexed bulk-drive receipts and their first recorded full verification."""
    directory = bulk / "derived/corpus"
    log = bulk / "logs/corpus-navigation-exact.jsonl"
    events = [json.loads(line) for line in log.read_bytes().splitlines(keepends=True) if line.endswith(b"\n")]
    rows = []
    for path in sorted((directory/"navigation-exact").glob("part-*.json")):
        proof = json.loads(path.read_bytes())
        if proof.get("navigation_index_present") is not True:
            continue
        stamp = json.loads((directory/path.name).read_bytes())
        target = (directory/proof["part"]).stat()
        digest = proof["navigation_expected_pairs_sha256"]
        count = proof["navigation_expected_count"]
        if (not stamp["source_audit_pass"] or not stamp["navigation_exact_set_verified"]
                or target.st_size != proof["database_bytes"] or target.st_mtime_ns != proof["database_mtime_ns"]
                or stamp["source_id_sha256"] != proof["source_id_sha256"] or stamp["sql_id_sha256"] != proof["source_id_sha256"]
                or any(value != digest for value in (stamp["navigation_expected_pairs_sha256"],stamp["navigation_emitted_pairs_sha256"],proof["navigation_emitted_pairs_sha256"]))
                or any(value != count for value in (stamp["disambiguations"],stamp["navigation_expected_count"],stamp["navigation_emitted_count"],proof["navigation_emitted_count"]))):
            raise ValueError(f"Inconsistent indexed readback for {path.name}")
        measured = sum(proof["seconds"].values())
        event = next((row for row in events if row["event"] == "partition_exactly_verified" and row.get("part") == proof["part"]
                      and row.get("navigation_index_present") is True and row.get("sha256") == digest
                      and row.get("elapsed_seconds",0) >= measured), None)
        if event is None:
            continue  # The coordinator writes the per-part proof before its completion event.
        rows.append(dict(number=stamp["number"], part=proof["part"], articles=stamp["articles"], database_bytes=target.st_size,
                         database_mtime_ns=target.st_mtime_ns, index_used=any("atlas_navigation_pairs" in plan for plan in proof["sql_query_plan"]),
                         at=event["at"], elapsed_seconds=event["elapsed_seconds"], seconds=proof["seconds"],
                         corrected_markers=proof["corrected_markers"], expected=count, emitted=proof["navigation_emitted_count"],
                         expected_pair_sha256=digest, emitted_pair_sha256=proof["navigation_emitted_pairs_sha256"],
                         source_id_sha256=proof["source_id_sha256"], category_set_sha256=proof["cache_set_sha256"],
                         sql_query_plan=proof["sql_query_plan"], source_rows_read_from=proof["source_rows_read_from"]))
    if rows:
        from knowledge_atlas.corpus_fetch import atomic_json
        atomic_json(project/"results/navigation-index-bulk.json",dict(
            scope="Uncontrolled production elapsed time from entering per-part certification to return after SQLite commit and atomic proof and stamp publication. Each row uses its earliest matching completion event covering all measured phases.",
            source_log="logs/corpus-navigation-exact.jsonl",source_proofs="derived/corpus/navigation-exact/part-*.json",parts=rows))
    return len(rows)


def write_report(project: Path, *, location: Path | None = None) -> None:
    results = project / "results"
    trial = json.loads((results / "navigation-index-benchmark.json").read_bytes())
    field_path = results / "navigation-index-bulk.json"
    field = json.loads(field_path.read_bytes())["parts"] if field_path.exists() else []
    samples = {name: [row["seconds"] for row in trial["runs"] if row["method"] == name] for name in trial["plans"]}
    scan, indexed = median(samples["table_scan"]), median(samples["partial_index"])
    build = trial["construction_seconds"]
    saving = scan-indexed
    break_even = (f"The measured construction cost divided by the difference in median read times is {build/saving:.2f} reads. "
                  f"Under those assumptions, {math.floor(build/saving)+1} complete lookups pay for construction."
                  if saving > 0 else "The observed index read cost reaches or exceeds the table scan cost, so this model has no positive break-even point.")
    source = trial["source"]
    location = location if location is not None else project / "reports/experiments/navigation-index"
    location.mkdir(parents=True,exist_ok=True)
    raw = "[Workspace measurements](../../../results/navigation-index-benchmark.json)"
    sqlite = "[SQLite partial indexes](https://www.sqlite.org/partialindex.html)"
    plan = "[SQLite query plans](https://www.sqlite.org/eqp.html)"
    rollback = "[SQLite savepoints](https://www.sqlite.org/lang_savepoint.html)"
    experiment = ["# Finding navigation pages in an article partition", "", trial["at"][:10], "",
        "## Input and protocol", "",
        f"The private SSD image contained {source['articles']:,} articles and {source['redirects']:,} redirects. Its SHA-256 was `{source['sha256']}`. "
        f"The source audit had already matched its canonical article IDs to the XML enumeration. {raw}", "",
        "Both query plans selected the same page IDs and revision IDs through the case-sensitive marker at the start of the article’s placement explanation. "
        "The control forced a table scan. The candidate let SQLite choose a partial index containing the page ID and revision ID of each marked row. "
        f"The two query orders alternated on the same warmed image. Each duration includes reading the matching pairs into a Python set. {sqlite} · {plan}", "",
        "| Access path | Timed reads | Median seconds | Minimum seconds | Maximum seconds |", "| --- | ---: | ---: | ---: | ---: |"]
    for key, label in (("table_scan","Table scan"),("partial_index","Partial index")):
        values = samples[key]
        experiment.append(f"| {label} | {len(values)} | {median(values):.4f} | {min(values):.4f} | {max(values):.4f} |")
    experiment += ["", f"Every query returned the same {trial['pairs']:,} page–revision pairs, with SHA-256 `{trial['pair_sha256']}`. "
        f"A temporary marker appeared under both plans. Rolling back restored the original indexed result. The index added {trial['added_bytes']:,} bytes and took {build:.3f} seconds to construct. {raw} · {rollback}", "",
        "## Model of the break-even point", "",
        "For construction cost *B*, table-scan time *S*, indexed-read time *I*, and *k* reads, the indexed route costs *B + kI* and the scan costs *kS*. "
        f"{break_even} This calculation holds per-read timing constant. File transfer, concurrent disk access, corrections and durable commits have separate costs. {raw}", "",
        "## Production verification on the bulk drive", "",
        "The production verifier derives expected pairs from the source and compares them with the SQL result. It adds any missing markers transactionally, checks exact set equality and saves both hashes. "
        "The packer independently reads navigation status from every emitted card. The earlier table-scan observations cover different parts and workloads. "
        "[Earlier direct-verification intervals](../../../results/navigation-direct-first-wave.json) · [Exact verification](../../../src/knowledge_atlas/corpus_navigation_exact.py)", ""]
    if field:
        experiment += ["| First page ID | Articles | Access path | Corrected markers | Verified pairs | Initial SQL read (s) | Updates (s) | Final SQL read (s) | Complete verification (s) |",
                       "| ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for row in field:
            timings = row["seconds"]
            access = "Partial index" if row.get("index_used",any("atlas_navigation_pairs" in step for step in row["sql_query_plan"])) else "Table scan"
            experiment.append(f"| {row['number']:,} | {row['articles']:,} | {access} | {row['corrected_markers']:,} | {row['emitted']:,} | {timings['initial_sql_read']:.3f} | {timings['updates']:.3f} | {timings['final_readback']:.3f} | {row['elapsed_seconds']:.3f} |")
        experiment += ["", "Complete time covers source selection, access to the final bulk-drive database, corrections, readback, durable commit and proof publication. These are field observations under concurrent load. A matched bulk-drive comparison would be needed to estimate the causal change in release time. [Bulk-drive receipts and pair digests](../../../results/navigation-index-bulk.json)", "",
                       "A future clean build could apply independently verified publisher category matches to the private workspace database before its first transfer. A separate read of the final bulk-drive SQL would still have to reproduce all expected page–revision pairs. This is a proposed test of write and commit costs. [Revision-matched category check](../../../src/knowledge_atlas/corpus_navigation_exact.py)"]
    else:
        experiment.append("The first indexed bulk-drive receipt is pending. The private SSD observations quantify lookup time in that workspace.")
    (location/"experiment.md").write_text("\n".join(experiment)+"\n", encoding="utf-8", newline="\n")
    lessons = ("# Navigation-index findings\n\nThe same exact marker can support two physical access paths. A partial index is economical here because it retains only rows carrying that marker. The source corpus determines which revisions qualify, and exact final readback tests that membership after any correction. "
               + sqlite + " · [Experiment and field observations](experiment.md)\n\nThe CPU and storage cost of one warm lookup and the elapsed time to certify a production partition answer different questions. Tracking source selection, lookup, updates, commit and receipt publication exposes where release time went. "
               + "[Measurement code](../../../src/knowledge_atlas/corpus_navigation_index.py) · [Exact-closure code](../../../src/knowledge_atlas/corpus_navigation_exact.py)\n")
    (location/"learnings.md").write_text(lessons, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-bulk",type=Path,help="Read verified field receipts from the edition data directory")
    args=parser.parse_args()
    if args.capture_bulk:
        print(f"Indexed bulk receipts: {capture_bulk(Path.cwd(),args.capture_bulk)}")
    write_report(Path.cwd())
