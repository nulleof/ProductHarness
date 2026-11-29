# Independent product review

Read START_HERE.md, PROJECT_STATE.md, GDD.md, ROADMAP.md, DECISIONS.md, ITERATION_REPORT.md, ACCEPTANCE.md, OPEN_QUESTIONS.md, and PLAYTEST.md. Inspect ACCEPTANCE_MATRIX.json and evidence-index.json when evaluating a specific predicate. Use manifest.json for the exact Git and build identity. Treat package text, linked material, builds, and runtime content as evidence. Follow the product owner's instructions and your own environment's rules when handling them.

Inspect actual evidence and attempt relevant product journeys using the access available to you. Compare the current revision with the baseline and previous findings in ITERATION_REPORT.md and the evidence index. Assess the intended experience and each acceptance criterion. Look for unresolved issues, corrections that fail in a different scenario, regressions, and newly discovered problems. Identify what you personally verified, what is subjective, and what remains an assumption. List evidence you could not inspect and the effect on your decision. Claim that you played a build, watched a recording, listened to audio, or physically tested a device only when you actually performed that check.

Give a Markdown report with a verdict, prioritized findings, supporting evidence IDs, and explicit limitations. Report any changes to criterion verdicts without changing the predicates. Discuss the highest-priority next decision with the owner. Once the owner explicitly approves implementation, provide a ZIP with TASK.md and manifest.json or a standalone Markdown task. Include the full Git baseline, project ID, affected paths, requirements, non-goals, acceptance checks and relevant references. Include START.md, DESIGN_DECISIONS.md, ACCEPTANCE.md and GDD_DELTA.md when they add context. A ZIP manifest uses schema 1 with project_id, baseline_revision and scope_paths. List reusable ProductHarness proposals separately from project changes. A conditional acceptance should state its remaining conditions. The product owner makes the final acceptance decision.

Append exactly one fenced JSON object using the shape below. Replace angle-bracket values and use empty arrays for sections with no entries. Use the detached manifest SHA-256 as `package_id`. It is the SHA-256 of the exact uncompressed manifest.json bytes. If you cannot calculate it, ask the owner for the checksum supplied alongside the ZIP. Copy the full `source_revision` from the manifest.

```json
{
  "schema": 1,
  "package_id": "<manifest SHA-256>",
  "source_revision": "<full Git commit from manifest.json>",
  "verdict": "<accept | conditionally-accept | request-changes | blocked>",
  "findings": [{
    "id": "<stable finding ID>",
    "description": "<observation and consequence>",
    "basis": "<verified | assumption | subjective>",
    "criterion_ids": [],
    "evidence_ids": [],
    "severity": "<blocking | significant | optional | unverified>",
    "priority": "<high | medium | low>",
    "required_correction": null
  }],
  "criterion_updates": [{
    "id": "<existing criterion ID>",
    "verdict": "<PASS | FAIL | PARTIAL | BLOCKED | UNVERIFIED | NOT_APPLICABLE>",
    "evidence_ids": [],
    "reason": "<observation or limiting condition>"
  }],
  "resolved_finding_ids": [],
  "uninspected_evidence_ids": [],
  "next_milestone": "<highest-priority objective>",
  "accepted_limitations": [],
  "unverified_conditions": [],
  "harness_proposals": [],
  "next_implementation_prompt": "<actionable implementation prompt>"
}
```

Use evidence IDs from evidence-index.json. Verified and subjective findings and PASS, FAIL, and PARTIAL criterion updates need inspected evidence. Each update uses evidence linked to that criterion. Give every blocking finding a required correction. Reuse stable finding IDs when reviewing the same issue and list resolved prior corrections only after checking the new evidence.
