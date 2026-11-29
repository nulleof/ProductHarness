#!/usr/bin/env python3
"""Install a reviewed, committed ProductHarness payload into a local Git repository."""

import argparse
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
import tomllib
from urllib.parse import urlsplit
from uuid import uuid4


SOURCE = Path(__file__).resolve().parents[1]
MANIFEST = ".productharness/manifest.json"
LICENSE = ".productharness/LICENSE"
LOCK = ".productharness-install.lock"
BEGIN = b"<!-- ProductHarness:begin -->"
END = b"<!-- ProductHarness:end -->"
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", re.ASCII)
COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
SLUG = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
MANAGED_PATH = re.compile(
    rf"AGENTS\.md|\.agents/skills/ph-{SLUG}/SKILL\.md|\.codex/agents/ph-{SLUG}\.toml"
    rf"|\.productharness/LICENSE|\.productharness/(?:references|templates|profiles)/[A-Za-z][A-Za-z0-9_-]*\.md"
    rf"|\.productharness/prompts/(?:EXPORT_PRODUCT_REVIEW|IMPORT_PRODUCT_REVIEW|"
    rf"VALIDATE_PRODUCT_REVIEW|REVIEW_PROMPT)\.md"
    rf"|\.productharness/tools/(?:product_review|review_contract|implementation_package)\.py"
)
REVIEW_FILES = {
    ".productharness/references/product-review.md",
    ".productharness/tools/product_review.py", ".productharness/tools/review_contract.py",
    *(f".productharness/prompts/{name}.md" for name in (
        "EXPORT_PRODUCT_REVIEW", "IMPORT_PRODUCT_REVIEW", "VALIDATE_PRODUCT_REVIEW", "REVIEW_PROMPT",
    )),
}
GIT_ENV = {key: value for key, value in os.environ.items() if key.upper() not in {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_NAMESPACE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
}}


class HarnessError(Exception):
    """An invalid source, target, or installation state."""


def require(condition, message):
    if not condition:
        raise HarnessError(message)


def git(directory, *args):
    windows_paths = ["-c", "core.longpaths=true"] if os.name == "nt" else []
    result = subprocess.run(
        ["git", "-C", str(directory), *windows_paths, *args], capture_output=True, env=GIT_ENV
    )
    if result.returncode:
        raise HarnessError(f"git {args[0]} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def repo_root(path):
    directory = Path(path).resolve(strict=True)
    root = Path(os.fsdecode(git(directory, "rev-parse", "--show-toplevel").rstrip())).resolve()
    require(root == directory, f"Use the Git repository root: {root}")
    return root


def json_object(data, label):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"{label}: duplicate JSON key {key!r}")
            result[key] = value
        return result

    try:
        value = json.loads(data, object_pairs_hook=unique_pairs)
    except (ValueError, UnicodeError) as exc:
        raise HarnessError(f"Invalid {label}: {exc}") from exc
    require(isinstance(value, dict), f"{label} must be a JSON object")
    return value


def version_key(value):
    require(isinstance(value, str) and VERSION.fullmatch(value), f"Invalid release version: {value!r}")
    return tuple(map(int, value.split(".")))


def profile_list(value):
    require(isinstance(value, list) and value and all(
        isinstance(name, str) and re.fullmatch(SLUG, name) for name in value
    ), "Profiles must be a nonempty list of lowercase names")
    require(len(set(value)) == len(value), "Duplicate profile selection")
    return value


def upstream_url(value):
    require(isinstance(value, str) and re.fullmatch(
        r"https://[A-Za-z0-9][A-Za-z0-9.-]*(?::[0-9]+)?(?:/[A-Za-z0-9_.-]+){2,}",
        value,
    ), "Use a credential-free HTTPS repository URL for --upstream")
    parsed = urlsplit(value)
    require(not {".", ".."}.intersection(parsed.path.split("/")), "Invalid upstream URL path")
    return value


def digest(data):
    # Normalize CRLF so Git text checkout settings do not create false conflicts.
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def managed_path(name):
    require(MANAGED_PATH.fullmatch(name), f"Invalid managed path: {name}")
    for segment in name.split("/"):
        stem = segment.split(".")[0].upper()
        require(not re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", stem),
                f"Nonportable managed path: {name}")


def unique_paths(paths):
    seen = {}
    for name in paths:
        parts = name.split("/")
        for length in range(1, len(parts) + 1):
            prefix = "/".join(parts[:length])
            other = seen.setdefault(prefix.casefold(), prefix)
            require(other == prefix, f"Case-colliding managed paths: {other}, {prefix}")


def block_span(data):
    if BEGIN not in data and END not in data:
        return None
    require(data.count(BEGIN) == data.count(END) == 1, "AGENTS.md has ambiguous ProductHarness markers")
    start = re.search(rb"(?m)^" + re.escape(BEGIN) + rb"\r?$", data)
    end = re.search(rb"(?m)^" + re.escape(END) + rb"(?:\r?\n|\Z)", data)
    require(start and end and start.end() < end.start(), "AGENTS.md has malformed ProductHarness markers")
    return start.start(), end.end()


def change_block(existing, payload):
    if existing is None:
        return payload
    try:
        existing.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HarnessError("AGENTS.md must be UTF-8 to merge the managed section") from exc
    span = block_span(existing)
    eol = b"\r\n" if b"\r\n" in existing else b"\n"
    block = payload.replace(b"\r\n", b"\n").replace(b"\n", eol)
    if span:
        start, end = span
        if end == len(existing) and not existing.endswith(b"\n"):
            block = block.removesuffix(eol)
        return existing[:start] + block + existing[end:]
    separator = eol if existing and not existing.endswith(b"\n") else b""
    return existing + separator + block


def content_hash(name, data):
    if name == "AGENTS.md":
        span = block_span(data)
        require(span is not None, "AGENTS.md managed section is missing")
        data = data[span[0]:span[1]].removesuffix(b"\n").removesuffix(b"\r")
    return digest(data)


def component_names(files):
    return sorted({
        "instructions" if name == "AGENTS.md" else
        "license" if name == LICENSE else
        "skills" if name.startswith(".agents/") else
        "agents" if name.startswith(".codex/") else name.split("/")[1]
        for name in files
    })


@dataclass(frozen=True)
class Release:
    version: str
    commit: str
    profiles: list[str]
    files: dict[str, bytes]


def read_release(source, ref, expected_version=None):
    tag = ref.startswith("v") and VERSION.fullmatch(ref[1:])
    require(tag or COMMIT.fullmatch(ref), "Use a version tag (vX.Y.Z) or a full commit hash")
    root = repo_root(source)
    revision = f"refs/tags/{ref}" if tag else ref
    commit = git(root, "rev-parse", "--verify", "--end-of-options", f"{revision}^{{commit}}").decode().strip()
    require(COMMIT.fullmatch(commit) and (tag or ref == commit),
            "Git did not resolve the requested full source commit")
    release = read_release_archive(root, commit, expected_version)
    require(not tag or ref == f"v{release.version}",
            f"Release tag {ref} disagrees with release version {release.version}")
    return release


def read_release_archive(root, revision, expected_version=None):
    archive = git(root, "archive", "--format=tar", revision, "--", "release.json", "LICENSE", "payload")
    files = {}
    metadata = None
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as contents:
        for member in contents:
            if member.isdir():
                continue
            require(member.isfile(), f"Release entry must be a regular file: {member.name}")
            with contents.extractfile(member) as stream:
                data = stream.read()
            if member.name == "release.json":
                metadata = json_object(data, "release.json")
                continue
            if member.name == "LICENSE":
                name = LICENSE
            else:
                require(member.name.startswith("payload/"), f"Unexpected archive entry: {member.name}")
                name = member.name.removeprefix("payload/")
            managed_path(name)
            require(name not in files, f"Duplicate archive path: {name}")
            validate_payload_file(name, data)
            files[name] = data

    require(metadata and type(metadata.get("schema")) is int and metadata["schema"] == 1,
            "Unsupported release schema")
    version = metadata.get("version")
    version_key(version)
    require(expected_version is None or expected_version == version,
            f"Requested release {expected_version}, found {version} at {revision}")
    profiles = profile_list(metadata.get("profiles"))
    require("general" in profiles, "Release must provide the general profile")
    validate_inventory(profiles, files, version)
    unique_paths(files)
    return Release(version, revision, profiles, files)


def validate_inventory(profiles, files, version):
    expected = {f".productharness/profiles/{profile}.md" for profile in profiles}
    found = {name for name in files if name.startswith(".productharness/profiles/")}
    require(found == expected, "Profile inventory differs from profile selection")
    require({"AGENTS.md", LICENSE, ".agents/skills/ph-task-router/SKILL.md"} <= files.keys(),
            "Missing core ProductHarness instructions or license")
    needs_review = version_key(version) >= (0, 3, 0) or bool(REVIEW_FILES & files.keys())
    require(not needs_review or REVIEW_FILES <= files.keys(),
            "Incomplete product review tooling, prompts, or contract")
    require(version_key(version) < (0, 4, 0) or ".productharness/tools/implementation_package.py" in files,
            "Missing implementation package intake")


def validate_payload_file(name, data):
    content = data.decode("utf-8")
    require(content.strip() and "\0" not in content, f"Invalid text payload: {name}")
    if name == "AGENTS.md":
        require(block_span(data) == (0, len(data)) and data.endswith(b"\n"),
                "Payload AGENTS.md must contain only the managed section with a final newline")
    elif name.endswith("/SKILL.md"):
        # ProductHarness authors use the simple single-line YAML scalar subset.
        match = re.match(r"\A---\nname: (ph-[a-z0-9-]+)\ndescription: ([^\n]+)\n---\n", content)
        require(match and match[1] == name.split("/")[-2] and match[2].strip()
                and not re.search(r":\s|(?:^|\s)#", match[2]),
                f"Invalid skill metadata: {name}")
    elif name.endswith(".toml"):
        agent = tomllib.loads(content)
        keys = {"name", "description", "model", "model_reasoning_effort", "developer_instructions"}
        require(agent.keys() == keys and all(isinstance(value, str) and value.strip()
                for value in agent.values()) and agent["name"] == Path(name).stem
                and agent["model_reasoning_effort"] in {"low", "medium", "high", "xhigh", "max"},
                f"Invalid custom agent schema: {name}")
    elif name.endswith(".py"):
        try:
            compile(content, name, "exec")
        except SyntaxError as exc:
            raise HarnessError(f"Invalid review tool syntax: {name}") from exc


def target_path(root, name):
    current = root
    segments = name.split("/")
    for index, segment in enumerate(segments):
        if current.exists():
            for entry in current.iterdir():
                require(entry.name.casefold() != segment.casefold() or entry.name == segment,
                        f"Case collision at {entry.relative_to(root)}")
        current = current / segment
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        require(not stat.S_ISLNK(info.st_mode) and not reparse
                and current.resolve().is_relative_to(root), f"Unsafe link or alias: {name}")
        expected_type = stat.S_ISREG if index == len(segments) - 1 else stat.S_ISDIR
        require(expected_type(info.st_mode), f"Unexpected filesystem object at {current.relative_to(root)}")
        if index < len(segments) - 1:
            require(not os.path.lexists(current / ".git"), f"Nested Git repository at {current.relative_to(root)}")
    return current


def read_target(root, name):
    path = target_path(root, name)
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def installed_manifest(data):
    manifest = json_object(data, MANIFEST)
    require(type(manifest.get("schema")) is int and manifest["schema"] == 1, "Unsupported manifest schema")
    upstream_url(manifest.get("upstream"))
    version_key(manifest.get("version"))
    require(isinstance(manifest.get("source_commit"), str) and COMMIT.fullmatch(manifest["source_commit"]),
            "Invalid manifest source commit")
    profiles = profile_list(manifest.get("profiles"))
    config = manifest.get("configuration")
    require(isinstance(config, dict) and config.keys() == {"allow_local_commits"}
            and type(config["allow_local_commits"]) is bool, "Invalid manifest configuration")
    files = manifest.get("files")
    require(isinstance(files, dict) and files, "Missing manifest file inventory")
    for name, baseline in files.items():
        managed_path(name)
        require(isinstance(baseline, str) and re.fullmatch("[0-9a-f]{64}", baseline),
                f"Invalid baseline hash for {name}")
    validate_inventory(profiles, files, manifest["version"])
    unique_paths(files)
    require(manifest.get("components") == component_names(files), "Invalid manifest components")
    return manifest


def check_baselines(root, inventory):
    existing = {}
    conflicts = []
    for name, baseline in sorted(inventory.items()):
        try:
            data = read_target(root, name)
            require(data is not None, "file is missing")
            require(content_hash(name, data) == baseline, "content differs from the installed baseline")
            existing[name] = data
        except HarnessError as exc:
            conflicts.append(f"{name}: {exc}")
    require(not conflicts, "Managed file conflicts:\n  " + "\n  ".join(conflicts))
    return existing


@dataclass(frozen=True)
class Change:
    name: str
    before: bytes | None
    after: bytes | None

    @property
    def action(self):
        if self.before is None:
            return "ADD"
        if self.after is None:
            return "REMOVE"
        return "UPDATE"


def build_plan(root, release, old_data, old, args):
    previous = old["files"] if old else {}
    existing = check_baselines(root, previous)
    profiles = profile_list(args.profile if args.profile is not None else (old["profiles"] if old else ["general"]))
    require(all(profile in release.profiles for profile in profiles),
            f"Available profiles: {', '.join(release.profiles)}. Select supported profiles using --profile.")
    upstream = args.upstream or (old["upstream"] if old else None)
    require(upstream is not None, "Supply --upstream with the reviewed source repository URL")
    upstream_url(upstream)
    commits = args.allow_local_commits
    if commits is None:
        commits = old["configuration"]["allow_local_commits"] if old else False
    if old:
        require(upstream == old["upstream"], "Upstream URL differs from the installed source")
        require(version_key(release.version) >= version_key(old["version"]) or args.allow_downgrade,
                "Downgrade requires --allow-downgrade and the reviewed older source")
        require(release.version != old["version"] or release.commit == old["source_commit"],
                "The installed release version already identifies another commit")
        if args.command == "install":
            require(release.version == old["version"] and profiles == old["profiles"]
                    and commits == old["configuration"]["allow_local_commits"],
                    "Use update to change an existing installation")

    selected = {f".productharness/profiles/{profile}.md" for profile in profiles}
    desired = {name: data for name, data in release.files.items()
               if not name.startswith(".productharness/profiles/") or name in selected}
    unique_paths(previous.keys() | desired.keys())
    changes = []
    new_hashes = {}
    for name in sorted(previous.keys() | desired.keys()):
        before = existing[name] if name in previous else read_target(root, name)
        after = desired.get(name)
        if name == "AGENTS.md":
            require(old or before is None or block_span(before) is None,
                    "AGENTS.md already contains an unmanaged ProductHarness section")
            after = change_block(before, after)
        elif name not in previous:
            require(before is None, f"Unmanaged destination already exists: {name}")
        if after is not None:
            new_hashes[name] = content_hash(name, after)
        if before is None or after is None or digest(before) != digest(after):
            changes.append(Change(name, before, after))

    manifest = {
        "schema": 1, "upstream": upstream, "version": release.version, "source_commit": release.commit,
        "profiles": profiles, "components": component_names(desired), "files": new_hashes,
        "configuration": {"allow_local_commits": commits},
    }
    new_data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    if old_data is None or digest(old_data) != digest(new_data):
        changes.append(Change(MANIFEST, old_data, new_data))
    return changes


def atomic_write(root, name, data):
    path = target_path(root, name)
    if data is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path = target_path(root, name)
    temporary = path.parent / f".ph-write-{uuid4().hex}"
    # Open once so Windows sandbox denials are surfaced even when os.access reports write access.
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    descriptor = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists():
            os.chmod(temporary, stat.S_IMODE(path.stat().st_mode))
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def apply_plan(root, changes):
    # The caller holds the install lock. Detect editor changes before writing each file.
    applied = []
    try:
        for change in changes:
            require(read_target(root, change.name) == change.before,
                    f"Destination changed after preview: {change.name}")
            atomic_write(root, change.name, change.after)
            applied.append(change)
    except (OSError, HarnessError) as exc:
        recovery_errors = []
        for change in reversed(applied):
            try:
                require(read_target(root, change.name) == change.after,
                        f"Destination changed after write: {change.name}")
                atomic_write(root, change.name, change.before)
            except (OSError, HarnessError) as recovery:
                recovery_errors.append(f"{change.name}: {recovery}")
        if recovery_errors:
            raise HarnessError(f"{exc}\nRollback requires manual recovery:\n  "
                               + "\n  ".join(recovery_errors)) from exc
        raise


def plan_install(root, release, args):
    data = read_target(root, MANIFEST)
    old = installed_manifest(data) if data is not None else None
    require(old is not None or args.command == "install", "No installed manifest. Run install first.")
    changes = build_plan(root, release, data, old, args)
    print(f"{args.command}: {release.version} at {release.commit}")
    if os.path.lexists(root / "AGENTS.override.md"):
        print("  AGENTS.override.md can take precedence. Invoke $ph-task-router explicitly "
              "or reference it from the active project instructions.")
    for change in changes:
        print(f"  {change.action} {change.name}")
    if not changes:
        print("  No changes.")
    if args.dry_run:
        print("Dry run. No files written.")
    else:
        apply_plan(root, changes)


def run(args):
    if args.command == "shared":
        from ph_shared import run_shared
        run_shared(args)
        return

    if args.command == "validate":
        root = repo_root(args.target)
        data = read_target(root, MANIFEST)
        require(data is not None, "No installed ProductHarness manifest")
        manifest = installed_manifest(data)
        for name, file_data in check_baselines(root, manifest["files"]).items():
            if name != "AGENTS.md":
                validate_payload_file(name, file_data.replace(b"\r\n", b"\n"))
        print(f"Validated {len(manifest['files'])} files for {manifest['version']} at {manifest['source_commit']}.")
        return

    release = read_release(args.source, args.ref, args.version)
    if args.command == "check-release":
        print(f"Validated release {release.version} at {release.commit} ({len(release.files)} payload files).")
        return
    root = repo_root(args.target)
    require(root != repo_root(args.source), "Install into a consumer repository distinct from the release source")
    if args.dry_run:
        plan_install(root, release, args)
        return
    lock = target_path(root, LOCK)
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise HarnessError(f"{LOCK} exists. Check for another installer or follow the recovery guide.") from exc
    try:
        os.close(descriptor)
        plan_install(root, release, args)
    finally:
        lock.unlink()


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    subcommands = root.add_subparsers(dest="command", required=True)
    for name in ("install", "update", "validate", "check-release"):
        command = subcommands.add_parser(name)
        if name != "check-release":
            command.add_argument("--target", default=".", help="consumer Git repository root")
        if name != "validate":
            command.add_argument("--source", default=SOURCE, help="local reviewed upstream Git repository")
            command.add_argument("--ref", required=True, help="reviewed release tag or full commit")
            command.add_argument("--version", help="required version at the source ref")
        if name in {"install", "update"}:
            command.add_argument("--profile", action="append", help="profile to install, repeat to select several")
            command.add_argument("--upstream", help="credential-free upstream HTTPS URL")
            command.add_argument("--allow-local-commits", action=argparse.BooleanOptionalAction, default=None,
                                 help="record user authorization for ordinary task-scoped local commits")
            command.add_argument("--dry-run", action="store_true", help="display the change plan without writes")
            command.set_defaults(allow_downgrade=False)
        if name == "update":
            command.add_argument("--allow-downgrade", action="store_true", help="permit a reviewed older release")
    from ph_shared import add_shared_parser
    add_shared_parser(subcommands)
    return root


def main():
    try:
        run(parser().parse_args())
    except (HarnessError, OSError, ValueError, tarfile.TarError) as exc:
        print(f"ProductHarness: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # Share the existing validator and exception types with the shared commands.
    sys.modules["productharness"] = sys.modules[__name__]
    raise SystemExit(main())
