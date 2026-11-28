# Update ProductHarness

Update ProductHarness in this repository using the source URL in `.productharness/manifest.json` and my requested version, or the newest stable version tag when I omit one. Inspect the status and current manifest. Use a separate temporary checkout, resolve the tag to a full commit, and review the installer, release metadata, and payload at that commit. Keep the installed profiles and commit authorization unless I direct a change.

Run `tools/productharness.py update` with `--target`, the full commit as `--ref`, `--version`, and `--dry-run`. If there is a conflict, report its exact paths and preserve local changes. Apply a clean plan and run `validate`. Follow `$ph-git-workflow` for a scoped local commit when authorized. Report the prior and new version, source commit, checks, local commit or blocker, and any session refresh needed. Leave external actions for separate authorization.

Preserve project-owned review configuration, collectors, and review state. For review tooling added by the release, consult the updated product review reference and keep existing collectors as project adapters.
