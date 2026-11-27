---
name: ph-git-workflow
description: Protect user work and make scoped local commits when explicitly authorized for a verified milestone.
---

# Git Workflow

1. Check Git root, branch, status, staged diff, unstaged diff, and relevant untracked paths before editing. Remember preexisting work and keep it outside your changes.
2. Use project-appropriate ignore rules for credentials, caches, logs, and outputs. Inspect untracked files before staging. Stage only known task paths. Review the exact staged diff for secrets, generated material, and unrelated hunks.
3. Confirm local commit authorization from the user or the manifest setting derived from explicit user consent. Respect revocation. Use an English Conventional Commit for the verified slice, including its project state updates when applicable. If unrelated paths are staged, use the disjoint-path workflow in `.productharness/references/git.md`. If paths overlap and ownership cannot be isolated, leave the index intact and report the conflict.
4. Keep hooks enabled. Verify the commit hash and actual committed paths, then recheck status and existing staged work. Report failures, including permissions or hooks. Require separate authorization for destructive Git work, remote pushes, and publication.

Output the verified commit ID and remaining working-tree state, or the exact reason a commit could not be safely made.
