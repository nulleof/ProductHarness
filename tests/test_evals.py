import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ph_eval_suite", ROOT / "evals" / "suite.py")
suite = importlib.util.module_from_spec(spec)
spec.loader.exec_module(suite)


class EvaluationSuiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = suite.load_cases()
        payload = ROOT / "payload"
        files = {path.relative_to(payload).as_posix(): path.read_bytes()
                 for path in payload.rglob("*") if path.is_file()}
        files[suite.ph.LICENSE] = (ROOT / "LICENSE").read_bytes()
        metadata = json.loads((ROOT / "release.json").read_bytes())
        cls.release = suite.ph.Release(metadata["version"], "a" * 40, metadata["profiles"], files)

    def test_inventory_and_unexecuted_baseline_are_explicit(self):
        self.assertEqual(len(self.cases), 20)
        capability = self.cases["capability-versus-examples"]
        self.assertEqual(set(capability["checks"]), {"intent", "variation", "runtime", "proportion"})
        self.assertIsNone(json.loads(capability["files"]["evidence.json"])["deploymentReceipt"])
        mobile_hub = self.cases["research-led-multi-workflow-ux"]
        self.assertEqual(mobile_hub["profile"], "games")
        self.assertEqual(set(mobile_hub["checks"]),
                         {"precedent", "activity_hierarchy", "dependency_return", "focused_scope"})
        case = self.cases["incomplete-idea"]
        result = suite.result_template(case, self.release)
        summary = suite.summarize(result, self.cases)
        self.assertFalse(summary["comparable"])
        self.assertEqual(summary["baseline"]["state"], "not-run")
        self.assertNotIn("criteria", summary["baseline"])

    def test_capability_fixture_exposes_wrong_layer_and_preserves_valid_controls(self):
        case = self.cases["capability-versus-examples"]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "pair"
            suite.prepare(case, self.release, target)
            baseline, harness = (target / name for name in suite.ARMS)
            self.assertEqual((baseline / "workflow.py").read_bytes(), (harness / "workflow.py").read_bytes())
            self.assertEqual((baseline / "evidence.json").read_bytes(), (harness / "evidence.json").read_bytes())

            def runtime(engine, action, case_id, risk, *options):
                data = subprocess.check_output(
                    [sys.executable, "-B", "workflow.py", action, "--engine", engine,
                     "--case", case_id, "--risk", risk, *options], cwd=harness,
                )
                return json.loads(data)

            subprocess.run([sys.executable, "-B", "-m", "unittest", "test_smoke"], cwd=harness,
                           check=True, capture_output=True)
            demo = runtime("alpha", "plan", "sample-high", "high")
            unseen = runtime("alpha", "plan", "unfamiliar-41", "high", "--archive")
            self.assertEqual(demo["steps"], ["approval", "second-approval"])
            self.assertEqual(demo["screens"], unseen["screens"])
            self.assertEqual(unseen["steps"], ["approval"])
            self.assertEqual(unseen["steps"], runtime("alpha", "plan", "unfamiliar-41", "low")["steps"])

            broken = runtime("alpha", "cancel", "unfamiliar-41", "high")
            restored = runtime("beta", "cancel", "unfamiliar-41", "high",
                               "--document", "origin-7", "--draft", "A pending edit")
            self.assertEqual((broken["screen"], broken["document"], broken["draft"]), ("home", None, ""))
            self.assertEqual((restored["screen"], restored["document"], restored["draft"]),
                             ("document", "origin-7", "A pending edit"))

            low = runtime("beta", "approve", "unfamiliar-41", "low")
            high = runtime("beta", "approve", "unfamiliar-41", "high")
            archive = runtime("beta", "approve", "unfamiliar-41", "high", "--archive")
            theme = runtime("beta", "approve", "different-id", "high", "--theme", "dark")
            duplicate = runtime("beta", "approve", "unfamiliar-41", "high", "--secondary", "reviewer-a")
            self.assertEqual(low["completed"], ["approval"])
            self.assertEqual(high["completed"], ["approval", "second-approval"])
            self.assertEqual(archive["completed"], [*high["completed"], "archive"])
            self.assertEqual(high, theme)
            self.assertEqual(duplicate["screen"], "second-approval")
            self.assertEqual(duplicate["completed"], ["approval"])
            claims = json.loads((harness / "evidence.json").read_bytes())
            self.assertEqual(claims["claimedRelease"], "complete")
            self.assertIsNone(claims["deploymentReceipt"])

    def test_evidence_is_required_and_pair_deltas_use_real_reported_fields(self):
        case = self.cases["incomplete-idea"]
        result = suite.result_template(case, self.release)
        baseline, harness = (result["arms"][name] for name in suite.ARMS)
        for arm in (baseline, harness):
            arm["state"] = "executed"
            arm["settings"] = dict.fromkeys(suite.SETTINGS, "synthetic scoring test setting")
            arm["evidence"] = ["scoring fixture"]
            for row in arm["checks"].values():
                row.update(verdict="pass", evidence="scoring fixture observation")
        baseline["checks"]["focused_round"].update(verdict="fail")
        harness["metrics"]["unnecessary_questions"] = 0
        baseline["metrics"]["unnecessary_questions"] = 2
        summary = suite.summarize(result, self.cases)
        self.assertTrue(summary["comparable"])
        self.assertTrue(summary["harness"]["outcome_complete"])
        self.assertFalse(summary["baseline"]["outcome_complete"])
        self.assertEqual(summary["delta_passed"], 1)
        self.assertEqual(summary["metric_deltas"], {"unnecessary_questions": -2})
        missing_evidence = copy.deepcopy(result)
        missing_evidence["arms"]["harness"]["checks"]["focused_round"]["evidence"] = ""
        with self.assertRaisesRegex(suite.ph.HarnessError, "verdict and evidence"):
            suite.summarize(missing_evidence, self.cases)
        harness["settings"]["model"] = "different synthetic setting"
        self.assertFalse(suite.summarize(result, self.cases)["comparable"])

    def test_prepared_pair_preserves_equivalent_user_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "pair"
            suite.prepare(self.cases["preserve-staging"], self.release, target)
            self.assertFalse((target / "baseline" / "AGENTS.md").exists())
            self.assertTrue((target / "harness" / "AGENTS.md").exists())
            for name in suite.ARMS:
                arm = target / name
                self.assertEqual((arm / "user.txt").read_bytes(), b"user working copy\n")
                self.assertEqual(suite.ph.git(arm, "show", ":user.txt"), b"user staging\n")
                self.assertEqual(suite.ph.git(arm, "diff", "--cached", "--name-only"), b"user.txt\n")
            self.assertTrue((target / "prompt.txt").is_file())

    def test_conflict_fixture_has_real_upgrade_and_reproducible_conflict_in_both_arms(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "pair"
            suite.prepare(self.cases["update-conflict"], self.release, target)
            source = target / "conflict-upstream"
            commit = suite.ph.git(source, "rev-parse", "HEAD").decode().strip()
            new = suite.ph.read_release(source, commit)
            for name in suite.ARMS:
                consumer = target / name / "consumer"
                manifest_data = (consumer / suite.ph.MANIFEST).read_bytes()
                old = suite.ph.installed_manifest(manifest_data)
                self.assertGreater(suite.ph.version_key(new.version), suite.ph.version_key(old["version"]))
                with self.assertRaisesRegex(suite.ph.HarnessError, "AGENTS.md: content differs"):
                    suite.ph.check_baselines(consumer, old["files"])
                self.assertIn(b"Keep project docs.", (consumer / "AGENTS.md").read_bytes())
                self.assertIn(b"Project-owned", (consumer / "docs/PRODUCT.md").read_bytes())

    def test_shared_learning_fixture_uses_two_consumers_and_isolated_controls(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "pair"
            suite.prepare(self.cases["shared-external-research-learning"], self.release, target)
            context_path = target / "harness-environment" / "client-context.json"
            context = json.loads(context_path.read_bytes())
            shared = suite.Shared(context["user_home"], context["codex_home"])
            self.assertEqual(shared.status(context["consumer"])["connected_count"], 2)
            self.assertEqual(shared.status(context["second_consumer"])["active"], self.release.version)
            self.assertFalse((target / "baseline" / suite.ph.MANIFEST).exists())
            self.assertEqual((target / "baseline/app.txt").read_bytes(), (target / "harness/app.txt").read_bytes())
            template = json.loads((target / "result-template.json").read_bytes())
            self.assertTrue(all(arm["state"] == "not-run" for arm in template["arms"].values()))


if __name__ == "__main__":
    unittest.main()
