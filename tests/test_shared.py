import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_installer import CLI, ROOT, commit_release, git, init, ph, write

sys.path.insert(0, str(ROOT / "tools"))
from ph_diagnostics import writable
import ph_learning as learning
from ph_shared import Shared, UPSTREAM, lock


RESEARCH = {
    "category": "Reusable discovery guidance gap in the active release",
    "reproduction": "Design a synthetic workshop reservation product from a vague brief.",
    "expected": "Ground consequential discovery choices in relevant public product evidence.",
    "observed": "The initial concept overlooked waitlists and reservation cancellation.",
    "hypothesis": "Discovery guidance did not distinguish market assumptions that needed research.",
    "change": "Add a focused research step before recommending consequential discovery defaults.",
    "risks": "Keep narrow edits fast and honor restrictions on web research.",
    "regression": "Report source evidence and label remaining design assumptions when alternatives matter.",
}


class SharedTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="ph-shared-")
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.source = self.root / "source"
        self.home = self.root / "person"
        self.first = self.root / "first"
        self.second = self.root / "second"
        self.home.mkdir()
        for root in (self.source, self.first, self.second):
            init(root)
        git(self.source, "remote", "add", "origin", UPSTREAM + ".git")
        for root in (self.first, self.second):
            write(root, "AGENTS.md", b"# Project-specific\nKeep the local rules.\n")
            write(root, "app.txt", b"Project-owned fixture\n")
            git(root, "add", "--", "AGENTS.md", "app.txt")
            git(root, "commit", "-qm", "test: seed consumer")
        shutil.copytree(ROOT / "payload", self.source / "payload")
        shutil.copyfile(ROOT / "release.json", self.source / "release.json")
        shutil.copyfile(ROOT / "LICENSE", self.source / "LICENSE")
        self.version = json.loads((self.source / "release.json").read_bytes())["version"]
        version = list(ph.version_key(self.version))
        version[-1] += 1
        self.next_version = ".".join(map(str, version))
        self.base = commit_release(self.source, self.version)
        write(self.source, "CHANGELOG.md", f"# Changelog\n\n## {self.version}\n".encode())
        # Real unittest discovery runs in the candidate. The fixture needs no external dependencies.
        write(self.source, ".gitignore", b"__pycache__/\n")
        git(self.source, "add", "--", ".gitignore", "CHANGELOG.md")
        git(self.source, "commit", "-qm", "test: add release notes")
        self.base = git(self.source, "rev-parse", "HEAD").decode().strip()
        self.shared = Shared(self.home, self.home / ".codex")
        self.run_state = None

    def shared_cli(self, *args, data=None, success=True):
        result = subprocess.run(
            [sys.executable, str(CLI), "shared", "--user-home", str(self.home),
             "--codex-home", str(self.home / ".codex"), *map(str, args)],
            input=data, capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**ph.GIT_ENV, "PYTHONIOENCODING": "utf-8"}, timeout=60,
        )
        self.assertEqual(success, result.returncode == 0, result.stdout + result.stderr)
        return result

    def setup_shared(self, *targets, flags=()):
        target_args = [argument for target in targets for argument in ("--target", target)]
        return self.shared_cli("setup", "--source", self.source, "--ref", self.base, *target_args, *flags)

    def status(self, root, *args):
        return json.loads(self.shared_cli("status", "--target", root, *args).stdout)

    def begin(self, fields=RESEARCH, **kwargs):
        return self.shared_cli("begin", "--target", self.first, data=json.dumps(fields), **kwargs)

    def candidate(self, *, pass_tests=True, valid_payload=True):
        if self.run_state is None:
            self.run_state = json.loads(self.begin().stdout)
        run = self.run_state
        worktree = Path(run["worktree"])
        metadata = json.loads((worktree / "release.json").read_bytes())
        metadata["version"] = self.next_version
        write(worktree, "release.json", json.dumps(metadata).encode())
        write(worktree, "CHANGELOG.md", f"# Changelog\n\n## {self.next_version}\n\n- Research comparables.\n".encode())
        discovery = "payload/.agents/skills/ph-product-discovery/SKILL.md"
        initial = ph.git(worktree, "show", f"{self.base}:{discovery}")
        write(worktree, discovery, initial + b"Research relevant public comparables when consequential.\n"
              if valid_payload else b"Missing skill frontmatter\n")
        write(worktree, "tests/test_discovery.py", (
            "import unittest\nfrom pathlib import Path\n\n"
            "class ResearchTest(unittest.TestCase):\n"
            "    def test_research(self):\n"
            f"        self.assertIn({'Research relevant public' if pass_tests else 'Bad evidence'!r}, "
            f"Path({discovery!r}).read_text(encoding='utf-8'))\n"
        ).encode())
        return run

    def finish(self, run, *flags, success=True):
        return self.shared_cli("finish", "--proposal", run["proposal"], "--lease", run["lease"],
                               "--behavioral", "unavailable",
                               *flags, success=success)

    def consumer_files(self, root):
        return {path.relative_to(root): path.read_bytes() for path in root.rglob("*")
                if path.is_file() and ".git" not in path.relative_to(root).parts}

    def test_research_learning_two_consumers_reload_and_rollback(self):
        write(self.first, ".productharness/review.json", b'{"schema": 1, "profiles": ["cli"]}\n')
        git(self.first, "add", "--", ".productharness/review.json")
        git(self.first, "commit", "-qm", "test: save project-owned review preferences")
        write(self.home, ".codex/AGENTS.override.md", b"# Existing user guidance\n")
        self.setup_shared(self.first, self.second, flags=("--commit",))
        manifest = json.loads((self.first / ph.MANIFEST).read_bytes())
        self.assertEqual(manifest["schema"], 2)
        self.assertTrue((self.home / ".codex/AGENTS.override.md").read_bytes().startswith(b"# Existing user guidance"))
        self.assertFalse((self.first / ".agents").exists())
        self.assertEqual(self.status(self.first)["snapshot"], self.status(self.second)["snapshot"])
        self.assertIsNone(self.shared.status(self.source)["consumer"])
        files_before = [self.consumer_files(root) for root in (self.first, self.second)]
        run = self.candidate()
        self.assertIn("pending", self.begin(success=False).stderr)
        resumed = self.shared_cli("begin", "--target", self.first, "--proposal", run["proposal"],
                                  "--lease", run["lease"])
        self.assertEqual(json.loads(resumed.stdout), run)
        saved = Path(run["proposal_file"]).read_text(encoding="utf-8")
        self.assertIn(RESEARCH["reproduction"], saved)
        self.assertNotIn(str(self.first), saved)
        completion = self.finish(run)
        self.assertIn("Active shared release: " + self.next_version, completion.stdout)
        receipt = json.loads((self.shared.root / learning.receipt_path(run["proposal"])).read_bytes())
        self.assertEqual(receipt["behavioral"], "unavailable")
        self.assertEqual(git(self.source, "rev-parse", "HEAD").decode().strip(), receipt["commit"])
        self.assertEqual(git(self.source, "status", "--porcelain"), b"")
        for root, files in zip((self.first, self.second), files_before):
            self.assertEqual(self.consumer_files(root), files)
            self.assertEqual(git(root, "status", "--porcelain"), b"")
            fresh = self.status(root)
            self.assertEqual(fresh["selected"], self.next_version)
            pinned = self.status(root, "--pin", self.version)
            self.assertEqual(pinned["active"], self.next_version)
            self.assertEqual(pinned["selected"], self.version)
            skill = Path(fresh["snapshot"]) / ".agents/skills/ph-product-discovery/SKILL.md"
            self.assertIn("Research relevant public", skill.read_text(encoding="utf-8"))
            for selected in (fresh, pinned):
                snapshot = Path(selected["snapshot"])
                self.assertTrue(all((snapshot / path).is_file() for path in ph.REVIEW_FILES))
                tool = snapshot / ".productharness/tools/product_review.py"
                result = subprocess.run([sys.executable, str(tool), "classify", "onboarding"], check=True,
                                        capture_output=True, encoding="utf-8")
                self.assertEqual(json.loads(result.stdout), {"profile": "full"})
        self.shared_cli("rollback")
        self.assertEqual(self.status(self.second)["active"], self.version)
        self.assertEqual(self.status(self.second, "--pin", self.next_version)["selected"], self.next_version)
        self.shared_cli("sync", "--ref", receipt["commit"])
        self.assertEqual(self.status(self.second)["active"], self.next_version)

    def test_publication_mismatch_does_not_undo_local_work_and_retry_checks_network(self):
        self.setup_shared(self.first)
        git(self.source, "remote", "set-url", "--push", "origin", "https://example.invalid/other/repo")
        run = self.candidate()
        failure = self.finish(run, "--publish", success=False)
        self.assertIn("effective origin fetch and push URLs", failure.stderr)
        self.assertEqual(self.status(self.first)["active"], self.next_version)
        proposal = run["proposal"]
        git(self.source, "remote", "set-url", "--push", "origin", UPSTREAM)
        with patch.object(learning, "remote_git", side_effect=ph.HarnessError("network unavailable")):
            with self.assertRaisesRegex(ph.HarnessError, "network unavailable"):
                learning.publish(self.shared, proposal)
        receipt = json.loads((self.shared.root / learning.receipt_path(proposal)).read_bytes())
        ref = receipt["branch"]
        base = f"{receipt['base']}\t{ref}\n".encode()
        tip = f"{receipt['commit']}\t{ref}\n".encode()
        with patch.object(learning, "remote_git", side_effect=[base, b"success", tip]) as remote:
            self.assertEqual(learning.publish(self.shared, proposal), "published")
            args = remote.call_args_list[1].args
            self.assertEqual(args[-2:], ("origin", f"{receipt['commit']}:{ref}"))
            self.assertNotIn("--force", args)
        with patch.object(learning, "remote_git", return_value=b"unrelated") as remote:
            with self.assertRaisesRegex(ph.HarnessError, "differs from the verified base"):
                learning.publish(self.shared, proposal)
            self.assertEqual(remote.call_count, 1)

    def test_failure_and_retry_keep_previous_release_until_validation(self):
        self.setup_shared(self.first)
        run = self.candidate(valid_payload=False)
        self.assertIn("Invalid skill metadata", self.finish(run, success=False).stderr)
        self.assertEqual(self.status(self.first)["active"], self.version)
        self.assertEqual(learning.head(self.source), self.base)
        run = self.candidate(pass_tests=False)
        self.assertIn("Deterministic tests failed", self.finish(run, success=False).stderr)
        self.assertEqual(self.status(self.first)["active"], self.version)
        self.assertEqual(learning.head(self.source), self.base)
        self.finish(self.candidate())
        self.assertEqual(self.status(self.first)["active"], self.next_version)

    def test_lock_pending_exclusion_and_scoped_files(self):
        self.setup_shared(self.first)
        with lock(self.shared.root, "shared.lock"):
            self.assertIn("shared.lock", self.begin(success=False).stderr)
        run = self.candidate()
        other = {**RESEARCH, "expected": "Use public evidence for local default decisions."}
        self.assertIn(run["proposal"], self.begin(other, success=False).stderr)
        self.assertIn("pending learning operation", self.shared_cli("rollback", success=False).stderr)
        write(Path(run["worktree"]), "consumer-source.py", b"x = 1\n")
        self.assertIn("outside harness scope", self.finish(run, success=False).stderr)
        self.assertEqual(self.status(self.first)["active"], self.version)

    def test_private_material_is_rejected_before_proposal_or_commit(self):
        self.setup_shared(self.first)
        for private in ("C:/Private/secret", "User: raw conversation", "test@example.invalid",
                        "ghp_12345678901234567890", "/home/customer/private", "https://private.invalid/repo"):
            with self.subTest(private=private):
                result = self.begin({**RESEARCH, "observed": private}, success=False)
                self.assertNotIn(private, result.stderr)
        self.assertFalse((self.shared.root / "proposals").exists())
        run = self.candidate()
        write(Path(run["worktree"]), "docs/research.md", b"Private record at C:/Private/hidden\n")
        self.assertIn("Potential private material", self.finish(run, success=False).stderr)
        self.assertEqual(learning.head(self.source), self.base)

    def test_migration_preview_conflicts_overrides_and_idempotence(self):
        flags = ["--source", str(self.source), "--target", str(self.first), "--upstream", UPSTREAM,
                 "--ref", self.base, "--profile", "web", "--allow-local-commits"]
        subprocess.run([sys.executable, str(CLI), "install", *flags], capture_output=True, check=True)
        git(self.first, "add", "-A")
        git(self.first, "commit", "-qm", "chore: install standalone")
        write(self.first, "docs/ACCEPTANCE.md", b"# Existing acceptance evidence\n")
        write(self.first, "AGENTS.override.md", b"# Local override\n")
        initial = self.consumer_files(self.first)
        preview = self.setup_shared(self.first, flags=("--dry-run",))
        self.assertIn("REMOVE .agents/skills/", preview.stdout)
        self.assertEqual(initial, self.consumer_files(self.first))
        self.assertFalse(self.shared.root.exists())
        legacy = ".agents/skills/ph-task-router/SKILL.md"
        write(self.first, legacy, initial[Path(legacy)] + b"Local customization\n")
        refusal = self.shared_cli("setup", "--source", self.source, "--ref", self.base, "--target",
                                  self.first, success=False)
        self.assertIn("Managed file conflicts", refusal.stderr)
        self.assertIn(b"Local customization", (self.first / legacy).read_bytes())
        write(self.first, legacy, initial[Path(legacy)])
        git(self.first, "add", "--", "docs/ACCEPTANCE.md")
        self.setup_shared(self.first, flags=("--commit",))
        state = self.status(self.first)["consumer"]
        self.assertEqual(state["profiles"], ["web"])
        self.assertTrue(state["configuration"]["allow_local_commits"])
        self.assertEqual((self.first / "AGENTS.md").read_bytes(), b"# Project-specific\nKeep the local rules.\n")
        self.assertEqual((self.first / "AGENTS.override.md").read_bytes(), b"# Local override\n")
        self.assertEqual(git(self.first, "diff", "--cached", "--name-only"), b"docs/ACCEPTANCE.md\n")
        rerun = self.setup_shared(self.first, flags=("--commit",))
        self.assertIn("No file changes", rerun.stdout)

    def test_duplicates_and_unavailable_paths_are_reported(self):
        custom = ".agents/skills/custom/SKILL.md"
        write(self.first, custom, b"---\nname: ph-learn\ndescription: Custom\n---\n")
        failure = self.shared_cli("setup", "--source", self.source, "--ref", self.base, "--target",
                                  self.first, "--dry-run", success=False)
        self.assertIn("Duplicate ProductHarness skills", failure.stderr)
        self.assertFalse((self.first / ph.MANIFEST).exists())
        self.setup_shared(self.second)
        nested = self.second / "feature"
        write(nested, custom, b"---\nname: ph-learn\ndescription: Custom\n---\n")
        self.assertEqual(self.status(self.second, "--cwd", nested)["duplicate_skills"],
                         [str(Path("feature") / custom)])
        self.assertIn("absent", self.shared_cli("status", "--target", self.root / "absent",
                                              success=False).stderr)
        with patch.object(ph, "atomic_write", side_effect=PermissionError("read-only shared storage")):
            with self.assertRaisesRegex(PermissionError, "read-only shared storage"):
                self.shared.activate(ph.Release(self.next_version, self.base, ["general"],
                                                {".productharness/references/shared.md": b"# Guide\n"}))
        self.assertEqual(self.status(self.second)["active"], self.version)

    def test_denied_writes_exit_after_one_open(self):
        for operation in (lambda: writable(self.home),
                          lambda: ph.atomic_write(self.home, "config.json", b"{}")):
            with patch("os.open", side_effect=[PermissionError("sandbox denied write"),
                                               AssertionError("retried a denied write")]) as open_file:
                with self.assertRaisesRegex(PermissionError, "sandbox denied write"):
                    operation()
                open_file.assert_called_once()
        self.assertEqual(list(self.home.iterdir()), [])
