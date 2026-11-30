# /// script
# requires-python = ">=3.11,<3.15"
# dependencies = ["numpy>=2.2,<3", "scipy>=1.15,<2", "requests>=2.32,<3"]
# ///
"""Rebuild the small, redistributable empirical records used in Atlas lessons."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import logging
import os
import subprocess
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from statistics import mean

import numpy as np
import requests
from requests.adapters import HTTPAdapter
from scipy.signal import butter, resample_poly, sosfiltfilt
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public/data/lessons"
CONTACT = "KnowledgeAtlas/1.0 (https://github.com/BurnyCoder/visual-map-of-all-human-knowledge)"
WIKI = "https://en.wikipedia.org/w/api.php"
GW = "https://gwosc.org/eventapi/json/GWTC-1-confident/GW150914/v3/"
DATAVERSE = "https://dataverse.harvard.edu/api/access/datafile/"
CACHE = Path(os.getenv("ATLAS_LESSON_CACHE", "D:/AI/knowledge-atlas-20261101/lessons" if os.name == "nt" else ".cache/atlas-lessons"))
WEB = requests.Session()
WEB.headers["User-Agent"] = CONTACT
WEB.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1,
          status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET", "POST"))))


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def raw_asset(key: str, url: str, **request) -> tuple[bytes, dict]:
    """Persist immutable upstream inputs on the bulk drive for reruns."""
    target = CACHE / key
    if not target.exists():
        logging.info("Retrieving %s", key)
        response = WEB.request(request.pop("method", "GET"), url, timeout=(15, 90), **request)
        response.raise_for_status()
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(target.suffix + ".partial")
        temp.write_bytes(response.content)
        temp.replace(target)
    raw = target.read_bytes()
    return raw, {"url": url, "sha256": sha(raw)}


def write(name: str, result: dict) -> None:
    target = OUT / (name + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".partial")
    temp.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temp.replace(target)
    logging.info("Published lesson asset %s", target.name)


def ligo() -> None:
    """Read the 32-s public releases documented at https://gwosc.org/events/GW150914/."""
    raw, meta = raw_asset("gw150914-event.json", GW)
    event = next(iter(json.loads(raw)["events"].values()))
    traces, sources = {}, [meta]
    rate, output_rate, window = 4096, 1024, .50
    for detector in ("H1", "L1"):
        descriptor = next(s for s in event["strain"] if s["detector"] == detector and s["duration"] == 32
                          and s["sampling_rate"] == rate and s["format"] == "txt")
        raw, source = raw_asset(f"{detector}-GW150914.txt.gz", descriptor["url"])
        samples = np.loadtxt(io.BytesIO(gzip.decompress(raw)))
        if len(samples) != rate * 32 or not np.isfinite(samples).all():
            raise ValueError(f"Unexpected strain series for {detector}")
        bandpass = butter(4, [35, 250], btype="bandpass", fs=rate, output="sos")
        filtered = resample_poly(sosfiltfilt(bandpass, samples), 1, rate // output_rate)
        peak = round((event["GPS"] - descriptor["GPSstart"]) * output_rate)
        radius = round(window * output_rate)
        traces[detector] = np.round(filtered[peak-radius:peak+radius+1] / 1e-21, 6).tolist()
        sources.append(source)
    # The time origin is tied to the actual decimated sample, including fractional-GPS rounding.
    offset = peak / output_rate + descriptor["GPSstart"] - event["GPS"]
    write("ligo", {"gps": event["GPS"], "rate": output_rate, "start": -window + offset,
                   "scale": 1e-21, "traces": traces, "sources": sources,
                   "credit": "Gravitational Wave Open Science Center, LIGO Scientific Collaboration and Virgo Collaboration"})


def forecasts() -> None:
    """Reduce CC0 GJP year-one records to anonymous first-day aggregate forecasts."""
    ids = {"1001-0", "1008-0", "1011-0"}
    raw, questions_source = raw_asset("gjp-ifps.csv", DATAVERSE + "2917330")
    # The archived question workbook exports legacy Windows punctuation.
    question_text = raw.decode("cp1252", errors="replace")
    questions = {r["ifp_id"]: r for r in csv.DictReader(io.StringIO(question_text, newline="")) if r["ifp_id"] in ids}
    raw, forecasts_source = raw_asset("gjp-survey-yr1.csv", DATAVERSE + "2917351?format=original")
    days = defaultdict(lambda: defaultdict(dict))
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")):
        key = row["ifp_id"]
        if key not in questions or row["answer_option"] != "a":
            continue
        q = questions[key]
        start = datetime.strptime(q["date_start"].split()[0], "%m/%d/%y").date()
        suspend = datetime.strptime(q["date_suspend"].split()[0], "%m/%d/%y").date()
        day = date.fromisoformat(row["fcast_date"])
        if not start <= day < suspend:
            continue
        stamp = (row["timestamp"], int(row["forecast_id"]))
        record = days[key][day].get(row["user_id"])
        if record is None or stamp > record[0]:
            days[key][day][row["user_id"]] = (stamp, float(row["value"]))
    results = []
    for key in sorted(ids):
        q = questions[key]
        assert q["options"] == "(a) Yes, (b) No" and q["outcome"] in ("a", "b")
        day = min(days[key])
        responses = days[key][day].values()
        results.append({"id": key, "question": q["q_text"], "rule": q["q_desc"], "title": q["short_title"],
                        "issued": day.isoformat(), "closed": datetime.strptime(q["date_closed"].split()[0], "%m/%d/%y").date().isoformat(),
                        "p": mean(r[1] for r in responses), "count": len(responses), "outcome": int(q["outcome"] == "a")})
    write("forecast", {"cases": results, "sources": [questions_source, forecasts_source], "license": "CC0 1.0",
                       "credit": "Good Judgment Project, GJP Data, Harvard Dataverse V1, doi:10.7910/DVN/BPCDH5"})


def pathways() -> None:
    """Use the same public bulk query as pyam.iiasa.Connection.query()."""
    # Only this public application's anonymous guest token is used. It is never stored or logged.
    auth = WEB.get("https://api.manager.ece.iiasa.ac.at/legacy/anonym/", timeout=20)
    auth.raise_for_status()
    base = "https://db1.ene.iiasa.ac.at/ar6-public-api/rest/v2.1/runs/bulk/ts"
    runs = [5785, 5944, 5996]
    variables = ["Emissions|CO2", "Primary Energy"]
    filters = dict(regions=["World"], variables=variables, runs=runs, years=[], units=[], timeslices=[])
    raw, source = raw_asset("ar6-runs-5785-5944-5996-v2.json", base, method="POST", json={"filters": filters},
                            headers={"Authorization": "Bearer " + auth.json()})
    result = {}
    for row in json.loads(raw):
        if row["region"] != "World" or row["runId"] not in runs or row["variable"] not in variables or row["version"] != 2:
            raise ValueError("Unexpected AR6 source metadata")
        scenario = result.setdefault(row["runId"], {"model": row["model"], "name": row["scenario"], "run": row["runId"], "series": {}})
        series = scenario["series"].setdefault(row["variable"], {"unit": row["unit"], "points": []})
        series["points"].append([row["year"], row["value"]])
    for scenario in result.values():
        assert set(scenario["series"]) == set(variables)
        for series in scenario["series"].values():
            series["points"].sort()
    assert set(result) == set(runs)
    write("pathways", {"scenarios": [result[r] for r in runs], "query": filters, "sources": [source],
                       "credit": "REMIND-MAgPIE teams and AR6 Scenarios Database v1.1, hosted by IIASA, doi:10.5281/zenodo.7197970"})


def dopamine() -> None:
    """Retain an actual, unmodified CC-BY mouse fluorescence recording figure."""
    raw, metadata = raw_asset("elife-21886.json", "https://api.elifesciences.org/articles/21886")
    article = json.loads(raw)
    assert article["copyright"]["license"] == "CC-BY-4.0"
    url = "https://iiif.elifesciences.org/lax/21886%2Felife-21886-fig3-v2.tif/full/1000,/0/default.jpg"
    raw, source = raw_asset("menegas-fig3.jpg", url)
    assert raw.startswith(b"\xff\xd8")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "menegas-fig3.jpg").write_bytes(raw)
    write("reward", {"figure": "menegas-fig3.jpg", "sources": [metadata, source], "license": "CC BY 4.0",
                     "url": "https://doi.org/10.7554/eLife.21886.013",
                     "credit": "Menegas et al. (2017), eLife 6:e21886, figure 3. Reproduced at reduced resolution under CC BY 4.0."})


def revisions() -> None:
    """Look up the last revision at or before the frozen snapshot time per title."""
    command = "import('./src/lessons/catalog.js').then(m=>console.log(JSON.stringify(m.LESSONS.map(x=>[x.id,x.article]))))"
    titles = json.loads(subprocess.check_output(["node", "-e", command], cwd=ROOT, encoding="utf-8"))
    result = {}
    for key, title in titles:
        params = {"action":"query", "format":"json","formatversion":2,"prop":"revisions","rvprop":"ids|timestamp",
                  "rvlimit":1,"rvstart":"2026-11-01T00:00:00Z","rvdir":"older","redirects":1,"titles":title}
        raw, source = raw_asset(f"wiki-rev-{key}.json", WIKI, params=params)
        page = json.loads(raw)["query"]["pages"][0]
        if page.get("missing") or not page.get("revisions"):
            raise ValueError(f"Missing historical revision for {title}")
        rev = page["revisions"][0]
        result[key] = {"id": page["pageid"], "title": page["title"], "revision": rev["revid"], "timestamp": rev["timestamp"],
                       "url": "https://en.wikipedia.org/w/index.php?oldid=" + str(rev["revid"])}
    write("wikipedia", result)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    runners = dict(ligo=ligo, forecast=forecasts, pathways=pathways, reward=dopamine, wikipedia=revisions)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", nargs="*", help="Optional names: " + ", ".join(runners))
    for name in parser.parse_args().assets or runners:
        runners[name]()
