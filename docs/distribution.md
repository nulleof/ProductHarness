# Ownership, updates, and recovery

This page describes standalone copies. For a user-level release and verified migration of an existing copy, see [Shared installation](shared.md).

## Distribution model

The upstream Git commit contains `release.json`, `LICENSE`, and the versioned `payload/`. The installer reads these from the pinned commit using a Git archive and checks payload paths and structure. It never downloads code. Run the installer itself from a reviewed checkout. Verify a release tag against a trusted commit or signature when the upstream provides one. Use full hashes for repeatable installations. A later ref with the same version and a different commit conflicts with the recorded version.

| Ownership | Policy |
| --- | --- |
| Upstream-managed | Namespaced `.agents/skills/ph-*` and `.codex/agents/ph-*` files, managed references, templates, selected profiles, review tools and prompts, and the license copied to `.productharness/LICENSE`. The manifest records the exact inventory and SHA-256 baselines. |
| Shared | `AGENTS.md` contains a single ProductHarness section framed by exact marker lines. Updates replace just that section and preserve existing bytes around it. Installation adds a line break before the section if existing text lacks a final newline. |
| Project-owned | Other instructions, project configuration including `.codex/config.toml`, copied templates, Git ignore rules, and every project artifact outside the manifest. Put local requirements in these files or outside the managed section of `AGENTS.md`. |

The manifest stores schema, upstream URL, release version, full commit, components, installed profiles, per-file baselines, and optional local commit authorization. Baselines normalize CRLF to LF. The shared section hash ignores its final line ending. Validate also checks the syntax of installed skills, custom agents, and review tools. The manifest is an ownership and audit record that should be reviewed with the installation diff.

Version 0.3.0 adds the review tool through the ordinary update procedure. The new files are namespaced and are subject to the existing destination-conflict checks. Project review configuration, review state, artifact ignore rules, and existing collectors are project-owned. [Product review adoption](../payload/.productharness/references/product-review.md)

Use a distinct consumer Git repository root. The installer rejects symlinks, Windows reparse points, case collisions, and nested repositories on managed paths. Keep the target quiet during application. The installer serializes its own writes and checks files for changes as it applies the plan. These safeguards assume another process is not actively replacing ancestor paths during an update.

An existing root `AGENTS.override.md` can take precedence over `AGENTS.md` in Codex. The installer reports it and preserves it. Invoke `$ph-task-router` explicitly or add a project-owned reference to the active instructions. If a long instruction file uses all of Codex's instruction budget, keep the project guidance within that budget and verify startup. The shared instructions must use UTF-8. [Codex instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md)

## Resolve conflicts

An install or update with any modified or missing managed item fails before payload writes. A new file cannot take over an unmanaged destination. The preview lists the exact conflict paths. To preserve a local edit, compare the file or shared section with the previous source commit, move the local guidance to a project-owned location, and restore the old managed content with the user's approval before retrying. Keep existing instructions outside the shared markers. Avoid editing the manifest to bypass a content conflict.

## Roll back or recover

- Before updating, keep a scoped installation commit or a backup of task-owned managed files and the manifest. Save any project-owned work separately.
- For a clean installation, preview `update --allow-downgrade --ref <previous-commit> --version <previous-version> --dry-run` with the reviewed source. Add previous `--profile` flags and the desired authorization setting if they changed. Apply the reviewed rollback and run `validate`.
- To undo a dedicated update commit, inspect it first. A separately authorized `git revert <update-commit>` preserves history. Verify manifest contents, shared file context, and project changes afterward.
- On ordinary write errors, the installer attempts to restore bytes already changed. An interruption can leave partial files or a stale `.productharness-install.lock`. Wait for any live installer, compare managed files and the manifest to the last verified state, restore only affected task-owned content, and remove the stale lock only after confirming no installer is running. Use a fresh preview after recovery. Empty directories from a partial write can be removed if unused.
- Validate after rollback. Start a new Codex session to pick up the resulting configuration.
