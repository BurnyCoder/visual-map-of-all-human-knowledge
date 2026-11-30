"""Rebuild the release paper and numerical figures from the saved evidence, then compare their bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from knowledge_atlas.corpus_fetch import now
from knowledge_atlas.pack_store import write_json


def main():
    """Regenerate from a fresh data root and compare the public outputs by relative path."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="Publication date printed on the paper")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1]
    fixed_paths = ("README.md", "docs/dataset-card.md", "reports/paper.pdf", "reports/summary.md",
                   "reports/generated-results.md", "reports/reviews/methods.md",
                   "reports/experiments/placement/qualitative.md")
    paths = [project / name for name in fixed_paths]
    paths.extend(sorted((project / "docs/figures").glob("*.svg")))
    paths.extend(sorted((project / "reports/experiments").glob("*/experiment.md")))

    def hashes():
        return {p.relative_to(project).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

    original = hashes()
    # An empty directory forces the generator to use its archived manifest and reference summary.
    with TemporaryDirectory() as empty:
        subprocess.run(
            [sys.executable, "scripts/report_atlas.py", "--data-root", empty, "--date", args.date, "--sync-readme"],
            cwd=project, check=True,
        )
    restored = hashes()
    changed = [name for name in original if original[name] != restored[name]]
    version = json.loads((project / "results/release-http.json").read_bytes())["version"]
    write_json(project / "results/report-reproducibility.json", {
        "checkedAt": now(), "editionDate": args.date, "version": version,
        "sha256": restored, "changed": changed, "verified": not changed,
    })
    if changed:
        raise ValueError(f"Different content after reproduction: {changed}")
    print(f"Matched {len(restored)} files, including the complete PDF")


if __name__ == "__main__":
    main()
