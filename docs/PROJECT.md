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
