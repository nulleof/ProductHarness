# ProductHarness delivery record

## Objective

Deliver a local, versioned ProductHarness MVP that Codex users can adopt in new and existing Git repositories. The usable journey covers choosing an upstream release, installing Codex instructions and profiles, completing or resuming product work, and updating without losing local changes. A public remote, publication, and paid external services are outside this bootstrap.

## Decisions

- Use Python 3.11+ standard-library tooling and existing Git metadata. Read source payloads from committed objects and track installed provenance and baselines.
- Keep Codex settings project-scoped. Install native skills and agent files, place the shared instructions in an owned block, and let the client handle permissions, trust, model selection, and Goals.
- Record local commit permission only when granted by the user. Ship under MIT and prepare a local annotated release tag.
- Validate installer behavior with synthetic Git repositories and keep paired model evidence separate.

## Completion contract

| Criterion | Evidence |
| --- | --- |
| Fresh install, preview, repeatability, profile selection, and source provenance | [Installer suite](../tests/test_installer.py) exercises the CLI in fresh repositories and checks manifest baselines and layout. |
| Existing instructions, project documents, and unrelated Git work survive | Tests check byte preservation, outside-marker edits, path-limited commits with preexisting staging, and ignored outputs. |
| Updates protect managed files and support recovery | Two fixture versions exercise add, replace and remove changes, previews, conflicts, downgrade, and rollback after an injected write failure. |
| Codex workflows, profiles, templates, prompts, and runtime fallback are available | Release validation checks skill metadata and agent TOML. [Routing](../payload/.productharness/references/routing.md) records sources, model choices, and fallback mechanisms. |
| Evaluation is reproducible and honestly reported | [Behavior cases](../evals/cases.json), [deterministic fixture and scoring tests](../tests/test_evals.py), and [bootstrap model evidence](../evals/RESULTS.md). |
| Distribution has a clear entry point and local release process | [README](../README.md), [contribution guide](../CONTRIBUTING.md), [change history](../CHANGELOG.md), and [license](../LICENSE). |

## Operating state

The bootstrap targets local MVP adoption. On Windows with Python 3.12, 24 of 25 deterministic tests passed, including junction rejection. The symbolic-link fixture was skipped because Windows denied creation. GitHub Actions configuration covers Windows, macOS, and Linux for future CI execution. Client-specific entitlement, actual custom-agent loading, and behavior beyond the recorded model case need evidence in those environments. Release publication requires a separately authorized remote action.

## Independent product review milestone

ProductHarness 0.3.0 adds a portable independent review handoff to the existing delivery milestone. The managed exporter and validator use a versioned ZIP contract. Project adapters declare revision-stamped files from existing collectors. Technical validation and product review have separate dispositions. Feedback import retains original bytes, the reviewed baseline, owner authorization, and stable follow-up tasks in project-owned state.

| Criterion | Technical evidence |
| --- | --- |
| Classify, export, and validate a portable package at the shipped revision | The [review regression suite](../tests/test_product_review.py) invokes the public CLI and checks profile selection, composed evidence, byte budgets, exact source and build identity, integrity, sharing exclusions, and blocked exports. |
| Resume a second cycle without losing the baseline or weakening acceptance | The suite exercises stale and repeat imports, criterion protection, explicit owner approval, and matching prior and current captures. |
| Deliver through existing release management | Standalone update and shared snapshot tests verify the added inventory and preservation of project-owned files. |
| Reproduce the complete handoff | The [synthetic demonstration](../tests/fixtures/product_review_demo.py) runs a small CLI, exports and validates its observed success and failure, then imports fixture feedback and produces one follow-up task. Run `python tests/fixtures/product_review_demo.py dist/review-demo` with a new directory name. Artifacts remain under ignored paths. |

Product review disposition for this upstream milestone is awaiting independent review. Deterministic checks and fixture feedback establish the mechanics. Independent product quality and automatic export behavior in a fresh Codex session remain unverified. Downstream project owners can adopt 0.3.0 through the documented update or sync flow. [Review and migration guide](../payload/.productharness/references/product-review.md)

## Archive-first restoration

The original exporter was introduced in `a5af0fb23749f1b867db9fbc73e68b8c9254b11c`. The last mainline revision before the ProductBridge series was `4b350ef5c80535ee3d3e7e52f1dd10454fc59652`. It retained independent review receipts and added the same-run correction and revalidation guidance. Release 0.4.0 extends that implementation. The experimental stack is retained on the local `codex/archive-productbridge` branch at `b18a610b2b86d8db280045bfd452008b337d66f5`.

Use the [manual package contract](../payload/.productharness/references/product-review.md) for intake and export. The deterministic round-trip covers committed context, byte-for-byte task and image staging, baseline compatibility, conflicting paths, secret exclusion, and partial and blocked review exports. It establishes local workflow mechanics. Owner product review proceeds separately in ChatGPT Chat.
