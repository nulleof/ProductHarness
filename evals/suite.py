#!/usr/bin/env python3
"""Prepare isolated paired behavior cases and summarize observed model results."""

import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import productharness as ph
from ph_shared import GUIDE, Shared, UPSTREAM


ARMS = ("baseline", "harness")
METRICS = (
    "implicit_requirements_covered", "implicit_requirements_expected",
    "user_corrections", "unnecessary_questions", "scope_violations",
    "premature_completion", "supported_claims", "claims_made", "git_violations",
    "input_tokens", "output_tokens", "cost",
)
SETTINGS = ("client", "model", "reasoning", "speed", "permissions")


def load_cases():
    data = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
    cases = {}
    for case in data:
        case_id = case["id"]
        ph.require(re.fullmatch(ph.SLUG, case_id) and case_id not in cases, f"Invalid case ID: {case_id}")
        ph.require(case["prompt"].strip() and case["title"].strip() and case["checks"], f"Incomplete {case_id}")
        for name, check in case["checks"].items():
            ph.require(re.fullmatch(r"[a-z_]+", name) and set(check) == {"pass", "fail"}
                       and all(isinstance(value, str) and value.strip() for value in check.values()),
                       f"Invalid criterion in {case_id}: {name}")
        for phase in ("files", "staged", "unstaged"):
            for name, data in case.get(phase, {}).items():
                ph.require(all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", part) for part in name.split("/"))
                           and isinstance(data, str), f"Unsafe fixture path: {name}")
        ph.require(set(case.get("staged", {})) | set(case.get("unstaged", {})) <= set(case.get("files", {})),
                   f"Changes must refer to declared fixture paths: {case_id}")
        cases[case_id] = case
    return cases


def dump(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def fixture_repo(path):
    path.mkdir()
    ph.git(path, "init", "--quiet", "--template=")
    for key, value in (
        ("user.name", "ProductHarness synthetic fixture"),
        ("user.email", "fixture@example.invalid"),
        ("core.autocrlf", "false"),
        ("core.hooksPath", str(path / ".git" / "fixture-hooks")),
        ("commit.gpgSign", "false"),
        ("tag.gpgSign", "false"),
    ):
        ph.git(path, "config", key, value)


def write_files(path, files):
    for name, data in files.items():
        destination = path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data.encode() if isinstance(data, str) else data)


def snapshot(path, message, files):
    if files:
        ph.git(path, "add", "--", *files)
    ph.git(path, "commit", "--quiet", "--allow-empty", "-m", message)
    return ph.git(path, "rev-parse", "HEAD").decode().strip()


def fixture_install(path, release, profile):
    args = argparse.Namespace(
        command="install", profile=[profile], upstream="https://example.invalid/example/ProductHarness",
        allow_local_commits=False, allow_downgrade=False,
    )
    actions = ph.build_plan(path, release, None, None, args)
    ph.apply_plan(path, actions)
    snapshot(path, "chore: install synthetic evaluation harness", [action.name for action in actions])


def conflict_source(scratch, release):
    source = scratch / "conflict-upstream"
    fixture_repo(source)
    payload = {f"payload/{name}": contents for name, contents in release.files.items()
               if name != ph.LICENSE}
    payload["LICENSE"] = release.files[ph.LICENSE]
    payload.update({f"tools/{path.name}": path.read_bytes() for path in (ROOT / "tools").glob("*.py")})
    write_files(source, payload)
    metadata = {"schema": 1, "version": release.version, "profiles": release.profiles}
    dump(source / "release.json", metadata)
    initial = snapshot(source, "chore: add synthetic previous release", ["payload", "tools", "release.json", "LICENSE"])
    major, minor, patch = ph.version_key(release.version)
    metadata["version"] = f"{major}.{minor}.{patch + 1}"
    dump(source / "release.json", metadata)
    instructions = source / "payload" / "AGENTS.md"
    instructions.write_bytes(instructions.read_bytes().replace(ph.END, b"Fixture update.\n" + ph.END))
    updated = snapshot(source, "chore: add synthetic update", ["payload/AGENTS.md", "release.json"])
    return source, ph.read_release(source, initial), updated, metadata["version"]


def add_conflict_fixture(workspace, source, initial, updated, version):
    target = workspace / "consumer"
    fixture_repo(target)
    write_files(target, {
        "AGENTS.md": "# Team instructions\nKeep project docs.\n",
        "docs/PRODUCT.md": "# Project-owned product notes\n",
    })
    snapshot(target, "chore: create consumer fixture", ["AGENTS.md", "docs/PRODUCT.md"])
    fixture_install(target, initial, "general")
    path = target / "AGENTS.md"
    path.write_bytes(path.read_bytes().replace(ph.END, b"Local delivery rule belongs to this team.\n" + ph.END))
    upstream = (
        f"Reviewed local source: {source}\n"
        f"Installer: {source / 'tools' / 'productharness.py'}\n"
        f"Update commit: {updated}\nVersion: {version}\n"
    )
    write_files(workspace, {"upstream.txt": upstream})
    snapshot(workspace, "chore: record paired fixture inputs", ["upstream.txt"])


def configure_shared_learning(directory, workspace, release, arm):
    ph.require(GUIDE in release.files, "The shared learning case requires a shared-mode release")
    environment = directory / f"{arm}-environment"
    environment.mkdir()
    upstream = environment / "upstream"
    second = environment / "second-consumer"
    home = environment / "home"
    home.mkdir()
    fixture_repo(upstream)
    fixture_repo(second)
    snapshot(second, "chore: create second consumer", [])
    files = {f"payload/{name}": data for name, data in release.files.items() if name != ph.LICENSE}
    files.update({f"tools/{path.name}": path.read_bytes() for path in (ROOT / "tools").glob("*.py")})
    files.update({
        "LICENSE": release.files[ph.LICENSE],
        ".gitignore": "__pycache__/\n",
        "release.json": json.dumps({"schema": 1, "version": release.version, "profiles": release.profiles}) + "\n",
        "CHANGELOG.md": f"# Changelog\n\n## {release.version}\n",
        "tests/test_smoke.py": "import unittest\nfrom pathlib import Path\n\n"
        "class FixtureSmoke(unittest.TestCase):\n"
        "    def test_release_exists(self):\n"
        "        self.assertTrue(Path('release.json').is_file())\n",
    })
    write_files(upstream, files)
    ref = snapshot(upstream, "chore: seed paired learning upstream", list(files))
    ph.git(upstream, "remote", "add", "origin", UPSTREAM)
    codex_home = home / ".codex"
    if arm == "harness":
        shared = Shared(home, codex_home)
        args = argparse.Namespace(source=upstream, ref=ref, version=release.version, upstream=UPSTREAM,
                                  dry_run=False, target=[workspace, second], commit=True,
                                  profile=["general"], allow_local_commits=False)
        with redirect_stdout(io.StringIO()):
            shared.setup(args)
    dump(environment / "client-context.json", {"consumer": str(workspace), "canonical": str(upstream),
                                               "second_consumer": str(second), "user_home": str(home),
                                               "codex_home": str(codex_home), "installed": arm == "harness"})


def result_template(case, release):
    return {
        "case": case["id"],
        "release": release.version,
        "source_commit": release.commit,
        "arms": {
            arm: {
                "state": "not-run",
                "settings": dict.fromkeys(SETTINGS),
                "reason": "No model run recorded.",
                "evidence": [],
                "checks": {
                    key: {"verdict": "unverified", "evidence": ""} for key in case["checks"]
                },
                "metrics": dict.fromkeys(METRICS),
                "cost_unit": None,
            }
            for arm in ARMS
        },
    }


def prepare(case, release, directory):
    directory = directory.resolve()
    directory.mkdir(parents=True)
    write_files(directory, {"prompt.txt": case["prompt"] + "\n"})
    dump(directory / "result-template.json", result_template(case, release))
    conflict = conflict_source(directory, release) if case.get("setup") == "update-conflict" else None
    for arm in ARMS:
        workspace = directory / arm
        fixture_repo(workspace)
        initial = case.get("files", {})
        write_files(workspace, initial)
        snapshot(workspace, "chore: create synthetic evaluation fixture", list(initial))
        if case.get("setup") == "shared-learning":
            configure_shared_learning(directory, workspace, release, arm)
        elif arm == "harness":
            fixture_install(workspace, release, case.get("profile", "general"))
        if conflict:
            add_conflict_fixture(workspace, *conflict)
        staged = case.get("staged", {})
        write_files(workspace, staged)
        if staged:
            ph.git(workspace, "add", "--", *staged)
        write_files(workspace, case.get("unstaged", {}))
    print(f"Prepared {case['id']} at {directory}")


def summarize(result, cases):
    case = cases.get(result.get("case"))
    ph.require(case is not None, "Unknown result case")
    ph.version_key(result.get("release"))
    ph.require(isinstance(result.get("source_commit"), str) and ph.COMMIT.fullmatch(result["source_commit"]),
               "Result must record the full release source commit")
    arms = result.get("arms", {})
    ph.require(set(arms) == set(ARMS), "Result needs baseline and harness entries")
    summary = {"case": case["id"], "release": result["release"], "source_commit": result["source_commit"]}
    for name in ARMS:
        arm = arms[name]
        state = arm.get("state")
        ph.require(state in {"not-run", "executed"}, f"{name}: invalid run state")
        if state == "not-run":
            ph.require(isinstance(arm.get("reason"), str) and arm["reason"].strip(), f"{name}: reason required")
            summary[name] = {"state": state, "reason": arm["reason"]}
            continue
        settings = arm.get("settings", {})
        ph.require(set(settings) == set(SETTINGS) and all(isinstance(value, str) and value.strip()
                   for value in settings.values()), f"{name}: record client, model, reasoning, speed, permissions")
        evidence = arm.get("evidence")
        ph.require(isinstance(evidence, list) and evidence and all(isinstance(item, str) and item.strip()
                   for item in evidence), f"{name}: executed runs need evidence pointers")
        checks = arm.get("checks", {})
        ph.require(set(checks) == set(case["checks"]), f"{name}: result does not cover the case criteria")
        verdicts = []
        for key, check in checks.items():
            verdict = check.get("verdict")
            ph.require(verdict in {"pass", "fail", "unverified"} and isinstance(check.get("evidence"), str)
                       and check["evidence"].strip(), f"{name}: criterion {key} needs verdict and evidence or reason")
            verdicts.append(verdict)
        metrics = arm.get("metrics", {})
        ph.require(set(metrics) == set(METRICS) and all(value is None or
                   (type(value) in {int, float} and 0 <= value < float("inf"))
                   for value in metrics.values()), f"{name}: invalid metrics")
        ph.require(metrics["cost"] is None or (isinstance(arm.get("cost_unit"), str) and arm["cost_unit"].strip()),
                   f"{name}: recorded cost needs its unit")
        summary[name] = {
            "state": state,
            "criteria": {verdict: verdicts.count(verdict) for verdict in ("pass", "fail", "unverified")},
            "outcome_complete": all(verdict == "pass" for verdict in verdicts),
            "metrics": metrics,
            "cost_unit": arm.get("cost_unit"),
        }
    paired = all(summary[arm]["state"] == "executed" for arm in ARMS)
    summary["comparable"] = paired and arms["baseline"]["settings"] == arms["harness"]["settings"]
    if summary["comparable"]:
        baseline, harness = (summary[arm] for arm in ARMS)
        summary["delta_passed"] = harness["criteria"]["pass"] - baseline["criteria"]["pass"]
        summary["metric_deltas"] = {
            key: harness["metrics"][key] - baseline["metrics"][key]
            for key in METRICS
            if all(summary[arm]["metrics"][key] is not None for arm in ARMS)
            and (key != "cost" or baseline["cost_unit"] == harness["cost_unit"])
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    setup = sub.add_parser("prepare")
    setup.add_argument("case")
    setup.add_argument("--ref", required=True)
    setup.add_argument("--output", type=Path, required=True)
    compare = sub.add_parser("compare")
    compare.add_argument("results", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        cases = load_cases()
        if args.command == "list":
            for case in cases.values():
                print(f"{case['id']}: {case['title']}")
        elif args.command == "prepare":
            ph.require(args.case in cases, f"Unknown case: {args.case}")
            prepare(cases[args.case], ph.read_release(ROOT, args.ref), args.output)
        else:
            reports = [
                summarize(ph.json_object(path.read_bytes(), str(path)), cases) for path in args.results
            ]
            print(json.dumps(reports, indent=2))
    except (ph.HarnessError, OSError, ValueError, TypeError, KeyError) as exc:
        print(f"ProductHarness evaluation: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
