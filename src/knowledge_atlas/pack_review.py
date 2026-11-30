"""Join actual case-by-case readings to the fixed audit sample and recompute descriptive totals."""

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from .corpus_classify import REGIONS
from .pack import DATA_HOME
from .pack_store import write_json

JUDGMENTS = ("supported","plausible","misplaced","abstained","insufficient-evidence")
STRATA = ("lowLink","multiDomain")


def compile_review(sample, authored, version, digest):
    """Require a dated judgment for every sampled membership, even when strata overlap."""
    if authored["version"] != version or authored["sampleSHA256"] != digest:
        raise ValueError("The assessments do not identify this release and exact saved sample")
    if not authored["reviewer"].strip() or datetime.fromisoformat(authored["checkedAt"]).tzinfo is None:
        raise ValueError("The review needs an identified reviewer and a timestamp with timezone")
    selected = {(field,page["id"]):page for field in STRATA for page in sample[field]["cases"]}
    notes = {(entry["stratum"],entry["id"]):entry for entry in authored["cases"]}
    if set(notes) != set(selected) or len(notes) != len(authored["cases"]):
        raise ValueError("Every sampled stratum and article must have exactly one assessment")
    fields = {field:{"eligible":sample[field]["eligible"],"sampled":len(sample[field]["cases"]),
                     "judgments":dict.fromkeys(JUDGMENTS,0),"unsupportedRelations":0,"missingSources":0}
              for field in STRATA}
    cases = []
    for key, page in selected.items():
        field, page_id = key
        note = notes[key]
        judgment, alternative = note["judgment"], note["alternateHome"]
        if judgment not in JUDGMENTS or not note["evidence"].strip():
            raise ValueError(f"Missing supported assessment fields for {key}")
        if alternative is not None and (alternative not in REGIONS.values() or alternative == page["domain"]):
            raise ValueError(f"Alternate home must identify another atlas field for {key}")
        if (judgment=="abstained") != (page["domain"]=="uncertain"):
            raise ValueError(f"Abstention must match the published home for {key}")
        if type(note["missingSource"]) is not bool:
            raise ValueError(f"The source check is missing for {key}")
        unsupported = note["unsupportedRelation"]
        if unsupported is not None and (not isinstance(unsupported,str) or not unsupported.strip()):
            raise ValueError(f"Unsupported relation needs a concrete description for {key}")
        summary = fields[field]
        summary["judgments"][judgment] += 1
        summary["missingSources"] += note["missingSource"]
        summary["unsupportedRelations"] += unsupported is not None
        cases.append({"stratum":field,"id":page_id,"title":page["title"],"revision":page["revision"],
                      "domain":page["domain"],"judgment":judgment,"alternateHome":alternative,
                      "evidence":note["evidence"],"unsupportedRelation":unsupported,
                      "missingSource":note["missingSource"],"source":page["source"],
                      "placementSources":page["placementSources"],
                      "additionalSources":note.get("additionalSources",[])})
    return {"version":version,"sampleSHA256":digest,"checkedAt":authored["checkedAt"],
            "reviewer":authored["reviewer"],"strata":fields,"cases":cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release",type=Path,default=DATA_HOME/"release")
    parser.add_argument("--results",type=Path,default=Path("results"))
    args = parser.parse_args()
    manifest = json.loads((args.release/"manifest.json").read_bytes())
    if not manifest["complete"]:
        raise ValueError("The descriptive audit uses the complete verified corpus")
    sample = (args.results/"qualitative-sample.json").read_bytes()
    judgments = json.loads((args.results/"qualitative-assessments.json").read_bytes())
    review = compile_review(json.loads(sample),judgments,manifest["version"],hashlib.sha256(sample).hexdigest())
    write_json(args.results/"qualitative-review.json",review)
    print(json.dumps(review["strata"],ensure_ascii=False))


if __name__ == "__main__":
    main()
