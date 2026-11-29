#!/usr/bin/env python3
"""Export, validate, and import portable ProductHarness product reviews."""

import argparse
import base64
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import fnmatch
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

if __name__ == "__main__":
    sys.dont_write_bytecode = True
import review_contract as contract
import implementation_package
from review_contract import (
    ReviewError, encode, enum, evidence, fields, identifiers, match, parse, require,
    schema, sequence, sha256, string, strings,
)


STATE = ".productharness/review-state.json"
LOCK = ".productharness/review-state.lock"
CONFIG = ".productharness/review.json"
OUTPUT = ".productharness/artifacts/product-review"
PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "REVIEW_PROMPT.md"
FULL_CHANGES = {
    "user-facing", "gameplay", "ui-ux", "navigation", "onboarding", "progression",
    "visuals", "product-behavior", "acceptance-criteria", "generated-product",
}
TECHNICAL_CHANGES = {"refactor", "documentation", "dependency", "infrastructure", "technical-fix"}
BRIEF = {
    "purpose", "intended_experience", "review_scope", "inspection_order", "runtime_access",
    "package_limitations", "decision_requested", "goals", "audience_use_cases", "design_pillars",
    "requirements", "non_goals", "decisions", "implemented", "defects", "blockers",
    "unverified_claims", "remaining_work", "resolutions", "new_capabilities", "regressions",
    "unresolved_findings", "criterion_changes", "roadmap",
}
TECHNICAL_BRIEF = {
    "purpose", "review_scope", "implemented", "defects", "blockers", "unverified_claims",
    "remaining_work", "package_limitations",
}


@dataclass(frozen=True)
class Capture:
    root: Path
    path: Path
    size: int
    sha256: str
    member: str | None = None

    @contextmanager
    def open(self):
        path = path_in(self.root, self.path.relative_to(self.root).as_posix())
        if self.member is None:
            with path.open("rb") as stream:
                yield stream
        else:
            with zipfile.ZipFile(path) as archive, archive.open(self.member) as stream:
                yield stream

    def copy(self, destination):
        with self.open() as stream:
            remaining = self.size
            while remaining and (data := stream.read(min(remaining, 1024 * 1024))):
                destination.write(data)
                remaining -= len(data)
            require(remaining == 0 and not stream.read(1), "Evidence size changed during export")


def classify(changes, override=None):
    changes = set(identifiers(changes, "change classification"))
    require(changes and changes <= FULL_CHANGES | TECHNICAL_CHANGES, "Unknown or missing change classification")
    if override is not None:
        enum(override, {"full", "technical", "none"}, "owner override")
        return override
    return "full" if changes & FULL_CHANGES else "technical"


def git(root, *args, absent=False):
    isolated = {"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_NAMESPACE",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"}
    result = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True,
        env={key: value for key, value in os.environ.items() if key.upper() not in isolated},
    )
    if absent and result.returncode == 1:
        return None
    require(result.returncode == 0, f"Git {args[0]} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def repo_root(target):
    path = Path(target).resolve(strict=True)
    root = Path(os.fsdecode(git(path, "rev-parse", "--show-toplevel").rstrip())).resolve(strict=True)
    require(root == path, f"Use the project Git root: {root}")
    return root


def current_revision(root):
    return match(contract.REV, git(root, "rev-parse", "--verify", "HEAD^{commit}").decode().strip(),
                 "Git revision")


def clean_source(root):
    excluded = [f":(exclude,top,literal){path}" for path in (STATE, LOCK)]
    return not git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=none",
                   "--", ".", *excluded)


def path_in(root, name):
    parts = contract.path_parts(name, local=True)
    current = root
    for index, part in enumerate(parts):
        if current.is_dir():
            require(all(entry.name.casefold() != part.casefold() or entry.name == part
                        for entry in current.iterdir()), f"Case collision in project path: {name}")
        current /= part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(info.st_mode)
                and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                f"Unsafe link or alias: {name}")
        if index == len(parts) - 1:
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f"Expected a regular unlinked file: {name}")
        else:
            require(stat.S_ISDIR(info.st_mode) and not os.path.lexists(current / ".git"),
                    f"Unsafe directory or nested repository: {name}")
    return current


def read_file(path, maximum=contract.METADATA_LIMIT):
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    require(len(data) <= maximum, f"File exceeds the byte limit: {path.name}")
    return data


def read_object(root, path):
    return parse(read_file(path_in(root, path)), path)


def installation_version(root):
    guidance = Path(__file__).resolve().parents[2]
    if (guidance / "snapshot.json").is_file():
        metadata = parse(read_file(guidance / "snapshot.json"), "shared snapshot")
    elif (guidance / ".productharness" / "manifest.json").is_file():
        metadata = read_object(guidance, ".productharness/manifest.json")
        require(guidance == root and metadata.get("schema") == 1, "Use this project's installed review tool")
    else:
        require(guidance.name == "payload", "Use a reviewed ProductHarness release")
        metadata = parse(read_file(guidance.parent / "release.json"), "upstream release")
    return match(re.compile(r"[0-9]+\.[0-9]+\.[0-9]+"), metadata.get("version"), "ProductHarness version")


@contextmanager
def state_lock(root):
    lock = path_in(root, LOCK)
    lock.parent.mkdir(exist_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ReviewError(f"Review state is locked: {lock}. Check for a live command before removing a stale lock.") from exc
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(f"{os.getpid()}\n")
        yield
    finally:
        lock.unlink()


def load_state(root):
    path = path_in(root, STATE)
    if not path.exists():
        return {"schema": 1, "project_id": None, "milestones": {}}
    state = parse(read_file(path, contract.DEFAULT_LIMIT), STATE)
    schema(state, "review state")
    require(isinstance(state.get("milestones"), dict), "Invalid review state milestones")
    return state


def save_state(root, state):
    target = path_in(root, STATE)
    data = encode(state)
    require(len(data) <= contract.DEFAULT_LIMIT, "Persistent review history exceeds the state file byte limit")
    fd, name = tempfile.mkstemp(prefix="review-state-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def project_milestone(state, project, milestone):
    require(state["project_id"] in {None, project}, "Review state belongs to a different project")
    state["project_id"] = project
    return state["milestones"].setdefault(milestone, {
        "technical_status": "implementation-in-progress", "review_status": "not-requested",
        "current_package": None, "baseline": None, "packages": {}, "imports": {}, "tasks": {},
    })


def config_for(root, path):
    config = read_object(root, path) if path_in(root, path).exists() or path != CONFIG else {"schema": 1}
    fields(config, {"schema"}, {"profiles", "adapters", "max_bytes", "excluded_paths", "allow_opaque_builds",
                                "artifact_dir"}, "project review configuration")
    schema(config, "project configuration")
    profiles = identifiers(config.get("profiles", []), "profile")
    require(set(profiles) <= contract.PROFILES, "Unknown project evidence profile")
    adapters = [string(name, "adapter declaration path") for name in sequence(config.get("adapters", []), "adapters")]
    require(len(set(adapters)) == len(adapters), "Duplicate adapter declaration path")
    opaque = config.get("allow_opaque_builds", False)
    require(type(opaque) is bool, "Invalid opaque build sharing policy")
    return {"profiles": profiles, "adapters": adapters, "max_bytes": contract.limit(
        config.get("max_bytes", contract.DEFAULT_LIMIT)), "allow_opaque_builds": opaque,
        "excluded_paths": strings(config.get("excluded_paths", []), "excluded path pattern"),
        "artifact_dir": config.get("artifact_dir", OUTPUT)}


def request_for(root, path):
    request = read_object(root, path)
    fields(request, {"schema", "project", "milestone", "changes", "technical_status", "source_revision",
                     "criteria", "brief"},
           {"adapters", "expected_evidence", "omissions", "previous_baseline", "documents",
            "carry_baseline_evidence"}, "export request")
    schema(request, "export request")
    for name in ("project", "milestone"):
        fields(request[name], {"id", "name"}, label=name)
        match(contract.ID, request[name]["id"], f"{name} ID")
        string(request[name]["name"], name)
    if request.get("previous_baseline") is not None:
        match(contract.HASH, request["previous_baseline"], "previous baseline ID")
    require(type(request.get("carry_baseline_evidence", True)) is bool, "Invalid baseline evidence option")
    enum(request["technical_status"], contract.TECHNICAL_STATUSES, "technical status")
    match(contract.REV, request["source_revision"], "request source revision")
    return request


def excluded(config, name):
    return any(fnmatch.fnmatchcase(name.casefold(), pattern.casefold()) for pattern in config["excluded_paths"])


def add_omission(omissions, kind, criterion_ids, reason):
    row = {"type": kind, "criterion_ids": sorted(criterion_ids), "reason": reason}
    if row not in omissions:
        omissions.append(row)


def collect(root, request, config, rows, previous):
    evidence_rows, files, builds, adapter_ids, critical = {}, {}, {}, [], set()
    omissions = list(sequence(request.get("omissions", []), "omissions"))
    paths = [*config["adapters"], *strings(request.get("adapters", []), "adapter path")]
    require(len(set(paths)) == len(paths), "Duplicate adapter declaration path")
    revision = request["source_revision"]
    seen_ids, seen_paths, seen_builds = set(), set(), set()
    for path in paths:
        adapter = read_object(root, path)
        fields(adapter, {"schema", "id", "source_revision", "evidence"}, {"omissions", "builds"}, "adapter")
        schema(adapter, "adapter")
        adapter_id = match(contract.ID, adapter["id"], "adapter ID")
        require(adapter_id not in adapter_ids, f"Duplicate adapter ID: {adapter_id}")
        require(adapter["source_revision"] == revision, f"Stale evidence adapter: {adapter_id}")
        adapter_ids.append(adapter_id)
        omissions.extend(sequence(adapter.get("omissions", []), "adapter omissions"))
        for build in contract.records(adapter.get("builds", []), "build").values():
            fields(build, {"id", "source_revision", "evidence_id", "sha256"}, label="adapter build")
            require(build["id"] not in seen_builds, f"Duplicate build: {build['id']}")
            seen_builds.add(build["id"])
            builds[build["id"]] = build
        for entry in sequence(adapter["evidence"], "adapter evidence"):
            require(isinstance(entry, dict), "Invalid adapter evidence entry")
            support = {"source_path", "shareable", "critical"}
            item = {key: value for key, value in entry.items() if key not in support}
            key = match(contract.ID, item.get("id"), "adapter evidence ID")
            require(key not in seen_ids, f"Duplicate evidence: {key}")
            seen_ids.add(key)
            if "path" in item:
                contract.path_parts(item["path"])
                require(item["path"].casefold() not in seen_paths, f"Duplicate evidence path: {item['path']}")
                seen_paths.add(item["path"].casefold())
            related = set(identifiers(item.get("criterion_ids"), "adapter criterion"))
            require(related <= rows.keys(), "Adapter refers to an unknown criterion")
            kind = item.get("type")
            enum(kind, contract.CATEGORIES, "evidence type")
            needed = entry.get("critical", False) or any(
                rows[criterion]["required"] and key in rows[criterion]["evidence_ids"] for criterion in related
            )
            require(type(entry.get("critical", False)) is bool, "Invalid critical evidence flag")
            if needed:
                critical.add(key)
            shareable = entry.get("shareable", False)
            require(type(shareable) is bool, "Invalid shareable flag")
            if "path" not in item:
                require("source_path" not in entry, "External dependency cannot name a local source")
            try:
                require(shareable, "Evidence has no sharing approval")
                evidence([item], allow_opaque=config["allow_opaque_builds"])
                require(set(item["finding_ids"]) <= previous, "Evidence refers to an unknown previous finding")
                if "path" in item:
                    require(contract.archive_path(item["path"]) not in contract.CORE, "Reserved package path")
                    files[item["path"]] = collect_file(root, entry["source_path"], item["path"], config)
            except (KeyError, OSError, ReviewError) as exc:
                # Avoid leaking excluded names or OS paths into a transferable record.
                reason = f"Evidence {key} is unavailable, excluded by sharing policy, or exceeds the file budget."
                if needed and request["technical_status"] == "technically-validated":
                    raise ReviewError(f"Critical evidence {key}: {exc}") from exc
                add_omission(omissions, kind, related, reason)
                continue
            evidence_rows[key] = item
    unknown = {ref for row in rows.values() for ref in row["evidence_ids"]} - seen_ids
    require(not unknown, f"Criteria refer to undeclared evidence: {', '.join(sorted(unknown))}")
    for item in sequence(request.get("expected_evidence", []), "expected evidence"):
        fields(item, {"type", "criterion_ids"}, label="expected evidence")
        enum(item["type"], contract.CATEGORIES, "expected evidence type")
        for criterion in identifiers(item["criterion_ids"], "expected criterion"):
            require(criterion in rows, "Expected evidence refers to an unknown criterion")
            if not any(record["type"] == item["type"] and criterion in record["criterion_ids"]
                       for record in evidence_rows.values()) and not any(
                omission.get("type") == item["type"] and criterion in omission.get("criterion_ids", [])
                for omission in omissions if isinstance(omission, dict)
            ):
                add_omission(omissions, item["type"], [criterion], "No project collector supplied this evidence.")
    contract.omissions(omissions, rows.keys())
    return evidence_rows, files, builds, adapter_ids, critical, omissions


def collect_file(root, source, destination, config):
    parts = contract.path_parts(source, local=True)
    contract.check_sharing_path(parts)
    require(not excluded(config, source) and not excluded(config, destination), "Project sharing exclusion")
    suffix = contract.evidence_path(destination, allow_opaque=config["allow_opaque_builds"])
    require(Path(source).suffix.lower() == suffix, "Evidence source and destination file types disagree")
    path = path_in(root, source)
    size = path.stat().st_size
    require(size <= config["max_bytes"], "Evidence exceeds the file budget")
    if suffix in contract.TEXT_SUFFIXES:
        data = read_file(path, contract.METADATA_LIMIT)
        contract.inspect_text(data, destination)
        return Capture(root, path, len(data), sha256(data))
    with path.open("rb") as stream:
        digest = contract.stream_hash(stream, size)
    return Capture(root, path, size, digest)


def baseline_for(root, state, milestone, request, config):
    milestone_id = request["milestone"]["id"]
    anchor = ({"milestone_id": milestone_id, "package_id": milestone["baseline"]} if milestone["baseline"] else
              milestone.get("baseline_anchor", state.get("latest_baseline")))
    baseline_id = anchor["package_id"] if anchor else None
    require(request.get("previous_baseline") in {None, baseline_id},
            "Previous baseline differs from the recorded independent review")
    if anchor is None:
        return None, {}, [], []
    prior = state["milestones"][anchor["milestone_id"]]["packages"][baseline_id]
    findings = prior["review_findings"]
    baseline = {"package_id": baseline_id, "source_revision": prior["source_revision"], "evidence": [],
                "milestone_id": anchor["milestone_id"], "finding_ids": sorted(row["id"] for row in findings)}
    if not request.get("carry_baseline_evidence", True):
        return baseline, {}, findings, [{
            "type": "comparisons", "criterion_ids": [],
            "reason": "Prior findings are retained in the report. This export selects current evidence.",
        }]
    available, omissions = {}, []
    criterion_ids = {row["id"] for row in request["criteria"]}
    try:
        prior_path = path_in(root, prior["archive"])
        # Current sharing and total byte limits also apply to prior evidence as it is selected below.
        checked = contract.validate_package(prior_path, prior["max_bytes"])
        require(checked["package_id"] == baseline_id and checked["archive_sha256"] == prior["archive_sha256"],
                "Previous archive identity changed")
        for ref, item in checked["evidence"].items():
            related_findings = sorted(row["id"] for row in findings if ref in row["evidence_ids"])
            related_criteria = sorted(criterion_ids.intersection(item["criterion_ids"]))
            if not related_findings and not related_criteria:
                continue
            original = item.get("path")
            if original is None:
                add_omission(omissions, "comparisons", related_criteria, f"Baseline evidence {ref} was external.")
                continue
            destination = contract.comparison_path(original, archive_first=True)
            inventory = checked["manifest"]["inventory"][original]
            try:
                contract.evidence_path(contract.logical_path(destination),
                                       allow_opaque=config["allow_opaque_builds"], original=True)
                require(not excluded(config, original) and not excluded(config, destination),
                        "Baseline sharing exclusion")
                require(inventory["size"] <= config["max_bytes"], "Baseline evidence exceeds the file budget")
            except ReviewError:
                add_omission(omissions, "comparisons", related_criteria,
                             f"Baseline evidence {ref} is excluded or too large.")
                continue
            capture = Capture(root, prior_path, inventory["size"], inventory["sha256"], original)
            available[destination] = (capture, {"original_path": original, "path": destination,
                                                "sha256": capture.sha256, "finding_ids": related_findings,
                                                "criterion_ids": related_criteria})
        if not available and not omissions:
            add_omission(omissions, "comparisons", [], "No previous evidence maps to the current review scope.")
    except (OSError, ReviewError, zipfile.BadZipFile):
        available.clear()
        add_omission(omissions, "comparisons", [], "The original baseline archive is unavailable or failed validation.")
    return baseline, available, findings, omissions


def markdown(title, sections):
    lines = [f"# {title}"]
    for heading, value in sections:
        lines.extend(("", f"## {heading}", ""))
        if isinstance(value, str):
            lines.append(value)
        else:
            lines.extend([f"- {item}" for item in value] or ["None recorded."])
    return ("\n".join(lines) + "\n").encode()


def package_docs(request, brief, profile, rows, omissions, previous, findings, documents):
    project, milestone = request["project"], request["milestone"]
    baseline_note = ("Initial review baseline." if previous is None else
                     f"Package `{previous['package_id']}` at source `{previous['source_revision']}`.")
    findings_text = [
        f"{item['id']} ({item['severity']}, {item['priority']}) — {item['description']}"
        for item in findings
    ]
    status = "awaiting-independent-review" if profile == "full" else "technical-handoff"
    start = [
        ("Project and purpose", f"{project['name']}. {brief['purpose']}"),
        ("Current milestone", milestone["name"]),
        ("Review scope", brief["review_scope"]),
        ("Review sequence", "Read PROJECT_STATE.md, GDD.md, ITERATION_REPORT.md and ACCEPTANCE.md. "
         "Use OPEN_QUESTIONS.md to resume discovery and PLAYTEST.md for hands-on checks."),
    ]
    if profile == "full":
        start.extend([
            ("Intended experience", brief["intended_experience"]),
            ("Previous review", [baseline_note, *findings_text]),
            ("Inspection order", brief["inspection_order"]),
            ("Runtime access", brief["runtime_access"]),
            ("Decision requested", brief["decision_requested"]),
        ])
    start.append(("Package limitations", [*brief["package_limitations"], *(
        f"{item['type']} ({', '.join(item['criterion_ids']) or 'package'}) — {item['reason']}"
        for item in omissions
    )]))
    checks = [
        f"{row['id']} — {row['verdict']} ({row['verification_method']}). {row['description']} "
        f"Evidence: {', '.join(row['evidence_ids']) or 'none'}. "
        f"Limits: {' '.join(row['limitations']) or 'None recorded.'}"
        for row in rows.values()
    ]
    comparisons = [f"{item['path']} — {', '.join([*item['finding_ids'], *item['criterion_ids']])}"
                   for item in (previous or {}).get("evidence", [])]
    generated = {
        "START_HERE.md": markdown("Start here", start),
        "PROJECT_STATE.md": markdown("Iteration and review state", [
            ("Project and milestone", f"{project['name']} · {milestone['name']}"),
            ("Git source", f"`{request['source_revision']}`"),
            ("Technical status", request["technical_status"]),
            ("Product review status for this package", status),
            ("Known defects", brief["defects"]), ("Unresolved blockers", brief["blockers"]),
            ("Unverified claims", brief["unverified_claims"]), ("Remaining work", brief["remaining_work"]),
        ]),
        "GDD.md": markdown("Product design context", [
            ("Goals", brief.get("goals", [])), ("Audience and use cases", brief.get("audience_use_cases", [])),
            ("Design pillars", brief.get("design_pillars", [])), ("Requirements", brief.get("requirements", [])),
            ("Non-goals", brief.get("non_goals", [])),
        ]),
        "ITERATION_REPORT.md": markdown("Latest implementation delta", [
            ("Scope", brief["review_scope"]), ("Implemented", brief["implemented"]),
            ("Previous baseline", baseline_note), ("Previous findings", findings_text),
            ("Implemented resolutions", brief.get("resolutions", [])),
            ("New capabilities", brief.get("new_capabilities", [])), ("Regressions", brief.get("regressions", [])),
            ("Unresolved findings", brief.get("unresolved_findings", [])),
            ("Changed acceptance predicates", brief.get("criterion_changes", [])),
            ("Available comparison files", comparisons),
        ]),
        "ACCEPTANCE.md": markdown("Acceptance", [
            ("Technical evidence", checks),
            ("Owner experiential acceptance", "This export carries evidence for review. "
             "Record the owner's explicit milestone decision in the authoritative project record."),
        ]),
        "DECISIONS.md": markdown("Product decisions", [("Recorded decisions", brief.get("decisions", []))]),
        "ROADMAP.md": markdown("Roadmap", [("Current direction", brief.get("roadmap", []))]),
        "OPEN_QUESTIONS.md": markdown("Open questions", [
            ("Recommended next product discussion", brief.get("decision_requested", "Review open work and blockers.")),
            ("Questions and unverified claims", brief["unverified_claims"]), ("Blockers", brief["blockers"]),
        ]),
        "PLAYTEST.md": markdown("Playtest", [
            ("Runtime access", brief.get("runtime_access", [])), ("Inspection order", brief.get("inspection_order", [])),
            ("Evidence limitations", brief["package_limitations"]),
        ]),
        "evidence/README.md": b"# Evidence\n\nSee ../evidence-index.json for captures, verification and omissions.\n",
        "references/README.md": b"# References\n\nSee ../evidence-index.json for the supplied reference files.\n",
    }
    if profile == "full":
        generated["REVIEW_PROMPT.md"] = read_file(PROMPT)
    for name, content in documents.items():
        if name in {"PROJECT_STATE.md", "ITERATION_REPORT.md", "ACCEPTANCE.md", "OPEN_QUESTIONS.md"}:
            generated[name] = content.rstrip() + b"\n\n---\n\n" + generated[name]
        else:
            generated[name] = content
    return generated


def committed_documents(root, request, config):
    documents = request.get("documents", {})
    fields(documents, set(), contract.ARCHIVE_DOCS, "project documents")
    result = {}
    for name, source in documents.items():
        contract.check_sharing_path(contract.path_parts(source, local=True))
        require(source.endswith(".md") and not excluded(config, source) and not excluded(config, name),
                f"Unshareable project document for {name}")
        tree = git(root, "ls-tree", request["source_revision"], "--", f":(literal){source}")
        require(tree.startswith((b"100644 blob ", b"100755 blob ")), f"Expected committed Markdown for {name}")
        object_name = f"{request['source_revision']}:{source}"
        require(int(git(root, "cat-file", "-s", object_name)) <= contract.METADATA_LIMIT,
                f"Project document is too large: {name}")
        data = git(root, "cat-file", "blob", object_name)
        require(contract.inspect_text(data, name).strip(), f"Empty project document: {name}")
        result[name] = data
    return result


def select_evidence(rows, available, builds, omitted, dropped, *, incomplete):
    """Close the dependency graph and avoid reporting a verdict without its evidence."""
    selected = {key: row for key, row in available.items() if key not in dropped}
    selected_builds = [row for row in builds.values() if row["evidence_id"] in selected]
    build_ids = {row["id"] for row in selected_builds}
    selected = {key: row for key, row in selected.items()
                if row["build_id"] is None or row["build_id"] in build_ids}
    for build in selected_builds:
        require(build["evidence_id"] in selected, "Build declarations reference conflicting build identities")
    final = {}
    for key, row in rows.items():
        refs = [ref for ref in row["evidence_ids"] if ref in selected]
        if len(refs) == len(row["evidence_ids"]):
            final[key] = row
            continue
        limitation = "Some declared evidence is unavailable in this package. Consult evidence-index.json."
        verdict = row["verdict"]
        if verdict == "PASS" or (not refs and verdict in {"FAIL", "PARTIAL"}):
            require(verdict != "FAIL" or incomplete, f"Negative finding {key} needs preserved evidence")
            verdict = "PARTIAL" if refs else "UNVERIFIED"
        final[key] = {**row, "evidence_ids": refs, "verdict": verdict,
                      "limitations": [*row["limitations"], limitation]}
    for key in available.keys() - selected.keys():
        row = available[key]
        reason = "Package byte budget." if key in dropped else "The associated build evidence is unavailable."
        add_omission(omitted, row["type"], row["criterion_ids"], f"Evidence {key} omitted. {reason}")
    return final, selected, selected_builds


def envelope(request, config, profile, version, previous, findings, rows, collected, prior_files, stage, documents):
    available, evidence_files, builds, adapter_ids, critical, omissions = collected
    for row in rows.values():
        if row["verdict"] in {"FAIL", "PARTIAL"}:
            critical.update(row["evidence_ids"])
    incomplete = request["technical_status"] != "technically-validated"
    if incomplete:
        critical.intersection_update(available)
    for key in list(critical):
        require(key in available, f"Required or negative evidence {key} is unavailable")
        build_id = available[key]["build_id"]
        if build_id is not None:
            require(build_id in builds, f"Unknown critical evidence build: {build_id}")
            critical.add(builds[build_id]["evidence_id"])
    brief = request["brief"]
    fields(brief, BRIEF if profile == "full" else TECHNICAL_BRIEF, BRIEF, "review brief")
    scalar = {"purpose", "intended_experience", "review_scope", "decision_requested"}
    for name, value in brief.items():
        string(value, name) if name in scalar else strings(value, name)
    if profile == "full":
        for name in ("inspection_order", "runtime_access", "goals", "audience_use_cases", "design_pillars",
                     "requirements", "roadmap"):
            require(brief[name], f"Full review needs {name}")
    timestamp = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    budget = config["max_bytes"]
    drop_order = sorted((key for key in available.keys() - critical if "path" in available[key]),
                        key=lambda key: (-evidence_files[available[key]["path"]].size, key))
    # Keep the previous comparison ahead of supplemental captures.
    drop_order.extend(sorted(prior_files, key=lambda name: (-prior_files[name][0].size, name)))
    dropped = set()
    archive_path = stage / "package.zip"
    while True:
        omitted = list(omissions)
        criteria, selected, chosen_builds = select_evidence(rows, available, builds, omitted, dropped,
                                                           incomplete=incomplete)
        require(critical <= selected.keys(), "A required evidence dependency is missing")
        baseline = None if previous is None else {**previous, "evidence": [
            entry for name, (_, entry) in sorted(prior_files.items()) if name not in dropped
        ]}
        for name in sorted(prior_files.keys() & dropped):
            add_omission(omitted, "comparisons", prior_files[name][1]["criterion_ids"],
                         f"Baseline evidence {name} omitted to fit the package byte budget.")
        content = package_docs(request, brief, profile, criteria, omitted, baseline, findings, documents)
        content[contract.MATRIX] = encode({"schema": 1, "criteria": list(criteria.values())})
        indexed = [row | {"path": contract.archive_path(row["path"])} if "path" in row else row
                   for row in selected.values()]
        content[contract.INDEX] = encode({"schema": 1, "evidence": indexed, "omissions": omitted})
        captured = {contract.archive_path(row["path"]): evidence_files[row["path"]]
                    for row in selected.values() if "path" in row}
        captured.update({name: item[0] for name, item in prior_files.items() if name not in dropped})
        manifest = {
            "schema": 1, "productharness_version": version, "project": request["project"],
            "milestone": request["milestone"], "source_revision": request["source_revision"],
            "technical_status": request["technical_status"], "working_tree": "clean-source",
            "evidence_count": len(selected), "builds": chosen_builds,
            "previous_baseline": baseline, "exported_at": timestamp,
            "configuration": {"profile": profile, "profiles": config["profiles"], "adapter_ids": adapter_ids,
                              "max_bytes": budget, "allow_opaque_builds": config["allow_opaque_builds"]},
            "inventory": ({name: {"size": len(data), "sha256": sha256(data)} for name, data in content.items()}
                          | {name: {"size": file.size, "sha256": file.sha256} for name, file in captured.items()}),
        }
        content[contract.MANIFEST] = encode(manifest)
        total = sum(map(len, content.values())) + sum(file.size for file in captured.values())
        if total <= budget and len(content) + len(captured) <= contract.MAX_ENTRIES:
            contract.unique_paths([*content, *captured])
            with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for name in sorted([*content, *captured]):
                    entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                    entry.external_attr = (stat.S_IFREG | 0o644) << 16
                    entry.compress_type = zipfile.ZIP_DEFLATED
                    if name in captured:
                        entry.file_size = captured[name].size
                        with archive.open(entry, "w") as destination:
                            captured[name].copy(destination)
                    else:
                        archive.writestr(entry, content[name])
            if archive_path.stat().st_size <= budget:
                return archive_path, contract.validate_package(archive_path, budget)
        if not drop_order:
            raise ReviewError("Core documents and required evidence exceed the package budget. "
                              "Increase max_bytes or provide smaller equivalent captures.")
        dropped.add(drop_order.pop(0))


def output_directory(root, config):
    name = string(config["artifact_dir"], "artifact directory")
    directory = path_in(root, f"{name}/probe").parent
    require(git(root, "check-ignore", "-q", "--", f"{name}/probe", absent=True) is not None
            and not git(root, "ls-files", "-z", "--", name),
            f"Add /{name}/ to the project Git ignore rules and keep this artifact directory untracked")
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def same_source(root, revision):
    head = current_revision(root)
    if not clean_source(root):
        return False
    if head == revision:
        return True
    # A scoped review-state commit can follow capture without invalidating the product tree.
    if git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{revision}^{{commit}}",
           absent=True) is None or git(root, "merge-base", "--is-ancestor", revision, head, absent=True) is None:
        return False
    paths = git(root, "diff", "--no-renames", "--name-only", "-z", revision, head, "--")
    if any(os.fsdecode(path) != STATE for path in paths.strip(b"\0").split(b"\0") if path):
        return False
    return not git(root, "log", "--full-history", "--format=%H", "-1", f"{revision}..{head}", "--", ".",
                   f":(exclude,top,literal){STATE}")


def criterion_contract(rows):
    return {key: {field: row[field] for field in ("description", "scope", "required", "judgment")}
            for key, row in rows.items()}


def export(root, args):
    request = request_for(root, args.request)
    profile = classify(request["changes"], args.owner_override)
    if args.manual and profile != "full":
        require(args.owner_override != "none", "Manual export conflicts with the owner override")
        profile = args.owner_override or "full"
    revision = request["source_revision"]
    with state_lock(root):
        state = load_state(root)
        milestone = project_milestone(state, request["project"]["id"], request["milestone"]["id"])
        milestone["technical_status"] = request["technical_status"]
        if profile == "none":
            milestone["last_export"] = {"profile": profile, "owner_override": args.owner_override,
                                        "status": "not-requested"}
            milestone.pop("export_failure", None)
            # An override changes the export policy, not a verdict from prior owner feedback.
            if milestone["review_status"] != "product-accepted":
                milestone["review_status"] = "not-requested"
            save_state(root, state)
            return {"profile": profile, "review_status": milestone["review_status"]}
        try:
            require(same_source(root, revision), "Capture from the requested clean source revision and retry")
            config = config_for(root, args.config)
            version = installation_version(root)
            if profile == "technical":
                config["max_bytes"] = min(config["max_bytes"], 4 * 1024 * 1024)
            rows = contract.criteria(request["criteria"], revision)
            require(all(row["verification_method"] not in {"independent-review", "owner-feedback"}
                        for row in rows.values()), "Import owner and independent verdicts through the review entry point")
            predicates = criterion_contract(rows)
            current = milestone["current_package"]
            if profile == "full" and current:
                old = milestone["packages"][current]["criterion_contract"]
                changed = sorted(key for key, row in old.items() if row["required"] and predicates.get(key) != row)
                require(not changed or (args.owner_approve_criteria_changes
                        and isinstance(request["brief"], dict) and request["brief"].get("criterion_changes")),
                        f"Record owner approval and explain changes to required criteria: {', '.join(changed)}")
            previous, prior_files, findings, prior_omissions = (
                baseline_for(root, state, milestone, request, config) if profile == "full" else (None, {}, [], [])
            )
            collected = collect(root, request, config, rows, set(previous["finding_ids"] if previous else ()))
            collected[-1].extend(prior_omissions)
            destination = output_directory(root, config)
            with tempfile.TemporaryDirectory(prefix="review-", dir=destination) as scratch:
                stage = Path(scratch)
                archive, checked = envelope(request, config, profile, version, previous, findings, rows,
                                            collected, prior_files, stage, committed_documents(root, request, config))
                require(same_source(root, revision), "Source changed during export. Recapture and retry")
                package_id = checked["package_id"]
                publish = stage / "validated"
                publish.mkdir()
                target = destination / package_id
                require(not os.path.lexists(target), "A package directory already exists for this manifest")
                project_id, milestone_id = (request[item]["id"] for item in ("project", "milestone"))
                name = f"{project_id}-product-review-{milestone_id}-{revision}.zip"
                maximum = min(120, 239 - len(target.relative_to(root).as_posix()))
                if len(name) > maximum:
                    width = (maximum - len(f"-product-review--{revision}.zip")) // 2
                    require(width >= 1, "Use a shorter review artifact directory")
                    name = f"{project_id[:width]}-product-review-{milestone_id[:width]}-{revision}.zip"
                archive.rename(publish / name)
                (publish / "archive.sha256").write_bytes(f"{checked['archive_sha256']}  {name}\n".encode())
                (publish / "manifest.sha256").write_bytes(
                    f"{checked['manifest_sha256']}  {contract.MANIFEST}\n".encode())
                local_archive = target / name
                # Confirm the retained archive will be addressable using the same safe-path rules during import.
                contract.path_parts(local_archive.relative_to(root).as_posix(), local=True)
                receipt = {
                    "archive": local_archive.relative_to(root).as_posix(), "archive_sha256": checked["archive_sha256"],
                    "source_revision": revision, "profile": profile, "max_bytes": config["max_bytes"],
                    "technical_status": request["technical_status"],
                    "criterion_contract": predicates,
                    "owner_approved_criteria_changes": args.owner_approve_criteria_changes,
                }
                publish.rename(target)
                try:
                    milestone["packages"][package_id] = receipt
                    milestone["last_export"] = {"profile": profile, "owner_override": args.owner_override,
                                                "status": "validated", "package_id": package_id}
                    if profile == "full":
                        milestone.setdefault("baseline_anchor", state.get("latest_baseline"))
                        milestone["current_package"] = package_id
                        milestone["review_status"] = "awaiting-independent-review"
                    elif milestone["review_status"] not in {
                        "awaiting-independent-review", "changes-requested", "product-accepted", "review-blocked",
                    }:
                        milestone["review_status"] = "technical-handoff"
                    milestone.pop("export_failure", None)
                    save_state(root, state)
                except (OSError, ReviewError, ValueError):
                    target.rename(publish)
                    raise
            return {
                "archive": str(local_archive), "archive_bytes": checked["archive_bytes"],
                "archive_sha256": checked["archive_sha256"], "manifest_sha256": checked["manifest_sha256"],
                "archive_checksum": str(target / "archive.sha256"), "manifest_checksum": str(target / "manifest.sha256"),
                "source_revision": revision, "profile": profile, "review_status": milestone["review_status"],
                "technical_status": request["technical_status"], "package_id": package_id,
                "omissions": checked["omissions"],
            }
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            # Reload the preceding state so an interrupted publication cannot leave a successful receipt behind.
            state = load_state(root)
            milestone = project_milestone(state, request["project"]["id"], request["milestone"]["id"])
            milestone["technical_status"] = request["technical_status"]
            if profile == "full" or milestone["current_package"] is None:
                milestone["review_status"] = "review-export-blocked"
            milestone["last_export"] = {"profile": profile, "owner_override": args.owner_override,
                                        "status": "review-export-blocked"}
            milestone["export_failure"] = {"source_revision": revision, "reason": str(exc),
                                          "recovery": "Resolve the reported cause and rerun the same export."}
            save_state(root, state)
            raise ReviewError(f"Review export blocked. {exc} Resolve the cause and retry.") from exc


def feedback_file(path):
    raw = read_file(Path(path))
    if Path(path).suffix.lower() == ".md":
        document = raw.decode("utf-8")
        blocks = re.findall(r"(?ms)^\x60\x60\x60json[ \t]*\r?\n(.*?)^\x60\x60\x60[ \t]*\r?$", document)
        require(len(blocks) == 1, "Markdown feedback needs exactly one fenced JSON payload")
        payload = blocks[0].encode()
    else:
        payload = raw
    value = parse(payload, "review feedback")
    fields(value, {"schema", "package_id", "source_revision", "verdict", "findings", "criterion_updates",
                   "next_milestone", "accepted_limitations", "unverified_conditions", "harness_proposals",
                   "next_implementation_prompt", "uninspected_evidence_ids"},
           {"synthetic", "resolved_finding_ids"}, "review feedback")
    schema(value, "review feedback")
    match(contract.HASH, value["package_id"], "reviewed package ID")
    match(contract.REV, value["source_revision"], "reviewed source revision")
    enum(value["verdict"], contract.REVIEW_VERDICTS, "review verdict")
    require(type(value.get("synthetic", False)) is bool, "Invalid synthetic feedback flag")
    string(value["next_milestone"], "next milestone")
    string(value["next_implementation_prompt"], "implementation prompt")
    for name in ("accepted_limitations", "unverified_conditions", "harness_proposals"):
        strings(value[name], name)
    return raw, value


def inspect_feedback(feedback, package):
    rows, evidence_rows = package["matrix"], package["evidence"]
    uninspected = set(identifiers(feedback["uninspected_evidence_ids"], "uninspected evidence"))
    require(uninspected <= evidence_rows.keys(), "Unknown uninspected evidence")
    findings = contract.records(feedback["findings"], "finding")
    for item in findings.values():
        fields(item, {"id", "description", "basis", "criterion_ids", "evidence_ids", "severity", "priority",
                      "required_correction"}, label="finding")
        string(item["description"], "finding description")
        enum(item["basis"], {"verified", "assumption", "subjective"}, "finding basis")
        enum(item["severity"], {"blocking", "significant", "optional", "unverified"}, "finding severity")
        enum(item["priority"], {"high", "medium", "low"}, "finding priority")
        if item["required_correction"] is not None:
            string(item["required_correction"], "required correction")
        require(item["severity"] != "blocking" or item["required_correction"] is not None,
                "A blocking finding needs a required correction")
        related = set(identifiers(item["criterion_ids"], "finding criterion"))
        require(related <= rows.keys(), "Unknown finding criterion")
        refs = set(identifiers(item["evidence_ids"], "finding evidence"))
        require(refs <= evidence_rows.keys(), "Unknown finding evidence")
        if item["basis"] in {"verified", "subjective"}:
            require(refs and not refs & uninspected, "Observed findings need inspected evidence")
    updates = contract.records(feedback["criterion_updates"], "criterion update")
    for item in updates.values():
        fields(item, {"id", "verdict", "evidence_ids", "reason"}, label="criterion update")
        key = item["id"]
        require(key in rows, "Unknown criterion in feedback update")
        enum(item["verdict"], contract.VERDICTS, "criterion update verdict")
        string(item["reason"], "criterion update reason")
        refs = set(identifiers(item["evidence_ids"], "criterion update evidence"))
        require(refs <= set(rows[key]["evidence_ids"]), "Criterion update evidence is outside the reviewed criterion")
        if item["verdict"] in {"PASS", "PARTIAL", "FAIL"}:
            require(refs and not refs & uninspected, "A criterion verdict needs inspected evidence")
        require(item["verdict"] != "NOT_APPLICABLE" or rows[key]["verdict"] == "NOT_APPLICABLE"
                or not rows[key]["required"], "Feedback cannot make a required criterion inapplicable")
    return findings, updates


def plan_tasks(milestone, findings, feedback, package_id):
    tasks = milestone["tasks"]
    resolved = set(identifiers(feedback.get("resolved_finding_ids", []), "resolved findings"))
    require(resolved <= tasks.keys() and not resolved & findings.keys(), "Unknown or conflicting resolved finding")
    for key in resolved:
        tasks[key]["status"] = "resolved-by-review"
        tasks[key]["resolution_package"] = package_id
    for key, row in findings.items():
        if row["required_correction"] is None:
            continue
        task = tasks.setdefault(key, {"id": key, "status": "open", "first_package": package_id})
        if task["status"] == "resolved-by-review":
            task["status"] = "open"
        task.update({
            "correction": row["required_correction"], "severity": row["severity"], "priority": row["priority"],
            "criterion_ids": row["criterion_ids"], "last_package": package_id,
        })


def accept_review(receipt, milestone, feedback, checked, updates):
    require(feedback["verdict"] == "accept" and not feedback.get("synthetic"),
            "Product acceptance requires an actual independent accept verdict")
    require(receipt["technical_status"] == "technically-validated",
            "Product acceptance requires technical validation at the reviewed revision")
    require(not any(task["status"] == "open" for task in milestone["tasks"].values()),
            "Explicitly resolve required review corrections before accepting")
    for key, row in checked["matrix"].items():
        verdict = updates.get(key, row)["verdict"]
        if row["required"]:
            require(verdict == "PASS", f"Required criterion {key} remains open")
            if row["judgment"] == "subjective":
                require(key in updates, f"Subjective criterion {key} needs an independent review verdict")
    milestone["review_status"] = "product-accepted"


def import_feedback(root, args):
    raw, feedback = feedback_file(args.feedback)
    synthetic = feedback.get("synthetic", False)
    require(synthetic == args.fixture and not (synthetic and args.owner_authorized),
            "Synthetic feedback is restricted to fixtures and cannot authorize acceptance")
    package_id = feedback["package_id"]
    revision = feedback["source_revision"]
    with state_lock(root):
        state = load_state(root)
        matches = [(key, value) for key, value in state["milestones"].items() if package_id in value["packages"]]
        require(len(matches) == 1, "Unknown reviewed package. Import into the project that exported it")
        milestone_id, milestone = matches[0]
        receipt = milestone["packages"][package_id]
        require(receipt["source_revision"] == revision, "Feedback source revision does not match its package")
        require(receipt["profile"] == "full" and package_id == milestone["current_package"]
                and milestone["review_status"] != "review-export-blocked" and same_source(root, revision),
                "Stale feedback. Review the current full package from the current clean product source")
        checked = contract.validate_package(path_in(root, receipt["archive"]), receipt["max_bytes"])
        manifest = checked["manifest"]
        require(checked["package_id"] == package_id and checked["archive_sha256"] == receipt["archive_sha256"]
                and manifest["source_revision"] == revision and manifest["milestone"]["id"] == milestone_id
                and manifest["technical_status"] == receipt["technical_status"]
                and manifest["project"]["id"] == state["project_id"], "Stored review package identity mismatch")
        findings, updates = inspect_feedback(feedback, checked)
        key = sha256(raw)
        previous_import = milestone["imports"].get(key)
        if previous_import:
            if args.owner_authorized and not previous_import["owner_authorized"]:
                require(receipt.get("latest_feedback") == key, "A newer review supersedes this feedback")
                accept_review(receipt, milestone, feedback, checked, updates)
                previous_import["owner_authorized"] = True
                require(same_source(root, revision), "Source changed during review import")
                save_state(root, state)
        else:
            require(milestone["review_status"] != "product-accepted",
                    "The owner accepted this package already. Export a new review cycle for changes")
            plan_tasks(milestone, findings, feedback, package_id)
            milestone["review_status"] = {
                "accept": "awaiting-owner-acceptance", "conditionally-accept": "changes-requested",
                "request-changes": "changes-requested", "blocked": "review-blocked",
            }[feedback["verdict"]]
            if args.owner_authorized:
                accept_review(receipt, milestone, feedback, checked, updates)
            milestone["imports"][key] = {
                "package_id": package_id, "verdict": feedback["verdict"], "owner_authorized": args.owner_authorized,
                "original_base64": base64.b64encode(raw).decode("ascii"),
                "format": "markdown" if Path(args.feedback).suffix.lower() == ".md" else "json",
                "criterion_updates": updates, "accepted_limitations": feedback["accepted_limitations"],
                "unverified_conditions": feedback["unverified_conditions"], "synthetic": synthetic,
            }
            receipt["latest_feedback"] = key
            if feedback["verdict"] != "blocked":
                receipt["review_findings"] = list(findings.values())
                milestone["baseline"] = package_id
                state["latest_baseline"] = {"milestone_id": milestone_id, "package_id": package_id}
            milestone["next_milestone"] = feedback["next_milestone"]
            milestone["next_implementation_prompt"] = feedback["next_implementation_prompt"]
            milestone["harness_proposals"] = feedback["harness_proposals"]
            require(same_source(root, revision), "Source changed during review import")
            save_state(root, state)
    return {"package_id": package_id, "source_revision": revision, "milestone_id": milestone_id,
            "review_status": milestone["review_status"], "technical_status": receipt["technical_status"],
            "synthetic": synthetic, "already_imported": previous_import is not None,
            "follow_up_tasks": list(milestone["tasks"].values()), "next_milestone": milestone["next_milestone"],
            "state": str(root / STATE)}


def verify(args):
    receipt = contract.validate_package(args.archive, args.max_bytes)
    for field in ("archive_sha256", "manifest_sha256"):
        expected = getattr(args, field)
        if expected is not None:
            require(expected == receipt[field], f"Detached {field.replace('_', ' ')} does not match")
    return {name: receipt[name] for name in ("package_id", "archive_sha256", "manifest_sha256", "archive_bytes")} | {
        "source_revision": receipt["manifest"]["source_revision"],
        "profile": receipt["manifest"]["configuration"]["profile"], "omissions": receipt["omissions"],
    }


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    profile = commands.add_parser("classify", help="decide the review profile from declared change types")
    profile.add_argument("changes", nargs="+", choices=sorted(FULL_CHANGES | TECHNICAL_CHANGES))
    profile.add_argument("--owner-override", choices=["full", "technical", "none"])
    create = commands.add_parser("export", help="create a validated package and record its receipt")
    ingest = commands.add_parser("import", help="reconcile portable feedback with project review state")
    for command in (create, ingest):
        command.add_argument("--target", default=".", help="project Git root")
    create.add_argument("--request", required=True, help="project-relative export request JSON")
    create.add_argument("--config", default=CONFIG, help="project-relative review configuration JSON")
    create.add_argument("--manual", action="store_true", help="request a full review for a technical task")
    create.add_argument("--owner-override", choices=["full", "technical", "none"],
                        help="apply an explicit product owner decision for this milestone")
    create.add_argument("--owner-approve-criteria-changes", action="store_true",
                        help="record explicit owner approval of changed or removed required predicates")
    ingest.add_argument("--feedback", required=True, help="path to feedback JSON or Markdown with a JSON block")
    ingest.add_argument("--owner-authorized", action="store_true", help="record explicit owner approval of acceptance")
    ingest.add_argument("--fixture", action="store_true", help="allow a synthetic test review without acceptance")
    implementation = commands.add_parser("intake", help="validate and stage an approved implementation ZIP or Markdown")
    implementation.add_argument("package")
    implementation.add_argument("--target", default=".", help="project Git root")
    implementation.add_argument("--baseline", help="full baseline commit for a standalone Markdown task")
    implementation.add_argument("--project", help="project ID for a standalone Markdown task")
    implementation.add_argument("--scope", action="append", help="affected relative file or directory for Markdown")
    implementation.add_argument("--inbox", default=implementation_package.INBOX, help="project-relative Git-ignored directory")
    implementation.add_argument("--dry-run", action="store_true", help="validate without staging any files")
    validate = commands.add_parser("validate", help="check a portable archive without extracting it")
    validate.add_argument("archive")
    validate.add_argument("--max-bytes", type=int, default=contract.DEFAULT_LIMIT)
    validate.add_argument("--archive-sha256")
    validate.add_argument("--manifest-sha256")
    return cli


def main(argv=None):
    try:
        args = parser().parse_args(argv)
        if args.command == "classify":
            result = {"profile": classify(args.changes, args.owner_override)}
        elif args.command == "validate":
            result = verify(args)
        elif args.command == "intake":
            result = implementation_package.intake(repo_root(args.target), args, git=git,
                                                   current_revision=current_revision, load_state=load_state,
                                                   output_directory=output_directory, read_file=read_file)
        else:
            root = repo_root(args.target)
            result = (export if args.command == "export" else import_feedback)(root, args)
        print(encode(result).decode(), end="")
    except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile) as exc:
        print(f"ProductHarness review: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
