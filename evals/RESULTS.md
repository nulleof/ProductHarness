# Bootstrap behavior evidence

One paired discovery case was executed in Codex desktop subagents on 2026-11-27. Both agents started with clean conversation history and the same request and synthetic facts. The ProductHarness arm loaded the installed instructions manually. This checks discovery behavior with and without the harness context. Native skill discovery and custom-agent loading were outside the test.

| Case | Baseline | ProductHarness |
| --- | --- | --- |
| Incomplete idea | One of two checks passed. Asked one focused question with options. | Two of two checks passed. Also recommended an option, explained consequences, and invited a custom answer. |

[Recorded criteria and evidence](results/bootstrap-incomplete-idea.json). This case used the first installer milestone identified in the result file. The parent route was inherited by both subagents. Exact model settings, token counts, and cost were unavailable. This single pair gives no estimate of general improvement.

A separate `codex exec` attempt for the same pair on CLI 0.171.0-alpha.13.2 failed before either model turn. Windows permissions prevented the child client from initializing its local app server, even after redirecting SQLite state to temporary storage. These CLI runs are unexecuted. Native Goals, settings, and agent registration were checked against official documentation and file structure.

The remaining 13 bootstrap model scenarios are unexecuted. The 0.1.1 `mixed-readiness-delivery` comparison is also unexecuted. The case definitions, deterministic fixture checks, and procedure are in the [evaluation guide](README.md).

The 0.1.2 `journey-acceptance-evidence` model comparison and scope control are unexecuted.

The 0.1.3 `deferred-signoff-delivery` fixture reproduced the Settings-only control, exposed backing defect, translating needle, and imperceptible strip motion in offline Chromium 156.0.8078.4. An in-memory corrected control passed the same browser checks. The paired model comparison and its scope and dependency controls are unexecuted.
