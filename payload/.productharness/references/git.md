# Scoped local Git commits

1. From the real repository root, inspect `git status --short --branch`, `git diff`, and `git diff --cached`. Record existing staged paths and preexisting changes on task paths.
2. Use repository conventions and `git check-ignore -- <path>` as appropriate. Inspect explicit paths and stage only approved changes with `git add -- <exact-paths>`. A path already containing mixed work needs verified hunk isolation. If ownership is ambiguous, leave it untouched and report the issue.
3. Inspect `git diff --cached --name-status`, `git diff --cached --check -- <exact-paths>`, and `git diff --cached -- <exact-paths>`. If earlier user-staged paths are disjoint, verify the task paths have no unstaged changes with `git diff --exit-code -- <exact-paths>` and use `git commit --only -m "type(scope): summary" -- <exact-paths>`. The path-limited commit uses working-tree content for those paths. When task-owned hunks are only partially staged, use ordinary `git commit` only if the entire staged set belongs to the task and has been inspected. If neither condition holds, preserve index state and report the reason.
4. Keep hooks active and inspect `git log -1 --format=%H`, `git show --format= --name-status HEAD`, and final staged diff and status. Verify that earlier user staging still matches its initial state. Report any failed command or unexpected change. Leave remote actions to separate authorization.

The installer prints exact managed paths and never stages files. Apply these steps when an installation prompt separately authorizes an installation commit.
