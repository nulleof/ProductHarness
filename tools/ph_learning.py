"""Save sanitized proposals and finish verified shared improvements locally."""

import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys

import productharness as ph
from ph_shared import GUIDE, encode, git_names, read_json


PENDING = "learning.json"
PROPOSAL = re.compile(r"ph-[0-9a-f]{24}")
FIELDS = {
    "category": "Category and affected harness version",
    "reproduction": "Synthetic reproduction",
    "expected": "Expected behavior",
    "observed": "Observed behavior and shareable evidence",
    "hypothesis": "Root-cause hypothesis",
    "change": "Proposed minimal change",
    "risks": "Potential unintended consequences",
    "regression": "Regression scenario and observable checks",
}
PRIVATE_PATTERNS = (
    r"(?i)(?:file://|[a-z]:[\\/]|(?:^|[\s`(])~?[\\/](?:Users|home|work|mnt|var|tmp|private|opt|workspace|projects|repos|root)[\\/]|\\\\[\w.]+\\)",
    r"[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}",
    r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:gh[pours]_[A-Za-z0-9_]{16,}|github_pat_[A-Za-z0-9_]{16,}|sk-[\w-]{16,}|AKIA[A-Z0-9]{16})",
    r"(?i)(?:authorization:\s*bearer\s+\S+|https?://[^/\s@]+@|(?:password|api[_-]?key|secret|token)\s*[:=]\s*[\"']?[\w+/-]{16,})",
    r"(?i)^\s*(?:user|assistant|system|developer|tool)\s*[:>]",
)
VERSION_ENTRY = "release.json"
CHANGELOG = "CHANGELOG.md"


def privacy_check(data):
    for line in data.splitlines():
        ph.require(not any(re.search(pattern, line) for pattern in PRIVATE_PATTERNS),
                   "Potential private material detected. Rewrite from synthetic evidence without paths or raw data.")


def proposal_path(proposal):
    ph.require(isinstance(proposal, str) and PROPOSAL.fullmatch(proposal), "Invalid proposal ID")
    return f"proposals/{proposal}.md"


def save_proposal(shared, stream):
    data = stream.read(16385)
    ph.require(len(data) <= 16384, "Proposal exceeds the structured input limit")
    fields = ph.json_object(data, "proposal input")
    ph.require(fields.keys() == FIELDS.keys(), "Supply the eight sanitized proposal fields")
    for value in fields.values():
        ph.require(isinstance(value, str) and 0 < len(value.strip()) <= 1600
                   and all(char.isprintable() or char == "\n" for char in value)
                   and not re.search(r"https?://|```|^#", value, re.IGNORECASE | re.MULTILINE),
                   "Proposal fields must use short synthetic prose without URLs, code blocks, or headings")
        privacy_check(value)
    body = "".join(f"## {title}\n\n{fields[name].strip()}\n\n" for name, title in FIELDS.items()).encode()
    proposal = f"ph-{ph.digest(body)[:24]}"
    path = proposal_path(proposal)
    content = f"# ProductHarness proposal {proposal}\n\n".encode() + body
    previous = ph.read_target(shared.root, path)
    ph.require(previous is None or previous == content, "Existing proposal content differs")
    if previous is None:
        ph.atomic_write(shared.root, path, content)
    return proposal


def verify_proposal(shared, proposal):
    data = ph.read_target(shared.root, proposal_path(proposal))
    header = f"# ProductHarness proposal {proposal}\n\n".encode()
    ph.require(data and data.startswith(header) and
               f"ph-{ph.digest(data[len(header):])[:24]}" == proposal, "Proposal is missing or altered")
    privacy_check(data.decode())


def canonical(shared):
    return ph.repo_root(shared.config()["source"])


def head(root):
    return ph.git(root, "rev-parse", "--verify", "HEAD").decode().strip()


def branch(root):
    return ph.git(root, "symbolic-ref", "--quiet", "HEAD").decode().strip()


def clean(root):
    return not ph.git(root, "status", "--porcelain=v1", "--untracked-files=all")


def receipt_path(proposal):
    proposal_path(proposal)
    return f"completed/{proposal}.json"


def worktree_path(shared, proposal):
    proposal_path(proposal)
    parent = ph.target_path(shared.root, "worktrees/pending").parent
    path = parent / proposal
    if os.path.lexists(path):
        info = path.lstat()
        ph.require(stat.S_ISDIR(info.st_mode) and not
                   (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT),
                   "Pending worktree path is an unsafe link or alias")
    return path


def begin(shared, target, proposal=None, lease=None):
    shared.require_consumer(target)
    if proposal is None:
        proposal = save_proposal(shared, sys.stdin.buffer)
    verify_proposal(shared, proposal)
    complete = read_json(shared.root, receipt_path(proposal), optional=True)
    if complete:
        pending = read_json(shared.root, PENDING, optional=True)
        if pending and pending["proposal"] == proposal and pending.get("commit") == complete["commit"]:
            complete_cleanup(shared, proposal, complete["version"])
        return {"proposal": proposal, "completed": complete}
    source = canonical(shared)
    pending = read_json(shared.root, PENDING, optional=True)
    if pending is None:
        ph.require(lease is None, "There is no learning operation for this lease")
        ph.require(clean(source), f"Saved {proposal}. Canonical checkout has existing changes. "
                   "Preserve or commit them separately first.")
        pending = {"proposal": proposal, "base": head(source), "branch": branch(source),
                   "active": shared.state()["active"], "lease": secrets.token_hex(16)}
        ph.atomic_write(shared.root, PENDING, encode(pending))
    else:
        ph.require(pending["proposal"] == proposal and pending["lease"] == lease,
                   f"Learning operation {pending['proposal']} is pending. Resume with its lease or wait for it.")
    worktree = worktree_path(shared, proposal)
    if not worktree.exists():
        ph.require(head(source) == pending["base"] and branch(source) == pending["branch"],
                   "Canonical branch moved. Review and cancel this pending operation before retrying.")
        worktree.parent.mkdir(exist_ok=True)
        ph.git(source, "worktree", "add", "--detach", str(worktree), pending["base"])
    ph.require(ph.repo_root(worktree) == worktree
               and ph.git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
               == ph.git(source, "rev-parse", "--path-format=absolute", "--git-common-dir").strip(),
               "Pending worktree is unrelated to the canonical checkout")
    return {**pending, "worktree": str(worktree), "proposal_file": str(shared.root / proposal_path(proposal))}


def allowed_path(name):
    if name.startswith("payload/"):
        ph.managed_path(name.removeprefix("payload/"))
        return True
    return bool(re.fullmatch(
        r"(?:release\.json|CHANGELOG\.md|AGENTS\.md|README\.md|CONTRIBUTING\.md|"
        r"(?:docs|prompts)/[A-Za-z0-9_-]+\.md|tools/[a-z][a-z_0-9]*\.py|"
        r"tests/test_[a-z_0-9]+\.py|evals/(?:cases\.json|suite\.py|README\.md))", name
    ))


def diff_review(root, base, candidate=None):
    revision = [base, candidate] if candidate else [base]
    names = git_names(root, "diff", "--no-renames", "--name-only", *revision)
    if candidate is None:
        names |= git_names(root, "ls-files", "--others", "--exclude-standard")
    ph.require(names and all(allowed_path(name) for name in names), "Changes include paths outside harness scope")
    ph.require({VERSION_ENTRY, CHANGELOG} <= names, "Update release.json and CHANGELOG.md")
    ph.require(any(name.startswith("tests/") or name == "evals/cases.json" for name in names),
               "Add or update a regression test or evaluation case")
    if candidate is None:
        for name in names:
            path = ph.target_path(root, name)
            if path.exists() and not ph.git(root, "ls-files", "--", name):
                privacy_check(path.read_text(encoding="utf-8"))
    patch = ph.git(root, "diff", "--no-renames", "--no-ext-diff", "--no-textconv",
                   "--no-color", "--unified=0", *revision)
    ph.require(b"Binary files " not in patch and b"GIT binary patch" not in patch, "Binary changes are outside learning scope")
    in_hunk = False
    for line in patch.decode("utf-8").splitlines():
        if line.startswith("diff --git "):
            in_hunk = False
        elif line.startswith("@@ "):
            in_hunk = True
        if in_hunk and line.startswith("+"):
            privacy_check(line[1:])
        if not in_hunk and line.startswith(("new file mode", "new mode")):
            ph.require(line.split()[-1] in {"100644", "100755"}, "Learning changes must be regular files")
    return names


def verify_release_bump(root, base):
    old = ph.json_object(ph.git(root, "show", f"{base}:{VERSION_ENTRY}"), VERSION_ENTRY)["version"]
    metadata = read_json(root, VERSION_ENTRY)
    version = metadata["version"]
    ph.require(ph.version_key(version) > ph.version_key(old), "Increment the release version")
    log = ph.read_target(root, CHANGELOG)
    ph.require(log and re.search(rb"(?m)^## " + re.escape(version.encode()) + rb"\r?$", log),
               "Add the new release heading to CHANGELOG.md")
    return version


def finish(shared, args):
    ph.require(args.behavioral != "failed", "Resolve the failed behavioral check before activation")
    pending = read_json(shared.root, PENDING, optional=True)
    if pending is None:
        return read_json(shared.root, receipt_path(args.proposal))
    base = pending["base"]
    proposal = pending["proposal"]
    ph.require(proposal == args.proposal and pending["lease"] == args.lease,
               f"Pending proposal is {proposal}. Use its learning lease.")
    verify_proposal(shared, proposal)
    source = canonical(shared)
    worktree = ph.repo_root(worktree_path(shared, proposal))
    ph.require(ph.git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
               == ph.git(source, "rev-parse", "--path-format=absolute", "--git-common-dir").strip(),
               "Pending worktree is unrelated to the canonical checkout")
    commit = pending.get("commit")
    ph.require(branch(source) == pending["branch"] and clean(source) and head(source) in {base, commit},
               "Canonical checkout changed. The active release has not been advanced by this operation.")
    ph.require(shared.state()["active"] in {pending["active"], pending.get("version")},
               "The active release changed during the learning operation")
    if commit is None:
        message = f"fix(harness): apply {proposal}"
        if head(worktree) == base:
            names = diff_review(worktree, base)
            version = verify_release_bump(worktree, base)
            ph.require(ph.version_key(version) > ph.version_key(pending["active"]),
                       "The new version must exceed the active release version")
            ph.require(git_names(worktree, "diff", "--cached", "--name-only", "--no-renames") <= names,
                       "The task index contains unexpected paths")
            ph.git(worktree, "add", "-A", "--", *sorted(names))
            tree = ph.git(worktree, "write-tree").decode().strip()
            # Audit the indexed bytes, including newly added files, before running or committing them.
            ph.require(diff_review(worktree, base, tree) == names, "The indexed paths differ from the reviewed candidate")
            candidate = ph.read_release_archive(worktree, tree, version)
            ph.require(GUIDE in candidate.files, "The candidate removed the shared command reference")
            shared.native_plan(candidate)
            result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                                    cwd=worktree, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            ph.require(result.returncode == 0, "Deterministic tests failed. The active shared release is unchanged.")
            ph.require(ph.git(worktree, "write-tree").decode().strip() == tree and
                       not ph.git(worktree, "diff", "--name-only") and
                       not ph.git(worktree, "ls-files", "--others", "--exclude-standard"),
                       "Candidate files changed during verification")
            pending.update(tree=tree, version=version, behavioral=args.behavioral)
            ph.atomic_write(shared.root, PENDING, encode(pending))
            ph.git(worktree, "commit", "-m", message)
        commit = head(worktree)
        ph.require(pending.get("tree") == ph.git(worktree, "rev-parse", "HEAD^{tree}").decode().strip()
                   and ph.git(worktree, "log", "-1", "--format=%B").decode().strip() == message,
                   "The candidate commit differs from the verified tree or commit message")
        ph.require(ph.git(worktree, "rev-list", "--parents", "-n", "1", commit).decode().split() == [commit, base],
                   "The verified commit must be a direct child of the learning base")
        pending.update(commit=commit)
        ph.atomic_write(shared.root, PENDING, encode(pending))
    names = diff_review(worktree, base, commit)
    release = ph.read_release(source, commit, pending["version"])
    shared.prepare_snapshot(release)
    if head(source) != commit:
        ph.require(head(source) == base and clean(source) and branch(source) == pending["branch"],
                   "Canonical checkout changed before fast-forward")
        ph.git(source, "merge", "--ff-only", "--no-edit", "--no-autostash", commit)
    ph.require(head(source) == commit and clean(source), "Canonical fast-forward could not be verified")
    shared.activate(release, expected=pending["active"])
    receipt = {key: pending[key] for key in ("proposal", "base", "branch", "commit", "version", "behavioral")}
    receipt.update(deterministic="passed", paths=sorted(names))
    ph.atomic_write(shared.root, receipt_path(proposal), encode(receipt))
    complete_cleanup(shared, proposal, release.version)
    return receipt


def complete_cleanup(shared, proposal, version):
    ph.target_path(shared.root, PENDING).unlink()
    worktree = worktree_path(shared, proposal)
    try:
        if worktree.exists():
            ph.git(canonical(shared), "worktree", "remove", str(worktree))
    except ph.HarnessError as exc:
        print(f"Activated {version}. Clean worktree cleanup requires attention: {exc}", file=sys.stderr)


def cancel(shared, proposal, lease):
    pending = read_json(shared.root, PENDING)
    ph.require(pending["proposal"] == proposal and pending["lease"] == lease,
               f"Pending proposal is {pending['proposal']}. Use its learning lease.")
    ph.require("commit" not in pending, "Resume the verified commit to recover activation")
    source = canonical(shared)
    worktree = worktree_path(shared, proposal)
    if worktree.exists():
        ph.require(head(worktree) == pending["base"] and clean(worktree),
                   "Pending worktree has changes. Preserve them before cancellation.")
        ph.git(source, "worktree", "remove", str(worktree))
    ph.target_path(shared.root, PENDING).unlink()


def remote_git(root, *args):
    env = {**ph.GIT_ENV, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"}
    try:
        result = subprocess.run(["git", "-C", str(root), "-c", "http.followRedirects=false", *args],
                                capture_output=True, env=env, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise ph.HarnessError(f"git {args[0]} timed out") from exc
    if result.returncode:
        error = re.sub(r"https?://[^/\s@]+@", "https://[redacted]@", result.stderr.decode(errors="replace"))
        raise ph.HarnessError(f"git {args[0]} failed: {error.strip()}")
    return result.stdout


def verify_remote(root, upstream):
    for flags in [(), ("--push",)]:
        urls = ph.git(root, "remote", "get-url", *flags, "--all", "origin").decode().splitlines()
        ph.require(len(urls) == 1 and urls[0].removesuffix(".git") == upstream.removesuffix(".git"),
                   "The effective origin fetch and push URLs must match the configured upstream")
    mirror = subprocess.run(["git", "-C", str(root), "config", "--get", "remote.origin.mirror"],
                            capture_output=True, env=ph.GIT_ENV)
    ph.require(mirror.returncode == 1 or mirror.stdout.strip().lower() in {b"false", b"no", b"0", b"off"},
               "Publication requires a regular, non-mirroring origin")


def publish(shared, proposal, dry_run=False):
    verify_proposal(shared, proposal)
    receipt = read_json(shared.root, receipt_path(proposal))
    source = canonical(shared)
    base, commit, ref = receipt["base"], receipt["commit"], receipt["branch"]
    ph.require(ph.COMMIT.fullmatch(base) and ph.COMMIT.fullmatch(commit) and ref.startswith("refs/heads/"),
               "Invalid publication receipt")
    ph.require(branch(source) == ref and clean(source), "Publication requires the clean canonical branch")
    ph.git(source, "merge-base", "--is-ancestor", commit, "HEAD")
    ph.require(ph.git(source, "rev-list", "--parents", "-n", "1", commit).decode().split() == [commit, base],
               "Publication must contain exactly the verified learning commit")
    ph.require(sorted(diff_review(source, base, commit)) == receipt["paths"], "Published scope differs from receipt")
    _, snapshot = shared.snapshot(receipt["version"])
    ph.require(snapshot["commit"] == commit, "Publication receipt does not match its verified snapshot")
    verify_remote(source, shared.config()["upstream"])
    remote = remote_git(source, "ls-remote", "--exit-code", "--refs", "origin", ref).decode().splitlines()
    if remote == [f"{commit}\t{ref}"]:
        return "already published"
    ph.require(remote == [f"{base}\t{ref}"],
               "Remote branch differs from the verified base. No unrelated commits can be included.")
    flags = ["--dry-run"] if dry_run else []
    remote_git(source, "push", *flags, "--porcelain", "--no-follow-tags", "--recurse-submodules=no",
               "origin", f"{commit}:{ref}")
    if not dry_run:
        ph.require(remote_git(source, "ls-remote", "--exit-code", "--refs", "origin", ref).decode().splitlines()
                   == [f"{commit}\t{ref}"], "Push returned successfully but the remote ref could not be verified")
    return "dry run accepted" if dry_run else "published"
