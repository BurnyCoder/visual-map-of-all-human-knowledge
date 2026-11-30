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
from urllib.parse import urlsplit

from .corpus import status
from .corpus_fetch import DEFAULT_ROOT, now
from .pack_store import write_json


def read_if_present(path):
    return json.loads(path.read_bytes()) if path.is_file() else None


def snapshot(root: Path, results: Path) -> dict:
    """Read real checkpoints, preserving the distinction between absent data and zero."""
    corpus = status(root) if (root/"sources.json").is_file() else None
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
    return {"updated": now(), "mode": "published", "corpus": corpus, "published": published,
            "checks": checks, "evaluation": read_if_present(results/"placement.json")}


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--results", type=Path, default=Path("results"))
    parser.add_argument("--site", type=Path, default=Path("dist"))
    parser.add_argument("--save", type=Path, help="Write a frozen JSON snapshot for the published site")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=4186)
    args = parser.parse_args()
    if args.serve:
        serve(args.root, args.results, args.site, args.port)
    elif args.save:
        write_json(args.save, snapshot(args.root, args.results))
    else:
        print(json.dumps(snapshot(args.root, args.results), indent=2))


if __name__ == "__main__":
    main()
