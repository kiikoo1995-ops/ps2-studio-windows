#!/usr/bin/env python3
"""Inventory a PS2 Studio candidate without extracting or executing it."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import struct
import sys
import zipfile

MAGIC = b"MEI\014\013\012\013\016"
COOKIE = struct.Struct("!8sIIII64s")
ENTRY = struct.Struct("!IIIIBc")
MAX_MEMBER = 256 * 1024 * 1024
MAX_TOTAL = 512 * 1024 * 1024
BINARY = {".exe", ".dll", ".pyd", ".so", ".dylib"}
FORBIDDEN = {".iso", ".bin", ".cue", ".chd", ".cso", ".zso", ".rom", ".elf", ".nrg", ".img", ".mds", ".mdf"}
REQUIRED = {"PS2Studio.exe", "engine/play/Play.exe", "engine/play/Play-LICENSE.txt"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalize(name):
    name = name.replace("\\", "/").rstrip("/")
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ":" in name or "\x00" in name:
        raise ValueError(f"unsafe member: {name!r}")
    if any(part in {"", ".", ".."} for part in name.split("/")):
        raise ValueError(f"unsafe member: {name!r}")
    return name


def members(z):
    files, seen = {}, set()
    sizes = 0
    for item in z.infolist():
        name = normalize(item.filename)
        folded = name.casefold()
        if folded in seen:
            raise ValueError(f"duplicate member: {name}")
        seen.add(folded)
        if item.is_dir():
            continue
        if (item.external_attr >> 16) & 0o170000 == 0o120000:
            raise ValueError(f"symlink member: {name}")
        sizes += item.file_size
        if item.file_size > MAX_MEMBER or sizes > MAX_TOTAL:
            raise ValueError("archive exceeds inventory limits")
        files[name] = item
    return files


def pyinstaller_entries(exe):
    i = exe.rfind(MAGIC)
    if i < 0 or i + COOKIE.size > len(exe):
        raise ValueError("missing PyInstaller archive")
    _, archive_size, offset, toc_size, version, library = COOKIE.unpack_from(exe, i)
    start = i + COOKIE.size - archive_size
    p, end = start + offset, start + offset + toc_size
    if not (0 <= start <= p < end <= i):
        raise ValueError("invalid PyInstaller archive bounds")
    paths = {}
    seen = set()
    while p < end:
        if p + ENTRY.size > end:
            raise ValueError("truncated PyInstaller entry")
        size, dataoff, compressed_size, unpacked_size, packed, kind = ENTRY.unpack_from(exe, p)
        if not (ENTRY.size < size <= end - p and start <= start + dataoff <= p
                and start + dataoff + compressed_size <= start + offset):
            raise ValueError("invalid PyInstaller entry bounds")
        name = normalize(exe[p + ENTRY.size:p + size].rstrip(b"\0").decode("utf-8"))
        p += size
        if name.casefold() in seen:
            raise ValueError(f"duplicate PyInstaller entry: {name}")
        seen.add(name.casefold())
        entry = {"type": kind.decode("ascii"), "size": unpacked_size}
        if PurePosixPath(name).suffix.lower() in BINARY:
            entry["stored_sha256"] = sha(exe[start + dataoff:start + dataoff + compressed_size])
            entry["compressed"] = bool(packed)
        paths[name] = entry
    return {"python_abi": version, "python_library": library.rstrip(b"\0").decode("ascii"),
            "entries": paths}


def prohibited(name):
    path = PurePosixPath(name)
    return (path.suffix.lower() in FORBIDDEN or
            any("pcsx2" in part.casefold() for part in path.parts) or
            any(part.casefold() == "bios" for part in path.parts))


def mtype(value, key):
    result = value.get(key)
    if not isinstance(result, dict):
        raise ValueError(f"metadata field {key!r} must be an object")
    return result


def verify_release(z, files, binaries):
    errors = []
    for path in ("LICENSE", "NOTICE.md", "licenses/THIRD_PARTY.json"):
        if path not in files:
            errors.append(f"required release file absent: {path}")
    if "licenses/THIRD_PARTY.json" not in files:
        return errors
    manifest = json.loads(z.read(files["licenses/THIRD_PARTY.json"]))
    owners, components = mtype(manifest, "binary_components"), mtype(manifest, "components")
    if set(owners) != binaries:
        for missing in sorted(binaries - set(owners)):
            errors.append(f"binary has no component attribution: {missing}")
        for extra in sorted(set(owners) - binaries):
            errors.append(f"manifest refers to absent binary: {extra}")
    for path, component in owners.items():
        if not isinstance(component, str) or component not in components:
            errors.append(f"unknown component for {path}")
    for name, details in components.items():
        if not isinstance(details, dict):
            errors.append(f"invalid component metadata: {name}")
            continue
        for key in ("version", "origin", "review"):
            if not isinstance(details.get(key), str) or not details[key].strip():
                errors.append(f"{name}: missing {key}")
        notices = details.get("notices")
        if not isinstance(notices, list) or not notices:
            errors.append(f"{name}: notices not identified")
        else:
            for path in notices:
                if not isinstance(path, str) or path not in files:
                    errors.append(f"{name}: included notice missing: {path}")
                elif not path.startswith("licenses/") and path != "engine/play/Play-LICENSE.txt":
                    errors.append(f"{name}: unexpected notice path: {path}")
                elif files[path].file_size == 0:
                    errors.append(f"{name}: empty notice: {path}")
        if details.get("needs_corresponding_source") is True:
            for key in ("corresponding_source", "replacement_instructions"):
                if not isinstance(details.get(key), str) or not details[key].strip():
                    errors.append(f"{name}: {key} not documented")
    return errors


def scan(data, expected=None, inventory_only=False):
    if len(data) > MAX_MEMBER:
        raise ValueError("archive exceeds inventory limits")
    with zipfile.ZipFile(io.BytesIO(data)) as wrapper:
        outer = members(wrapper)
        if not REQUIRED.issubset(outer):
            nested = [n for n in outer if PurePosixPath(n).name == "PS2Studio-Play-internal.zip"]
            if len(nested) == 1:
                data = wrapper.read(outer[nested[0]])
    digest = sha(data)
    if expected is not None and digest != expected.lower():
        raise ValueError(f"SHA-256 mismatch: {digest}")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        files = members(z)
        missing = REQUIRED - set(files)
        if missing:
            raise ValueError(f"required candidate files absent: {', '.join(sorted(missing))}")
        bad = sorted(path for path in files if prohibited(path))
        records = {path: {"size": item.file_size, "sha256": sha(z.read(item))}
                   for path, item in sorted(files.items())}
        embedded = pyinstaller_entries(z.read(files["PS2Studio.exe"]))
        bad += ["PS2Studio.exe::" + path for path in embedded["entries"] if prohibited(path)]
        if bad:
            raise ValueError(f"prohibited package contents: {', '.join(bad)}")
        binaries = {p for p in files if PurePosixPath(p).suffix.lower() in BINARY}
        binaries.update("PS2Studio.exe::" + p for p,v in embedded["entries"].items()
                        if "stored_sha256" in v)
        blockers = verify_release(z, files, binaries)
    return {"zip_sha256": digest, "files": records, "pyinstaller": embedded,
            "binaries_to_attribute": sorted(binaries), "release_blockers": blockers,
            "license_gate_passed": not blockers, "inventory_only": inventory_only}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--inventory-only", action="store_true",
                        help="report missing release notices without failing on them")
    args = parser.parse_args()
    try:
        if args.zip.stat().st_size > MAX_MEMBER:
            raise ValueError("archive exceeds inventory limits")
        result = scan(args.zip.read_bytes(), args.expected_sha256, args.inventory_only)
    except (OSError, ValueError, UnicodeError, zipfile.BadZipFile) as exc:
        print(f"Release audit failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if args.inventory_only or result["license_gate_passed"] else 3


if __name__ == "__main__":
    sys.exit(main())
