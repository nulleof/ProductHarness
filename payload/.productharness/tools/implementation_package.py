"""Validate a manually supplied implementation package and stage its original files."""

import os
from pathlib import Path
import stat
import tempfile
import zipfile

import review_contract as contract
from review_contract import fields, match, require


MANIFEST = "manifest.json"
NOTES = {"START.md", "TASK.md", "DESIGN_DECISIONS.md", "ACCEPTANCE.md", "GDD_DELTA.md"}
INBOX = ".productharness/artifacts/implementation"


def read_members(source):
    require(source.stat().st_size <= contract.DEFAULT_LIMIT, "Implementation archive exceeds the byte limit")
    with zipfile.ZipFile(source) as archive:
        entries = archive.infolist()
        require(len(entries) <= contract.MAX_ENTRIES, "Too many implementation archive entries")
        contract.unique_paths(
            (entry.orig_filename for entry in entries if not entry.is_dir()),
            directories=(entry.orig_filename.removesuffix("/") for entry in entries if entry.is_dir()),
        )
        require(sum(entry.file_size for entry in entries) <= contract.DEFAULT_LIMIT,
                "Expanded implementation archive exceeds the byte limit")
        files = {}
        for entry in entries:
            name = entry.filename
            parts = contract.path_parts(name.removesuffix("/"))
            require(name == entry.orig_filename and not entry.flag_bits & 1
                    and entry.compress_type in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                    and stat.S_IFMT(entry.external_attr >> 16) in
                    ({0, stat.S_IFDIR} if entry.is_dir() else {0, stat.S_IFREG}),
                    "Unsafe implementation archive entry")
            contract.check_sharing_path(parts)
            if entry.is_dir():
                require(parts[0] in {"references", "assets"} and entry.file_size == 0,
                        "Unexpected implementation archive directory")
                continue
            suffix = Path(name).suffix.lower()
            require(name in NOTES | {MANIFEST} or (len(parts) > 1 and parts[0] in {"references", "assets"}
                    and suffix in contract.TEXT_SUFFIXES | contract.MEDIA_SUFFIXES | {".glb", ".gltf"}),
                    f"Unsupported implementation package file: {name}")
            is_text = suffix in contract.TEXT_SUFFIXES | {".gltf"}
            require(not is_text or entry.file_size <= contract.METADATA_LIMIT, f"Text file too large: {name}")
            data = archive.read(entry)
            if is_text:
                contract.inspect_text(data, name)
            files[name] = data
        require({MANIFEST, "TASK.md"} <= files.keys(), "Implementation ZIP needs manifest.json and TASK.md")
        return files


def changed_paths(root, baseline, scope, git):
    changes = set()
    for command in (("diff", "--no-renames", "--name-only", "-z", baseline, "HEAD", "--"),
                    ("diff", "--no-renames", "--name-only", "-z", "HEAD", "--"),
                    ("diff", "--cached", "--no-renames", "--name-only", "-z", "HEAD", "--"),
                    ("ls-files", "--others", "--exclude-standard", "-z", "--")):
        changes.update(os.fsdecode(name) for name in git(root, *command).split(b"\0") if name)
    return sorted(name for name in changes if any(
        name.casefold() == path or name.casefold().startswith(path + "/") or path.startswith(name.casefold() + "/")
        for path in scope
    ))


def intake(root, args, *, git, current_revision, load_state, output_directory, read_file):
    source = Path(args.package)
    require(source.is_file(), "Implementation package file is missing")
    if source.suffix.lower() == ".md":
        require(args.baseline and args.project and args.scope,
                "Standalone Markdown requires --baseline, --project and one or more --scope paths")
        manifest = {"schema": 1, "project_id": args.project, "baseline_revision": args.baseline,
                    "scope_paths": args.scope}
        files = {"TASK.md": read_file(source), MANIFEST: contract.encode(manifest)}
    else:
        require(source.suffix.lower() == ".zip" and not (args.baseline or args.project or args.scope),
                "Use a ZIP with its own manifest or a Markdown task with explicit metadata")
        files = read_members(source)
        manifest = contract.parse(files[MANIFEST], MANIFEST)
    require(contract.inspect_text(files["TASK.md"], "TASK.md").strip(), "TASK.md is empty")
    fields(manifest, {"schema", "project_id", "baseline_revision", "scope_paths"}, {"id"}, "implementation manifest")
    contract.schema(manifest, "implementation package")
    project_id = match(contract.ID, manifest["project_id"], "project ID")
    if "id" in manifest:
        match(contract.ID, manifest["id"], "implementation ID")
    known = load_state(root)["project_id"]
    require(known in {None, project_id}, "Implementation package targets a different project")
    scope = contract.strings(manifest["scope_paths"], "scope path")
    require(scope, "Declare at least one scope path")
    contract.unique_paths(scope, local=True)
    for name in scope:
        require(name.casefold() != ".productharness/artifacts"
                and not name.casefold().startswith(".productharness/artifacts/"),
                "Scope must identify product or project records")
    baseline = match(contract.REV, manifest["baseline_revision"], "implementation baseline")
    resolved = git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{baseline}^{{commit}}",
                   absent=True)
    require(resolved is not None and resolved.decode().strip() == baseline,
            f"Implementation baseline is unavailable: {baseline}")
    head = current_revision(root)
    conflicts = changed_paths(root, baseline, {name.casefold() for name in scope}, git)
    require(not conflicts, "Review conflicting scope paths against the approved task: " + ", ".join(conflicts))
    require(current_revision(root) == head, "Git HEAD changed during validation. Retry intake.")

    inventory = {name: contract.sha256(data) for name, data in files.items()}
    package_id = contract.sha256(contract.encode(inventory))
    receipt = {"package_id": package_id, "project_id": project_id, "baseline_revision": baseline,
               "current_revision": head, "compatibility": "exact" if head == baseline else "compatible-scope",
               "scope_paths": scope, "inventory": inventory}
    if args.dry_run:
        return receipt
    directory = output_directory(root, {"artifact_dir": args.inbox})
    destination = directory / package_id
    with tempfile.TemporaryDirectory(prefix="intake-", dir=directory) as scratch:
        stage = Path(scratch) / "package"
        stage.mkdir()
        for name, data in files.items():
            path = stage.joinpath(*name.split("/"))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (stage / "intake.json").write_bytes(contract.encode(receipt))
        require(current_revision(root) == head
                and not changed_paths(root, baseline, {name.casefold() for name in scope}, git),
                "Project changed during staging. Retry intake.")
        require(not os.path.lexists(destination), "Package already staged; inspect " + str(destination))
        stage.rename(destination)
    return receipt | {"directory": str(destination)}
