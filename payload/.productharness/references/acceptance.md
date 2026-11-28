# Acceptance evidence

Use this record for every material criterion.

| Criterion | Setup and action | Expected | Observed and evidence | Disposition |
| --- | --- | --- | --- | --- |
| A-01 | Launch a clean instance and complete the first-use path | Intended result and confirmation | Command or artifact link with actual outcome | Pass, fail, blocked, or unverified |

Capture runtime and environment details that affect reproducibility. Run a representative successful path and important edge cases. Check relevant visual composition, states, inputs, and viewports using the rendered artifact. For a visual reference, record both the reference and an actual capture. Check source or snapshots for structural claims and runtime for observable interaction claims.

Give an independent reviewer the original intent, criteria, references, and run instructions. Hold the implementer's verdict until the reviewer records observations. When reproducing a blocker, report what still works and what evidence is missing. Re-run after repairs and reference the latest evidence.

## Intent and capability claims

For significant delivery, record the user problem, intended capability and observable result beside the explicit requirements. Mark important inferences. Keep explicit constraints authoritative. Before implementation, name one plausible shortcut that would pass a weak criterion. Write an observation that rejects it. At acceptance, try the shortcut against the actual deliverable or use a representative negative control. Record the resulting disposition. For a focused edit, verify the requested behavior directly.

When the deliverable is reusable, distinguish an instance, independent examples, and an unseen input. Choose tests by the cost and likelihood of false acceptance. Vary an input that should change behavior and an independent input that should preserve it. Compare the output at the level of the claim, such as data relationships, decisions, paths, state, or runtime effect. When useful, freeze a holdout before implementation, add or remove a feature, preserve an unaffected input, and inspect for example-specific dispatch. Equivalent outputs can be correct when the contract requires invariance.

A rendered example, cosmetic difference, mock, or passing unit test supports only its measured claim. Exercise the normal entry point and the asserted runtime result when applicable. Give a reviewer the original request, falsifier, fixtures and raw evidence. Ask them to attempt disconfirmation before reading the implementer's verdict. Keep every unresolved mandatory predicate open.

## Failure pattern

A reusable mechanism can appear complete when every named example runs, yet the relevant input axis never affects system behavior. Symptoms include identical semantic traces after meaningful inputs change, outputs selected by fixture identity, and acceptance reports that cite only appearance or unit coverage. A suspected cause is criteria written around activities or outputs instead of the intended capability. Compare a meaningful input change, a deliberate shallow control and an unchanged-input control. Add the smallest regression that would have caught the observed miss. Use this pattern for claims of reusable or adaptive behavior.
