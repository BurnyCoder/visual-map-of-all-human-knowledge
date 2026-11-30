"""Verify the public file inventory and the contents of the edition's source archive."""
from collections import Counter
import hashlib
import io
import json
from pathlib import PurePosixPath
import re
from urllib.parse import urlsplit
from zipfile import ZipFile

from knowledge_atlas.corpus_fetch import now
from knowledge_atlas.pack_store import write_json
from knowledge_atlas.publish import READER_INDEXES, REPOSITORY, api_json


MODEL_OR_VECTOR = {".parquet", ".arrow", ".npy", ".npz", ".safetensors", ".onnx",
                   ".faiss", ".pt", ".pth", ".gguf", ".vec", ".fvecs"}
PACK = re.compile(r"atlas/versions/[0-9a-f]+/packs/(" + "|".join(READER_INDEXES) + r")-[0-9]+\.bin")


def public_paths(dataset, commit):
    """Follow Hub pagination within its public dataset tree at the recorded commit."""
    url = f"https://huggingface.co/api/datasets/{dataset}/tree/{commit}"
    params = {"recursive": "true", "limit": 500}
    paths = []
    while url:
        with api_json(url, params) as response:
            paths.extend(row["path"] for row in response.json() if row["type"] == "file")
            url = response.links.get("next", {}).get("url")
        if url and urlsplit(url).hostname != "huggingface.co":
            raise ValueError("Unexpected pagination host")
        params = None
    return sorted(paths)


def classify(paths):
    """Separate the reader's four binary pack types from vector and model artifacts."""
    extensions = Counter()
    pack_types = Counter()
    code_or_docs = []
    unexpected = []
    for path in paths:
        suffix = PurePosixPath(path).suffix.lower()
        extensions[suffix] += 1
        if match := PACK.fullmatch(path):
            pack_types[match.group(1)] += 1
        elif suffix in MODEL_OR_VECTOR or suffix == ".bin":
            unexpected.append(path)
        elif "embedding" in path.lower():
            if suffix in {".md", ".py"}:
                code_or_docs.append(path)
            else:
                unexpected.append(path)
    return {"files": len(paths), "extensions": dict(sorted(extensions.items())),
            "readerPacks": dict(sorted(pack_types.items())), "embeddingCodeOrDocumentation": code_or_docs,
            "unexpectedDataOrWeights": unexpected}


def main():
    """Audit the published bytes and save a receipt independently of local inference files."""
    publisher = json.loads((REPOSITORY / "results/research-publication.json").read_bytes())
    dataset, commit = publisher["dataset"], publisher["commit"]
    paths = public_paths(dataset, commit)
    archive = "research/project-source.zip"
    expected = next(row["sha256"] for row in publisher["files"] if row["path"] == archive)
    with api_json(f"https://huggingface.co/datasets/{dataset}/resolve/{commit}/{archive}") as response:
        payload = response.content
    if hashlib.sha256(payload).hexdigest() != expected or archive not in paths:
        raise ValueError("The public source archive differs from the publication receipt")
    with ZipFile(io.BytesIO(payload)) as zipped:
        archived_paths = sorted(item.filename for item in zipped.infolist() if not item.is_dir())
    public = classify(paths)
    source = classify(archived_paths)
    verified = not (public["unexpectedDataOrWeights"] or source["unexpectedDataOrWeights"])
    write_json(REPOSITORY / "results/hub-content-audit.json", {
        "checkedAt": now(), "dataset": dataset, "commit": commit, "version": publisher["version"],
        "publicTree": public, "sourceArchive": source, "sourceArchiveSHA256": expected,
        "verified": verified,
    })
    if not verified:
        raise ValueError("Unexpected data files in the tree or source archive. See the saved inventory.")
    print(f"Inspected {len(paths)} public files and {len(archived_paths)} archived source files at {commit}")


if __name__ == "__main__":
    main()
