# Contributing to ProductHarness

Reproduce the user impact with synthetic data. Pick the smallest change to the installer, validator, skill, agent, profile, or template that addresses it. Keep the consumer root instructions short. Add a deterministic regression for data or installer bugs and a behavior scenario for an observed workflow gap. Run the test suite before creating a Conventional Commit.

Use the [feedback format](payload/.productharness/templates/FEEDBACK.md) for a reusable issue. Keep sensitive project material out of public artifacts. Re-run the smallest relevant [model evaluation](evals/README.md) when permitted and report missing evidence explicitly.

## Release locally

1. Update `release.json` and the changelog. Review ownership or compatibility changes and give consumers a migration or rollback path when needed.
2. Run the deterministic suite. Record separately any executed model evaluations, client versions, and limitations.
3. Commit the reviewed release. Validate it with `python tools/productharness.py check-release --ref <full-commit> --version <version>`. Preview and smoke test installation from that commit.
4. Tag the verified commit using an annotated `vX.Y.Z` tag. Keep released refs immutable. Review exactly what would be published and get authorization before pushing or publishing.

## Shared learning releases

The [shared workflow](docs/shared.md) uses an isolated, detached Git worktree, a scoped Conventional Commit, and a validated local snapshot. Keep its candidate diff synthetic and review the paths before running `shared finish`. The command verifies the exact staged tree, runs the deterministic suite, and fast-forwards only the canonical branch it started from. Publication is optional and targets only the verified commit. Formal source tags still use the release steps above.
