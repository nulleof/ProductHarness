---
name: ph-product-acceptance
description: Independently verify a substantial delivered outcome against user intent, runtime behavior, and approved references.
---

# Product Acceptance

1. Start from the original request, confirmed decisions, scope, acceptance contract, and runnable artifact. Reproduce important claims before reading the implementer's conclusions.
2. Choose checks that would expose a failure of each criterion. Include the first-use and primary end-to-end journeys when relevant, with representative state, permissions, integrations, failure, and recovery. For UI, use actual renders and interactions at relevant viewports and compare approved references. For performance, record environment and meaningful measurements.

   Match interactive evidence to the criterion. Check continuity within one running journey under comparable conditions, exercise required modes through their user controls, and observe visible feedback before the action, at onset, and after it settles. Inspect rendered composition in the required states. Record the artifact, relevant state and conditions, and observation in the existing acceptance row. Keep requirements open where evidence is incomplete.
3. For meaningful milestones use a reviewer independent of implementation if supported and justified. Otherwise perform a fresh evidence-first pass, state that it was self-reviewed, and label checks that need missing runtime access as unverified. See `.productharness/references/acceptance.md`.
4. Classify findings as **Blocking**, **Significant but non-blocking**, **Optional improvement**, or **Unverified**. Keep criterion IDs, reproduction, expected versus observed behavior, and evidence. Fix blocking issues or return them to the implementer, then rerun affected journeys and regressions.

Output an acceptance record with the resulting readiness level and evidence links or commands. Finish only when required criteria have evidence or are explicitly blocked or unverified. A structural check alone cannot establish visual fidelity.
