# Independent product review

Use a local Review Package ZIP to hand each implementation iteration to the owner. Include partial and blocked results. The owner uploads the ZIP to ChatGPT Chat, reviews the product independently, and returns an implementation package after explicit approval. Git is authoritative for scope, decisions, implementation and state. Only the owner can authorize product acceptance.

## Delivery and review

1. Validate the approved implementation package against Git before editing. Classify actual changes for the review export. Use a full export for user-facing functionality, gameplay, UI or UX, navigation, onboarding, progression, visuals, product behavior, acceptance criteria, or generated-product quality. A mixed scope takes the full profile. Internal refactoring, documentation, dependencies, infrastructure and small technical fixes take the lightweight technical profile, capped at 4 MiB. An explicit owner decision can select `full`, `technical`, or `none`. A manual export can request a full package.
2. Use existing technical gates and prepare the request and evidence. Commit the authorized increment and current project records before export. Source and project records other than the review state must be clean at the nominated Git commit. Follow the project's commit authorization. Capture from that source and stamp the revision in all adapter declarations. Write generated evidence and per-run JSON to a project-ignored run directory. Add `/.productharness/artifacts/product-review/` to the project-owned ignore rules before capture, or configure an existing ignored artifact directory.
3. Run the applicable export in the same delivery turn. In standalone mode use the tool under the consumer root. In shared mode use the validated, pinned snapshot root reported by shared status. The tool validates before publishing. On failure preserve the work, link the recorded cause and recovery action, and report `review-export-blocked`. If a parse or filesystem failure prevents saving state, record it in the project's existing blocker record.
4. Give the owner a clickable absolute path to the actual ZIP, its byte size, Git revision, archive SHA-256, detached manifest SHA-256, technical and product status, evidence limitations, and outstanding blockers. The owner manually uploads the ZIP into ChatGPT Chat. Supply the detached manifest hash for optional structured feedback import. Review and discovery can begin with START_HERE.md inside the ZIP.
5. When portable feedback is received, import its JSON block or JSON file and link the review state in the project's planning and resume records. Continue authorized corrections on open findings within the delivery cycle limit. The suggested implementation prompt and upstream proposals carry no execution authority.

```sh
python <guidance-root>/.productharness/tools/product_review.py classify user-facing technical-fix
python <guidance-root>/.productharness/tools/product_review.py export --target <project-root> --request <ignored-run-dir>/request.json
python <guidance-root>/.productharness/tools/product_review.py validate <absolute-archive> --archive-sha256 <hash> --manifest-sha256 <hash>
python <guidance-root>/.productharness/tools/product_review.py import --target <project-root> --feedback <feedback.md>
```

Public prompts are [EXPORT_PRODUCT_REVIEW](../prompts/EXPORT_PRODUCT_REVIEW.md), [VALIDATE_PRODUCT_REVIEW](../prompts/VALIDATE_PRODUCT_REVIEW.md), and [IMPORT_PRODUCT_REVIEW](../prompts/IMPORT_PRODUCT_REVIEW.md). Add `--manual` on export to request full review for an internal change. Use `--owner-override` only for an explicit owner decision. To record explicit approval of an eligible independent `accept`, import that same feedback with `--owner-authorized`. This flag records local owner authorization supplied by the operator. The tool does not authenticate the human reviewer or authorize use of the flag.

## Implementation Package v1

In ChatGPT Chat, discuss the Review Package with the owner. After explicit implementation approval, write the approved scope, non-goals, and observable acceptance checks. Record the exact source commit from the Review Package as the baseline. The owner manually supplies the resulting ZIP or Markdown to Codex.

| File | Contents |
| --- | --- |
| `manifest.json` | Required in a ZIP. Schema integer 1, `project_id`, full lowercase Git `baseline_revision`, nonempty `scope_paths` of affected repository files or directories, and optional stable `id`. |
| `TASK.md` | Required in a ZIP. Approved outcome, requirements, non-goals and constraints. |
| `START.md` | Optional reading order and project context. |
| `DESIGN_DECISIONS.md` | Optional explicit owner decisions and rationale. |
| `ACCEPTANCE.md` | Optional separate checks. Include the checks in TASK.md when omitted. |
| `GDD_DELTA.md` | Optional additions or corrections to canonical product direction. |
| `references/`, `assets/` | Optional supporting text or media. Preserve relative links in the package. |

```json
{"schema":1,"project_id":"demo","baseline_revision":"0123456789abcdef0123456789abcdef01234567","scope_paths":["src/editor","docs/GDD.md"]}
```

```sh
python <guidance-root>/.productharness/tools/product_review.py intake <approved.zip> --target <project-root> --dry-run
python <guidance-root>/.productharness/tools/product_review.py intake <approved.zip> --target <project-root>
python <guidance-root>/.productharness/tools/product_review.py intake <approved.md> --target <project-root> --project <id> --baseline <full-commit> --scope <affected-path>
```

Ignore `/.productharness/artifacts/implementation/` or choose an existing untracked ignored directory using `--inbox`. Intake validates the package and stages its file bytes and hashes together. It checks differences between the baseline, HEAD, index and working tree in the declared scope and reports overlapping paths for reconciliation. Changes outside scope carry forward. If the baseline is unavailable, recover the commit or obtain an owner-approved updated baseline. Review actual overlaps against the requirements before implementing, and return to the owner for conflicting product decisions.

The intake receipt is a compatibility check. The owner grants implementation authority in the current delivery conversation. Read the package, verify the authorized requirements, and record accepted durable decisions in the project's canonical GDD and decision log. Keep needed references in their relevant project-owned paths and include shareable copies in the next review. Commit authorized changes and records, then export the next Review Package.

## Project configuration and adapters

`.productharness/review.json` is optional and project-owned. Use JSON `schema: 1`, with optional keys `profiles` (array), `adapters` (project-relative declaration files), `max_bytes` (default 64 MiB, allowed up to 2 GiB), `artifact_dir` (ignored directory), `excluded_paths` (case-insensitive glob patterns applied to source and package paths), and `allow_opaque_builds` (default false). A run request can name more declarations. All selected declarations are composed in order. Duplicate IDs, paths or build IDs are conflicts. The profiles can be combined. Profile names describe coverage, and the applicable criteria determine which captures are necessary.

| Profile | Evidence to collect when applicable |
| --- | --- |
| `interactive` | Playable build or explicit runtime access, fresh-user and ordinary journeys, failure, recovery and interruption, navigation, progression and state changes, screenshots and recordings, before/after and visual references, device and input limits. |
| `web` | Representative journeys, screenshots across supported viewports, positive and negative paths, accessibility checks, browser and runtime limits, and reproduction steps. |
| `cli` | Reproduction commands with inputs and outputs, integration results, failures, API or contract changes, and relevant performance and reliability runs. |
| `generator` | Safe inputs, generated products and inventories, meaningful output variation, transferability and holdouts, negative controls, and actual output quality evidence. Use separate criteria for the generator and generated products. |

Existing games can point a declaration at an existing build and capture pipeline. Existing generators can compose an adapter for input/output inventories with another for runtime evidence and independently assessed output quality. Existing projects without collectors can record real manual observations or explicit omissions for each affected criterion. New installations can start with one acceptance criterion and one collector, then add profiles as the project grows. Run trusted project collectors through their normal entry points. The shared tool reads file declarations and never runs collector commands or extracted builds. Existing exporting systems can generate declarations from their inventories instead of capturing the evidence twice.

### Export request v1

- Required top-level fields are `schema`, `project`, `milestone`, `changes`, `technical_status`, `source_revision`, `criteria`, and `brief`. Project and milestone each have `id` and `name`. Use the full Git commit hash. Technical status is `implementation-in-progress`, `blocked` or `technically-validated`. Missing evidence on incomplete exports is recorded as an omission and unsupported verdicts are lowered.
- Full change tags are `user-facing`, `gameplay`, `ui-ux`, `navigation`, `onboarding`, `progression`, `visuals`, `product-behavior`, `acceptance-criteria`, and `generated-product`. Technical tags are `refactor`, `documentation`, `dependency`, `infrastructure`, and `technical-fix`.
- Optional `documents` maps the canonical Markdown filenames below to explicitly reviewed, committed Git paths. Map the current GDD, roadmap, project state and decision log wherever available. The exporter reads their bytes from the nominated commit. It appends iteration-specific status to mapped state, report, acceptance and questions files.
- Set optional `carry_baseline_evidence` to false when current captures and prior findings provide the relevant comparison. The prior package identity and findings remain in the report.
- Optional `adapters` adds declaration paths. Optional `expected_evidence` names objects with `type` and `criterion_ids`. A missing capture receives a reason through `omissions`, an optional list of objects with `type`, `criterion_ids`, and `reason`. Optional `previous_baseline` asserts the recorded baseline's package ID.
- The full `brief` contains strings for `purpose`, `intended_experience`, `review_scope`, and `decision_requested`. Supply arrays of strings for `inspection_order`, `runtime_access`, `package_limitations`, `goals`, `audience_use_cases`, `design_pillars`, `requirements`, `non_goals`, `decisions`, `implemented`, `defects`, `blockers`, `unverified_claims`, `remaining_work`, `resolutions`, `new_capabilities`, `regressions`, `unresolved_findings`, `criterion_changes`, and `roadmap`. Record unavailable runtime access and why. For a technical brief the required fields are `purpose`, `review_scope`, `implemented`, `defects`, `blockers`, `unverified_claims`, `remaining_work`, and `package_limitations`.

### Adapter declaration v1

A UTF-8 JSON object includes `schema`, a stable `id`, full `source_revision`, and `evidence`. Optional `omissions` and `builds` use the index and manifest row formats below. For each evidence row add `shareable: true` after inspecting and approving it for transfer. Add `source_path` for local files and omit it for external dependencies. Optional `critical: true` marks indispensable evidence. The exporter also protects evidence linked by a required criterion, evidence supporting FAIL or PARTIAL, and associated build identities. Supply related previous finding IDs when current captures show a prior issue or its resolution.

## Package contract v1

Every ZIP contains PROJECT_STATE.md, GDD.md, ROADMAP.md, ITERATION_REPORT.md, ACCEPTANCE.md, DECISIONS.md, OPEN_QUESTIONS.md, PLAYTEST.md, manifest.json, evidence/ and references/. START_HERE.md, ACCEPTANCE_MATRIX.json and evidence-index.json provide navigation and machine-readable checks. Full packages include REVIEW_PROMPT.md. Adapter paths start with the categories below. In the archive, reference files retain their references/ prefix and other categories are under evidence/. Both directories reserve README.md for index pointers. Historical run-manifest.json archives remain valid. The default archive name is `<project>-product-review-<milestone>-<revision>.zip` inside the package ID directory. Very long IDs are shortened to fit portable paths.

| JSON file | Root fields and interpretation |
| --- | --- |
| ACCEPTANCE_MATRIX.json | `schema`, `criteria`. Each row has `id`, `description`, `scope`, boolean `required`, `judgment` (objective or subjective), `verification_method` (automated, runtime, physical-device, owner-feedback, independent-review, or unverified), `verdict`, `evidence_ids`, `source_revision`, `limitations`, and `reviewer_action`. Verdicts are PASS, FAIL, PARTIAL, BLOCKED, UNVERIFIED, and NOT_APPLICABLE. Executor exports cannot assert owner or independent inspection. Subjective PASS requires one of those methods. |
| evidence-index.json | `schema`, `evidence`, `omissions`. Each evidence row has `id`, `type`, `criterion_ids`, `finding_ids`, `capture_method`, nullable `build_id` and `scenario_id`, and `limitations`. Use exactly one portable `path` or explicit `external_url` with access limitations. Type matches the directory for local evidence. Types are builds, journeys, screenshots, recordings, comparisons, references, traces, and technical. Criterion references are reciprocal. |
| manifest.json | `schema`, `productharness_version`, `project`, `milestone`, `source_revision`, `working_tree`, `technical_status`, `builds`, `previous_baseline`, `configuration`, `inventory`, `evidence_count`, and UTC `exported_at`. A build has `id`, `source_revision`, `sha256`, and a builds-type `evidence_id`. The checksum is verified for local builds and declared for external builds. The baseline is null for the initial review or has `package_id`, `milestone_id`, `source_revision`, `finding_ids`, and selected prior evidence mappings with `original_path`, `path`, `sha256`, `criterion_ids`, and `finding_ids`. Configuration records the review profile, profile IDs, adapter IDs, byte limit, and opaque-build policy. Inventory maps every path other than the manifest to its `size` and `sha256`. |

All JSON uses UTF-8 and schema integer 1. IDs use ASCII letters, digits, underscores, or hyphens and begin with a letter or digit. ZIP paths use portable relative forward-slash names with case-insensitive collision checks. Hashes are lowercase hex SHA-256 over exact uncompressed file bytes, with no newline conversion. The manifest omits itself from inventory. `manifest.sha256` hashes its exact bytes and doubles as the package ID. `archive.sha256` hashes the finished ZIP bytes. These detached files sit beside the package. No digest is self-referential. The export timestamp makes distinct export runs distinct package identities. Validate detached values against a trusted copy. Integrity checks establish structure and consistency, while record authors remain responsible for provenance and observations.

The validator reads the ZIP without writing entries to disk. It checks entry types, collisions, size limits, hashes, and references, including the baseline map. Review sources must be regular project-local files. The sharing policy excludes secret-looking paths, common secret patterns and email addresses in UTF-8 text, source directories, dependency caches, and Git internals. Text artifacts are capped at 4 MiB per file. No source folders are recursively included. Explicitly approve each capture and redact project-specific private details before export. Binary images, videos, PDFs, and opted-in opaque build artifacts require a project sharing review for embedded private data, metadata, credentials, and third-party licensing. The tool does not inspect binary internals or contact external links. Keep input paths and capture files stable while the export runs. Supply `--max-bytes` to validate a trusted package larger than the default maximum.

## Feedback and persistent state

[REVIEW_PROMPT.md](../prompts/REVIEW_PROMPT.md) defines the v1 feedback fields and Markdown wrapper. The importer preserves the exact original bytes in project-owned `.productharness/review-state.json`, with its format, content digest, reviewed package, explicit owner approval and criterion updates. It makes follow-up tasks from findings with required corrections. Finding IDs are stable within a milestone. Repeated imports do not create duplicate tasks. Projects can link to the task records from their existing planner. Use the project's normal approval flow for remaining work. A synthetic fixture must declare `synthetic: true` and use `--fixture`. Synthetic approval is rejected.

Review status can be `not-requested`, `technical-handoff`, `review-export-blocked`, `awaiting-independent-review`, `awaiting-owner-acceptance`, `review-blocked`, `changes-requested`, or `product-accepted`. Product acceptance requires a current independent accept verdict, separate explicit owner approval, technical validation, all required criteria passing, and no open required corrections. A conditional verdict leads to follow-up. Predicate changes for an existing full-review milestone require an explanation in the delta and `--owner-approve-criteria-changes` when changing or removing required predicates. Keep any owner's authorization in the authoritative project record.

Keep review state separately from the ignored archives, capture files, and run requests. Commit project state only under existing project Git and sharing rules. Use a scoped state-only commit after export. The importer accepts that bookkeeping revision when source and other project files still match; newer source changes or a superseding full package make feedback stale. Preserve the package directory as long as its review might be imported or its comparisons reused. New cycles use the milestone's last imported independent baseline, or the project baseline pinned at the milestone's first full export. Missing baseline assets are reported while the recorded baseline identity remains visible. Treat state and received feedback as potentially private project data.
