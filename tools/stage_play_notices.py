#!/usr/bin/env python3
"""Stage an exact, reviewed PS2 Studio candidate; never infer license approval."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import sys
import zipfile

from audit_play_package import MAX_MEMBER, members, pe_file_version, scan, sha

SDK_MATCH = "5.15.2.0"
REQ_TOOLCHAIN = {"qt": "5.15.2", "python": "3.12.10", "pyinstaller": "6.22.3"}
REDIST_TERMS = "https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution"
SOURCE_LOCK = "qt-corresponding-source-5.15.2.json"
DYNAMIC_QT = "Qt 5.15.2 x64 MSVC 2019 shared libraries; replace DLLs and plugins together in engine/play with a compatible build."
CRT = {"msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll"}
QT = {
    "qt5core.dll": "qt", "qt5gui.dll": "qt", "qt5svg.dll": "qt", "qt5widgets.dll": "qt",
    "iconengines/qsvgicon.dll": "qt", "platforms/qwindows.dll": "qt",
    "styles/qwindowsvistastyle.dll": "qt", "imageformats/qgif.dll": "qt",
    "imageformats/qicns.dll": "qt", "imageformats/qico.dll": "qt",
    "imageformats/qsvg.dll": "qt", "imageformats/qtga.dll": "qt",
    "imageformats/qwbmp.dll": "qt", "imageformats/qjpeg.dll": "qt-jpeg",
    "imageformats/qtiff.dll": "qt-tiff", "imageformats/qwebp.dll": "qt-webp",
}
EMBEDDED_PY = {
    "python312.dll", "_bz2.pyd", "_decimal.pyd", "_hashlib.pyd", "_lzma.pyd",
    "_socket.pyd", "_tkinter.pyd", "select.pyd", "unicodedata.pyd",
}
# Exact observed UCRT forwarding DLL names. Do not silently attribute new binaries.
UCRT = {
    "ucrtbase.dll", "vcruntime140.dll",
    *{"api-ms-win-core-" + x + ".dll" for x in (
        "console-l1-1-0", "datetime-l1-1-0", "debug-l1-1-0", "errorhandling-l1-1-0",
        "fibers-l1-1-0", "fibers-l1-1-1", "file-l1-1-0", "file-l1-2-0", "file-l2-1-0",
        "handle-l1-1-0", "heap-l1-1-0", "interlocked-l1-1-0", "kernel32-legacy-l1-1-1",
        "libraryloader-l1-1-0", "localization-l1-2-0", "memory-l1-1-0", "namedpipe-l1-1-0",
        "processenvironment-l1-1-0", "processthreads-l1-1-0", "processthreads-l1-1-1",
        "profile-l1-1-0", "rtlsupport-l1-1-0", "string-l1-1-0", "synch-l1-1-0",
        "synch-l1-2-0", "sysinfo-l1-1-0", "sysinfo-l1-2-0", "timezone-l1-1-0", "util-l1-1-0")},
    *{"api-ms-win-crt-" + x + "-l1-1-0.dll" for x in (
        "conio", "convert", "environment", "filesystem", "heap", "locale", "math",
        "process", "runtime", "stdio", "string", "time", "utility")},
}
QT_NOTICES = ("Qt-GPL-3.0.txt", "Qt-LGPL-3.0.txt")
PLAY_CORE = (
    "Play-Framework-LICENSE.txt", "Play-CodeGen-LICENSE.txt",
    "Play-Nuanceur-LICENSE.txt", "Play-libchdr-LICENSE.txt",
    "Play-bzip2-1.0.6-LICENSE.txt", "Play-xxHash-LICENSE.txt",
    "Play-libchdr-LZMA-22.01-LICENSE.txt", "Play-libchdr-zlib-1.2.12-NOTICE.txt",
    "Play-zstd-BSD-LICENSE.txt",
)
EVIDENCE_KEYS = (
    "qt_source_build_match", "qt_replacement_verified", "play_linker_inventory",
    "frozen_runtime_inventory", "microsoft_redist_rights", "microsoft_frozen_runtime_origin",
)


def sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def exact_component(path):
    p = path.casefold()
    if p == "ps2studio.exe":
        return "frontend"
    if p == "engine/play/play.exe":
        return "play"
    if p.startswith("engine/play/"):
        name = p.removeprefix("engine/play/")
        if name in CRT:
            return "msvc"
        if name in QT:
            return QT[name]
    if p.startswith("ps2studio.exe::"):
        p = p.removeprefix("ps2studio.exe::")
        if p in EMBEDDED_PY:
            return "cpython"
        if p in UCRT:
            return "frozen-msvc-ucrt"
        if p == "libcrypto-3.dll":
            return "openssl"
        if p == "tcl86t.dll":
            return "tcl"
        if p == "tk86t.dll":
            return "tk"
        if p == "zlib1.dll":
            return "zlib"
    raise ValueError(f"unreviewed or unrecognized binary: {path}")


def binary_hashes(audit):
    result = {}
    for path in audit["binaries_to_attribute"]:
        if "::" in path:
            inner = path.split("::", 1)[1]
            # Digest of stored (often compressed) CArchive member bytes.
            digest = audit["pyinstaller"]["entries"][inner]["stored_sha256"]
        else:
            digest = audit["files"][path]["sha256"]
        result[path] = digest
    return result


def text_evidence(v, what):
    if not isinstance(v, str) or not v.strip() or v.strip().casefold() in {"todo", "pending", "none", "n/a"}:
        raise ValueError(f"missing reviewed evidence: {what}")
    return v.strip()


def verify_review(audit, review):
    if review.get("candidate_sha256") != audit["zip_sha256"]:
        raise ValueError("review does not match exact pre-staging candidate SHA-256")
    commit = review.get("source_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("review requires a 40-character source commit")
    if review.get("toolchain") != REQ_TOOLCHAIN:
        raise ValueError(f"toolchain must match {REQ_TOOLCHAIN}")
    if not isinstance(review.get("evidence"), dict):
        raise ValueError("missing reviewed evidence object")
    for key in EVIDENCE_KEYS:
        text_evidence(review["evidence"].get(key), key)
    expected = binary_hashes(audit)
    if review.get("binary_sha256") != expected:
        raise ValueError("reviewed inventory/hash map does not match the candidate binaries")
    return {path: exact_component(path) for path in expected}


def verify_crt(z, audit, review, owned):
    files = audit["files"]
    name = "engine/play/MSVC-REDIST.json"
    if name not in files:
        raise ValueError("missing signed-SDK CRT provenance record")
    record = json.loads(z.read(name))
    version = review.get("vc_redist_version")
    if (not isinstance(version, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){2,3}", version)
            or record.get("source") != f"VC/Redist/MSVC/{version}/x64/Microsoft.VC143.CRT"
            or record.get("distribution_terms") != REDIST_TERMS):
        raise ValueError("unmatched Microsoft redist version, official origin, or REDIST terms")
    listed = record.get("files", [])
    if not isinstance(listed, list) or len(listed) != len(CRT):
        raise ValueError("Microsoft redist provenance inventory has wrong file count")
    expected_versions = review.get("vc_redist_file_versions")
    if not isinstance(expected_versions, dict) or set(expected_versions) != CRT:
        raise ValueError("review requires exact PE file versions for the Microsoft runtime quartet")
    seen = set()
    for entry in listed:
        path = "engine/play/" + entry.get("file", "")
        seen.add(entry.get("file"))
        pe_version = entry.get("version")
        if (owned.get(path) != "msvc" or files[path]["sha256"] != entry.get("sha256")
                or not isinstance(pe_version, str) or not re.match(r"[0-9]+\.[0-9]+\.[0-9]+", pe_version)
                or pe_file_version(z.read(path)) != expected_versions.get(entry.get("file"))
                or ".".join(re.findall(r"\d+", pe_version)[:4]) != expected_versions.get(entry.get("file"))
                or "Microsoft Corporation" not in entry.get("publisher", "")
                or not re.fullmatch(r"[A-Fa-f0-9]{40}", entry.get("thumbprint", ""))):
            raise ValueError(f"mismatched Microsoft runtime provenance: {path}")
    if seen != CRT:
        raise ValueError("Microsoft runtime provenance record does not cover required quartet")


def verify_qt_sources(root, source_dir, review):
    record = json.loads((root / "licenses" / SOURCE_LOCK).read_text(encoding="utf-8"))
    prefix = review.get("qt_source_delivery_base")
    if (record.get("qt_version") != REQ_TOOLCHAIN["qt"] or not isinstance(prefix, str)
            or not re.fullmatch(r"https://[^\s/?#]+(?:/[^\s?#]*)?", prefix)):
        raise ValueError("missing HTTPS equivalent-access source location or wrong Qt source lock")
    outputs = {}
    for module in record["modules"]:
        name = PurePosixPath(module["url"]).name
        if name != f"{module['module']}-everywhere-src-5.15.2.tar.xz":
            raise ValueError("unexpected module filename in Qt source lock")
        file = source_dir / name
        if not file.is_file() or sha_file(file) != module["sha256"]:
            raise ValueError(f"missing or unmatched corresponding Qt source bytes: {name}")
        outputs[name] = {"url": prefix.rstrip("/") + "/" + name, "sha256": module["sha256"]}
    if len(outputs) != 3:
        raise ValueError("unexpected incomplete Qt module source set")
    return outputs


def component_map(review, sources):
    def row(ver, origin, notices, review_key=None, **extra):
        return {"version": ver, "origin": origin,
                "review": review["evidence"][review_key] if review_key else review["source_commit"],
                "notices": ["licenses/" + n for n in notices], **extra}

    qt_kwargs = {"needs_corresponding_source": True,
                 "corresponding_source": "See Qt-SOURCE-PACKAGE.json (exact URLs and hashes).",
                 "replacement_instructions": DYNAMIC_QT + " " + review["evidence"]["qt_replacement_verified"]}
    qt_repo = "https://download.qt.io/archive/qt/5.15/5.15.2/submodules/"
    microsoft = ("Microsoft-VC143-CRT-NOTICE.md",)
    play = row("0.70+PS2Studio (0bd77c19)", "https://github.com/jpd002/Play-/tree/0bd77c19fbbdb83e98988fc5b7944dbeee9eee3e",
               PLAY_CORE + tuple(review.get("additional_play_notices", [])), "play_linker_inventory")
    play["notices"].append("engine/play/Play-LICENSE.txt")
    return {
        "frontend": row("0.4.0.dev0 / PyInstaller 6.22.3", "https://github.com/kiikoo1995-ops/ps2-studio-windows/commit/" + review["source_commit"],
                        ("PyInstaller-6.22.3-COPYING.txt",), "frozen_runtime_inventory"),
        "play": play,
        "qt": row("5.15.2", qt_repo, QT_NOTICES, "qt_source_build_match", **qt_kwargs),
        "qt-jpeg": row("5.15.2 / libjpeg-turbo 2.0.5", qt_repo, QT_NOTICES + ("Qt-libjpeg-turbo-2.0.5-LICENSE.txt",), "qt_source_build_match", **qt_kwargs),
        "qt-tiff": row("5.15.2 / libtiff 4.1.0", qt_repo, QT_NOTICES + ("Qt-libtiff-4.1.0-COPYRIGHT.txt",), "qt_source_build_match", **qt_kwargs),
        "qt-webp": row("5.15.2 / libwebp 1.1.0", qt_repo, QT_NOTICES + ("Qt-libwebp-1.1.0-COPYING.txt",), "qt_source_build_match", **qt_kwargs),
        "msvc": row(review["vc_redist_version"], REDIST_TERMS, microsoft, "microsoft_redist_rights"),
        "frozen-msvc-ucrt": row(text_evidence(review.get("frozen_crt_version"), "frozen_crt_version"),
                               "https://learn.microsoft.com/cpp/windows/universal-crt-deployment", microsoft, "microsoft_frozen_runtime_origin"),
        "cpython": row("3.12.10", "https://github.com/python/cpython/tree/v3.12.10", ("CPython-3.12.10-LICENSE.txt", "CPython-bzip2-1.0.8-LICENSE.txt", "CPython-XZ-5.2.5-COPYING.txt",
                         "CPython-XZ-5.2.5-LGPL-2.1.txt", "CPython-libmpdec-NOTICE.txt") + tuple(review.get("additional_python_notices", [])), "frozen_runtime_inventory"),
        "tcl": row("8.6.15", "https://github.com/tcltk/tcl/tree/core-8-6-15", ("Tcl-8.6.15-license.terms",), "frozen_runtime_inventory"),
        "tk": row("8.6.15", "https://github.com/tcltk/tk/tree/core-8-6-15", ("Tk-8.6.15-license.terms",), "frozen_runtime_inventory"),
        "openssl": row("3.0.16", "https://github.com/openssl/openssl/tree/openssl-3.0.16", ("OpenSSL-3.0.16-LICENSE.txt",), "frozen_runtime_inventory"),
        "zlib": row("1.3.1", "https://github.com/madler/zlib/tree/v1.3.1", ("zlib-1.3.1-LICENSE.txt",), "frozen_runtime_inventory"),
    }


def json_bytes(doc):
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def stage(candidate, review, root, sdk, source_dir):
    mode = dict(qt_root=sdk, expected_qt=SDK_MATCH, expected_python=312)
    before = scan(candidate, inventory_only=True, **mode)
    if sha(candidate) != before["zip_sha256"]:
        raise ValueError("pass the inner candidate ZIP, not the GitHub Actions wrapper")
    owner_map = verify_review(before, review)
    if not CRT.issubset({PurePosixPath(p).name for p, c in owner_map.items() if c == "msvc"}):
        raise ValueError("candidate is not self-contained: missing app-local MSVC quartet")
    sources = verify_qt_sources(root, source_dir, review)
    components = component_map(review, sources)
    components = {k: v for k, v in components.items() if k in set(owner_map.values())}
    additions = {"LICENSE": (root / "LICENSE").read_bytes(),
                 "NOTICE.md": (root / "NOTICE.md").read_bytes(),
                 "licenses/Qt-SOURCE-PACKAGE.json": json_bytes(sources),
                 "licenses/THIRD_PARTY.json": json_bytes({
                     "schema": 1, "source_commit": review["source_commit"],
                     "candidate_sha256_before_notices": before["zip_sha256"],
                     "binary_components": owner_map, "binary_sha256": binary_hashes(before), "components": components})}
    for path in sorted({p for c in components.values() for p in c["notices"] if p.startswith("licenses/")}):
        if PurePosixPath(path).parts != ("licenses", PurePosixPath(path).name):
            raise ValueError(f"notice path is not a curated flat license file: {path}")
        additions[path] = (root / path).read_bytes()
    if any(not v for v in additions.values()):
        raise ValueError("refusing empty notice or manifest")
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(candidate)) as incoming, zipfile.ZipFile(out, "w") as archive:
        files = members(incoming)
        verify_crt(incoming, before, review, owner_map)
        for path in sorted(set(additions).intersection(files)):
            present = incoming.read(files[path])
            # Windows checkout changes line endings, not the underlying legal text.
            if (path in {"licenses/THIRD_PARTY.json", "licenses/Qt-SOURCE-PACKAGE.json"}
                    or present.replace(b"\r\n", b"\n") != additions[path].replace(b"\r\n", b"\n")):
                raise ValueError(f"refusing to overwrite preexisting release data: {path}")
            additions[path] = present
        for path in sorted(set(files) | set(additions)):
            info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
            archive.writestr(info, additions[path] if path in additions else incoming.read(files[path]),
                             compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    result = out.getvalue()
    checked = scan(result, **mode)
    if checked["release_blockers"]:
        raise ValueError("post-staging release gate: " + "; ".join(checked["release_blockers"]))
    if binary_hashes(checked) != binary_hashes(before):
        raise ValueError("staging changed packaged binary bytes")
    return result


def draft_review(candidate, sdk):
    audited = scan(candidate, inventory_only=True, qt_root=sdk, expected_qt=SDK_MATCH, expected_python=312)
    if sha(candidate) != audited["zip_sha256"]:
        raise ValueError("pass the inner candidate ZIP, not the GitHub Actions wrapper")
    paths = binary_hashes(audited)
    for path in paths:
        exact_component(path)
    return {
        "candidate_sha256": audited["zip_sha256"], "binary_sha256": paths,
        "source_commit": None, "toolchain": REQ_TOOLCHAIN, "vc_redist_version": None,
        "vc_redist_file_versions": {p: None for p in sorted(CRT)}, "frozen_crt_version": None,
        "qt_source_delivery_base": None, "evidence": {k: None for k in EVIDENCE_KEYS},
        "additional_play_notices": [], "additional_python_notices": [],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--review", type=Path, help="exact reviewed candidate facts; no auto-approval")
    parser.add_argument("--draft-review", type=Path, help="write an unsigned template; never stage notices")
    parser.add_argument("--qt-sdk", type=Path, required=True)
    parser.add_argument("--qt-source-dir", type=Path)
    parser.add_argument("--source-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        if args.candidate.stat().st_size > MAX_MEMBER:
            raise ValueError("candidate exceeds inventory limits")
        candidate = args.candidate.read_bytes()
        if args.draft_review:
            if args.review or args.out or args.qt_source_dir:
                raise ValueError("--draft-review is a separate mode")
            draft = draft_review(candidate, args.qt_sdk)
            with args.draft_review.open("xb") as f:
                f.write(json_bytes(draft))
            print("Unsigned review template created; no package staged.")
            return 0
        if not (args.review and args.qt_source_dir and args.out):
            raise ValueError("staging requires --review, --qt-source-dir, and --out")
        result = stage(candidate, json.loads(args.review.read_text(encoding="utf-8")),
                       args.source_root, args.qt_sdk, args.qt_source_dir)
        with args.out.open("xb") as f:
            f.write(result)
        print(f"{sha(result)}  {args.out}")
        return 0
    except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile) as exc:
        print(f"Release staging refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
