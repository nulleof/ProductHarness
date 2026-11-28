"""User-level ProductHarness releases and explicitly connected Git repositories."""

import argparse
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tomllib
import uuid

import productharness as ph


UPSTREAM = "https://github.com/nulleof/ProductHarness"
GUIDE = ".productharness/references/shared.md"
GLOBAL = """<!-- ProductHarness:begin -->
## ProductHarness shared mode

Use ProductHarness delivery guidance only in a Git repository with a shared
`.productharness/manifest.json` (schema 2) that passes the shared status check.
Keep project-specific instructions authoritative for the project. For opted-in
product work, use `$ph-start`, `$ph-feature`, or `$ph-resume` as appropriate.
Honor the user's scope and discussion mode. Explicit management commands can
be used to connect a repository or inspect the installation.
<!-- ProductHarness:end -->
""".encode()
COMMANDS = {
    "init": "Explicitly connect or migrate this project to shared ProductHarness (подключи репозиторий)",
    "start": "Start product work in a connected project (начни работу над продуктом)",
    "feature": "Plan or deliver a feature in a connected project (добавь функцию)",
    "resume": "Resume authorized work in a connected project (продолжи проект)",
    "learn": "Learn from ProductHarness workflow feedback in a connected project (разбери ошибку ProductHarness)",
    "apply": "Apply a saved shared ProductHarness proposal (примени предложение)",
    "sync": "Activate a reviewed ProductHarness release locally (обнови общий ProductHarness)",
    "status": "Inspect a shared ProductHarness installation (статус ProductHarness)",
    "rollback": "Restore the previous shared ProductHarness release (откати ProductHarness)",
}
BOOTSTRAP = """Find `productharness/config.json` under `CODEX_HOME` (default
`~/.codex`). From the current conversation use the configured Python executable
to run the canonical checkout's `tools/productharness.py shared status --target <Git-root>`.
If Python moved, use another available Python 3.11+ executable.
Add `--cwd <current-directory>` when working below the root. Use the absolute
checkout and project paths. Omit `--target` outside a Git repository. For a
connected project, keep the
resolved release version as the conversation's pin and pass `--pin <version>`
on later status calls. Use the returned snapshot's
`.productharness/references/shared.md` for the requested command.
"""


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def read_json(root, name, optional=False):
    data = ph.read_target(root, name)
    if optional and data is None:
        return None
    ph.require(data is not None, f"Missing {root / name}")
    return ph.json_object(data, name)


@contextmanager
def lock(root, name):
    path = ph.target_path(root, name)
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ph.HarnessError(f"{path} exists. Wait for the current operation or follow lock recovery.") from exc
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(f"{os.getpid()}\n")
        yield
    finally:
        path.unlink()


def native_skill(command, description):
    return (f"---\nname: ph-{command}\ndescription: {description}.\n---\n\n"
            f"# ProductHarness {command}\n\n{BOOTSTRAP}\n"
            f"Follow the `ph-{command}` entry. If setup is absent, report it and use "
            "the reviewed checkout's setup instructions. Do not infer publication "
            "or global learning authorization from ordinary project feedback.\n").encode()


def native_agent(name, data):
    role = tomllib.loads(data.decode())
    ph.require(role["name"] == name, f"Unexpected native role {name}")
    description = f"ProductHarness {name.removeprefix('ph-')} role for a connected project."
    instructions = (
        f"For a connected ProductHarness project, read the {name} TOML from the "
        "validated release snapshot supplied by the parent. Follow its role instructions "
        "within the parent task. Require the parent's snapshot and explicit task scope."
    )
    fields = {"name": f"ph-shared-{name.removeprefix('ph-')}", "description": description,
              "developer_instructions": instructions}
    return "".join(f"{key} = {json.dumps(value, ensure_ascii=False)}\n"
                   for key, value in fields.items()).encode()


class Shared:
    def __init__(self, user_home=None, codex_home=None):
        self.home = Path(user_home or Path.home()).expanduser().resolve()
        self.codex = Path(codex_home or os.environ.get("CODEX_HOME") or self.home / ".codex").expanduser().resolve()
        self.root = ph.target_path(self.codex, "productharness/config.json").parent

    def skill_location(self):
        receipt = read_json(self.root, "native.json", optional=True) or {}
        scope = receipt.get("skill_scope")
        if scope is None:
            # The Windows client resolves the OS profile independently of HOME overrides.
            # The native CODEX_HOME compatibility root also isolates custom Codex homes.
            scope = "codex" if os.name == "nt" or self.codex != self.home / ".codex" or (
                self.home != Path.home().resolve()
            ) else "user"
        ph.require(scope in {"codex", "user"}, "Invalid native skill root receipt")
        return (self.codex, "skills", scope) if scope == "codex" else (self.home, ".agents/skills", scope)

    def config(self):
        config = read_json(self.root, "config.json")
        ph.require(config.get("schema") == 1 and isinstance(config.get("source"), str)
                   and isinstance(config.get("python"), str),
                   "Unsupported shared configuration")
        ph.upstream_url(config.get("upstream"))
        ph.require(re.fullmatch(r"[0-9a-f]{32}", config.get("id", "")), "Invalid shared installation ID")
        return config

    def state(self):
        return read_json(self.root, "active.json")

    def registry(self):
        registry = read_json(self.root, "consumers.json", optional=True)
        return {} if registry is None else registry

    def snapshot(self, version):
        ph.version_key(version)
        base = f"releases/{version}"
        metadata = read_json(self.root, f"{base}/snapshot.json")
        ph.require(metadata.get("version") == version and ph.COMMIT.fullmatch(metadata.get("commit", "")),
                   "Invalid shared snapshot metadata")
        inventory = metadata.get("files", {})
        ph.require(isinstance(inventory, dict) and GUIDE in inventory, "Missing shared snapshot inventory")
        ph.validate_inventory(ph.profile_list(metadata.get("profiles")), inventory, version)
        ph.unique_paths(inventory)
        for name, baseline in inventory.items():
            ph.managed_path(name)
            data = ph.read_target(self.root, f"{base}/{name}")
            ph.require(data is not None and ph.digest(data) == baseline,
                       f"Shared release {version} failed validation at {name}")
        return self.root / base, metadata

    def prepare_snapshot(self, release):
        ph.require(GUIDE in release.files, "This release predates shared mode")
        parent = ph.target_path(self.root, "releases/pending").parent
        parent.mkdir(exist_ok=True)
        destination = parent / release.version
        metadata = {
            "version": release.version, "commit": release.commit, "profiles": release.profiles,
            "files": {name: ph.digest(data) for name, data in release.files.items()},
        }
        if os.path.lexists(destination):
            _, existing = self.snapshot(release.version)
            ph.require(existing == metadata, f"Release {release.version} already identifies another commit")
        else:
            stage = parent / f".prepare-{uuid.uuid4().hex}"
            stage.mkdir()
            try:
                for name, data in release.files.items():
                    ph.atomic_write(stage, name, data)
                ph.atomic_write(stage, "snapshot.json", encode(metadata))
                stage.rename(destination)
            finally:
                if stage.exists():
                    ph.require(stage.resolve() == stage and stage.parent == parent,
                               "Unsafe snapshot staging path")
                    shutil.rmtree(stage)
            self.snapshot(release.version)

    def activate(self, release, expected=None):
        state = read_json(self.root, "active.json", optional=True) or {}
        current = state.get("active")
        if current == release.version:
            self.prepare_snapshot(release)
            self.ensure_native(release)
            return
        ph.require(expected is None or current == expected, "The active release changed during preparation")
        self.prepare_snapshot(release)
        self.ensure_native(release)
        ph.atomic_write(self.root, "active.json", encode({"active": release.version, "previous": current}))

    def connected(self, root):
        config = self.config()
        data = ph.read_target(root, ph.MANIFEST)
        manifest = ph.json_object(data, ph.MANIFEST) if data is not None else {}
        if manifest.get("schema") != 2:
            return None
        ph.require(manifest.get("mode") == "shared" and manifest.get("installation") == config["id"],
                   f"{root} belongs to a different shared installation")
        ph.require(str(root) in self.registry(), f"{root} is not registered. Run shared connect.")
        ph.profile_list(manifest.get("profiles"))
        policy = manifest.get("configuration")
        ph.require(isinstance(policy, dict) and type(policy.get("allow_local_commits")) is bool,
                   "Invalid shared consumer Git policy")
        return manifest

    def require_consumer(self, target):
        root = ph.repo_root(target)
        ph.require(self.connected(root) is not None, "Connect this repository with ph-init first")
        return root

    def status(self, target, pin=None, cwd=None):
        config = self.config()
        state = self.state()
        _, active = self.snapshot(state["active"])
        snapshot, selected = self.snapshot(pin) if pin and pin != state["active"] else (
            self.root / "releases" / state["active"], active
        )
        result = {**state, "source": config["source"], "python": config["python"], "upstream": config["upstream"],
                  "active_commit": active["commit"], "selected": selected["version"],
                  "selected_commit": selected["commit"], "snapshot": str(snapshot),
                  "consumer": None, "connected_count": len(self.registry())}
        if target is not None:
            root = ph.repo_root(target)
            result["consumer"] = self.connected(root)
            if result["consumer"]:
                result["duplicate_skills"] = duplicate_skills(root, skill_names(selected["files"]), cwd=cwd)
                ph.require(set(result["consumer"]["profiles"]) <= set(selected["profiles"]),
                           "A project profile is unavailable in the selected release.")
        return result

    def setup(self, args):
        source = ph.repo_root(args.source)
        release = ph.read_release(source, args.ref, args.version)
        ph.require(GUIDE in release.files, "This release predates shared mode")
        upstream = ph.upstream_url(args.upstream)
        if not args.dry_run:
            self.root.mkdir(parents=True, exist_ok=True)
        with nullcontext() if args.dry_run else lock(self.root, "shared.lock"):
            existing = read_json(self.root, "config.json", optional=True)
            config = self.config() if existing is not None else {
                "schema": 1, "id": uuid.uuid4().hex, "source": str(source), "upstream": upstream,
                "python": sys.executable,
            }
            ph.require((config["source"], config["upstream"]) == (str(source), upstream),
                       "Shared setup already identifies a different canonical checkout or upstream")
            state = read_json(self.root, "active.json", optional=True)
            if state:
                _, active = self.snapshot(state["active"])
                ph.require((active["version"], active["commit"]) == (release.version, release.commit),
                           "Use shared sync to change the active release")
            native, _ = self.native_plan(release)
            planned = []
            for target in dict.fromkeys(args.target):
                root = ph.repo_root(target)
                planned.append((root, migration_plan(root, config, release.profiles,
                                                      skill_names(release.files), args)))
            if args.dry_run:
                print(f"Shared setup preview for {release.version} at {release.commit}")
                for root, changes in native + planned:
                    show_plan(root, changes)
                print("Dry run. No files written.")
                return
            if existing is None:
                ph.atomic_write(self.root, "config.json", encode(config))
            self.activate(release)
            for root, _ in planned:
                self.connect(root, args)
            print(f"Active ProductHarness {release.version} at {release.commit}. Start a fresh Codex chat.")

    def ensure_native(self, release):
        plans, receipt = self.native_plan(release)
        for root, changes in plans:
            ph.apply_plan(root, changes)
        data = encode(receipt)
        if ph.read_target(self.root, "native.json") != data:
            ph.atomic_write(self.root, "native.json", data)

    def native_plan(self, release):
        before = read_json(self.root, "native.json", optional=True) or {}
        override = ph.read_target(self.codex, "AGENTS.override.md")
        global_name = "AGENTS.override.md" if override and override.strip() else "AGENTS.md"
        ph.require(before.get("global", global_name) == global_name,
                   "The effective Codex instructions file changed. Restore the managed global section first.")
        skill_root, skill_prefix, skill_scope = self.skill_location()
        skills = {f"{skill_prefix}/ph-{key}/SKILL.md": native_skill(key, value)
                  for key, value in COMMANDS.items()}
        agents = {f"agents/ph-shared-{Path(name).stem.removeprefix('ph-')}.toml":
                  native_agent(Path(name).stem, data)
                  for name, data in release.files.items() if name.startswith(".codex/agents/")}
        scope_names = set(skill_names(release.files)) | {f"ph-{name}" for name in COMMANDS}
        duplicates = set()
        for directory in {self.home / ".agents/skills", self.codex / "skills"}:
            for name, path in named_skills(directory):
                if name in scope_names and str(path) not in before.get("files", {}):
                    duplicates.add(str(path))
        # An interrupted initial setup can be rerun with the exact generated adapters.
        known = {str(skill_root / name) for name, data in skills.items()
                 if ph.read_target(skill_root, name) == data}
        ph.require(not duplicates - known, "Duplicate user skill names: " + ", ".join(sorted(duplicates - known)))
        files = dict(before.get("files", {}))
        plans = []
        for root, desired in [(skill_root, skills), (self.codex, agents)]:
            changes = []
            for name, data in desired.items():
                old = ph.read_target(root, name)
                expected = files.get(str(root / name))
                ph.require(old is None or old == data or ph.digest(old) == expected,
                           f"Preserve and resolve the existing native file: {root / name}")
                if old != data:
                    changes.append(ph.Change(name, old, data))
                files[str(root / name)] = ph.digest(data)
            plans.append((root, changes))
        current = ph.read_target(self.codex, global_name)
        if current and ph.block_span(current):
            baseline = ph.content_hash("AGENTS.md", current)
            ph.require(baseline in {before.get("instructions"), ph.content_hash("AGENTS.md", GLOBAL)},
                       f"Preserve and resolve the existing ProductHarness section in {self.codex / global_name}")
        other = "AGENTS.md" if global_name == "AGENTS.override.md" else "AGENTS.override.md"
        other_data = ph.read_target(self.codex, other)
        ph.require(not other_data or ph.block_span(other_data) is None,
                   f"Duplicate ProductHarness instructions in {self.codex / other}")
        desired = ph.change_block(current, GLOBAL)
        if current != desired:
            plans.append((self.codex, [ph.Change(global_name, current, desired)]))
        return plans, {"files": files, "global": global_name, "skill_scope": skill_scope,
                       "instructions": ph.content_hash("AGENTS.md", desired)}

    def connect(self, root, args):
        config = self.config()
        ph.require(root != Path(config["source"]), "Use a consumer distinct from the canonical checkout")
        _, release = self.snapshot(self.state()["active"])
        names = skill_names(release["files"])
        with nullcontext() if args.dry_run else lock(root, ph.LOCK):
            changes = migration_plan(root, config, release["profiles"], names, args)
            show_plan(root, changes)
            if args.dry_run:
                return
            paths = [item.name for item in changes]
            if args.commit and paths:
                require_commit_paths(root, paths)
            ph.apply_plan(root, changes)
            try:
                registry = self.registry()
                if str(root) not in registry:
                    registry[str(root)] = {"mode": "shared"}
                    ph.atomic_write(self.root, "consumers.json", encode(registry))
            except (OSError, ph.HarnessError):
                ph.apply_plan(root, [ph.Change(x.name, x.after, x.before) for x in reversed(changes)])
                raise
            if args.commit and paths:
                commit_paths(root, paths, "chore: connect project to shared ProductHarness")


def named_skills(directory):
    if not directory.is_dir():
        return
    for path in directory.glob("*/SKILL.md"):
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            frontmatter = stream.read(65536)
        block = re.match(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", frontmatter, re.DOTALL)
        if block:
            name = re.search(r"(?m)^name:\s*[\"']?([\w-]+)", block[1])
            if name:
                yield name[1], path


def skill_names(files):
    return {name.split("/")[-2] for name in files if name.startswith(".agents/skills/")}


def duplicate_skills(root, names, removed=(), cwd=None):
    cwd = Path(cwd).resolve(strict=True) if cwd else root
    ph.require(cwd.is_dir() and cwd.is_relative_to(root), "The chosen working directory is outside the Git root")
    directories = [root]
    if cwd != root:
        directories.extend(path for path in (cwd, *cwd.parents) if path != root and path.is_relative_to(root))
    return sorted(str(path.relative_to(root)) for directory in directories
                  for name, path in named_skills(directory / ".agents/skills")
                  if name in names | {f"ph-{key}" for key in COMMANDS}
                  and path.relative_to(root).as_posix() not in removed)


def show_plan(root, changes):
    print(f"{root}")
    for item in changes:
        print(f"  {item.action} {item.name}")
    if not changes:
        print("  No file changes.")


def migration_plan(root, config, available_profiles, names, args):
    ph.require(root != Path(config["source"]), "Use a consumer distinct from the canonical checkout")
    data = ph.read_target(root, ph.MANIFEST)
    old = ph.json_object(data, ph.MANIFEST) if data is not None else {}
    changes = []
    legacy = {}
    if old.get("schema") == 2:
        ph.require(old.get("mode") == "shared" and old.get("installation") == config["id"],
                   "The project already belongs to a different shared installation")
    elif data is not None:
        old = ph.installed_manifest(data)
        ph.require(old["upstream"].removesuffix(".git") == config["upstream"].removesuffix(".git"),
                   "Standalone manifest identifies a different upstream")
        pinned = ph.read_release(config["source"], old["source_commit"], old["version"])
        inventory = {name: ph.content_hash(name, content) for name, content in pinned.files.items()
                     if not name.startswith(".productharness/profiles/")
                     or Path(name).stem in old["profiles"]}
        ph.require(inventory == old["files"], "Standalone ownership differs from the committed release")
        legacy = ph.check_baselines(root, inventory)
    for name, before in sorted(legacy.items()):
        after = None
        if name == "AGENTS.md":
            start, end = ph.block_span(before)
            after = (before[:start] + before[end:]) or None
        changes.append(ph.Change(name, before, after))
    if "AGENTS.md" not in legacy:
        instructions = ph.read_target(root, "AGENTS.md")
        ph.require(not instructions or ph.block_span(instructions) is None,
                   "Unmanaged legacy ProductHarness instructions in AGENTS.md")
    override = ph.read_target(root, "AGENTS.override.md")
    ph.require(not override or ph.block_span(override) is None,
               "Legacy ProductHarness instructions in AGENTS.override.md require review")
    duplicates = duplicate_skills(root, skill_names(legacy) | names, legacy)
    ph.require(not duplicates, "Duplicate ProductHarness skills: " + ", ".join(duplicates))
    profiles = ph.profile_list(args.profile or old.get("profiles", ["general"]))
    ph.require(set(profiles) <= set(available_profiles), "A selected profile is unavailable in this release")
    commits = args.allow_local_commits
    if commits is None:
        commits = old.get("configuration", {}).get("allow_local_commits", False)
    ph.require(type(commits) is bool, "Invalid local commit policy")
    manifest = {"schema": 2, "mode": "shared", "installation": config["id"], "profiles": profiles,
                "configuration": {"allow_local_commits": commits}}
    after = encode(manifest)
    if after != data:
        changes.append(ph.Change(ph.MANIFEST, data, after))
    return changes


def require_commit_paths(root, paths):
    staged = git_names(root, "diff", "--cached", "--name-only")
    ph.require(not staged.intersection(paths), "Task paths overlap pre-existing staged changes")
    ph.git(root, "var", "GIT_AUTHOR_IDENT")
    ph.git(root, "var", "GIT_COMMITTER_IDENT")


def git_names(root, *args):
    return {name.decode("utf-8") for name in ph.git(root, *args, "-z").split(b"\0") if name}


def commit_paths(root, paths, message):
    added = [path for path in paths if not ph.git(root, "ls-files", "--", path) and (root / path).is_file()]
    try:
        if added:
            ph.git(root, "add", "-N", "--", *added)
        ph.git(root, "commit", "--only", "-m", message, "--", *paths)
    except ph.HarnessError:
        if added:
            ph.git(root, "reset", "-q", "--", *added)
        raise
    commit = ph.git(root, "rev-parse", "HEAD").decode().strip()
    committed = git_names(root, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", commit)
    ph.require(committed == set(paths), f"Commit {commit} contains unexpected paths")
    print(f"Verified local commit {commit}")
    return commit


def add_shared_parser(subcommands):
    parser = subcommands.add_parser("shared", help="manage the user-level installation")
    parser.add_argument("--codex-home", help="override CODEX_HOME for this invocation")
    parser.add_argument("--user-home", help="override the native user skill root's home for this invocation")
    commands = parser.add_subparsers(dest="operation", required=True)
    for name in ("setup", "connect", "sync", "status", "doctor", "rollback", "begin",
                 "finish", "cancel", "publish"):
        command = commands.add_parser(name)
        if name in {"setup", "sync"}:
            if name == "setup":
                command.add_argument("--source", default=ph.SOURCE, help="canonical ProductHarness checkout")
                command.add_argument("--upstream", default=UPSTREAM)
            command.add_argument("--ref", required=True, help="reviewed full commit or version tag")
            command.add_argument("--version", help="required version at the source ref")
        if name in {"setup", "connect"}:
            command.add_argument("--target", action="append" if name == "setup" else "store",
                                 default=[] if name == "setup" else ".",
                                 help="explicit consumer Git root, repeat for setup")
            command.add_argument("--profile", action="append", help="select shared profiles")
            command.add_argument("--allow-local-commits", action=argparse.BooleanOptionalAction,
                                 default=None, help="remember ordinary task commit authorization")
            command.add_argument("--commit", action="store_true", help="authorize a scoped migration commit now")
            command.add_argument("--dry-run", action="store_true", help="preview without writing")
        if name in {"status", "doctor", "begin"}:
            command.add_argument("--target", default="." if name == "begin" else None,
                                 help="consumer Git root")
        if name == "status":
            command.add_argument("--pin", help="release pinned to this chat or implementation")
            command.add_argument("--cwd", help="inspect repository skill roots down to this working directory")
        if name == "doctor":
            command.add_argument("--client", action="store_true", help="probe skill discovery in native Codex")
            command.add_argument("--remote", action="store_true", help="probe the configured remote (read only)")
            command.add_argument("--publish-check", metavar="PROPOSAL", help="run an authorized Git push dry run")
        if name in {"finish", "cancel", "publish"}:
            command.add_argument("--proposal", required=True)
        if name == "begin":
            command.add_argument("--proposal", help="reuse a saved proposal, otherwise read sanitized JSON on stdin")
        if name in {"begin", "finish", "cancel"}:
            command.add_argument("--lease", required=name != "begin",
                                 help="lease from the original learning operation")
        if name == "finish":
            command.add_argument("--behavioral", required=True,
                                 choices=["passed", "failed", "unavailable", "not-applicable"])
            command.add_argument("--publish", action="store_true", help="authorize publication after local activation")


def run_shared(args):
    import ph_learning as learning

    shared = Shared(args.user_home, args.codex_home)
    operation = args.operation
    if operation == "setup":
        shared.setup(args)
        return
    if operation == "status":
        ph.require(args.target or not args.cwd, "--cwd requires --target")
        print(json.dumps(shared.status(args.target, args.pin, args.cwd), indent=2))
        return
    if operation == "doctor":
        from ph_diagnostics import doctor
        doctor(shared, args)
        return
    shared.config()
    preview = operation == "connect" and args.dry_run
    with nullcontext() if preview else lock(shared.root, "shared.lock"):
        if operation == "connect":
            shared.connect(ph.repo_root(args.target), args)
        elif operation in {"sync", "rollback"}:
            ph.require(read_json(shared.root, learning.PENDING, optional=True) is None,
                       "Finish or cancel the pending learning operation first")
            state = shared.state()
            if operation == "sync":
                release = ph.read_release(learning.canonical(shared), args.ref, args.version)
                ph.require(ph.version_key(release.version) >= ph.version_key(state["active"]),
                           "Use shared rollback to select the previous release")
                shared.activate(release, expected=state["active"])
                active = release.version
            else:
                active = state.get("previous")
                ph.require(active, "No previous shared release is available")
                shared.snapshot(active)
                ph.atomic_write(shared.root, "active.json", encode({"active": active, "previous": state["active"]}))
            print(f"Active ProductHarness {active}. Start a fresh Codex chat when ready to switch.")
        elif operation == "begin":
            print(json.dumps(learning.begin(shared, args.target, args.proposal, args.lease), indent=2))
        elif operation == "cancel":
            learning.cancel(shared, args.proposal, args.lease)
            print(f"Cancelled {args.proposal}. The proposal remains in the shared store.")
        else:
            if operation == "finish":
                receipt = learning.finish(shared, args)
                print(json.dumps(receipt, indent=2), flush=True)
                print(f"Active shared release: {shared.state()['active']}. Start a fresh Codex chat when ready to switch.",
                      flush=True)
                if not args.publish:
                    return
            try:
                outcome = learning.publish(shared, args.proposal)
            except ph.HarnessError as exc:
                raise ph.HarnessError(f"Publication blocked for {args.proposal}: {exc}. "
                                      f"Local active release remains {shared.state()['active']}.") from exc
            print(f"{args.proposal}: {outcome}")
