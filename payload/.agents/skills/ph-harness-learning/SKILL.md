---
name: ph-harness-learning
description: Analyze a workflow miss and propose a reusable ProductHarness improvement from sanitized evidence.
---

# Harness Learning

1. Reconstruct the missed outcome from observable behavior. Classify the cause as a product-specific requirement gap, project-specific engineering rule, general agent behavior gap, missing verification mechanism, inappropriate model routing, missing tool capability, or environment or permission limitation.
2. Apply authorized project-specific improvements to the smallest relevant consumer instruction, test, or decision record. For a reusable gap, fill `.productharness/templates/FEEDBACK.md` with a synthetic reproduction and measurable regression. Separate observations from hypotheses.
3. Remove proprietary code, credentials, customer data, internal paths, raw logs, and conversation text. Keep the proposal local unless the user authorizes transfer to a specific destination.
4. In the upstream repository, target the narrowest instruction, skill, profile, template, or validator. Run the matching deterministic or model regression where possible and report unavailable evidence.

For explicit shared global learning or application of a saved proposal, use the
shared command reference from the pinned snapshot to complete the local release
in this conversation.

Output a project correction or sanitized local proposal with a regression case. Finish when the finding has an owner, a proposed change, and observable success or a documented limitation.
