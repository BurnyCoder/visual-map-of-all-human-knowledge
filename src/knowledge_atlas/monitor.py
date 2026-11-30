"""Serve the atlas with live measurements or freeze a status snapshot for Pages.

The loopback server exposes aggregate counts only. It serves browser assets from
the static site and reads the separate bulk directory when a status request arrives.
https://docs.python.org/3/library/http.server.html#http.server.SimpleHTTPRequestHandler
"""
from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit

from .corpus import status
from .corpus_fetch import DEFAULT_ROOT, now
from .pack_store import write_json
from .publish import DATASET


def read_if_present(path):
    return json.loads(path.read_bytes()) if path.is_file() else None


def snapshot(root: Path, results: Path) -> dict:
    """Read real checkpoints, preserving the distinction between absent data and zero."""
    corpus = status(root) if (root/"sources.json").is_file() else None
    packing = read_if_present(root/"pack-work"/"build-progress.json")
    if not (packing and packing.get("sourceComplete") is True and corpus and packing.get("snapshot")==corpus["snapshot"]):
        packing = None
    release = read_if_present(results/"release-http.json")
    published = None
    if release is not None:
        published = {"articles": release["inventory"], "complete": release["complete"],
                     "version": release["version"], "verifiedAt": release.get("checkedAt")}
    checks = {}
    for dataset, name in (("lesson-browser", "Lesson interactions"), ("atlas-browser", "Map journeys")):
        observations = read_if_present(results/f"{dataset}.json")
        if observations is not None:
            rows = observations["cases"] if isinstance(observations, dict) else observations
            checks[name] = {"passed": sum(row["status"] == "pass" for row in rows), "tested": len(rows)}
    evaluation = read_if_present(results/"placement.json")
    review = read_if_present(results/"qualitative-review.json")
    if not (review and evaluation and evaluation.get('version') and review.get('version')==evaluation['version']):
        review = None
    return {"updated": now(), "mode": "published", "corpus": corpus, "packing": packing, "published": published,
            "checks": checks, "evaluation": evaluation, "review":review}


def serve(root: Path, results: Path, site: Path, port: int):
    """Serve the same status schema as Pages while recomputing local progress on demand."""
    class AtlasReader(SimpleHTTPRequestHandler):
        def do_GET(self):
            if urlsplit(self.path).path != "/data/build-status.json":
                return super().do_GET()
            payload = json.dumps({**snapshot(root, results), "mode": "live"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    handler = partial(AtlasReader, directory=str(site.resolve()))
    with ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
        print(f"{now()} Monitoring at http://127.0.0.1:{server.server_port}/#/evaluation", flush=True)
        server.serve_forever()


def publish_checkpoints(root: Path, results: Path, every: int):
    """Refresh the small public status record during this build while preserving immutable map files."""
    output=root/"status"/"build.json"
    log_path=root/"logs"/"publication-status.jsonl"
    log_path.parent.mkdir(parents=True,exist_ok=True)
    while True:
        doc=snapshot(root,results)
        write_json(output,doc)
        result=subprocess.run(["hf","upload",DATASET,str(output),"status/build.json","--type","dataset",
                               "--commit-message","Refresh measured snapshot build progress","-q"],
                              capture_output=True,text=True)
        event={"at":now(),"event":"published" if result.returncode==0 else "retry",
               "bytes":(doc["corpus"] or {}).get("acquired_bytes"),"receipt":(result.stdout or result.stderr).strip()[-500:]}
        with log_path.open("a",encoding="utf-8") as log:
            log.write(json.dumps(event)+"\n")
        print(json.dumps(event),flush=True)
        if every==0:
            result.check_returncode()
            return
        if result.returncode==0 and (doc["published"] or {}).get("complete") and doc['review']:
            return
        time.sleep(every if result.returncode==0 else min(60,every))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--site", type=Path, default=Path("dist"))
    parser.add_argument("--save", type=Path, help="Write a frozen JSON snapshot for the published site")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--publish", action="store_true",help="Publish only the aggregated status JSON on Hugging Face")
    parser.add_argument("--every", type=int, default=0,help="Seconds between public checkpoints, zero for once")
    parser.add_argument("--port", type=int, default=4186)
    args = parser.parse_args()
    if args.every<0:
        parser.error("--every must be nonnegative")
    if args.publish:
        publish_checkpoints(args.root,args.results,args.every)
    elif args.serve:
        serve(args.root, args.results, args.site, args.port)
    elif args.save:
        write_json(args.save, snapshot(args.root, args.results))
    else:
        print(json.dumps(snapshot(args.root, args.results), indent=2))


if __name__ == "__main__":
    main()
