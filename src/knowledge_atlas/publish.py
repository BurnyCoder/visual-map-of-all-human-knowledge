"""Publish audited atlas assets, verify Hub objects and pin the reader to one commit.

The stable pointer is promoted only after its versioned files exist upstream.
The client still uses its previous immutable commit until the probe succeeds.
https://huggingface.co/docs/huggingface_hub/guides/upload
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

import requests

from .corpus_fetch import DEFAULT_ROOT, now
from .pack_store import write_json


DATASET = "BurnyCoder/visual-map-of-all-human-knowledge"
# Use the same four reader indexes for local auditing and the Hub's upload filter.
# https://huggingface.co/docs/huggingface_hub/guides/upload#upload-a-folder
READER_INDEXES = ("cards", "search", "browse", "families")
ASSETS = (
    "manifest.json", "provenance.json", "articles.pmtiles",
    *(f"index/{name}/*.json" for name in READER_INDEXES),
    *(f"packs/{name}-[0-9]*.bin" for name in READER_INDEXES),
)
REPOSITORY = Path(__file__).resolve().parents[2]


def version_files(base):
    """Enumerate only the versioned files consumed by openAtlas and MapLibre."""
    return {path.relative_to(base).as_posix():path for pattern in ASSETS for path in base.glob(pattern) if path.is_file()}


def object_matches(local, metadata):
    """The Hub reports a content SHA-256 for LFS and the Git blob SHA-1 otherwise.

    A Git blob hashes its type and byte length before its content.
    https://git-scm.com/book/en/v2/Git-Internals-Git-Objects
    """
    size=local.stat().st_size
    if metadata["size"]!=size:
        return False
    with local.open("rb") as stream:
        if metadata.get("lfs"):
            return hashlib.file_digest(stream,"sha256").hexdigest()==metadata["lfs"]["oid"]
        sha=hashlib.sha1(f"blob {size}\0".encode("ascii"))
        while piece:=stream.read(1<<20):
            sha.update(piece)
        return sha.hexdigest()==metadata["oid"]


def api_json(url, params=None):
    reply=requests.get(url,params=params,timeout=90)
    reply.raise_for_status()
    return reply


def audit_objects(repo,commit,base,version):
    """Check every published object at the immutable commit, following tree pagination."""
    prefix=f"atlas/versions/{version}/"
    local=version_files(base)
    url=f"https://huggingface.co/api/datasets/{repo}/tree/{commit}/{prefix.rstrip('/')}"
    params={"recursive":"true","limit":500}
    verified=[]
    while url:
        response=api_json(url,params)
        for entry in response.json():
            if entry["type"]!="file":
                continue
            key=entry["path"].removeprefix(prefix)
            if key not in local or not object_matches(local.pop(key),entry):
                raise ValueError(f"Unexpected public file, length or content identity: {entry['path']}")
            verified.append({"file":key,"bytes":entry["size"],"object":entry.get("lfs",{}).get("oid",entry.get("oid"))})
        url=response.links.get("next",{}).get("url")
        if url and urlsplit(url).hostname!="huggingface.co":
            raise ValueError("Unexpected pagination host")
        params=None
    if local:
        raise ValueError(f"Public release missing {len(local)} files, including {next(iter(local))}")
    return sorted(verified,key=lambda item:item["file"])


def upload(repo,local,remote,message,patterns=()):
    command=["hf","upload",repo,str(local),remote,"--type","dataset","--commit-message",message]
    for pattern in patterns:
        command+=["--include",pattern]
    subprocess.run(command,check=True)


def release(args):
    manifest=json.loads((args.release/"manifest.json").read_bytes())
    version=manifest["version"]
    if not re.fullmatch(r"[0-9a-f]{20}",version) or manifest["dataRoot"]!=f"versions/{version}/":
        raise ValueError("Unrecognized release version or root")
    if not manifest["coverage"]["artifactPass"]:
        raise ValueError("The local artifact inventory did not pass")
    full=bool(manifest["complete"])
    edition="snapshot" if full else args.edition
    if not full and edition=="snapshot":
        raise ValueError("The local manifest requires an editorial or partial edition label")
    base=args.release/"versions"/version
    root=f"https://huggingface.co/datasets/{args.dataset}"
    commit=args.audit_commit
    if not commit:
        upload(args.dataset,base,f"atlas/versions/{version}",f"Publish audited atlas version {version}",ASSETS)
        upload(args.dataset,args.release/"manifest.json","atlas/manifest.json",f"Promote atlas version {version}")
        commit=api_json(f"https://huggingface.co/api/datasets/{args.dataset}").json()["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}",commit):
        raise ValueError("The release requires an immutable Hub commit")
    url=f"{root}/resolve/{commit}/atlas/"
    if api_json(url+"manifest.json").json()!=manifest:
        raise ValueError("The remote release pointer differs from the local package")
    files=audit_objects(args.dataset,commit,base,version)
    receipt={"checkedAt":now(),"dataset":args.dataset,"commit":commit,"version":version,"complete":full,
             "articles":manifest["counts"]["articles"],"totalBytes":sum(f["bytes"] for f in files),"files":files}
    write_json(args.receipt,receipt)
    print(f"{now()} Verified {len(files)} public files ({receipt['totalBytes']:,} bytes) at {commit}",flush=True)
    if not args.audit_commit:
        new_pointer={"snapshot":manifest["snapshot"],"url":url,"state":edition,"dataset":root}
        temporary=args.release/"reader-next.json"
        write_json(temporary,new_pointer)
        # Probe through the same JS API that serves the reader before changing the website pointer.
        subprocess.run(["node",str(REPOSITORY/"scripts/check-data-release.mjs"),str(temporary),
                        str(REPOSITORY/"results/release-http.json")],cwd=REPOSITORY,check=True)
        write_json(REPOSITORY/"public/data/release.json",new_pointer)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release",type=Path,default=DEFAULT_ROOT/"release")
    parser.add_argument("--dataset",default=DATASET)
    parser.add_argument("--edition",choices=("editorial","partial","snapshot"),default="partial",help="Label an incomplete release by its observed population")
    parser.add_argument("--receipt",type=Path,default=REPOSITORY/"results/hub-files.json")
    parser.add_argument("--audit-commit",help="Verify an existing published package without changing any remote files")
    release(parser.parse_args())


if __name__=="__main__":
    main()
