import base64
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile

from test_installer import CLI, ROOT, UPSTREAM, commit_release, git, init, ph, write

sys.path.insert(0, str(ROOT / "tests" / "fixtures"))
from product_review_demo import MILESTONE, REQUEST, RUN, TOOL, capture, evidence_row, feedback, initialize, json_file

sys.path.insert(0, str(TOOL.parent))
write_bytecode = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    import product_review as review
    import review_contract as contract
finally:
    sys.dont_write_bytecode = write_bytecode


class ProductReviewTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="ph-pr-")
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)
        self.root = self.scratch / "fixture"
        self.revision = initialize(self.root)
        self.request = capture(self.root)

    def command(self, *args, failure=None, tool=TOOL):
        result = subprocess.run([sys.executable, str(tool), *map(str, args)], capture_output=True,
                                encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, int(failure is not None), result.stdout + result.stderr)
        if failure:
            self.assertIn(failure, result.stderr)
            return result.stderr
        return json.loads(result.stdout)

    def export(self, *flags, **kwargs):
        return self.command("export", "--target", self.root, "--request", REQUEST, *flags, **kwargs)

    def import_review(self, value, *flags, markdown=False, **kwargs):
        name = f"{RUN}/feedback." + ("md" if markdown else "json")
        raw = json.dumps(value, indent=2) + "\n"
        if markdown:
            raw = "# Independent feedback fixture\r\n\r\n```json\r\n" + raw.replace("\n", "\r\n") + "```\r\n"
        path = self.root / name
        path.write_bytes(raw.encode())
        return self.command("import", "--target", self.root, "--feedback", path, *flags, **kwargs)

    def state(self):
        return json.loads((self.root / review.STATE).read_bytes())["milestones"][MILESTONE["id"]]

    def set_config(self, **values):
        name = ".productharness/review.json"
        config = json.loads((self.root / name).read_bytes())
        json_file(self.root, name, config | values)
        git(self.root, "add", "--", name)
        git(self.root, "commit", "-qm", "test: configure review")
        self.revision = git(self.root, "rev-parse", "HEAD").decode().strip()
        self.request = capture(self.root)

    def set_extra(self, *entries):
        json_file(self.root, f"{RUN}/extra.json", {
            "schema": 1, "id": "supplemental", "source_revision": self.revision, "evidence": list(entries),
        })
        self.request["adapters"].append(f"{RUN}/extra.json")
        json_file(self.root, REQUEST, self.request)

    def rewrite(self, archive, changes=None, *, rehash=False, extra=None):
        with zipfile.ZipFile(archive) as source:
            contents = {name: source.read(name) for name in source.namelist()}
        for name, value in (changes or {}).items():
            if value is None:
                contents.pop(name)
            else:
                contents[name] = value
        if rehash:
            manifest = json.loads(contents[contract.MANIFEST])
            manifest["inventory"] = {name: {"sha256": contract.sha256(data), "size": len(data)}
                                     for name, data in contents.items() if name != contract.MANIFEST}
            contents[contract.MANIFEST] = contract.encode(manifest)
        result = self.scratch / "mutated.zip"
        with zipfile.ZipFile(result, "w") as target:
            for name, data in contents.items():
                target.writestr(name, data)
            if extra:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    target.writestr(*extra)
        return result

    def test_classification_and_override(self):
        for kind in sorted(review.FULL_CHANGES):
            with self.subTest(kind=kind):
                self.assertEqual(review.classify(["technical-fix", kind]), "full")
        for kind in sorted(review.TECHNICAL_CHANGES):
            self.assertEqual(review.classify([kind]), "technical")
        self.assertEqual(self.command("classify", "technical-fix", "--owner-override", "full"), {"profile": "full"})
        self.assertEqual(self.export("--owner-override", "none")["review_status"], "not-requested")

    def test_technical_profile_and_manual_full(self):
        self.request["changes"] = ["refactor"]
        json_file(self.root, REQUEST, self.request)
        technical = self.export()
        self.assertEqual(technical["profile"], "technical")
        with zipfile.ZipFile(technical["archive"]) as archive:
            self.assertNotIn("REVIEW_PROMPT.md", archive.namelist())
            manifest = json.loads(archive.read(contract.MANIFEST))
            self.assertEqual(manifest["configuration"]["max_bytes"], 4 * 1024 * 1024)
        self.assertEqual(self.export("--manual")["review_status"], "awaiting-independent-review")

    def test_export_validate_composed_evidence_and_omissions(self):
        result = self.export()
        checked = contract.validate_package(result["archive"])
        self.assertEqual(result["review_status"], "awaiting-independent-review")
        self.assertEqual(result["technical_status"], "technically-validated")
        self.assertEqual(result["source_revision"], self.revision)
        self.assertEqual(checked["manifest"]["configuration"]["adapter_ids"], ["direct-cli", "negative-control"])
        self.assertEqual(checked["manifest"]["configuration"]["profiles"], ["cli", "generator"])
        self.assertEqual(set(checked["evidence"]), {"happy", "empty"})
        self.assertEqual(checked["matrix"]["empty"]["verdict"], "PARTIAL")
        self.assertIsNone(checked["manifest"]["previous_baseline"])
        self.assertEqual(checked["omissions"][0]["type"], "recordings")
        self.assertTrue(Path(result["manifest_checksum"]).is_file())
        self.assertTrue(Path(result["archive_checksum"]).is_file())
        with zipfile.ZipFile(result["archive"]) as archive:
            self.assertEqual(set(archive.namelist()), contract.FULL | {"evidence/journeys/success.txt", "evidence/technical/empty.txt"})
        self.command("validate", result["archive"], "--archive-sha256", "x", failure="Detached archive sha256")

    def test_required_docs_unknown_schema_and_corrupt_evidence(self):
        result = self.export()
        for mutation, message in [
            ({"REVIEW_PROMPT.md": None}, "Missing required full"),
            ({"evidence/journeys/success.txt": b"X" * 87}, "Checksum mismatch"),
        ]:
            with self.subTest(message=message):
                if message.startswith("Checksum"):
                    with zipfile.ZipFile(result["archive"]) as archive:
                        mutation["evidence/journeys/success.txt"] = b"X" * len(archive.read("evidence/journeys/success.txt"))
                path = self.rewrite(result["archive"], mutation)
                self.command("validate", path, failure=message)
        with zipfile.ZipFile(result["archive"]) as archive:
            manifest = json.loads(archive.read(contract.MANIFEST))
        manifest["schema"] = 2
        path = self.rewrite(result["archive"], {contract.MANIFEST: contract.encode(manifest)})
        self.command("validate", path, failure="Unsupported package schema")
        path.write_bytes(b"corrupted ZIP")
        self.command("validate", path, failure="Invalid or unreadable")

    def test_missing_and_nonreciprocal_evidence_references(self):
        result = self.export()
        with zipfile.ZipFile(result["archive"]) as archive:
            matrix = json.loads(archive.read(contract.MATRIX))
        matrix["criteria"][0]["evidence_ids"] = ["missing"]
        broken = self.rewrite(result["archive"], {contract.MATRIX: contract.encode(matrix)}, rehash=True)
        self.command("validate", broken, failure="criterion evidence reference")
        self.request["criteria"][0]["evidence_ids"] = ["missing"]
        json_file(self.root, REQUEST, self.request)
        self.export(failure="undeclared evidence")

    def test_unsafe_archive_entry_types_and_conflicts(self):
        result = self.export()
        symlink = zipfile.ZipInfo("technical/device.txt")
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        backslash = zipfile.ZipInfo("outside.txt")
        backslash.filename = "technical\\outside.txt"
        for entry, message in [
            ("../outside.txt", "Unsafe relative path"),
            ("C:/outside.txt", "Unsafe relative path"),
            (backslash, "Unsafe relative path"),
            ("evidence/technical/empty.txt", "Duplicate archive entry"),
            ("evidence/Technical/device.txt", "Conflicting paths"),
            ("evidence/technical", "both a file and a directory"),
            (symlink, "Unsafe archive entry type"),
        ]:
            with self.subTest(entry=entry):
                broken = self.rewrite(result["archive"], extra=(entry, b"x"))
                self.command("validate", broken, failure=message)

    def test_sharing_excludes_secrets_source_and_unapproved_files(self):
        write(self.root, f"{RUN}/redaction.txt", b"api_key=synthetic-credential-value")
        write(self.root, f"{RUN}/tokens.txt", b"safe synthetic contents")
        write(self.root, f"{RUN}/private-note.txt", b"safe synthetic contents")
        write(self.root, f"{RUN}/third-party.txt", b"unapproved reference")
        self.set_extra(
            evidence_row("sensitive-content", "technical/redaction.txt", None),
            evidence_row("sensitive-name", "technical/tokens.txt", None),
            evidence_row("private-name", "technical/private-note.txt", None),
            evidence_row("unlicensed", "references/third-party.txt", None) | {"shareable": False},
            evidence_row("outside", "technical/outside.txt", None) | {"source_path": "../outside.txt"},
        )
        exported = self.export()
        checked = contract.validate_package(exported["archive"])
        self.assertEqual(len(checked["omissions"]), 6)
        self.assertEqual(set(checked["evidence"]), {"happy", "empty"})
        with zipfile.ZipFile(exported["archive"]) as archive:
            joined = b"\n".join(archive.read(name) for name in archive.namelist())
            self.assertNotIn(b"synthetic-credential-value", joined)
            self.assertNotIn(b"tokens.txt", joined)

    def test_symlink_and_external_source_are_excluded(self):
        outside = self.scratch / "outside.txt"
        outside.write_text("This file is outside the fixture.", encoding="utf-8")
        alias = self.root / RUN / "alias.txt"
        try:
            alias.symlink_to(outside)
        except OSError:
            self.skipTest("Symbolic links unavailable in this environment")
        self.set_extra(evidence_row("alias", "technical/alias.txt", None))
        result = self.export()
        self.assertNotIn("alias", contract.validate_package(result["archive"])["evidence"])

    def test_hardlink_is_excluded(self):
        outside = self.scratch / "outside.txt"
        outside.write_text("This file is outside the fixture.", encoding="utf-8")
        try:
            os.link(outside, self.root / RUN / "alias.txt")
        except OSError:
            self.skipTest("Hard links unavailable in this environment")
        self.set_extra(evidence_row("alias", "technical/alias.txt", None))
        self.assertNotIn("alias", contract.validate_package(self.export()["archive"])["evidence"])

    def test_budget_keeps_negative_and_critical_evidence(self):
        self.set_config(max_bytes=13500)
        write(self.root, f"{RUN}/supplement.txt", b"Supplementary event\n" * 500)
        self.set_extra(evidence_row("supplement", "technical/supplement.txt", None))
        result = self.export()
        checked = contract.validate_package(result["archive"])
        self.assertEqual(set(checked["evidence"]), {"empty", "happy"})
        self.assertEqual(checked["matrix"]["empty"]["verdict"], "PARTIAL")
        self.assertTrue(any("byte budget" in item["reason"] for item in checked["omissions"]))

    def test_failure_records_block_and_preserves_implementation(self):
        (self.root / RUN / "empty.txt").unlink()
        self.export(failure="Critical evidence empty")
        state = self.state()
        self.assertEqual(state["technical_status"], "technically-validated")
        self.assertEqual(state["review_status"], "review-export-blocked")
        self.assertEqual(state["packages"], {})
        self.assertIn("rerun", state["export_failure"]["recovery"])
        self.assertEqual(git(self.root, "rev-parse", "HEAD").decode().strip(), self.revision)
        capture(self.root)
        self.assertEqual(self.export()["review_status"], "awaiting-independent-review")

    def test_archive_round_trip_and_blocked_export(self):
        write(self.root, "docs/GDD.md", b"# Durable design\n\nKeep the existing note workflow.\n")
        git(self.root, "add", "--", "docs/GDD.md")
        git(self.root, "commit", "-qm", "docs: record product direction")
        self.request = capture(self.root)
        self.request["documents"] = {"GDD.md": "docs/GDD.md"}
        json_file(self.root, REQUEST, self.request)
        report = self.export()
        with zipfile.ZipFile(report["archive"]) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            self.assertIn(b"Keep the existing note workflow.", archive.read("GDD.md"))
            self.assertEqual(set(archive.namelist()) - {"manifest.json"}, set(manifest["inventory"]))

        task = b"# Approved fixture\n\nUse the exact image. ![Reference](references/example.png)\n"
        image = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
        )
        package = self.scratch / "approved.zip"
        intake_manifest = {"schema": 1, "project_id": manifest["project"]["id"],
                           "baseline_revision": manifest["source_revision"], "scope_paths": ["notes.py"]}
        with zipfile.ZipFile(package, "w") as archive:
            archive.writestr("manifest.json", contract.encode(intake_manifest))
            archive.writestr("TASK.md", task)
            archive.writestr("references/", b"")
            archive.writestr("references/example.png", image)
        flags = ("intake", package, "--target", self.root, "--inbox", f"{RUN}/inbox")
        self.assertEqual(self.command(*flags, "--dry-run")["compatibility"], "exact")
        self.assertFalse((self.root / RUN / "inbox").exists())
        write(self.root, "extra.md", b"Concurrent changes outside the approved scope.\n")
        git(self.root, "add", "--", "extra.md")
        git(self.root, "commit", "-qm", "docs: make a compatible change")
        receipt = self.command(*flags)
        self.assertEqual(receipt["compatibility"], "compatible-scope")
        self.assertEqual(receipt["baseline_revision"], manifest["source_revision"])
        self.assertEqual(receipt["inventory"]["references/example.png"], contract.sha256(image))
        destination = Path(receipt["directory"])
        self.assertEqual((destination / "TASK.md").read_bytes(), task)
        self.assertEqual((destination / "references/example.png").read_bytes(), image)
        write(self.root, "notes.py", b"changed within scope\n")
        self.command(*flags, "--dry-run", failure="conflicting scope paths against the approved task: notes.py")
        git(self.root, "restore", "--", "notes.py")

        standalone = self.scratch / "approved.md"
        standalone.write_bytes(task.split(b" ![")[0] + b"\n")
        md = self.command("intake", standalone, "--target", self.root, "--inbox", f"{RUN}/inbox",
                          "--baseline", intake_manifest["baseline_revision"], "--project",
                          intake_manifest["project_id"], "--scope", "notes.py")
        self.assertEqual((Path(md["directory"]) / "TASK.md").read_bytes(), standalone.read_bytes())
        with zipfile.ZipFile(package, "a") as archive:
            archive.writestr("references/notes.txt", b"api_key=synthetic-credential-value")
        self.command(*flags, "--dry-run", failure="Possible secret")

        for status in ("implementation-in-progress", "blocked"):
            self.request = capture(self.root)
            self.request["technical_status"] = status
            self.request["brief"]["blockers"] = ["The negative-control capture is unavailable."]
            (self.root / RUN / "empty.txt").unlink()
            json_file(self.root, REQUEST, self.request)
            blocked = self.export()
            checked = contract.validate_package(blocked["archive"])
            self.assertEqual(checked["manifest"]["technical_status"], status)
            self.assertEqual(checked["matrix"]["empty"]["verdict"], "UNVERIFIED")
            self.assertTrue(any("Evidence empty" in row["reason"] for row in checked["omissions"]))

    def test_source_and_build_revision_provenance(self):
        self.request["source_revision"] = "0" * 40
        json_file(self.root, REQUEST, self.request)
        self.export(failure="requested clean source revision")
        self.request = capture(self.root)
        write(self.root, "notes.py", b"changed source\n")
        self.export(failure="requested clean source revision")
        git(self.root, "restore", "--", "notes.py")
        self.set_extra(evidence_row("demo-build", "builds/demo.txt", None, build_id="demo"))
        write(self.root, f"{RUN}/demo.txt", b"Synthetic build identity fixture\n")
        build_file = self.root / RUN / "demo.txt"
        name = f"{RUN}/extra.json"
        declaration = json.loads((self.root / name).read_bytes())
        declaration["builds"] = [{"id": "demo", "source_revision": self.revision, "evidence_id": "demo-build",
                                  "sha256": contract.sha256(build_file.read_bytes())}]
        json_file(self.root, name, declaration)
        valid = self.export()
        self.assertEqual(contract.validate_package(valid["archive"])["manifest"]["builds"][0]["id"], "demo")
        declaration["builds"][0]["source_revision"] = "0" * 40
        json_file(self.root, name, declaration)
        self.export(failure="Inconsistent build identity")

    def test_feedback_rejects_unauthorized_acceptance_and_open_required_criteria(self):
        package = self.export()
        synthetic = feedback(package, verdict="accept")
        self.import_review(synthetic, "--fixture", "--owner-authorized", failure="Synthetic feedback")
        owner_review = feedback(package, synthetic=False, verdict="accept")
        result = self.import_review(owner_review)
        self.assertEqual(result["review_status"], "awaiting-owner-acceptance")
        open_criteria = owner_review | {"criterion_updates": []}
        self.import_review(open_criteria, "--owner-authorized", failure="Required criterion empty remains open")
        accepted = self.import_review(owner_review, "--owner-authorized")
        self.assertEqual(accepted["review_status"], "product-accepted")
        self.assertTrue(accepted["already_imported"])
        self.assertEqual(self.import_review(owner_review)["review_status"], "product-accepted")

    def test_markdown_idempotent_import_stale_feedback_and_follow_up_baseline(self):
        package = self.export()
        # A scoped bookkeeping commit keeps the shipped source revision reviewable.
        git(self.root, "add", "--", review.STATE)
        git(self.root, "commit", "-qm", "docs: record the review receipt")
        value = feedback(package)
        first = self.import_review(value, "--fixture", markdown=True)
        raw = (self.root / RUN / "feedback.md").read_bytes()
        repeated = self.import_review(value, "--fixture", markdown=True)
        self.assertFalse(first["already_imported"])
        self.assertTrue(repeated["already_imported"])
        self.assertEqual(first["review_status"], "changes-requested")
        self.assertEqual(len(repeated["follow_up_tasks"]), 1)
        self.assertEqual(base64.b64decode(self.state()["imports"][contract.sha256(raw)]["original_base64"]), raw)
        source = self.root / "notes.py"
        source.write_text(source.read_text().replace('parser.error("empty note")',
                          'parser.error("empty note. Try python notes.py with a short note.")'), encoding="utf-8")
        git(self.root, "add", "--", "notes.py")
        git(self.root, "commit", "-qm", "fix: add a retry example")
        self.import_review(value, "--fixture", failure="Stale feedback")
        capture(self.root, after=True)
        following = self.export()
        checked = contract.validate_package(following["archive"])
        baseline = checked["manifest"]["previous_baseline"]
        self.assertEqual(baseline["package_id"], package["package_id"])
        self.assertEqual(baseline["source_revision"], self.revision)
        by_path = {item["original_path"]: item for item in baseline["evidence"]}
        self.assertEqual(by_path["evidence/technical/empty.txt"]["finding_ids"], ["recovery-hint"])
        self.assertEqual(by_path["evidence/journeys/success.txt"]["criterion_ids"], ["save"])
        with zipfile.ZipFile(following["archive"]) as archive:
            self.assertIn("evidence/comparisons/baseline/technical/empty.txt", archive.namelist())
            self.assertIn(b"short note", archive.read("evidence/technical/empty.txt"))
        self.import_review(value, "--fixture", failure="Stale feedback")

    def test_explicit_criterion_changes_and_invalid_feedback_identity(self):
        package = self.export()
        value = feedback(package)
        self.import_review(value | {"source_revision": "0" * 40}, "--fixture", failure="does not match")
        self.import_review(value | {"package_id": "a" * 64}, "--fixture", failure="Unknown reviewed package")
        unknown = value | {"criterion_updates": [
            value["criterion_updates"][0] | {"id": "save", "verdict": "NOT_APPLICABLE", "evidence_ids": []},
        ]}
        self.import_review(unknown, "--fixture", failure="required criterion inapplicable")
        self.request["criteria"][0]["description"] = "Confirm and store a note."
        self.request["brief"]["criterion_changes"] = ["Require storage under the owner-reviewed scope."]
        json_file(self.root, REQUEST, self.request)
        self.export(failure="Record owner approval")
        self.assertEqual(self.export("--owner-approve-criteria-changes")["profile"], "full")

    def test_distributed_standalone_upgrade_preserves_project_files(self):
        source = self.scratch / "upstream"
        init(source)
        shutil.copytree(ROOT / "payload", source / "payload", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "LICENSE", source / "LICENSE")
        current = json.loads((ROOT / "release.json").read_bytes())
        for name in ph.REVIEW_FILES:
            (source / "payload" / name).unlink()
        json_file(source, "release.json", current | {"version": "0.2.4"})
        old = commit_release(source, "0.2.4")
        for name in ph.REVIEW_FILES:
            write(source, f"payload/{name}", (ROOT / "payload" / name).read_bytes())
        json_file(source, "release.json", current)
        new = commit_release(source, current["version"])
        options = ["--target", str(self.root), "--source", str(source)]
        config = (self.root / review.CONFIG).read_bytes()
        custom = self.root / ".productharness/custom-evidence.txt"
        custom.write_bytes(b"Custom collector inventory\n")
        for args in (
            ["install", *options, "--ref", old, "--upstream", UPSTREAM],
            ["update", *options, "--ref", new, "--dry-run"],
            ["update", *options, "--ref", new],
            ["validate", "--target", str(self.root)],
        ):
            subprocess.run([sys.executable, str(CLI), *args], check=True, capture_output=True, encoding="utf-8")
        self.assertEqual((self.root / review.CONFIG).read_bytes(), config)
        self.assertEqual((self.root / ".productharness/custom-evidence.txt").read_bytes(),
                         b"Custom collector inventory\n")
        installed_tool = self.root / ".productharness/tools/product_review.py"
        self.assertTrue(installed_tool.is_file())
        self.assertEqual(self.command("classify", "ui-ux", tool=installed_tool), {"profile": "full"})
