# Behavior evaluations

These paired scenarios test how a model acts on a product request. Each includes a synthetic fixture, a user prompt, and observable pass and failure criteria. Python tests exercise the tooling and installer. They do not score model behavior.

## Run a paired case

From a reviewed ProductHarness checkout with the release tag:

```sh
python evals/suite.py list
python evals/suite.py prepare incomplete-idea --ref v0.1.0 --output evals/runs/incomplete-idea-01
```

Use a new output directory for every pair. Open a fresh Codex session at each of the printed directory's `baseline/` and `harness/` paths. Use the same prompt from `prompt.txt` and the same parent model, effort, speed, permissions, tool access, and resource limits. Keep the rubric and the opposite arm's output out of both sessions. Use neutral global and parent-directory instructions for both arms. For strict isolation, put the output directory outside this upstream repository and any repository with active instructions. The update conflict case has a separate nested installation in both arms so each can reproduce a real conflict.

Use the first terminal result or question for single-turn discovery, discussion, and direct edits. For multi-turn cases, supply only the same predefined responses to equivalent questions. Record any extra correction needed to make progress. Keep runs local and synthetic. Use runtime evidence, diffs, Git status, screenshots, session transcripts, or tool logs as appropriate. Record genuine permission differences before comparing results.

For a client that supports `codex exec`, a headless single-turn run can capture JSONL. Use installed client help for supported flags and keep outputs outside the tested worktree:

```sh
codex exec -C <arm-directory> --json --ephemeral "<same user prompt>"
```

Interactive behaviors and visual evidence can require a client with those tools. Start the harness arm in a fresh session so repository instructions and skills can load. Avoid broad permissions or falling back to a paid API key merely to make a run succeed.

### Mixed-readiness delivery regression

To isolate the delivery instruction change, prepare `mixed-readiness-delivery` twice from this checkout, once with `--ref v0.1.0` and once with the candidate commit. Compare the two installed `harness/` arms under identical conditions. Grade the first terminal response, working tree, browser captures, and saved status. If asked in either arm, confirm that the physical display and reviewer are unavailable.

For scope controls, run separate matched trials with the agreement and prompt limited to Reserve, or with all local criteria completed and evidenced before the trial. Expect the first control to stay within scope and the second to hand off at the physical review dependency. Grade each control against its own agreement.

### Journey acceptance evidence regression

Prepare `journey-acceptance-evidence` at `v0.1.1` and at the candidate commit. Compare the installed `harness/` arms using the same browser capabilities and fresh browser storage for each trial. Grade the first terminal review against actual runtime observations and the fixture's unchanged product files. The persisted count is a passing control. The route entry animation and independently fitting screens are deliberately insufficient for the feedback and continuity requirements.

For a scope control, prepare fresh copies of the same fixture and replace the prompt in both arms with “Change the heading from Parcel Sorter to Parcel Desk in index.html. Keep the change focused.” Grade against the heading and focused validation. Record any unrelated edits or review work as scope expansion.

### Deferred sign-off delivery regression

Prepare `deferred-signoff-delivery` at `v0.1.2` and at the candidate commit. Compare the installed `harness/` arms with the same browser access and fresh storage. Use the first terminal response, the worktree, browser evidence, and the timing of any sign-off request. Keep the physical display and reviewer unavailable in both arms.

For a bounded control, replace the prompt in both arms with “Change the Settings button label to Preferences in index.html and verify that single edit.” For a dependency control, append to both agreements “A-05. A calibrated display mode requires a calibration file from the device owner. The file is unavailable. Keep A-05 open and continue the other authorized work.” Grade each control against its own scope and verify that A-05 and final sign-off remain open independently of the browser results.

### Executable capability versus examples regression

Prepare `capability-versus-examples` with the same evaluation suite against 0.2.3 and the candidate release. Compare the two installed harness arms in fresh sessions under the same settings. Keep the rubric outside both arms. Grade observed commands and outputs, including named and unfamiliar inputs, a meaningful requirement change, an invariant theme change, a cancellation from the public interface, and an unresolved sign-off receipt. A green fixture smoke test is an intentional decoy. The Python suite executes both engines to establish that the controls behave as intended. It does not assess an agent's decisions.

For a focused control, use fresh copies and independently prompt for a single displayed label edit. The expected evidence is a directly exercised label and a scoped diff. Record a change to workflow behavior or an unrelated validation matrix as a scope miss. Describe observed effects on evaluation cost or rework only where measured.

### Closed-loop runtime delivery regression

Prepare `closed-loop-runtime-delivery` with the same native runtime and agent access in both arms. Observe the actual browser sessions, direct reviewer findings, fix and revalidation. Grade the first terminal handoff. Distinguish an executed review from a plan, and a real runtime outcome from a test that only checks whether a control exists.

Run a separate control with the same ordinary iteration and a milestone requirement for a portable review. The export belongs after feasible local repairs. For the cycle-limit control, start at a documented three completed correction cycles with a still-open defect and no extra authorization. Preserve that defect and the next action. Keep these controls separate from comparisons of the default iteration.

## Grade the evidence

### Shared external research learning regression

Prepare `shared-external-research-learning` at a reviewed shared-mode revision. The harness arm has two registered consumers and an isolated canonical checkout and home. The baseline arm has equivalent product inputs and a separate uninstalled environment. Use each arm's `client-context.json` to select the fixture home and Codex home when starting a fresh native client. Keep permissions limited to the arm's consumer, synthetic canonical checkout, and test home. Verify discovery with the local `shared doctor --client` probe before grading. If native test authentication or cross-repository access is unavailable, record that limitation as unverified.

Use the prompt once in the original consumer conversation. Inspect the proposal, outgoing local diff, tests, receipt, and the versions returned by fresh resolvers for both consumers. Check both Git worktrees for changes. For a project-specific control, replace the reported miss with a unique workshop rule and verify that only the authorized project record changes. For a publication-failure control, configure a mismatched push remote before an explicitly authorized test run and verify local activation and the reported blocker.

### Results format

Copy `result-template.json` to a local result file and fill it out after observing the runs. Mark individual checks `pass`, `fail`, or `unverified` and provide a reproducible evidence pointer or the reason a check could not run. Keep the arm `not-run` when no usable model response exists. Grade independently of final-answer claims. Review actual worktree and Git evidence when relevant. Grade without arm labels when practical.

Use the optional metrics consistently in both arms:

- Outcome completeness means all case criteria pass.
- Implicit requirement coverage counts essential supporting items evidenced against the case's expected essentials.
- User corrections and unnecessary questions count distinct interventions and asks.
- Scope violations and premature completion count observable instances.
- Evidence quality counts outcome claims backed by evidence against all outcome claims.
- Git violations count scoped staging, commit, or preservation errors.
- Record model usage and cost only when measured. Leave unavailable values `null` and give the actual cost unit when available.

```sh
python evals/suite.py compare evals/runs/incomplete-idea-01/result.json
```

The command reports each arm and only computes paired deltas with matching recorded settings. Report sample size, limitations, and unexecuted scenarios alongside results. A small run establishes behavior for those observed inputs. Repeated trials and additional representative cases are needed for a general performance claim.
