"""Optionally serve repeated reads from byte-verified mirrors of certified source partitions."""

import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from .pack_store import write_json

RESERVE = 5 << 30
CHUNK = 8 << 20


def file_hash(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle,"sha256").hexdigest()


def authority(path, info):
    """Bind a checksum to both the exact source file stamp and its complete publisher receipt."""
    stat = path.stat()
    proof = json.dumps(info,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf8")
    return {"stamp":[stat.st_size,stat.st_mtime_ns],"proof":hashlib.sha256(proof).hexdigest()}


def has_room(directory, required):
    try:
        return shutil.disk_usage(directory).free >= required
    except OSError:
        return False


def existing_mirror(directory, original, digest, size):
    """Always rehash cached bytes before selecting a mirror, including on a resumed build."""
    if not directory or not digest:
        return None
    target = directory/digest/original.name
    try:
        if (target.resolve().is_relative_to(directory) and target.is_file()
            and target.stat().st_size==size and file_hash(target)==digest):
            return target
    except OSError:
        pass
    return None


def discard(handle, temporary):
    """Release only this process's temporary cache file, including after capacity changes."""
    try:
        handle.close()
    except OSError:
        pass
    try:
        temporary.unlink(missing_ok=True)
    except OSError:
        pass


def read_original(path, directory, reserve, known_hash, size):
    """Hash D once on a fresh build while copying optional cache data on that same read."""
    if not directory or not has_room(directory,size+reserve):
        return known_hash or file_hash(path),path
    try:
        spool = tempfile.NamedTemporaryFile(dir=directory,prefix="atlas-",suffix=".part",delete=False)
    except OSError:
        return known_hash or file_hash(path),path
    temporary = Path(spool.name)
    digest = hashlib.sha256()
    copying = True
    try:
        with path.open("rb") as src:
            while chunk := src.read(CHUNK):
                digest.update(chunk)
                if copying:
                    try:
                        if not has_room(directory,reserve+len(chunk)):
                            raise OSError("SSD reserve reached")
                        spool.write(chunk)
                    except OSError:
                        copying = False
                        discard(spool,temporary)
        checksum = digest.hexdigest()
        if known_hash and checksum != known_hash:
            raise ValueError(f"Source bytes changed behind their accepted file stamp: {path.name}")
        try:
            spool.close()
            if copying and file_hash(temporary)==checksum:
                target = directory/checksum/path.name
                if not target.resolve().is_relative_to(directory):
                    return checksum,path
                target.parent.mkdir(parents=True,exist_ok=True)
                temporary.replace(target)
                return checksum,target
        except OSError:
            pass
        return checksum,path
    finally:
        discard(spool,temporary)


def verified_inputs(parts, receipt_path, directory=None, reserve=RESERVE, *, expected=None, log=print):
    """Preserve canonical names and hashes while choosing each source's verified read path."""
    if reserve<0:
        raise ValueError("The source cache needs a nonnegative free-space reserve")
    if directory:
        directory = Path(directory).resolve()
        try:
            directory.mkdir(parents=True,exist_ok=True)
        except OSError:
            directory = None
    try:
        saved = json.loads(receipt_path.read_bytes()) if receipt_path.exists() else {}
    except (OSError,ValueError):
        saved = {}
    paths, hashes, authorities = [], {}, {}
    mirrored = mirrored_bytes = 0
    for original, info in parts:
        stamp = authority(original,info)
        previous = saved.get(str(original),{})
        trusted = (previous.get("stamp")==stamp["stamp"] and previous.get("proof")==stamp["proof"])
        known = previous.get("sha256") if trusted else None
        if not isinstance(known,str) or len(known)!=64 or any(char not in "0123456789abcdef" for char in known):
            known = None
        if expected is not None and known!=expected.get(original.name):
            known = None
        eligible = (info.get("source_audit_pass") is True and info.get("publisher_navigation_checked") is True
                    and info.get("navigation_exact_set_verified") is True)
        location = directory if eligible else None
        size = stamp["stamp"][0]
        selected = existing_mirror(location,original,known,size)
        if selected:
            checksum = known
        else:
            checksum,selected = read_original(original,location,reserve,known,size)
        if expected is not None and expected.get(original.name)!=checksum:
            raise ValueError(f"Source SHA-256 differs from the published release: {original.name}")
        if authority(original,info)!=stamp:
            raise ValueError(f"The certified source changed while being read: {original.name}")
        saved[str(original)] = {**stamp,"sha256":checksum}
        write_json(receipt_path,saved)
        authorities[str(original)] = stamp
        hashes[original.name] = checksum
        paths.append((selected,info))
        if selected!=original:
            mirrored += 1
            mirrored_bytes += size
    if directory:
        log(f"Verified SSD source mirrors for {mirrored}/{len(parts)} partitions ({mirrored_bytes:,} bytes)")
    return paths,hashes,authorities


def check_authorities(parts, recorded):
    current = {str(path):authority(path,info) for path,info in parts}
    if current!=recorded:
        raise ValueError("Certified source stamps or navigation proofs changed during the build")
