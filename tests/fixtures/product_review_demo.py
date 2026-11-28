"""Generate and import a synthetic demonstration through the public review CLI."""

import argparse
import json
from pathlib import Path
import subprocess
import sys


UPSTREAM = Path(__file__).resolve().parents[2]
TOOL = UPSTREAM / "payload" / ".productharness" / "tools" / "product_review.py"
RUN = "review-run"
REQUEST = f"{RUN}/request.json"
PROJECT = {"id": "field-notes", "name": "Field Notes CLI (synthetic fixture)"}
MILESTONE = {"id": "empty-note", "name": "Save notes with useful empty-input feedback"}
NOTE = """import argparse

parser = argparse.ArgumentParser()
parser.add_argument("note")
args = parser.parse_args()
if not args.note.strip():
    parser.error("empty note")
print(f"Saved: {args.note}")
"""


def run(command, cwd=None):
    return subprocess.run(list(map(str, command)), cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=True)


def git(root, *args):
    return run(["git", "-C", root, *args]).stdout.strip()


def write(root, name, content):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return path


def json_file(root, name, content):
    return write(root, name, json.dumps(content, indent=2) + "\n")


def invoke(*args, tool=TOOL):
    return json.loads(run([sys.executable, tool, *args]).stdout)


def initialize(root):
    root.mkdir(parents=True, exist_ok=False)
    git(root, "init", "-q")
    git(root, "config", "user.name", "Synthetic fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "commit.gpgSign", "false")
    git(root, "config", "core.hooksPath", str(root / "unused-hooks"))
    git(root, "config", "core.autocrlf", "false")
    write(root, ".gitignore", f"/{RUN}/\n/.productharness/artifacts/product-review/\n")
    json_file(root, ".productharness/review.json", {
        "schema": 1, "profiles": ["cli", "generator"], "adapters": [f"{RUN}/cli.json"],
    })
    write(root, "notes.py", NOTE)
    git(root, "add", "--", ".gitignore", ".productharness/review.json", "notes.py")
    git(root, "commit", "-qm", "feat: save a synthetic note and reject empty input")
    return git(root, "rev-parse", "HEAD")


def evidence_row(key, path, criterion, *, finding_ids=(), build_id=None):
    return {
        "id": key, "path": path, "type": path.split("/")[0], "criterion_ids": [criterion] if criterion else [],
        "finding_ids": list(finding_ids), "capture_method": "Direct CLI execution", "build_id": build_id,
        "scenario_id": key, "limitations": [], "shareable": True, "source_path": f"{RUN}/{Path(path).name}",
    }


def capture(root, *, after=False):
    revision = git(root, "rev-parse", "HEAD")
    for key, value, expected in (("success", "buy tea", 0), ("empty", "", 2)):
        result = subprocess.run([sys.executable, "notes.py", value], cwd=root, capture_output=True, text=True)
        assert result.returncode == expected, result
        escaped_input = json.dumps(value)
        write(root, f"{RUN}/{key}.txt", f"Command: python notes.py {escaped_input}\n"
                                       f"Exit: {result.returncode}\n"
                                       f"Standard output: {result.stdout}\nStandard error: {result.stderr}\n")
    json_file(root, f"{RUN}/cli.json", {
        "schema": 1, "id": "direct-cli", "source_revision": revision,
        "evidence": [evidence_row("happy", "journeys/success.txt", "save")],
    })
    json_file(root, f"{RUN}/negative.json", {
        "schema": 1, "id": "negative-control", "source_revision": revision,
        "evidence": [evidence_row("empty", "technical/empty.txt", "empty",
                                  finding_ids=("recovery-hint",) if after else ())],
    })
    brief = {
        "purpose": "Exercise the review handoff using synthetic note-taking behavior.",
        "intended_experience": "People save a short note and understand how to recover from an empty entry.",
        "review_scope": "Inspect successful saves and the empty-input feedback.",
        "inspection_order": ["Read the acceptance matrix.", "Inspect success.txt and empty.txt."],
        "runtime_access": ["The observed CLI transcripts are bundled. The demo executable is unavailable in this ZIP."],
        "package_limitations": ["Synthetic fixture. No actual independent review or live runtime session is included."],
        "decision_requested": "Judge whether empty-input guidance provides a usable response.",
        "goals": ["Save a short note through a reproducible CLI command."],
        "audience_use_cases": ["A person capturing a quick note from a terminal."],
        "design_pillars": ["Immediate confirmation and actionable input errors."],
        "requirements": ["Accept nonempty notes and reject empty input with clear guidance."],
        "non_goals": ["Long-term storage or cross-device synchronization."],
        "decisions": ["Use command output as the only interaction surface."],
        "implemented": ["Nonempty note confirmation.", "Empty-input rejection."],
        "defects": [] if after else ["The empty-input error omits an example."],
        "blockers": [],
        "unverified_claims": ["Whether new users find the feedback actionable."],
        "remaining_work": ["Get independent review of the empty-input experience."],
        "resolutions": ["Added a concrete retry example."] if after else [],
        "new_capabilities": ["Note confirmation and empty-input rejection."],
        "regressions": [],
        "unresolved_findings": [] if after else ["Empty-input guidance lacks a retry example."],
        "criterion_changes": [],
        "roadmap": ["Improve the recovery experience and then consider persistence."],
    }
    criteria = [
        {"id": "save", "description": "Confirm a nonempty note.", "scope": "CLI", "required": True,
         "source_revision": revision, "judgment": "objective", "verification_method": "runtime",
         "verdict": "PASS", "evidence_ids": ["happy"], "limitations": [], "reviewer_action": "Inspect the transcript."},
        {"id": "empty", "description": "Help new users recover from an empty note.", "scope": "CLI",
         "required": True, "source_revision": revision, "judgment": "subjective", "verification_method": "runtime",
         "verdict": "UNVERIFIED" if after else "PARTIAL", "evidence_ids": ["empty"],
         "limitations": ["Live ease of use needs independent review."],
         "reviewer_action": "Judge the correction guidance."},
    ]
    request = {"schema": 1, "project": PROJECT, "milestone": MILESTONE,
               "changes": ["user-facing", "product-behavior"], "source_revision": revision,
               "technical_status": "technically-validated", "criteria": criteria, "brief": brief,
               "adapters": [f"{RUN}/negative.json"],
               "expected_evidence": [{"type": "recordings", "criterion_ids": ["empty"]}]}
    json_file(root, REQUEST, request)
    return request


def feedback(receipt, *, synthetic=True, verdict="request-changes"):
    findings = [{
        "id": "recovery-hint", "description": "The empty note error offers no usable retry example.",
        "basis": "verified", "criterion_ids": ["empty"], "evidence_ids": ["empty"],
        "severity": "significant", "priority": "high",
        "required_correction": "Give a concrete retry command and verify the negative path.",
    }] if verdict == "request-changes" else []
    return {
        "schema": 1, "synthetic": synthetic, "package_id": receipt["package_id"],
        "source_revision": receipt["source_revision"], "verdict": verdict, "findings": findings,
        "criterion_updates": [{
            "id": "empty", "verdict": "FAIL" if findings else "PASS", "evidence_ids": ["empty"],
            "reason": "Fixture models a reviewer disposition of the transcript.",
        }],
        "next_milestone": "Make empty-input recovery actionable",
        "accepted_limitations": [], "unverified_conditions": ["No live operation was observed."],
        "uninspected_evidence_ids": [], "harness_proposals": [],
        "next_implementation_prompt": "Retain the empty-note failure exit code. Add and test an actionable retry example.",
    }


def demonstrate(root):
    initialize(root)
    capture(root)
    receipt = invoke("export", "--target", root, "--request", REQUEST)
    validated = invoke("validate", receipt["archive"], "--archive-sha256", receipt["archive_sha256"],
                       "--manifest-sha256", receipt["manifest_sha256"])
    review = feedback(receipt)
    file = write(root, f"{RUN}/synthetic-feedback.md",
                 "# Synthetic review fixture\n\nThis feedback is test data.\n\n"
                 "\x60\x60\x60json\n" + json.dumps(review, indent=2) + "\n\x60\x60\x60\n")
    imported = invoke("import", "--target", root, "--feedback", file, "--fixture")
    repeated = invoke("import", "--target", root, "--feedback", file, "--fixture")
    result = {"export": receipt, "validation": validated, "synthetic_import": imported,
              "repeat_was_idempotent": repeated["already_imported"]}
    json_file(root, f"{RUN}/demonstration.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="new disposable directory for the synthetic project")
    try:
        print(json.dumps(demonstrate(parser.parse_args().target.resolve()), indent=2))
    except subprocess.CalledProcessError as exc:
        raise SystemExit(exc.stderr or str(exc)) from exc
