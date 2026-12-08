"""ZIP paper handoff integrity and editable-source consent."""

import base64
import hashlib
import json
import os
import stat
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from mudplot import plot, to_json
from mudplot._bundle_format import spec_record, verify_archive, write_archive
from mudplot._cli_result import MANIFEST_SCHEMA, CliProblem

PNG = "figures/trend/trend.png"
PGF = "figures/trend/trend.pgf"
SIDECAR = "figures/trend/trend-img0.png"
SPEC = "figures/trend/trend.mplot.json"
BIB = "references.bib"
MANIFEST = "manifest.json"
_PNG_DATA = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMB/"
    "6X8ZKkAAAAASUVORK5CYII="
)
_PGF_REF = (
    rb"\pgftext[left,bottom]{\pgfimage[interpolate=true,width=1in,height=1in]"
    rb"{trend-img0.png}}%" + b"\n"
)
_BIB_DATA = b"@article{example,title={An example},year={2026}}\n"


def _file_record(data, role):
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "role": role}


def _members(*, specs, bibliography, include_bib):
    spec = plot({"x": [1, 2], "Δy": [3, 5]}).line("x", "Δy").size(4, 3).spec
    spec.dpi = 120
    raw = to_json(spec).encode("utf-8")
    payloads = {PNG: _PNG_DATA, PGF: _PGF_REF, SIDECAR: _PNG_DATA}
    roles = {PNG: "output", PGF: "output", SIDECAR: "pgf-sidecar"}
    if specs:
        payloads[SPEC] = raw
        roles[SPEC] = "spec"
    if include_bib:
        payloads[BIB] = _BIB_DATA
        roles[BIB] = "bibliography"
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "environment": {
            "python": "3.12.0",
            "system": "Linux",
            "machine": "x86_64",
            "mudplot": "3.0.0",
            "versions": {"numpy": "2.0.0", "matplotlib": "3.8.0", "pillow": "13.0.0"},
        },
        "figures": [
            {
                "id": "trend",
                "formats": ["png", "pgf"],
                "primary_font_sha256": "a" * 64,
                **spec_record(spec, raw),
            },
        ],
        "bibliography": (
            {"sha256": hashlib.sha256(_BIB_DATA).hexdigest(), "included": include_bib}
            if bibliography
            else None
        ),
        "include_specs": specs,
    }
    return payloads, roles, manifest


def _stage(directory, payloads):
    for name, data in payloads.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return directory


@pytest.fixture
def bundle(tmp_path):
    payloads, roles, manifest = _members(
        specs=True, bibliography=True, include_bib=True
    )
    path = tmp_path / "paper.zip"
    write_archive(path, _stage(tmp_path / "source", payloads), manifest, roles)
    return path, payloads, manifest


def _repack(path, payloads, manifest):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in payloads.items():
            archive.writestr(name, data)
        archive.writestr(MANIFEST, json.dumps(manifest))


@pytest.mark.parametrize(
    ("specs", "bibliography", "include_bib"),
    [(False, False, False), (False, True, False), (True, True, True)],
)
def test_bundle_round_trip_has_exact_inventory(
    tmp_path, specs, bibliography, include_bib
):
    members, roles, manifest = _members(
        specs=specs, bibliography=bibliography, include_bib=include_bib
    )
    if not specs:
        members[PGF] = members[PGF].replace(rb"\pgfimage", rb"\includegraphics")
    path = tmp_path / "paper.zip"
    write_archive(path, _stage(tmp_path / "private", members), manifest, roles)
    assert verify_archive(path) == manifest
    with zipfile.ZipFile(path) as archive:
        assert set(archive.namelist()) == {MANIFEST, *members}
        assert {name: archive.read(name) for name in members} == members
    assert manifest["files"] == {
        name: _file_record(data, roles[name]) for name, data in members.items()
    }


def test_archive_is_independent_of_staging_location_mode_and_mtime(tmp_path):
    payloads, roles, manifest = _members(
        specs=True, bibliography=True, include_bib=True
    )
    first = tmp_path / "first.zip"
    second = tmp_path / "second.zip"
    write_archive(first, _stage(tmp_path / "first-root", payloads), manifest, roles)
    other_root = _stage(tmp_path / "another-root", payloads)
    for name in payloads:
        os.utime(other_root / name, (1700000000, 1700000000))
        (other_root / name).chmod(0o600)
    write_archive(second, other_root, manifest, dict(reversed(tuple(roles.items()))))
    assert first.read_bytes() == second.read_bytes()
    with zipfile.ZipFile(second) as archive:
        for member in archive.infolist():
            assert member.date_time == (1980, 1, 1, 0, 0, 0)
            assert member.external_attr >> 16 == stat.S_IFREG | 0o644


def test_spec_provenance_matches_documented_canonical_encodings():
    spec = plot({"x": [1], "hé": ["é"]}).line("x", "hé").size(4, 3).spec
    raw = to_json(spec, indent=4).encode("utf-8")
    canonical = to_json(spec, indent=None, sort_keys=True).encode("utf-8")
    data = json.dumps(spec.data.to_dict(), sort_keys=True, separators=(",", ":"))
    record = spec_record(spec, raw)
    assert record["source_sha256"] == hashlib.sha256(raw).hexdigest()
    assert record["canonical_spec_sha256"] == hashlib.sha256(canonical).hexdigest()
    assert record["data_sha256"] == hashlib.sha256(data.encode("utf-8")).hexdigest()


def test_large_stored_editable_spec_can_be_verified(bundle):
    path, payloads, manifest = bundle
    payloads[SPEC] += b" " * (2 << 20)
    record = _file_record(payloads[SPEC], "spec")
    manifest["figures"][0]["source_sha256"] = record["sha256"]
    manifest["files"][SPEC] = record
    _repack(path, payloads, manifest)
    assert verify_archive(path) == manifest


def test_verify_in_isolated_python_without_render_dependencies(bundle):
    path, _, _ = bundle
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-c",
            """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from mudplot._bundle_format import verify_archive
manifest = verify_archive(Path(sys.argv[2]))
assert manifest['figures'][0]['id'] == 'trend'
assert not {'matplotlib', 'numpy', 'PIL'} & sys.modules.keys()
""",
            str(Path(__file__).resolve().parents[1]),
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_crc_broken_zip_is_content_invalid(bundle):
    path, _, _ = bundle
    with zipfile.ZipFile(path) as archive:
        header = archive.getinfo(PNG).header_offset
    raw = bytearray(path.read_bytes())
    name_len, extra_len = struct.unpack_from("<HH", raw, header + 26)
    raw[header + 30 + name_len + extra_len] ^= 1
    path.write_bytes(raw)
    with pytest.raises(CliProblem, match="CRC") as exc:
        verify_archive(path)
    assert exc.value.invalid


def test_bad_zip_does_not_turn_missing_input_into_content_invalid(tmp_path):
    path = tmp_path / "paper.zip"
    with pytest.raises(FileNotFoundError):
        verify_archive(path)
    path.write_bytes(b"not a ZIP")
    with pytest.raises(CliProblem, match="Invalid bundle ZIP") as exc:
        verify_archive(path)
    assert exc.value.invalid


def test_valid_zip_with_changed_output_still_fails_hash_verification(bundle):
    path, payloads, manifest = bundle
    payloads[PNG] = b"\x00" * len(payloads[PNG])
    _repack(path, payloads, manifest)
    with pytest.raises(CliProblem, match=r"SHA-256 mismatch.*trend\.png"):
        verify_archive(path)


@pytest.mark.parametrize("listed", [False, True])
def test_rejects_extra_members_even_with_valid_digest(bundle, listed):
    path, payloads, manifest = bundle
    name = "figures/trend/trend-img1.png"
    payloads[name] = _PNG_DATA
    if listed:
        manifest["files"][name] = _file_record(payloads[name], "pgf-sidecar")
    _repack(path, payloads, manifest)
    with pytest.raises(CliProblem, match=r"Unexpected.*trend-img1\.png"):
        verify_archive(path)


@pytest.mark.parametrize("omit_record", [False, True])
def test_rejects_missing_sidecar_even_if_manifest_omits_it(bundle, omit_record):
    path, payloads, manifest = bundle
    del payloads[SIDECAR]
    if omit_record:
        del manifest["files"][SIDECAR]
    _repack(path, payloads, manifest)
    with pytest.raises(CliProblem, match=r"Missing.*trend-img0\.png"):
        verify_archive(path)


def test_build_also_rejects_missing_sidecar_before_returning_manifest(tmp_path):
    payloads, roles, manifest = _members(
        specs=False, bibliography=False, include_bib=False
    )
    del payloads[SIDECAR]
    del roles[SIDECAR]
    stage = _stage(tmp_path, payloads)
    with pytest.raises(CliProblem, match=r"Missing.*trend-img0\.png"):
        write_archive(tmp_path / "private.zip", stage, manifest, roles)


@pytest.mark.parametrize(
    "name", [PNG, MANIFEST, "FIGURES/TREND/TREND.PNG", "MANIFEST.JSON"]
)
def test_rejects_duplicate_and_case_colliding_zip_members(bundle, name):
    path, _, _ = bundle
    with zipfile.ZipFile(path, "a") as archive:
        if name in archive.namelist():
            with pytest.warns(UserWarning, match="Duplicate name"):
                archive.writestr(name, b"second copy")
        else:
            archive.writestr(name, b"case collision")
    with pytest.raises(CliProblem, match="Duplicate or case-colliding"):
        verify_archive(path)


@pytest.mark.parametrize(
    "name", ["../secret", "/absolute", "figures\\trend", "figures/nul"]
)
def test_rejects_unsafe_names_without_extracting(bundle, name):
    path, _, _ = bundle
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr(name, b"unsafe")
    with pytest.raises(CliProblem, match="Unsafe bundle member"):
        verify_archive(path)


@pytest.mark.parametrize("kind", [stat.S_IFLNK, stat.S_IFDIR, stat.S_IFIFO])
def test_rejects_nonregular_files_even_when_known_member_path(bundle, kind):
    path, payloads, manifest = bundle
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in payloads.items():
            info = zipfile.ZipInfo(name)
            if name == PNG:
                info.create_system = 3
                info.external_attr = (kind | 0o644) << 16
            archive.writestr(info, data)
        archive.writestr(MANIFEST, json.dumps(manifest))
    with pytest.raises(CliProblem, match="not a regular file"):
        verify_archive(path)


def test_rejects_local_header_encryption_flag(bundle):
    path, _, _ = bundle
    with zipfile.ZipFile(path) as archive:
        offset = archive.getinfo(PNG).header_offset
    raw = bytearray(path.read_bytes())
    raw[offset + 6] |= 1
    path.write_bytes(raw)
    with pytest.raises(CliProblem, match="Inconsistent ZIP header"):
        verify_archive(path)


def test_rejects_unsupported_compression(bundle):
    path, payloads, manifest = bundle
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in payloads.items():
            method = zipfile.ZIP_BZIP2 if name == PNG else zipfile.ZIP_STORED
            archive.writestr(name, data, compress_type=method)
        archive.writestr(MANIFEST, json.dumps(manifest))
    with pytest.raises(CliProblem, match="Unsupported compression"):
        verify_archive(path)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("canonical_spec_sha256", "0" * 64),
        ("data_sha256", "0" * 64),
        ("size_inches", [4, 4]),
        ("dpi", 121),
    ],
)
def test_verifies_semantic_fields_against_embedded_spec(bundle, key, value):
    path, payloads, manifest = bundle
    manifest["figures"][0][key] = value
    _repack(path, payloads, manifest)
    with pytest.raises(CliProblem, match=f"Editable spec.*{key}"):
        verify_archive(path)


def test_unknown_field_is_rejected_in_embedded_spec_even_if_byte_hash_agrees(bundle):
    path, payloads, manifest = bundle
    document = json.loads(payloads[SPEC])
    document["future_spec_field"] = True
    payloads[SPEC] = json.dumps(document).encode()
    files = manifest["files"]
    files[SPEC] = _file_record(payloads[SPEC], "spec")
    manifest["figures"][0]["source_sha256"] = files[SPEC]["sha256"]
    _repack(path, payloads, manifest)
    with pytest.raises(CliProblem, match=r"Invalid editable spec.*future_spec_field"):
        verify_archive(path)


def test_rejects_forged_bibliography_digest(bundle):
    path, payloads, manifest = bundle
    manifest["bibliography"]["sha256"] = "0" * 64
    _repack(path, payloads, manifest)
    with pytest.raises(CliProblem, match="Bibliography SHA-256"):
        verify_archive(path)


@pytest.mark.parametrize(
    "bibliography", [None, {"included": False, "sha256": "0" * 64}]
)
def test_rejects_listed_bibliography_without_inclusion_consent(bundle, bibliography):
    path, payloads, manifest = bundle
    manifest["bibliography"] = bibliography
    _repack(path, payloads, manifest)
    message = r"Unexpected bundle member 'references\.bib'"
    with pytest.raises(CliProblem, match=message) as exc:
        verify_archive(path)
    assert exc.value.invalid
    assert exc.value.code == "invalid-bundle"


@pytest.mark.parametrize("value", ["Duplicate figure ID", "Duplicate figure format"])
def test_rejects_duplicate_figure_ids_and_formats(bundle, value):
    path, payloads, manifest = bundle
    if value.endswith("ID"):
        manifest["figures"].extend(manifest["figures"][:1])
    else:
        manifest["figures"][0]["formats"].append("pgf")
    _repack(path, payloads, manifest)
    with pytest.raises(CliProblem, match=value):
        verify_archive(path)


def test_manifest_size_is_checked_before_decompression(tmp_path):
    path = tmp_path / "paper.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST, b" " * ((2 << 20) + 1))
    with pytest.raises(CliProblem, match=r"Invalid size.*manifest\.json"):
        verify_archive(path)
