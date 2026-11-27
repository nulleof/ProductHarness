# Install ProductHarness

For a personal user-level installation, use the canonical checkout's [shared setup and migration guide](../docs/shared.md). The following prompt installs a standalone copy.

Install ProductHarness into the current Git repository from the GitHub URL I provided. Use the specified version or the latest stable version tag I have access to and report its full commit. If the directory is empty and lacks Git, initialize it before installation. Preserve the repository's existing instructions, documentation, staged changes, and working files.

Use a separate temporary checkout. Resolve the version tag to a commit, inspect the installer, release metadata, and payload at that commit, and run only the reviewed installer. Use Python 3.11 or later and Git. Run `tools/productharness.py install` with `--target`, `--upstream`, `--ref` set to the full commit, `--version`, and `--dry-run` first. Choose the applicable profile or use general. Explain consequential choices only when they require my decision.

I authorize ordinary local commits for verified ProductHarness work in this repository within tasks I authorize. Record this via `--allow-local-commits`. Apply the reviewed installation if conflict-free, run `validate`, and commit the installation when its changes can be isolated. Inspect staged changes and use the installed Git guide. Report the manifest version and commit, the installation commit or blocker, and when to open a new Codex session. Leave publication, pushes, deployments, spending, and destructive Git work for separate authorization.
