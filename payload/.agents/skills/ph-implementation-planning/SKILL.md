---
name: ph-implementation-planning
description: Plan work for a multi-step implementation with clear acceptance, dependencies, and coherent increments.
---

# Implementation Planning

Start from the intended user outcome, constraints, non-goals, and known decisions. List evidence for essential requirements before committing to an approach. For significant work, test the wording against the easiest plausible shortcut and record an observation that would expose it. Map each increment to usable behavior, affected paths or integrations, dependencies, risks, and a verification step. Include a migration or rollback approach if persistent state or compatibility is at risk.

Use a short checklist for small changes. For complex work reuse the project's roadmap or acceptance record and give each criterion a stable ID. Keep links to facts in their authoritative location. Replan when a dependency or assumption changes and record why. Execute the first authorized increment as soon as the plan is sufficient.

When the delivery scope requires independent review, identify acceptance-critical captures and sharing limits while planning. Reuse project collectors and carry prior review finding IDs into the related implementation tasks. See `.productharness/references/product-review.md`.

Output a sequenced, verifiable plan with a concrete next action. The plan is complete when implementation can proceed and every essential outcome has a plausible verification method.
