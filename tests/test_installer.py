import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "productharness.py"
UPSTREAM = "https://github.com/example/ProductHarness"
MANIFEST = ".productharness/manifest.json"
REVIEW_SKILL = ".agents/skills/ph-product-acceptance/SKILL.md"
spec = importlib.util.spec_from_file_location("productharness", CLI)
ph = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = ph
spec.loader.exec_module(ph)


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, check=True, env=ph.GIT_ENV
    ).stdout


def init(root):
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "commit.gpgSign", "false")
    git(root, "config", "tag.gpgSign", "false")
    git(root, "config", "core.autocrlf", "false")
    git(root, "config", "core.hooksPath", str(root / "fixture-hooks"))


def write(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def commit_release(source, version):
    git(source, "add", "--", "payload", "release.json", "LICENSE")
    git(source, "commit", "-qm", f"release: {version}")
    git(source, "tag", f"v{version}")
    return git(source, "rev-parse", "HEAD").decode().strip()


class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="ph-tests-")
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.source = Path(cls.scratch.name) / "source"
        init(cls.source)
        shutil.copytree(ROOT / "payload", cls.source / "payload")
        shutil.copyfile(ROOT / "release.json", cls.source / "release.json")
        shutil.copyfile(ROOT / "LICENSE", cls.source / "LICENSE")
        cls.first_version = json.loads((cls.source / "release.json").read_bytes())["version"]
        cls.first_ref = f"v{cls.first_version}"
        cls.first = commit_release(cls.source, cls.first_version)

        major, minor, patch_version = map(int, cls.first_version.split("."))
        cls.next_version = f"{major}.{minor}.{patch_version + 1}"
        cls.next_ref = f"v{cls.next_version}"
        metadata = json.loads((cls.source / "release.json").read_bytes())
        metadata["version"] = cls.next_version
        write(cls.source, "release.json", json.dumps(metadata).encode())
        rules = cls.source / "payload" / "AGENTS.md"
        rules.write_bytes(rules.read_bytes().replace(ph.END, b"Use the fixture guidance.\n" + ph.END))
        old = cls.source / "payload" / ".productharness" / "references" / "discovery.md"
        old.unlink()
        write(cls.source, "payload/.productharness/references/fixture.md", b"# Added in upgrade\n")
        cls.second = commit_release(cls.source, cls.next_version)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=self.scratch.name)
        self.addCleanup(self.temp.cleanup)
        self.target = Path(self.temp.name) / "target"
        init(self.target)

    def command(self, command, *options, success=True):
        args = [sys.executable, str(CLI), command]
        if command != "check-release":
            args += ["--target", str(self.target)]
        if command != "validate":
            args += ["--source", str(self.source)]
        result = subprocess.run([*args, *options], capture_output=True, text=True, env=ph.GIT_ENV)
        log = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0 if success else 1, log)
        return log

    def install(self, *options, success=True):
        return self.command("install", "--ref", self.first_ref, "--upstream", UPSTREAM,
                            *options, success=success)

    def update(self, *options, success=True):
        return self.command("update", "--ref", self.next_ref, *options, success=success)

    def manifest(self):
        return json.loads((self.target / MANIFEST).read_bytes())

    def snapshots(self):
        return {
            path.relative_to(self.target).as_posix(): path.read_bytes()
            for path in self.target.rglob("*")
            if path.is_file() and ".git" not in path.relative_to(self.target).parts
        }

    def test_fresh_install_preview_pin_inventory_and_validation(self):
        preview = self.install("--dry-run", "--version", self.first_version, "--profile", "web")
        self.assertIn("ADD " + MANIFEST, preview)
        self.assertEqual(self.snapshots(), {})
        self.install("--version", self.first_version, "--profile", "web", "--profile", "general")
        manifest = self.manifest()
        self.assertEqual(manifest["source_commit"], self.first)
        self.assertEqual(manifest["version"], self.first_version)
        self.assertEqual(manifest["upstream"], UPSTREAM)
        self.assertEqual(manifest["profiles"], ["web", "general"])
        self.assertFalse(manifest["configuration"]["allow_local_commits"])
        self.assertIn("profiles", manifest["components"])
        self.assertIn("license", manifest["components"])
        self.assertEqual((self.target / ph.LICENSE).read_bytes(), (ROOT / "LICENSE").read_bytes())
        self.assertNotIn(".productharness/profiles/games.md", manifest["files"])
        self.assertEqual(set(self.snapshots()), {*manifest["files"], MANIFEST})
        self.assertIn("Validated", self.command("validate"))

    def test_existing_instructions_and_work_survive_idempotent_install(self):
        prefix = b"# Team conventions\r\nKeep this exact.\r\n"
        write(self.target, "AGENTS.md", prefix)
        write(self.target, "docs/PRODUCT.md", b"Existing product notes")
        write(self.target, "LICENSE", b"Existing project license")
        write(self.target, "user.txt", b"staged")
        git(self.target, "add", "--", "user.txt")
        write(self.target, "user.txt", b"unstaged overwrite")
        staged = git(self.target, "diff", "--cached", "--binary")
        self.install("--allow-local-commits")
        installed = self.snapshots()
        self.assertEqual(installed["docs/PRODUCT.md"], b"Existing product notes")
        self.assertEqual(installed["LICENSE"], b"Existing project license")
        self.assertEqual(installed["user.txt"], b"unstaged overwrite")
        self.assertTrue(installed["AGENTS.md"].startswith(prefix + ph.BEGIN + b"\r\n"))
        self.assertTrue(self.manifest()["configuration"]["allow_local_commits"])
        self.assertEqual(git(self.target, "diff", "--cached", "--binary"), staged)
        self.assertIn("No changes.", self.install("--allow-local-commits"))
        self.assertEqual(self.snapshots(), installed)

    def test_upgrade_preview_preserves_surrounding_and_project_owned_content(self):
        self.install("--allow-local-commits")
        rules = self.target / "AGENTS.md"
        prefix, suffix = b"# Prefix\n", b"# Suffix with no final newline"
        rules.write_bytes(prefix + rules.read_bytes() + suffix)
        write(self.target, "docs/PRODUCT.md", b"Mine")
        write(self.target, ".productharness/decisions.md", b"Also mine")
        before = self.snapshots()
        preview = self.update("--dry-run")
        self.assertIn("REMOVE .productharness/references/discovery.md", preview)
        self.assertIn("ADD .productharness/references/fixture.md", preview)
        self.assertEqual(self.snapshots(), before)
        self.update()
        self.assertEqual(self.manifest()["source_commit"], self.second)
        self.assertEqual(self.manifest()["version"], self.next_version)
        self.assertTrue(self.manifest()["configuration"]["allow_local_commits"])
        self.assertEqual((self.target / "docs/PRODUCT.md").read_bytes(), b"Mine")
        self.assertEqual((self.target / ".productharness/decisions.md").read_bytes(), b"Also mine")
        self.assertTrue(rules.read_bytes().startswith(prefix))
        self.assertTrue(rules.read_bytes().endswith(suffix))
        self.assertIn(b"Use the fixture guidance.", rules.read_bytes())
        self.command("validate")

    def test_managed_file_and_block_conflicts_stop_all_writes(self):
        self.install()
        write(self.target, REVIEW_SKILL, b"Local skill changes\n")
        rules = self.target / "AGENTS.md"
        rules.write_bytes(rules.read_bytes().replace(b"applicable skills", b"custom local skills"))
        before = self.snapshots()
        for extra in [("--dry-run",), ()]:
            error = self.update(*extra, success=False)
            self.assertIn(REVIEW_SKILL, error)
            self.assertIn("AGENTS.md", error)
            self.assertEqual(self.snapshots(), before)
        self.command("validate", success=False)

    def test_missing_managed_file_blocks_update(self):
        self.install()
        (self.target / REVIEW_SKILL).unlink()
        before = self.snapshots()
        self.assertIn("file is missing", self.update(success=False))
        self.assertEqual(self.snapshots(), before)

    def test_malformed_or_unmanaged_instruction_markers_are_rejected(self):
        for data in (ph.BEGIN, ph.BEGIN + b"\nExisting block\n" + ph.END + b"\n"):
            write(self.target, "AGENTS.md", data)
            before = self.snapshots()
            self.assertIn("AGENTS.md", self.install(success=False))
            self.assertEqual(self.snapshots(), before)

    def test_existing_override_is_preserved_and_reports_activation_guidance(self):
        name = "AGENTS.override.md"
        write(self.target, name, b"# Override")
        self.assertIn("can take precedence", self.install("--dry-run"))
        self.assertIn("$ph-task-router", self.install())
        self.assertEqual((self.target / name).read_bytes(), b"# Override")
        self.command("validate")

    def test_invalid_instruction_encoding_is_rejected_without_writes(self):
        write(self.target, "AGENTS.md", "existing".encode("utf-16"))
        before = self.snapshots()
        self.assertIn("AGENTS.md must be UTF-8", self.install(success=False))
        self.assertEqual(self.snapshots(), before)

    def test_unmanaged_file_collision_blocks_install(self):
        write(self.target, REVIEW_SKILL, b"Manually maintained")
        before = self.snapshots()
        self.assertIn("Unmanaged destination", self.install(success=False))
        self.assertEqual(self.snapshots(), before)

    def test_update_can_change_profiles_and_revoke_commit_permission(self):
        self.install("--allow-local-commits")
        self.update("--profile", "web", "--no-allow-local-commits")
        manifest = self.manifest()
        self.assertEqual(manifest["profiles"], ["web"])
        self.assertFalse(manifest["configuration"]["allow_local_commits"])
        self.assertFalse((self.target / ".productharness/profiles/general.md").exists())
        self.command("validate")

    def test_pins_and_downgrade(self):
        self.assertIn("version tag", self.command("check-release", "--ref", "HEAD", success=False))
        self.assertIn("Requested release", self.install("--version", self.next_version, success=False))
        self.install()
        self.update()
        self.assertIn("Downgrade requires", self.command("update", "--ref", self.first, success=False))
        self.command("update", "--ref", self.first, "--allow-downgrade")
        self.assertEqual(self.manifest()["source_commit"], self.first)
        self.command("validate")

    def test_ref_reads_committed_release_and_payload_schema(self):
        result = self.command("check-release", "--ref", self.first)
        self.assertIn(self.first, result)
        release = ph.read_release(self.source, self.first)
        skills = [name for name in release.files if name.endswith("/SKILL.md")]
        agents = [name for name in release.files if name.endswith(".toml")]
        self.assertEqual(len(skills), 11)
        self.assertEqual(len(agents), 5)
        self.assertEqual(set(release.profiles), {"general", "games", "web", "mobile", "developer-tools"})
        installed = ph.read_release(self.source, self.next_ref)
        self.assertNotEqual(installed.files["AGENTS.md"], release.files["AGENTS.md"])

    def test_manifest_rejects_tampered_destination_paths(self):
        self.install()
        manifest = self.manifest()
        for path in ("../outside.md", ".productharness/profiles/../outside.md",
                     ".productharness/templates/CON.md"):
            tampered = {**manifest, "files": {**manifest["files"], path: "a" * 64}}
            write(self.target, MANIFEST, json.dumps(tampered).encode())
            self.assertIn("managed path", self.update(success=False))

    def test_nested_repository_is_rejected(self):
        nested = self.target / ".productharness"
        init(nested)
        self.assertIn("Nested Git repository", self.install(success=False))
        self.assertFalse((nested / "manifest.json").exists())

    def test_case_collisions_are_rejected(self):
        write(self.target, "agents.md", b"Existing instruction file")
        self.assertIn("Case collision", self.install(success=False))

    def test_link_outside_target_is_rejected(self):
        outside = self.target.parent / "outside"
        outside.mkdir()
        try:
            (self.target / ".productharness").symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"Operating system did not allow symlink creation: {exc}")
        self.assertIn("Unsafe link", self.install(success=False))
        self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipUnless(os.name == "nt", "Windows junctions")
    def test_junction_outside_target_is_rejected(self):
        outside = self.target.parent / "outside"
        outside.mkdir()
        link = self.target / ".productharness"
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if shell is None:
            self.skipTest("PowerShell is required to create a test junction")
        env = {**os.environ, "PH_TEST_LINK": str(link), "PH_TEST_TARGET": str(outside)}
        command = "New-Item -ItemType Junction -Path $env:PH_TEST_LINK -Target $env:PH_TEST_TARGET"
        result = subprocess.run([shell, "-NoProfile", "-Command", command], capture_output=True, env=env)
        if result.returncode:
            self.skipTest(f"Operating system did not allow a junction: {result.stderr!r}")
        try:
            self.assertIn("Unsafe link", self.install(success=False))
            self.assertEqual(list(outside.iterdir()), [])
        finally:
            link.rmdir()

    def test_crlf_checkout_and_markers_without_final_newline(self):
        self.install()
        rules = self.target / "AGENTS.md"
        rules.write_bytes(rules.read_bytes().replace(b"\n", b"\r\n").rstrip(b"\r\n"))
        path = self.target / REVIEW_SKILL
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.command("validate")
        self.assertIn("No changes.", self.install())
        self.update()
        self.assertTrue(rules.read_bytes().endswith(ph.END))
        self.command("validate")

    def test_existing_lock_blocks_writes(self):
        write(self.target, ph.LOCK, b"")
        self.assertIn("exists", self.install(success=False))
        self.assertEqual(self.snapshots(), {ph.LOCK: b""})

    def test_failed_apply_rolls_back_prior_content(self):
        write(self.target, "AGENTS.md", b"original")
        changes = [
            ph.Change("AGENTS.md", b"original", b"updated"),
            ph.Change(MANIFEST, None, b"new"),
        ]
        real_write = ph.atomic_write

        def fail_manifest(root, name, data):
            if name == MANIFEST:
                raise OSError("Injected write failure")
            real_write(root, name, data)

        with patch.object(ph, "atomic_write", side_effect=fail_manifest):
            with self.assertRaisesRegex(OSError, "Injected"):
                ph.apply_plan(self.target, changes)
        self.assertEqual(self.snapshots(), {"AGENTS.md": b"original"})

    def test_path_limited_commit_preserves_user_staging_and_generated_files(self):
        write(self.target, ".gitignore", b"build/\n.productharness-install.lock\n")
        write(self.target, "task.txt", b"original")
        git(self.target, "add", "--", ".gitignore", "task.txt")
        git(self.target, "commit", "-qm", "chore: baseline")
        write(self.target, "user.txt", b"staged user work")
        git(self.target, "add", "--", "user.txt")
        write(self.target, "user.txt", b"unstaged user work")
        write(self.target, "build/output.txt", b"generated")
        staged = git(self.target, "diff", "--cached", "--binary")
        self.install()
        paths = sorted([*self.manifest()["files"], MANIFEST])
        git(self.target, "add", "--", *paths)
        git(self.target, "diff", "--cached", "--check", "--", *paths)
        git(self.target, "diff", "--exit-code", "--", *paths)
        git(self.target, "commit", "--only", "-qm", "chore: install harness", "--", *paths)
        self.assertTrue(ph.COMMIT.fullmatch(git(self.target, "rev-parse", "HEAD").decode().strip()))
        committed = git(self.target, "show", "--format=", "--name-only", "HEAD").decode().splitlines()
        self.assertEqual(sorted(committed), paths)
        self.assertEqual(git(self.target, "diff", "--cached", "--binary"), staged)
        self.assertEqual((self.target / "user.txt").read_bytes(), b"unstaged user work")
        self.assertIn(b"build/output.txt", git(self.target, "check-ignore", "--", "build/output.txt"))


if __name__ == "__main__":
    unittest.main()
