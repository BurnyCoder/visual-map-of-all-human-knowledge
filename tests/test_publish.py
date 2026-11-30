"""The release publisher only handles the artifacts read by this atlas edition."""
import hashlib
from knowledge_atlas.publish import object_matches, version_files


def test_remote_object_identity_uses_git_or_lfs_representation(tmp_path):
    local = tmp_path/"manifest.json"
    local.write_bytes(b"abc")
    assert object_matches(local,{"size":3,"oid":hashlib.sha1(b"blob 3\0abc").hexdigest()})
    assert object_matches(local,{"size":3,"lfs":{"oid":hashlib.sha256(b"abc").hexdigest()}})
    assert not object_matches(local,{"size":4,"oid":"other"})


def test_only_reader_artifacts_can_be_published(tmp_path):
    public = {"manifest.json", "articles.pmtiles", "provenance.json"}
    for kind in ("cards", "search", "browse", "families"):
        public.update((f"packs/{kind}-0000.bin", f"index/{kind}/0.json"))
    local_only = {"scratch/other.bin", "unrelated.parquet", "packs/embeddings-0000.bin",
                  "index/embeddings/0.json", "packs/cards-0000.building"}
    for name in public | local_only:
        file=tmp_path/name
        file.parent.mkdir(parents=True,exist_ok=True)
        file.touch()
    assert set(version_files(tmp_path)) == public
