from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import stage_play_notices as stage


class Node:
    """Tiny immutable in-memory filesystem for deterministic tests."""
    def __init__(self, data, path=""):
        self.data, self.path = data, path

    def __truediv__(self, name):
        return Node(self.data, (self.path + "/" + name).strip("/"))

    def read_bytes(self):
        if self.path not in self.data:
            raise OSError(self.path)
        return self.data[self.path]

    def read_text(self, encoding):
        return self.read_bytes().decode(encoding)

    def is_file(self):
        return self.path in self.data

    def open(self, mode):
        if mode != "rb":
            raise ValueError(mode)
        return io.BytesIO(self.read_bytes())


def fixture(existing_notice=None):
    root = {"LICENSE": b"MIT", "NOTICE.md": b"Notices"}
    for n in stage.PLAY_CORE + ("PyInstaller-6.22.3-COPYING.txt", "Microsoft-VC143-CRT-NOTICE.md") + stage.QT_NOTICES:
        root["licenses/" + n] = n.encode()
    source = {}
    modules = []
    for module in ("qtbase", "qtsvg", "qtimageformats"):
        name = f"{module}-everywhere-src-5.15.2.tar.xz"
        source[name] = module.encode()
        modules.append({"module": module, "url": "https://example.test/" + name,
                        "sha256": stage.sha(source[name])})
    root["licenses/" + stage.SOURCE_LOCK] = stage.json_bytes({"qt_version": "5.15.2", "modules": modules})
    prefix = "engine/play/"
    data = {"PS2Studio.exe": b"PY", prefix + "Play.exe": b"PE",
            prefix + "Qt5Core.dll": b"Qt", prefix + "Play-LICENSE.txt": b"Play license"}
    data.update({prefix + p: p.encode() for p in stage.CRT})
    record = {"source": "VC/Redist/MSVC/14.44.35208/x64/Microsoft.VC143.CRT",
              "distribution_terms": stage.REDIST_TERMS, "files": [
                  {"file": p, "version": "14.44.35211.0", "sha256": stage.sha(p.encode()),
                   "publisher": "CN=Microsoft Corporation", "thumbprint": "a" * 40}
                  for p in sorted(stage.CRT)]}
    data[prefix + "MSVC-REDIST.json"] = stage.json_bytes(record)
    if existing_notice is not None:
        data["NOTICE.md"] = existing_notice
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        for path, value in data.items():
            archive.writestr(path, value)
    binary_paths = [p for p in sorted(data) if p.lower().endswith((".exe", ".dll"))]

    def audited(payload, **_):
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            files = {path: {"sha256": stage.sha(archive.read(path))} for path in archive.namelist()}
        release_blockers = []
        if "licenses/THIRD_PARTY.json" not in files:
            release_blockers.append("not staged")
        return {"zip_sha256": stage.sha(payload), "binaries_to_attribute": binary_paths,
                "files": files, "release_blockers": release_blockers}

    incoming = content.getvalue()
    review = {"candidate_sha256": stage.sha(incoming), "binary_sha256": stage.binary_hashes(audited(incoming)),
              "source_commit": "b" * 40, "toolchain": stage.REQ_TOOLCHAIN.copy(),
              "vc_redist_version": "14.44.35208", "vc_redist_file_versions": {p: "14.44.35211.0" for p in stage.CRT},
              "frozen_crt_version": "Windows SDK redistributable for CPython x64 3.12.10",
              "qt_source_delivery_base": "https://example.test/downloads/source",
              "evidence": {k: "Controlled test evidence" for k in stage.EVIDENCE_KEYS}}
    return incoming, review, Node(root), Node(source), audited, data


class StageNoticesTests(unittest.TestCase):
    def test_strict_stage_is_reproducible_without_replacing_files(self):
        incoming, review, root, source, audited, data = fixture()
        with patch.object(stage, "scan", audited), patch.object(stage, "pe_file_version", return_value="14.44.35211.0"):
            result = stage.stage(incoming, review, root, None, source)
            self.assertEqual(result, stage.stage(incoming, review, root, None, source))
        with zipfile.ZipFile(io.BytesIO(result)) as archive:
            self.assertEqual(archive.read("LICENSE"), b"MIT")
            self.assertEqual(archive.read("engine/play/Play.exe"), data["engine/play/Play.exe"])
            manifest = json.loads(archive.read("licenses/THIRD_PARTY.json"))
            self.assertEqual(manifest["binary_components"]["engine/play/Play.exe"], "play")
            self.assertEqual(manifest["binary_sha256"], review["binary_sha256"])
            self.assertEqual(manifest["components"]["msvc"]["version"], "14.44.35208")

    def test_identical_internal_notice_is_accepted_but_not_overwritten(self):
        for existing, allowed in ((b"Notices", True), (b"Notices\r\n", False), (b"Mismatched notice", False)):
            with self.subTest(allowed=allowed):
                incoming, review, root, source, audited, _data = fixture(existing)
                with patch.object(stage, "scan", audited), patch.object(stage, "pe_file_version", return_value="14.44.35211.0"):
                    if not allowed:
                        with self.assertRaisesRegex(ValueError, "preexisting release data: NOTICE"):
                            stage.stage(incoming, review, root, None, source)
                    else:
                        result = stage.stage(incoming, review, root, None, source)
                        with zipfile.ZipFile(io.BytesIO(result)) as archive:
                            self.assertEqual(archive.read("NOTICE.md"), existing)

    def test_windows_checkout_line_endings_preserve_unchanged_notice_bytes(self):
        incoming, review, root, source, audited, _data = fixture(b"Notice\r\nline\r\n")
        root.data["NOTICE.md"] = b"Notice\nline\n"
        with patch.object(stage, "scan", audited), patch.object(stage, "pe_file_version", return_value="14.44.35211.0"):
            result = stage.stage(incoming, review, root, None, source)
        with zipfile.ZipFile(io.BytesIO(result)) as archive:
            self.assertEqual(archive.read("NOTICE.md"), b"Notice\r\nline\r\n")

    def test_unknown_binary_and_toolchain_changes_fail_even_if_hashes_match(self):
        incoming, review, *_other, audited, _data = fixture()
        mocked = audited(incoming)
        mocked["binaries_to_attribute"].append("engine/play/mystery.dll")
        mocked["files"]["engine/play/mystery.dll"] = {"sha256": "c" * 64}
        review["binary_sha256"]["engine/play/mystery.dll"] = "c" * 64
        with self.assertRaisesRegex(ValueError, "unrecognized binary"):
            stage.verify_review(mocked, review)
        review["toolchain"]["python"] = "3.13.0"
        with self.assertRaisesRegex(ValueError, "toolchain"):
            stage.verify_review(mocked, review)

    def test_qt_missing_source_and_unreviewed_provenance_fail(self):
        incoming, review, root, source, audited, _data = fixture()
        source.data["qtbase-everywhere-src-5.15.2.tar.xz"] = b"wrong bytes"
        with patch.object(stage, "scan", audited):
            with self.assertRaisesRegex(ValueError, "unmatched corresponding Qt source"):
                stage.stage(incoming, review, root, None, source)
            review["evidence"]["microsoft_redist_rights"] = None
            with self.assertRaisesRegex(ValueError, "microsoft_redist_rights"):
                stage.stage(incoming, review, root, None, source)

    def test_crt_file_version_mismatch_is_not_accepted(self):
        incoming, review, root, source, audited, _data = fixture()
        with patch.object(stage, "scan", audited), patch.object(stage, "pe_file_version", return_value="14.44.00000.0"):
            with self.assertRaisesRegex(ValueError, "mismatched Microsoft runtime provenance"):
                stage.stage(incoming, review, root, None, source)

    def test_draft_does_not_claim_review(self):
        incoming, _review, _root, _source, audited, _data = fixture()
        with patch.object(stage, "scan", audited):
            draft = stage.draft_review(incoming, None)
        self.assertIsNone(draft["source_commit"])
        self.assertTrue(all(v is None for v in draft["evidence"].values()))


if __name__ == "__main__":
    unittest.main()
