---
name: ph-product-acceptance
description: Independently verify a substantial delivered outcome against user intent, runtime behavior, and approved references.
---

# Product Acceptance

1. Start from the original request, confirmed decisions, scope, acceptance contract, and runnable artifact. Reproduce important claims before reading the implementer's conclusions. Revisit the planned falsifier against the exact deliverable. For reusable claims, verify the specified semantic layer, invariant and demonstrated input coverage using the acceptance evidence guidance.
2. Choose checks that would expose a failure of each criterion. Include the first-use and primary end-to-end journeys when relevant, with representative state, permissions, integrations, failure, and recovery. For UI, use actual renders and interactions at relevant viewports and compare approved references. For performance, record environment and meaningful measurements.

   Match interactive evidence to the criterion. Check continuity within one running journey under comparable conditions and operate required controls on the specified surface. Observe visible feedback before the action, at onset, and after it settles. Inspect the rendered composition in required states, including what interaction can uncover. For motion criteria, check each required element's visible change and intended movement in the full scene. Record the artifact, state, conditions, and observation in the acceptance row.
   For material navigation or multi-workflow changes, attempt a representative task in the runnable product from the user goal and realistic starting state. Omit route, control and sequence hints unless the product itself provides them. Record first action, detours, discovery of alternatives or prerequisites, completion and return context. A scripted route demonstrates reachability. Keep discoverability open until the task evidence supports it.
3. For meaningful milestones use a reviewer independent of implementation if supported and justified, and have them record observations before seeing the implementation verdict. Otherwise perform a fresh evidence-first pass, state that it was self-reviewed, and label checks that need missing runtime access as unverified. See `.productharness/references/acceptance.md`.
4. Classify findings as **Blocking**, **Significant but non-blocking**, **Optional improvement**, or **Unverified**. Return each actionable finding directly to the coordinating agent in the same task with criterion ID, exact build, starting state, reproduction, expected and observed behavior, and evidence. On recheck, run the affected goal on the repaired build and record its outcome against the original finding. Leave any criterion open when its evidence is unavailable.

Output an acceptance record with evidence and a readiness verdict limited to what it supports. Keep blocked or unverified criteria open. In Deliver mode, apply `$ph-autonomous-delivery` before handoff.

This verification remains a technical and readiness gate. For milestones requiring a portable product review, use `.productharness/references/product-review.md` after the gate and record product acceptance through explicit authorized feedback.
