# Acceptance evidence

Use this record for every material criterion.

| Criterion | Setup and action | Expected | Observed and evidence | Disposition |
| --- | --- | --- | --- | --- |
| A-01 | Launch a clean instance and complete the first-use path | Intended result and confirmation | Command or artifact link with actual outcome | Pass, fail, blocked, or unverified |

Capture runtime and environment details that affect reproducibility. Run a representative successful path and important edge cases. Check relevant visual composition, states, inputs, and viewports using the rendered artifact. For a visual reference, record both the reference and an actual capture. Check source or snapshots for structural claims and runtime for observable interaction claims.

## Intent and falsification

For significant delivery, record the underlying problem, requested outcome and capability, and an observation that demonstrates them. Trace each material criterion to an explicit requirement, confirmed decision, or marked inference. Resolve consequential conflicts through the existing discovery workflow. Explicit requirements remain authoritative.

Before implementation, identify the easiest plausible implementation that would satisfy the wording while missing the intended outcome. Choose the smallest observation that would expose it. At final acceptance, revisit that shortcut against the exact delivered artifact. Record the counterexample, its observed disposition, and any criterion repaired or narrowed after review. Use the normal entry point for runtime claims and observe the consequential state after the action. A focused edit needs a direct check.

Give an independent reviewer the original intent, criteria, exact artifact, launch instructions, and raw evidence. Ask them to try disproving the strongest claim and record their observations before reading the implementation verdict. Record who observed what. Where independence or needed runtime access is unavailable, identify the evidence gap. Keep every mandatory predicate without suitable evidence open.

## Reusable capabilities

Choose the comparison at the layer the user asked to vary, such as topology, state transitions, functional behavior, journey or runtime outcome. State which input should change that layer, which input should preserve it, and the exact outcome or invariant to compare. A relevant visual claim can use visual evidence. Presentation, labels, implementation volume or passing tests at another layer cannot establish a semantic change.

| Claim coverage | Evidence |
| --- | --- |
| Named instance | Run the nominated output through its normal entry point. |
| Independent inputs | Run a relevant meaningful variation and compare the claimed semantic behavior. Add an invariant control when a plausible shortcut could pass. |
| Previously unseen inputs | Fix the holdout before implementation where feasible, keep its values from the implementer until evidence collection, and record when it was fixed and who saw it. If exposure or timing is uncertain, report the case as independent or unverified at the unseen level. |

Select only controls that could change the verdict. Change one meaningful input while holding unrelated inputs stable. Compare an intentionally shallow case if it could fool the criterion. Where feature composition is part of the claim, add or remove one feature and check that its dependents change and unrelated paths still work. Probe an unfamiliar value or identifier and inspect an apparent case-specific dispatch when examples might be hardcoded. Equivalent outputs satisfy a declared invariant. Record build or revision, inputs, expected and observed outcomes, covered level, and remaining scope.

## Failure pattern: evidence at the wrong layer

- **Trigger.** A substantial delivery claims a reusable mechanism, meaningful variation, or a user journey using successful examples and summarized technical evidence.
- **Symptoms.** Changed colors or terms leave the same dependency roles, a named example works while an unfamiliar case falls back, a screen inventory hides a broken return, or an aggregate pass hides an open mandatory result.
- **Suspected causes.** Criteria count activities or outputs, a test observes an adjacent layer, or the evidence never leaves a mock. Confirm a cause against the implementation and observed behavior before recording it as established.
- **Detection and prevention.** Trace the explicit intent to the semantic layer and normal runtime entry point. Try the plausible shortcut, and compare an appropriate changing case with an invariant control. Keep required missing observations open and attach one reproducible regression for the failure.
- **Applicability.** Use the relevant part for material journey and capability claims. For a focused edit or intentionally invariant result, verify the scoped behavior directly.
