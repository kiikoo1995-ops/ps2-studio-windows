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


def pe_file_version(data):
    # FILEVERSION in a VS_VERSION_INFO resource, not a string or product label.
    key = "VS_VERSION_INFO".encode("utf-16le") + b"\0\0"
    start = data.find(key)
    if start < 0:
        return None
    pos = (start + len(key) + 3) & ~3
    if pos + 24 > len(data):
        return None
    signature, structure_version, ms, ls = struct.unpack_from("<IIII", data, pos)
    if signature != 0xFEEF04BD or structure_version != 0x00010000:
        return None
    return ".".join(str(x) for x in (ms >> 16, ms & 65535, ls >> 16, ls & 65535))


def pe_imports(data):
    def u16(o):
        return struct.unpack_from("<H", data, o)[0]

    def u32(o):
        return struct.unpack_from("<I", data, o)[0]

    try:
        if data[:2] != b"MZ":
            raise ValueError("not a PE file")
        pe = u32(0x3c)
        if data[pe:pe + 4] != b"PE\0\0":
            raise ValueError("invalid PE signature")
        coff, opt = pe + 4, pe + 24
        is64 = u16(opt) == 0x20b
        if not is64 and u16(opt) != 0x10b:
            raise ValueError("unsupported PE optional header")
        base = struct.unpack_from("<Q" if is64 else "<I", data, opt + (24 if is64 else 28))[0]
        ddbase, secs = opt + (112 if is64 else 96), opt + u16(coff + 16)

        def rva(addr):
            for i in range(u16(coff + 2)):
                size, vaddr, raw_size, raw = struct.unpack_from("<IIII", data, secs + i * 40 + 8)
                if vaddr <= addr < vaddr + max(size, raw_size):
                    return raw + addr - vaddr
            return addr

        imports = []
        for num in (1, 13):
            start, size = struct.unpack_from("<II", data, ddbase + num * 8)
            if not start or not size:
                continue
            start = rva(start)
            step = 20 if num == 1 else 32
            if start < 0 or start + size > len(data):
                raise ValueError("PE import table out of file bounds")
            for p in range(start, start + size, step):
                vals = struct.unpack_from("<" + "I" * (step // 4), data, p)
                if not any(vals):
                    break
                addr = vals[3] if num == 1 else vals[1] if vals[0] & 1 else vals[1] - base
                offset = rva(addr)
                if offset < 0 or offset >= len(data):
                    raise ValueError("invalid PE import name address")
                imports.append(data[offset:data.index(0, offset)].decode("ascii").lower())
        return sorted(set(imports))
    except (struct.error, UnicodeError) as exc:
        raise ValueError(f"malformed PE import table: {exc}") from exc


def qt_sdk_match(path, data, sdk_root, expected_qt):
    prefix = "engine/play/"
    if not path.startswith(prefix) or not path.lower().endswith(".dll"):
        return None
    tail = path[len(prefix):]
    base = PurePosixPath(tail).name
    mandatory = len(PurePosixPath(tail).parts) > 1 or base.startswith("Qt5")
    helper = base.casefold() in {"libegl.dll", "libglesv2.dll", "opengl32sw.dll", "d3dcompiler_47.dll"}
    if not mandatory and not helper:
        return None
    version = pe_file_version(data)
    if mandatory and expected_qt is not None and version != expected_qt:
        raise ValueError(f"{path}: Qt version {version!r}, expected {expected_qt}")
    note = {"file_version": version}
    if sdk_root is not None:
        source = (sdk_root / "plugins" / tail if "/" in tail else sdk_root / "bin" / tail)
        if not source.is_file() or source.stat().st_size != len(data) or sha(source.read_bytes()) != sha(data):
            raise ValueError(f"{path}: binary differs from supplied Qt SDK: {source}")
        note["byte_match"] = True
    return note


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


def scan(data, expected=None, inventory_only=False, qt_root=None, expected_qt=None, expected_python=None):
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
        records, qt_inventory, import_graph = {}, {}, {}
        for path, item in sorted(files.items()):
            entry = z.read(item)
            records[path] = {"size": item.file_size, "sha256": sha(entry)}
            if PurePosixPath(path).suffix.lower() in {".exe", ".dll"}:
                import_graph[path] = pe_imports(entry)
            note = qt_sdk_match(path, entry, qt_root, expected_qt)
            if note is not None:
                qt_inventory[path] = note
        embedded = pyinstaller_entries(z.read(files["PS2Studio.exe"]))
        if expected_python is not None and embedded["python_abi"] != expected_python:
            raise ValueError(f"unmatched Python ABI: {embedded['python_abi']}")
        bad += ["PS2Studio.exe::" + path for path in embedded["entries"] if prohibited(path)]
        if bad:
            raise ValueError(f"prohibited package contents: {', '.join(bad)}")
        binaries = {p for p in files if PurePosixPath(p).suffix.lower() in BINARY}
        binaries.update("PS2Studio.exe::" + p for p,v in embedded["entries"].items()
                        if "stored_sha256" in v)
        blockers = verify_release(z, files, binaries)
        app_local = {p[len("engine/play/"):].casefold() for p in files
                     if p.startswith("engine/play/") and "/" not in p[len("engine/play/"):]}
        missing_vc = sorted({dll for path, imports in import_graph.items()
                             if path.startswith("engine/play/")
                             for dll in imports
                             if dll.startswith(("msvcp", "vcruntime", "concrt")) and dll not in app_local})
        if missing_vc:
            blockers.append("native engine MSVC runtime not app-local: " + ", ".join(missing_vc))
    return {"zip_sha256": digest, "files": records, "pyinstaller": embedded,
            "binaries_to_attribute": sorted(binaries), "qt_sdk_inventory": qt_inventory, "pe_import_graph": import_graph, "release_blockers": blockers,
            "license_gate_passed": not blockers, "inventory_only": inventory_only}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--expected-qt", help="exact PE file version, e.g. 5.15.2.0")
    parser.add_argument("--expected-python", type=int, help="numeric ABI, e.g. 312")
    parser.add_argument("--qt-root", type=Path,
                        help="compare packaged Qt bytes with the installed SDK bin/plugins")
    parser.add_argument("--inventory-only", action="store_true",
                        help="report missing release notices without failing on them")
    args = parser.parse_args()
    try:
        if args.zip.stat().st_size > MAX_MEMBER:
            raise ValueError("archive exceeds inventory limits")
        result = scan(args.zip.read_bytes(), args.expected_sha256, args.inventory_only,
                      args.qt_root, args.expected_qt, args.expected_python)
    except (OSError, ValueError, UnicodeError, zipfile.BadZipFile) as exc:
        print(f"Release audit failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if args.inventory_only or result["license_gate_passed"] else 3


if __name__ == "__main__":
    sys.exit(main())
