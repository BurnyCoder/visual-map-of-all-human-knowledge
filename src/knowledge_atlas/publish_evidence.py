"""Publish the census, scientific results and report for the verified public atlas.

The card, receipts and paper share an immutable Hub commit. Reader packs use the
independent release procedure in publish.py so readers can access the map while
the source-by-source scientific review is in progress.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import quote
from zipfile import ZipFile

from .corpus_fetch import DEFAULT_ROOT, now
from .pack_store import write_json
from .publish import DATASET, REPOSITORY, api_json, upload


REPORTS = {"README.md": "docs/dataset-card.md", "research/paper.pdf": "reports/paper.pdf",
           "research/summary.md": "reports/summary.md"}
SOURCE_FILES = ("source-manifest.json", "corpus-manifest.json", "navigation-exact-manifest.json")
RESULTS = ("xml-census.json", "hub-files.json", "release-http.json", "placement.json",
           "placement-cases.json.gz", "placement-exclusions.json", "qualitative-sample.json",
           "qualitative-assessments.json", "qualitative-review.json", "qualitative-source-checks.json",
           "pages-browser.json", "pages-tiles.json", "pages-lessons.json")
MEASUREMENTS = ("join-assist.jsonl", "navigation-index-bulk.json", "navigation-index-handoff.json",
                "pack-mechanical-slice.json", "pack-mechanical-slice-prepublication.json",
                "report-reproducibility.json")
PROJECT_INPUTS = (".env.example", ".gitattributes", ".github", ".gitignore", "AGENTS.md", "README.md",
                  "data", "docs", "index.html", "package.json", "package-lock.json", "public", "pyproject.toml",
                  "reports", "results", "scripts", "src", "tests", "uv.lock", "vite.config.js")


def evidence_files(project, bulk):
    """Map public names to saved inputs without traversing output or private directories."""
    files = {name: project / local for name, local in REPORTS.items()}
    for name in (*SOURCE_FILES, *RESULTS, *MEASUREMENTS):
        local = project / "results" / name
        if name in SOURCE_FILES and not local.is_file():
            local = bulk / "derived" / "corpus" / name
        files[f"research/{name}"] = local
    return {remote: local for remote, local in files.items() if local.is_file()}


def check_edition(files):
    """Compare public inventory, independently enumerated IDs and the exact audit sample."""
    def read(name):
        return json.loads(files[f"{name}.json"].read_bytes())

    http, hub, census = read("release-http"), read("hub-files"), read("xml-census")
    placement, review = read("placement"), read("qualitative-review")
    edition = http["version"]
    if not (http["complete"] and hub["complete"] and
            edition == hub["version"] == placement["version"] == review["version"]):
        raise ValueError("The public reader and scientific results must describe the same complete edition")
    if not (http["snapshot"] == census["snapshot"] and
            http["inventory"] == hub["articles"] == census["canonical_ids"] and
            census["disjoint_ranges_verified"] and census["all_source_and_sql_digests_match"]):
        raise ValueError("The public inventory differs from the independently verified XML census")
    if hashlib.sha256(files["qualitative-sample.json"].read_bytes()).hexdigest() != review["sampleSHA256"]:
        raise ValueError("The published assessments refer to a different case sample")
    if "pages-browser.json" in files:
        browser = read("pages-browser")
        observed = browser.get("edition", {})
        if (observed.get("state") != "snapshot" or observed.get("url") != http["base"] or
                not browser["cases"] or browser["errors"] or any(case["status"] != "pass" for case in browser["cases"])):
            raise ValueError("The deployed browser checks must pass against the same immutable dataset")
    if "report-reproducibility.json" in files:
        reproduction = read("report-reproducibility")
        if not (reproduction["verified"] and reproduction["version"] == edition and not reproduction["changed"]):
            raise ValueError("The report reproduction must match the published edition")
    return edition


def upload_and_verify(stage, paths, dataset, message):
    """Publish explicitly selected records and compare each anonymous download with its source."""
    upload(dataset, stage, ".", message, tuple(paths))
    commit = api_json(f"https://huggingface.co/api/datasets/{dataset}").json()["sha"]

    def verify(name):
        data = (stage / name).read_bytes()
        url = f"https://huggingface.co/datasets/{dataset}/resolve/{commit}/{quote(name)}"
        with api_json(url) as response:
            if data != response.content:
                raise ValueError(f"Published bytes differ for {name}")
        return {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    with ThreadPoolExecutor(max_workers=4) as workers:
        checked = list(workers.map(verify, sorted(paths)))
    return commit, checked


def check_archive_reports(archive, expected):
    """Check that the downloadable source has the exact bytes produced by the isolated rebuild."""
    with ZipFile(archive) as source:
        for path, digest in expected.items():
            if hashlib.sha256(source.read(path)).hexdigest() != digest:
                raise ValueError(f"Source archive differs from the reproduced {path}")


def publish(project, bulk, dataset, receipt):
    files = evidence_files(project, bulk)
    required = set(REPORTS) | {f"research/{name}" for name in (*SOURCE_FILES, *RESULTS, "report-reproducibility.json")}
    if missing := required.difference(files):
        raise FileNotFoundError("Still awaiting " + ", ".join(sorted(missing)))

    # Stage immutable copies because a checkpoint may update during a transfer.
    with TemporaryDirectory(prefix="atlas-evidence-") as directory:
        stage = Path(directory)
        for remote, local in files.items():
            destination = stage / remote
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local, destination)
        edition = check_edition({Path(name).name: stage / name for name in files})
        # Archive the committed public reader and reproduction inputs, independently of local caches.
        source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=project, text=True).strip()
        bundle = "research/project-source.zip"
        subprocess.run(
            ["git", "archive", "--format=zip", "-o", str(stage / bundle), source_commit, "--", *PROJECT_INPUTS],
            cwd=project, check=True,
        )
        reproduction = json.loads((stage / "research/report-reproducibility.json").read_bytes())
        check_archive_reports(stage / bundle, reproduction["sha256"])
        provenance = "research/project-source.json"
        write_json(stage / provenance, {"repository": "https://github.com/BurnyCoder/visual-map-of-all-human-knowledge",
                                        "commit": source_commit, "archive": bundle, "version": edition})
        commit, checked = upload_and_verify(
            stage, (*files, bundle, provenance), dataset, f"Publish atlas evidence and paper for {edition}"
        )
    write_json(receipt, {"checkedAt": now(), "version": edition, "dataset": dataset,
                         "commit": commit, "sourceCommit": source_commit, "files": checked})
    print(f"{now()} Verified {len(checked)} public research files at {commit}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--dataset", default=DATASET)
    parser.add_argument("--receipt", type=Path, default=REPOSITORY / "results/research-publication.json")
    args = parser.parse_args()
    publish(REPOSITORY, args.data_root, args.dataset, args.receipt)


if __name__ == "__main__":
    main()
