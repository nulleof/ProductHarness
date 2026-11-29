"""Portable ProductHarness review package v1 contract and validation."""

from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit
import zipfile
import zlib


SCHEMA = 1
DEFAULT_LIMIT = 64 * 1024 * 1024
MAX_LIMIT = 2 * 1024**3
MAX_ENTRIES = 2048
METADATA_LIMIT = 4 * 1024 * 1024
MANIFEST = "manifest.json"
LEGACY_MANIFEST = "run-manifest.json"
INDEX = "evidence-index.json"
MATRIX = "ACCEPTANCE_MATRIX.json"
ARCHIVE_DOCS = {"PROJECT_STATE.md", "GDD.md", "ROADMAP.md", "ITERATION_REPORT.md",
                "ACCEPTANCE.md", "DECISIONS.md", "OPEN_QUESTIONS.md", "PLAYTEST.md"}
CORE = ARCHIVE_DOCS | {"START_HERE.md", MANIFEST, INDEX, MATRIX, "evidence/README.md",
                       "references/README.md"}
FULL = CORE | {"REVIEW_PROMPT.md"}
LEGACY_CORE = {"START_HERE.md", "PRODUCT_STATUS.md", LEGACY_MANIFEST, INDEX, MATRIX}
LEGACY_FULL = LEGACY_CORE | {"PRODUCT_CONTEXT.md", "DELTA.md", "ROADMAP.md", "REVIEW_PROMPT.md"}
CATEGORIES = {
    "builds", "journeys", "screenshots", "recordings", "comparisons", "references", "traces", "technical",
}
VERDICTS = {"PASS", "FAIL", "PARTIAL", "BLOCKED", "UNVERIFIED", "NOT_APPLICABLE"}
METHODS = {"automated", "runtime", "physical-device", "owner-feedback", "independent-review", "unverified"}
PROFILES = {"interactive", "web", "cli", "generator"}
REVIEW_VERDICTS = {"accept", "conditionally-accept", "request-changes", "blocked"}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
REV = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
HASH = re.compile(r"[0-9a-f]{64}")
SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")
PRIVATE = re.compile(
    r"(?:^|[._-])(?:credentials?|secrets?|tokens?|passwords?|private|personal|"
    r"auth|config|id_rsa|id_ed25519)(?:$|[._-])", re.I,
)
DENIED = {"node_modules", "vendor", "site-packages", "packages", "cache", "caches", "venv", "src", "source",
          "library", "temp", "obj"}
TECHNICAL_STATUSES = {"implementation-in-progress", "blocked", "technically-validated"}
TEXT_SUFFIXES = {".md", ".txt", ".json", ".csv", ".tsv", ".log", ".xml", ".html", ".svg"}
MEDIA_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".bmp",
    ".pdf", ".mp4", ".webm", ".mov", ".wav", ".mp3", ".ogg",
}
OPAQUE_SUFFIXES = {".zip", ".apk", ".ipa", ".exe", ".dmg", ".msi", ".appimage", ".whl", ".tar", ".gz"}
SENSITIVE = re.compile(
    rb"-----BEGIN [^\r\n-]*PRIVATE KEY-----|\b(?:gh[pousr]_[A-Za-z0-9]{20,}|"
    rb"github_pat_[A-Za-z0-9_]{20,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b"
    rb"|\b(?:password|api[_-]?key|client[_-]?secret|access[_-]?token|authorization)"
    rb"[\"']?\s*[:=]\s*[\"']?(?:bearer\s+)?[A-Za-z0-9_./+=-]{8,}"
    rb"|\b[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    re.I,
)


class ReviewError(ValueError):
    """Invalid or unavailable review evidence."""


def require(condition, message):
    if not condition:
        raise ReviewError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def stream_hash(stream, expected=None):
    digest = hashlib.sha256()
    size = 0
    while chunk := stream.read(1024 * 1024):
        size += len(chunk)
        require(expected is None or size <= expected, "File grew while hashing")
        digest.update(chunk)
    require(expected is None or size == expected, "File shrank while hashing")
    return digest.hexdigest()


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode()


def parse(data, label):
    def pairs(items):
        value = dict(items)
        require(len(value) == len(items), f"Duplicate JSON key in {label}")
        return value

    def constant(_value):
        raise ReviewError(f"Invalid numeric constant in {label}")

    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, RecursionError) as exc:
        raise ReviewError(f"Invalid JSON in {label}") from exc
    require(isinstance(value, dict), f"{label} must be an object")
    return value


def schema(value, label):
    require(type(value.get("schema")) is int and value["schema"] == SCHEMA,
            f"Unsupported {label} schema")


def fields(value, required, optional=(), label="record"):
    require(isinstance(value, dict) and set(required) <= value.keys() <= set(required) | set(optional),
            f"Invalid {label} fields")


def match(pattern, value, label):
    require(isinstance(value, str) and pattern.fullmatch(value), f"Invalid {label}")
    return value


def string(value, label, *, empty=False):
    require(isinstance(value, str) and (empty or value.strip()) and "\0" not in value,
            f"Invalid {label}")
    return value


def sequence(value, label):
    require(isinstance(value, list) and len(value) <= MAX_ENTRIES, f"Invalid {label} list")
    return value


def strings(value, label):
    return [string(item, label) for item in sequence(value, label)]


def identifiers(value, label):
    ids = [match(ID, item, label) for item in sequence(value, label)]
    require(len(set(ids)) == len(ids), f"Duplicate {label}")
    return ids


def enum(value, choices, label):
    require(isinstance(value, str) and value in choices, f"Invalid {label}")


def limit(value):
    require(type(value) is int and 1 <= value <= MAX_LIMIT, "Invalid package byte limit")
    return value


def path_parts(name, *, local=False):
    require(isinstance(name, str) and 0 < len(name) <= 240, "Invalid relative path")
    parts = name.split("/")
    for part in parts:
        allowed = part[1:] if local and part.startswith(".") and part.casefold() != ".git" else part
        require(SEGMENT.fullmatch(allowed) and not part.endswith(".") and not re.fullmatch(
            r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", part.split(".")[0], re.I,
        ), f"Unsafe relative path: {name!r}")
    return parts


def evidence_path(name, *, allow_opaque=False, original=False):
    parts = path_parts(name)
    require(len(parts) >= 2 and parts[0] in CATEGORIES, f"Unsupported evidence path: {name}")
    require(original or parts[0] != "comparisons" or parts[1] != "baseline",
            "comparisons/baseline is reserved for prior-package evidence")
    check_sharing_path(parts)
    suffix = Path(parts[-1]).suffix.lower()
    require(suffix in TEXT_SUFFIXES | MEDIA_SUFFIXES or
            (allow_opaque and suffix in OPAQUE_SUFFIXES and
             (parts[0] == "builds" or parts[:3] == ["comparisons", "baseline", "builds"])),
            f"Unsupported or unapproved evidence file type: {name}")
    return suffix


def archive_path(name):
    return name if name.startswith("references/") else "evidence/" + name


def logical_path(name):
    if name.startswith("references/"):
        return name
    require(name.startswith("evidence/"), "Evidence needs an evidence or references directory")
    return name.removeprefix("evidence/")


def comparison_path(original, *, archive_first):
    if archive_first:
        logical = original.removeprefix("evidence/")
        return archive_path("comparisons/baseline/" + logical)
    return "comparisons/baseline/" + original


def check_sharing_path(parts):
    require(not any(part.lower() in DENIED or PRIVATE.search(part)
                    or (part.startswith(".") and part not in {".productharness", ".gitignore"})
                    for part in parts),
            f"Restricted sharing path: {'/'.join(parts)}")


def inspect_text(data, label):
    # A conservative backstop for reviewed text, not a general DLP scanner.
    try:
        decoded = data.decode("utf-8")
    except UnicodeError as exc:
        raise ReviewError(f"Expected shareable UTF-8 text in {label}") from exc
    require("\0" not in decoded and not SENSITIVE.search(data),
            f"Possible secret or personal identifier in {label}")
    return decoded


def unique_paths(names, *, directories=(), local=False):
    known = {}
    files = set()
    parents = set()
    seen = set()
    for name, directory in [*((name, False) for name in names), *((name, True) for name in directories)]:
        parts = path_parts(name, local=local)
        require(name not in seen, f"Duplicate archive entry: {name}")
        seen.add(name)
        (parents if directory else files).add(name)
        for count in range(1, len(parts) + 1):
            prefix = "/".join(parts[:count])
            require(known.setdefault(prefix.casefold(), prefix) == prefix, f"Conflicting paths: {name}")
            if count < len(parts):
                parents.add(prefix)
    require(not files & parents, "Archive path is both a file and a directory")


def external_url(url):
    value = urlsplit(string(url, "external URL"))
    require(value.scheme == "https" and value.hostname and value.netloc == value.hostname
            and not value.query and not value.fragment and not any(c.isspace() for c in url)
            and "\\" not in url, "Use a credential-free HTTPS dependency URL")


def records(value, label):
    result = {}
    for item in sequence(value, label):
        require(isinstance(item, dict), f"Invalid {label} row")
        key = match(ID, item.get("id"), f"{label} ID")
        require(key not in result, f"Duplicate {label} ID: {key}")
        result[key] = item
    return result


def criteria(rows, revision):
    result = records(rows, "criterion")
    require(result, "Supply at least one acceptance criterion")
    for row in result.values():
        fields(row, {"id", "description", "scope", "required", "verification_method", "verdict",
                     "evidence_ids", "source_revision", "limitations", "reviewer_action", "judgment"},
               label="criterion")
        for name in ("description", "scope", "reviewer_action"):
            string(row[name], name)
        require(type(row["required"]) is bool, "Invalid criterion required flag")
        require(row["source_revision"] == revision, "Criterion source revision mismatch")
        enum(row["judgment"], {"objective", "subjective"}, "criterion judgment")
        enum(row["verification_method"], METHODS, "verification method")
        enum(row["verdict"], VERDICTS, "criterion verdict")
        refs = identifiers(row["evidence_ids"], "criterion evidence ID")
        limitations = strings(row["limitations"], "criterion limitation")
        if row["verdict"] in {"PASS", "FAIL", "PARTIAL"}:
            require(refs and row["verification_method"] != "unverified", "Observed verdict needs evidence")
        if row["verdict"] != "PASS":
            require(limitations, "Open or negative verdict needs a limitation")
        if row["judgment"] == "subjective":
            require(row["verdict"] != "PASS" or row["verification_method"] in {
                "owner-feedback", "independent-review",
            }, "Subjective criterion needs owner or independent review evidence")
    return result


def evidence(rows, *, allow_opaque, archive_first=False):
    result = records(rows, "evidence")
    for row in result.values():
        kind = row.get("type")
        enum(kind, CATEGORIES, "evidence type")
        fields(row, {"id", "type", "criterion_ids", "finding_ids", "capture_method", "build_id",
                     "scenario_id", "limitations"}, {"path", "external_url"}, label="evidence")
        require(("path" in row) != ("external_url" in row), "Evidence needs one path or external dependency")
        if "path" in row:
            name = logical_path(row["path"]) if archive_first else row["path"]
            evidence_path(name, allow_opaque=allow_opaque)
            require(name.split("/")[0] == kind, "Evidence type and directory disagree")
        else:
            external_url(row["external_url"])
            require(row["limitations"], "External dependencies need access limitations")
        identifiers(row["criterion_ids"], "related criterion ID")
        identifiers(row["finding_ids"], "related previous finding ID")
        string(row["capture_method"], "capture method")
        if row["build_id"] is not None:
            match(ID, row["build_id"], "evidence build ID")
        if row["scenario_id"] is not None:
            match(ID, row["scenario_id"], "scenario ID")
        strings(row["limitations"], "evidence limitation")
    return result


def omissions(rows, known):
    for row in sequence(rows, "omission"):
        fields(row, {"type", "criterion_ids", "reason"}, label="evidence omission")
        enum(row["type"], CATEGORIES, "omitted evidence type")
        require(set(identifiers(row["criterion_ids"], "omitted criterion ID")) <= known,
                "Omission refers to an unknown criterion")
        string(row["reason"], "omission reason")


def baseline(value, inventory, criterion_ids, *, archive_first=False):
    if value is None:
        return set()
    fields(value, {"package_id", "source_revision", "finding_ids", "evidence", "milestone_id"},
           label="previous baseline")
    match(HASH, value["package_id"], "baseline package ID")
    match(REV, value["source_revision"], "baseline source revision")
    match(ID, value["milestone_id"], "baseline milestone ID")
    paths = set()
    known = set(identifiers(value["finding_ids"], "baseline finding ID"))
    for item in sequence(value["evidence"], "baseline evidence"):
        fields(item, {"original_path", "path", "sha256", "finding_ids", "criterion_ids"}, label="baseline evidence")
        original = string(item["original_path"], "baseline path")
        require(item["path"] == comparison_path(original, archive_first=archive_first)
                and item["path"] not in paths and item["path"] in inventory
                and item["sha256"] == inventory[item["path"]]["sha256"], "Inconsistent baseline evidence")
        paths.add(item["path"])
        related = set(identifiers(item["finding_ids"], "baseline evidence finding ID"))
        criteria = set(identifiers(item["criterion_ids"], "baseline evidence criterion ID"))
        require((related or criteria) and related <= known and criteria <= criterion_ids,
                "Unknown baseline evidence finding or criterion")
    prefix = archive_path("comparisons/baseline/") if archive_first else "comparisons/baseline/"
    require(paths == {name for name in inventory if name.startswith(prefix)},
            "Unmapped baseline evidence files")
    return known


def validate_package(path, max_bytes=DEFAULT_LIMIT):
    """Validate an untrusted ZIP without extracting or executing its contents."""
    path = Path(path)
    maximum = limit(max_bytes)
    require(path.is_file() and path.stat().st_size <= maximum, "Archive is missing or exceeds the byte limit")
    try:
        with path.open("rb") as stream:
            archive_hash = stream_hash(stream)
            with zipfile.ZipFile(stream) as archive:
                return _validate_archive(archive, path, archive_hash, maximum)
    except (OSError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error, NotImplementedError) as exc:
        raise ReviewError("Invalid or unreadable review archive") from exc


def _validate_archive(archive, path, archive_hash, maximum):
    entries = archive.infolist()
    require(len(entries) <= MAX_ENTRIES, "Too many archive entries")
    unique_paths(entry.orig_filename for entry in entries)
    names = {entry.filename for entry in entries}
    archive_first = MANIFEST in names
    manifest_name = MANIFEST if archive_first else LEGACY_MANIFEST
    core, full = (CORE, FULL) if archive_first else (LEGACY_CORE, LEGACY_FULL)
    require(core <= names, "Missing required review documents")
    require(all(not entry.is_dir() and entry.orig_filename == entry.filename
                and stat.S_IFMT(entry.external_attr >> 16) in {0, stat.S_IFREG}
                and not entry.flag_bits & 1 and entry.compress_type in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                for entry in entries), "Unsafe archive entry type, name, or compression")
    require(sum(entry.file_size for entry in entries) <= maximum, "Expanded archive exceeds the byte limit")
    require(all(entry.file_size <= METADATA_LIMIT for entry in entries if entry.filename in full),
            "A core review document is too large")
    raw = archive.read(manifest_name)
    manifest = parse(inspect_text(raw, manifest_name).encode(), manifest_name)
    fields(manifest, {"schema", "productharness_version", "project", "milestone", "source_revision",
                      "working_tree", "builds", "previous_baseline", "configuration", "inventory",
                      "exported_at", "evidence_count", "technical_status"}, label="run manifest")
    schema(manifest, "package")
    match(re.compile(r"[0-9]+\.[0-9]+\.[0-9]+"), manifest["productharness_version"], "ProductHarness version")
    for name in ("project", "milestone"):
        fields(manifest[name], {"id", "name"}, label=name)
        match(ID, manifest[name]["id"], f"{name} ID")
        string(manifest[name]["name"], name)
    revision = match(REV, manifest["source_revision"], "source Git revision")
    require(manifest["working_tree"] == "clean-source", "Invalid working-tree status")
    enum(manifest["technical_status"], TECHNICAL_STATUSES, "technical status")
    try:
        timestamp = datetime.fromisoformat(string(manifest["exported_at"], "export timestamp"))
    except ValueError as exc:
        raise ReviewError("Invalid export timestamp") from exc
    require(timestamp.tzinfo is not None and manifest["exported_at"].endswith("Z"), "Export time must be UTC")
    config = manifest["configuration"]
    fields(config, {"profile", "profiles", "adapter_ids", "max_bytes", "allow_opaque_builds"}, label="configuration")
    enum(config["profile"], {"full", "technical"}, "package profile")
    profiles = identifiers(config["profiles"], "profile")
    require(set(profiles) <= PROFILES, "Unknown evidence profile")
    identifiers(config["adapter_ids"], "adapter")
    max_bytes = limit(config["max_bytes"])
    require(sum(entry.file_size for entry in entries) <= max_bytes and path.stat().st_size <= max_bytes,
            "Archive exceeds its declared byte limit")
    opaque = config["allow_opaque_builds"]
    require(type(opaque) is bool, "Invalid opaque-build policy")
    required = full if config["profile"] == "full" else core
    require(required <= names, "Missing required full review documents")
    inventory = manifest["inventory"]
    require(isinstance(inventory, dict) and set(inventory) == names - {manifest_name}, "Manifest inventory mismatch")
    for entry in entries:
        name = entry.filename
        if name == manifest_name:
            continue
        item = inventory[name]
        fields(item, {"size", "sha256"}, label="inventory entry")
        require(type(item["size"]) is int and item["size"] == entry.file_size, f"File size mismatch: {name}")
        digest = match(HASH, item["sha256"], "file checksum")
        logical = logical_path(name) if archive_first and name not in required else name
        suffix = Path(name).suffix if name in required else evidence_path(logical, allow_opaque=opaque, original=True)
        with archive.open(entry) as data:
            if suffix in TEXT_SUFFIXES:
                require(entry.file_size <= METADATA_LIMIT, f"Text evidence is too large: {name}")
                content = data.read()
                decoded = inspect_text(content, name)
                require(name not in required or decoded.strip(), f"Empty core document: {name}")
                actual = sha256(content)
            else:
                actual = stream_hash(data, entry.file_size)
            require(digest == actual, f"Checksum mismatch: {name}")
    matrix = parse(archive.read(MATRIX), MATRIX)
    index = parse(archive.read(INDEX), INDEX)
    fields(matrix, {"schema", "criteria"}, label="acceptance matrix")
    fields(index, {"schema", "evidence", "omissions"}, label="evidence index")
    schema(matrix, "matrix")
    schema(index, "evidence index")
    rows = criteria(matrix["criteria"], revision)
    indexed = evidence(index["evidence"], allow_opaque=opaque, archive_first=archive_first)
    require(type(manifest["evidence_count"]) is int and manifest["evidence_count"] == len(indexed),
            "Evidence count mismatch")
    omissions(index["omissions"], rows.keys())
    previous = baseline(manifest["previous_baseline"], inventory, rows.keys(), archive_first=archive_first)
    require(manifest["previous_baseline"] is not None or
            not any(name.startswith(comparison_path("", archive_first=archive_first)) for name in inventory),
            "Baseline evidence needs a baseline identity")
    builds = records(manifest["builds"], "build")
    for item in builds.values():
        fields(item, {"id", "source_revision", "sha256", "evidence_id"}, label="build")
        ref = match(ID, item["evidence_id"], "build evidence ID")
        artifact = indexed.get(ref)
        require(item["source_revision"] == revision and artifact and artifact["type"] == "builds"
                and artifact["build_id"] == item["id"], "Inconsistent build identity")
        require(match(HASH, item["sha256"], "build checksum") and
                ("path" not in artifact or inventory.get(artifact["path"], {}).get("sha256") == item["sha256"]),
                "Build evidence checksum mismatch")
    paths = [row["path"] for row in indexed.values() if "path" in row]
    previous_paths = {item["path"] for item in manifest["previous_baseline"]["evidence"]} if (
        manifest["previous_baseline"] is not None
    ) else set()
    require(len(paths) == len(set(paths)) and set(paths) | previous_paths == names - required,
            "Archive evidence files and index disagree")
    for row in indexed.values():
        require(row["build_id"] is None or row["build_id"] in builds, "Unknown evidence build")
        require(row["type"] != "builds" or row["build_id"] is not None, "Build artifact needs a build identity")
        require(set(row["criterion_ids"]) <= rows.keys(), "Unknown evidence criterion")
        require(set(row["finding_ids"]) <= previous, "Unknown previous finding")
        require(all(row["id"] in rows[key]["evidence_ids"] for key in row["criterion_ids"]),
                "Missing reciprocal criterion evidence reference")
    for row in rows.values():
        require(all(ref in indexed and row["id"] in indexed[ref]["criterion_ids"]
                    for ref in row["evidence_ids"]), "Unknown or unrelated criterion evidence")
    manifest_hash = sha256(raw)
    return {"package_id": manifest_hash, "manifest_sha256": manifest_hash, "archive_sha256": archive_hash,
            "archive_bytes": path.stat().st_size, "manifest": manifest, "matrix": rows, "evidence": indexed,
            "omissions": index["omissions"]}
