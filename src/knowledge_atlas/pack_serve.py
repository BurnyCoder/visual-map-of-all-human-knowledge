"""Serve a local release with the same HTTP byte ranges and CORS used in production."""

import argparse
import mimetypes
import re
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .pack import DATA_HOME


class ReleaseHandler(BaseHTTPRequestHandler):
    """Read-only loopback handler implementing single range reads from the release directory."""

    def __init__(self, *args, directory, **kwargs):
        self.directory = Path(directory).resolve()
        super().__init__(*args, **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Range, If-Match")
        self.send_header("Access-Control-Expose-Headers", "Content-Range, Content-Length, Accept-Ranges, ETag")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.end_headers()

    def do_GET(self):
        self.serve_file(send_body=True)

    def do_HEAD(self):
        self.serve_file(send_body=False)

    def serve_file(self, send_body):
        relative = unquote(urlsplit(self.path).path).lstrip("/")
        path = (self.directory / relative).resolve()
        if not path.is_relative_to(self.directory) or not path.is_file():
            self.send_error(404)
            return
        stat = path.stat()
        size = stat.st_size
        etag = f'"{stat.st_mtime_ns:x}-{size:x}"'
        if self.headers.get("If-Match") not in (None, "*", etag):
            self.send_error(412)
            return
        start, end = 0, size-1
        requested = self.headers.get("Range")
        if requested:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested)
            if match and (match[1] or match[2]):
                if match[1]:
                    start = int(match[1])
                    end = min(end,int(match[2])) if match[2] else end
                else:
                    start = max(0,size-int(match[2]))
            else:
                start = size
            if start>end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
        self.send_response(206 if requested else 200)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("ETag", etag)
        self.send_header("Content-Length", str(end-start+1))
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        if requested:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if send_body:
            try:
                with path.open("rb") as f:
                    f.seek(start)
                    remaining = end-start+1
                    while remaining:
                        data = f.read(min(128<<10,remaining))
                        if not data:
                            break
                        self.wfile.write(data)
                        remaining -= len(data)
            except (ConnectionResetError, BrokenPipeError):
                pass  # A browser can cancel ranges when its viewport changes.


def server(directory, port):
    return ThreadingHTTPServer(("127.0.0.1",port), partial(ReleaseHandler,directory=directory))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=DATA_HOME/"release")
    p.add_argument("--port",type=int,default=8149)
    args=p.parse_args()
    if not (args.root/"manifest.json").is_file():
        p.error(f"Release manifest missing from {args.root}")
    with server(args.root,args.port) as httpd:
        print(f"Serving {args.root} at http://127.0.0.1:{httpd.server_port}/",flush=True)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
