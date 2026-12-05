"""Paper bundle ZIP format. Verification checks consistency, not authenticity."""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import stat
import struct
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path

from ._cli_result import FORMATS, MANIFEST_SCHEMA, CliProblem
from .io import _loads_json, from_json, to_json
from .spec import SPEC_VERSION, FigureSpec

_MANIFEST = "manifest.json"
_BIBLIOGRAPHY = "references.bib"
_CHUNK = 1 << 20
_MAX_DIRECTORY = 2 << 20
_MAX_MANIFEST = 2 << 20
_MAX_SPEC = 32 << 20
_MAX_MEMBER = 256 << 20  # Enough for a 40 MP RGBA image, including PNG overhead.
_MAX_TOTAL = 2 << 30
_MAX_MEMBERS = 4096
_FORMAT_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_RESERVED_NAMES = {
    "aux",
    "con",
    "nul",
    "prn",
    *(f"{prefix}{n}" for prefix in ("com", "lpt") for n in range(1, 10)),
}
_PATH_PART = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_ENV_VALUE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+!-]{0,127}")
_LOCAL_HEADER = struct.Struct("<4s5H3I2H")
_ENCRYPTION = 0x2041  # ZIP encryption, strong encryption, masked header values.
_PGF_IMAGE = re.compile(
    rb"^\\pgftext\[left,bottom\]\{\\(?:includegraphics|pgfimage)"
    rb"\[[^\]\r\n]*\]\{([^}\r\n]+)\}\}"
)
_SPEC_FIELDS = {
    "source_sha256",
    "canonical_spec_sha256",
    "data_sha256",
    "spec_version",
    "size_inches",
    "dpi",
}


def _invalid(message: str) -> CliProblem:
    return CliProblem("invalid-bundle", message, invalid=True)


def check_id(value: object) -> str:
    if (
        not isinstance(value, str)
        or not _FORMAT_ID.fullmatch(value)
        or value in _RESERVED_NAMES
    ):
        raise _invalid(
            "Invalid figure ID: use 1-64 lowercase ASCII letters, digits or hyphens, "
            "start with a letter or digit, and avoid Windows device names."
        )
    return value


def check_formats(value: object) -> list[str]:
    if (
        not isinstance(value, list)
        or not value
        or any(not isinstance(fmt, str) or fmt not in FORMATS for fmt in value)
    ):
        formats = ", ".join(FORMATS)
        raise _invalid(f"Figure formats must be a nonempty list of {formats}.")
    if len(set(value)) != len(value):
        raise _invalid("Duplicate figure format in bundle.")
    return value


def spec_record(spec: FigureSpec, raw: bytes) -> dict:
    """Use the canonical spec and compact data encodings from output provenance."""
    canonical_sha256 = hashlib.sha256(
        to_json(spec, indent=None, sort_keys=True).encode("utf-8")
    ).hexdigest()
    data_sha256 = hashlib.sha256(
        json.dumps(spec.data.to_dict(), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "canonical_spec_sha256": canonical_sha256,
        "data_sha256": data_sha256,
        "spec_version": spec.version,
        "size_inches": list(spec.size),
        "dpi": spec.dpi,
    }


def _fields(value: object, expected: set[str], label: str) -> dict:
    if not isinstance(value, dict) or value.keys() != expected:
        fields = ", ".join(sorted(expected))
        raise _invalid(f"Invalid fields in {label}; expected {fields}.")
    return value


def _check_digest(value: object, label: str) -> None:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise _invalid(f"Invalid SHA-256 in {label}.")


def _spec_member_name(figure_id: str) -> str:
    return f"figures/{figure_id}/{figure_id}.mplot.json"


def _manifest_members(manifest: dict) -> tuple[dict[str, str], dict[str, dict]]:
    _fields(
        manifest,
        {"schema", "environment", "figures", "bibliography", "include_specs", "files"},
        "bundle manifest",
    )
    if manifest["schema"] != MANIFEST_SCHEMA:
        raise _invalid("Unsupported bundle manifest schema.")
    environment = _fields(
        manifest["environment"],
        {"python", "system", "machine", "mudplot", "versions"},
        "bundle environment",
    )
    versions = _fields(
        environment["versions"], {"numpy", "matplotlib", "pillow"}, "library versions"
    )
    for key, value in {**environment, **versions}.items():
        if key != "versions" and (
            not isinstance(value, str) or not _ENV_VALUE.fullmatch(value)
        ):
            raise _invalid(f"Invalid bundle environment value for {key}.")
    if type(manifest["include_specs"]) is not bool:
        raise _invalid("The bundle's include_specs must be a boolean.")
    figures = manifest["figures"]
    if not isinstance(figures, list) or not figures or len(figures) >= _MAX_MEMBERS:
        raise _invalid("Expected a nonempty, bounded list of bundle figures.")
    expected = {}
    specs = {}
    ids = set()
    for figure in figures:
        _fields(
            figure, {"id", "formats", "primary_font_sha256"} | _SPEC_FIELDS, "figure"
        )
        figure_id = check_id(figure["id"])
        if figure_id in ids:
            raise _invalid(f"Duplicate figure ID {figure_id!r}.")
        ids.add(figure_id)
        formats = check_formats(figure["formats"])
        for key in ("source", "canonical_spec", "data", "primary_font"):
            _check_digest(figure[f"{key}_sha256"], f"{figure_id} {key}")
        if figure["spec_version"] != SPEC_VERSION:
            raise _invalid(f"Unsupported FigureSpec version for {figure_id!r}.")
        size = figure["size_inches"]
        dpi = figure["dpi"]
        if (
            not isinstance(size, list)
            or len(size) != 2
            or any(
                type(value) not in (int, float)
                or value <= 0
                or (type(value) is float and not math.isfinite(value))
                for value in size
            )
            or type(dpi) is not int
            or dpi <= 0
        ):
            raise _invalid(f"Invalid physical size or DPI for figure {figure_id!r}.")
        stem = f"figures/{figure_id}/{figure_id}"
        expected.update({f"{stem}.{fmt}": "output" for fmt in formats})
        if manifest["include_specs"]:
            name = _spec_member_name(figure_id)
            expected[name] = "spec"
            specs[name] = figure
    bibliography = manifest["bibliography"]
    if bibliography is not None:
        _fields(bibliography, {"included", "sha256"}, "bibliography")
        _check_digest(bibliography["sha256"], "bibliography")
        if type(bibliography["included"]) is not bool:
            raise _invalid("The bibliography's included flag must be a boolean.")
        if bibliography["included"]:
            expected[_BIBLIOGRAPHY] = "bibliography"
    return expected, specs


def _check_names(names) -> None:
    seen = set()
    for name in names:
        if (
            not isinstance(name, str)
            or len(name) > 256
            or any(
                not _PATH_PART.fullmatch(part)
                or part.split(".", 1)[0].lower() in _RESERVED_NAMES
                for part in name.split("/")
            )
        ):
            raise _invalid(f"Unsafe bundle member name {name!r}.")
        key = name.lower()
        if key in seen:
            raise _invalid(f"Duplicate or case-colliding bundle member {name!r}.")
        seen.add(key)


def _check_roles(roles: dict, expected: dict, *, exact: bool = False) -> None:
    if missing := expected.keys() - roles.keys():
        raise _invalid(f"Missing bundle member {min(missing)!r}.")
    if exact and (extra := roles.keys() - expected.keys()):
        raise _invalid(f"Unexpected bundle member {min(extra)!r}.")
    for name, role in expected.items():
        if roles[name] != role:
            raise _invalid(f"Unexpected role for member {name!r}; expected {role}.")


def _member_size_limit(name: str) -> int:
    if name == _MANIFEST:
        return _MAX_MANIFEST
    if name.endswith(".mplot.json"):
        return _MAX_SPEC
    return _MAX_MEMBER


def _check_size(name: str, size: int) -> None:
    limit = _member_size_limit(name)
    if type(size) is not int or not 0 <= size <= limit:
        raise _invalid(f"Invalid size for member {name!r}; limit is {limit} bytes.")


def _source_read_bound(name: str, total: int) -> int:
    # Allow one sentinel byte to distinguish an exact fit from a growing source.
    return min(_member_size_limit(name), _MAX_TOTAL - total) + 1


def _check_total(size: int) -> None:
    if size > _MAX_TOTAL:
        raise _invalid(f"Bundle exceeds the {_MAX_TOTAL}-byte uncompressed size limit.")


def _check_count(count: int) -> None:
    if count > _MAX_MEMBERS:
        raise _invalid(f"Bundle exceeds the {_MAX_MEMBERS}-member limit.")


def _stream_member(source, name: str, size: int, target=None) -> tuple[str, set[str]]:
    # Look only for Matplotlib's sidecar commands, not arbitrary TeX. Limit each
    # read even if a PGF file has a very long line. The emitted commands are short.
    pgf = name.endswith(".pgf")
    reader = source.readline if pgf else source.read
    if pgf:
        directory, _, stem = name.removesuffix(".pgf").rpartition("/")
        image_name = re.compile(
            re.escape(stem.encode()) + rb"-img(?:0|[1-9][0-9]*)\.png"
        )
    digest = hashlib.sha256()
    references = set()
    read = 0
    line_start = True
    while chunk := reader(_CHUNK):
        read += len(chunk)
        if read > size:
            raise _invalid(f"Size mismatch for bundle member {name!r}.")
        digest.update(chunk)
        if target is not None:
            target.write(chunk)
        if pgf:
            if line_start and (match := _PGF_IMAGE.match(chunk)):
                image = match[1]
                if len(directory) + len(image) >= 256 or not image_name.fullmatch(
                    image
                ):
                    raise _invalid(f"Unexpected image reference in {name!r}.")
                references.add(f"{directory}/{image.decode('ascii')}")
                _check_count(len(references))
            line_start = chunk.endswith(b"\n")
    if read != size:
        raise _invalid(f"Size mismatch for bundle member {name!r}.")
    return digest.hexdigest(), references


def _process_members(
    roles: dict[str, str],
    expected: dict[str, str],
    process: Callable[[str], set[str]],
) -> None:
    # Derive the sidecars before accepting the inventory or reading large images.
    pgfs = {name for name in expected if name.endswith(".pgf")}
    sidecars = set()
    for name in sorted(pgfs):
        sidecars.update(process(name))
        _check_count(len(expected) + len(sidecars) + 1)
    expected.update(dict.fromkeys(sidecars, "pgf-sidecar"))
    _check_roles(roles, expected, exact=True)
    for name in sorted(expected.keys() - pgfs):
        process(name)


def _check_source_digests(manifest: dict, files: dict, specs: dict[str, dict]) -> None:
    for name, figure in specs.items():
        if files[name]["sha256"] != figure["source_sha256"]:
            raise _invalid(f"Source SHA-256 mismatch for {name!r}.")
    bibliography = manifest["bibliography"]
    if (
        bibliography is not None
        and bibliography["included"]
        and files[_BIBLIOGRAPHY]["sha256"] != bibliography["sha256"]
    ):
        raise _invalid("Bibliography SHA-256 does not match the included bibliography.")


def _zip_info(name: str, size: int) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3  # UNIX file type and permissions, even on Windows.
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    info.file_size = size
    if not name.endswith((".png", ".pdf")):
        info.compress_type = zipfile.ZIP_DEFLATED
    return info


def write_archive(
    destination: Path, root: Path, manifest: dict, roles: dict[str, str]
) -> None:
    """Write a deterministic ZIP to a private destination and register its files."""
    document = {**manifest, "files": {}}
    expected, specs = _manifest_members(document)
    files = document["files"]
    _check_count(len(roles) + 1)
    _check_names([_MANIFEST, *roles])
    _check_roles(roles, expected)
    root = root.resolve()
    total = 0
    with zipfile.ZipFile(destination, "w") as archive:

        def write_member(name: str) -> set[str]:
            nonlocal total
            path = root / name
            metadata = path.lstat()
            if (
                not stat.S_ISREG(metadata.st_mode)
                or path.parent.resolve() != path.parent
            ):
                raise _invalid(f"Staged bundle member {name!r} is not a regular file.")
            size = metadata.st_size
            _check_size(name, size)
            total += size
            _check_total(total)
            with (
                path.open("rb") as source,
                archive.open(_zip_info(name, size), "w") as target,
            ):
                digest, references = _stream_member(source, name, size, target)
            files[name] = {"size": size, "sha256": digest, "role": roles[name]}
            return references

        _process_members(roles, expected, write_member)
        _check_source_digests(document, files, specs)
        raw = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode("utf-8")
        _check_size(_MANIFEST, len(raw))
        _check_total(total + len(raw))
        archive.writestr(_zip_info(_MANIFEST, len(raw)), raw)
    manifest["files"] = files


class _ZipInput(io.BufferedReader):
    """Bound zipfile's eager central-directory read before it allocates memory."""

    def read(self, size: int | None = -1, /) -> bytes:
        if size is not None and size > _MAX_DIRECTORY:
            raise _invalid("Bundle ZIP directory exceeds the size limit.")
        if size is None or size < 0:
            # Older Python versions use read() for the ZIP comment at EOF.
            data = super().read(_MAX_DIRECTORY + 1)
            if len(data) > _MAX_DIRECTORY:
                raise _invalid("Bundle ZIP directory exceeds the size limit.")
            return data
        return super().read(size)


def _zip_infos(
    archive: zipfile.ZipFile, source: _ZipInput
) -> dict[str, zipfile.ZipInfo]:
    infos = archive.infolist()
    _check_count(len(infos))
    _check_names(info.orig_filename for info in infos)
    total = 0
    offsets = set()
    for info in infos:
        name = info.orig_filename
        if info.filename != name:
            raise _invalid(f"Unsafe alias for bundle member {name!r}.")
        kind = stat.S_IFMT(info.external_attr >> 16)
        if kind not in (0, stat.S_IFREG) or info.external_attr & 0x58:
            raise _invalid(f"Bundle member {name!r} is not a regular file.")
        if info.flag_bits & _ENCRYPTION:
            raise _invalid(f"Encrypted bundle member {name!r} is not supported.")
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise _invalid(f"Unsupported compression for bundle member {name!r}.")
        _check_size(name, info.file_size)
        if info.compress_type == zipfile.ZIP_STORED and (
            info.compress_size != info.file_size
        ):
            raise _invalid(f"Size mismatch for stored bundle member {name!r}.")
        # Allow DEFLATE expansion, but not arbitrary amounts of packed data
        # when the claimed unpacked size is small.
        if info.compress_size > info.file_size + info.file_size // 512 + 64:
            raise _invalid(f"Excessive compressed size for bundle member {name!r}.")
        total += info.file_size
        _check_total(total)
        if info.header_offset < 0 or info.header_offset in offsets:
            raise _invalid(f"Invalid or overlapping ZIP header for {name!r}.")
        offsets.add(info.header_offset)
        source.seek(info.header_offset)
        header = source.read(_LOCAL_HEADER.size)
        if len(header) != _LOCAL_HEADER.size:
            raise _invalid(f"Truncated ZIP header for {name!r}.")
        signature, _, flags, method, _, _, crc, packed, size, _, _ = (
            _LOCAL_HEADER.unpack(header)
        )
        if (
            signature != b"PK\x03\x04"
            or flags != info.flag_bits
            or method != info.compress_type
        ):
            raise _invalid(f"Inconsistent ZIP header for {name!r}.")
        if not flags & 8 and (
            crc != info.CRC
            or packed not in (info.compress_size, 0xFFFFFFFF)
            or size not in (info.file_size, 0xFFFFFFFF)
        ):
            raise _invalid(f"Inconsistent ZIP size or CRC for {name!r}.")
    return {info.filename: info for info in infos}


def _read_document(member, name: str, size: int) -> bytes:
    # The manifest and editable spec need JSON decoding, but ZIP input still
    # uses bounded reads (including when a spec is stored without compression).
    if size < _CHUNK:
        raw = member.read(size + 1)
    else:
        with io.BytesIO() as buffer:
            while chunk := member.read(_CHUNK):
                buffer.write(chunk)
            raw = buffer.getvalue()
    if len(raw) != size:
        raise _invalid(f"Size mismatch for bundle member {name!r}.")
    return raw


def _verify_bundle(archive: zipfile.ZipFile, source: _ZipInput) -> dict:
    infos = _zip_infos(archive, source)
    if _MANIFEST not in infos:
        raise _invalid("Missing bundle manifest.json.")
    manifest_info = infos.pop(_MANIFEST)
    with archive.open(manifest_info) as member:
        raw = _read_document(member, _MANIFEST, manifest_info.file_size)
        try:
            manifest = _loads_json(raw.decode("utf-8"))
        except ValueError as error:
            raise _invalid(f"Invalid bundle manifest: {error}") from error
    expected, specs = _manifest_members(manifest)
    files = manifest["files"]
    if not isinstance(files, dict):
        raise _invalid("The bundle manifest's files must be an object.")
    if missing := files.keys() - infos.keys():
        raise _invalid(f"Missing ZIP member {min(missing)!r}.")
    if extra := infos.keys() - files.keys():
        raise _invalid(f"Unexpected ZIP member {min(extra)!r}.")
    roles = {}
    for name, record in files.items():
        _fields(record, {"size", "sha256", "role"}, f"file record for {name!r}")
        _check_digest(record["sha256"], name)
        if type(record["size"]) is not int or record["size"] != infos[name].file_size:
            raise _invalid(f"Size mismatch for bundle member {name!r}.")
        roles[name] = record["role"]
    _check_roles(roles, expected)
    _check_source_digests(manifest, files, specs)

    def verify_member(name: str) -> set[str]:
        with archive.open(infos[name]) as member:
            if name in specs:
                raw = _read_document(member, name, files[name]["size"])
                try:
                    spec = from_json(raw.decode("utf-8"), strict_fields=True)
                    record = spec_record(spec, raw)
                except (ValueError, RecursionError) as error:
                    message = f"Invalid editable spec {name!r}: {error}"
                    raise _invalid(message) from error
                for key, value in record.items():
                    if value != specs[name][key]:
                        raise _invalid(f"Editable spec {name!r} does not match {key}.")
                digest, references = record["source_sha256"], set()
            else:
                digest, references = _stream_member(member, name, files[name]["size"])
        if digest != files[name]["sha256"]:
            raise _invalid(f"SHA-256 mismatch for bundle member {name!r}.")
        return references

    _process_members(roles, expected, verify_member)
    return manifest


def verify_archive(path: Path) -> dict:
    """Verify hashes and logical membership without extracting any files."""
    with _ZipInput(path.open("rb", buffering=0)) as source:
        try:
            with zipfile.ZipFile(source) as archive:
                return _verify_bundle(archive, source)
        except (
            zipfile.BadZipFile,
            EOFError,
            UnicodeDecodeError,
            NotImplementedError,
            struct.error,
            zlib.error,
        ) as error:
            detail = str(error) or "Truncated member data."
            raise _invalid(f"Invalid bundle ZIP: {detail}") from error
