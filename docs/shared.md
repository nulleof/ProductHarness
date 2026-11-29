# Shared installation

Use one trusted local checkout of [ProductHarness](https://github.com/nulleof/ProductHarness). Review the installer and payload at the intended source revision before executing Python. Windows, macOS, and Linux use the same Python 3.11+ and Git commands. Where needed, use `py -3` or `python3` in place of `python`. The installer uses the existing Codex account and Git credentials.

```sh
python tools/productharness.py check-release --ref <reviewed-commit>
python tools/productharness.py shared setup --ref <reviewed-commit> --target "<project-a>" --target "<project-b>" --dry-run
python tools/productharness.py shared setup --ref <reviewed-commit> --target "<project-a>" --target "<project-b>"
python tools/productharness.py shared doctor --target "<project-a>" --client
```

Setup with no targets installs the user's shared release. Repeat `--target` for each explicitly approved existing Git root. Use `shared connect --target "<project>"` for later registration. `--profile` selects applicable profiles and can be repeated. `--commit` authorizes a migration commit for this invocation. `--allow-local-commits` separately grants ordinary task commit permission and `--no-allow-local-commits` revokes it. Each target uses its existing Git configuration and hooks.

## Native discovery and versioning

- Codex reads user skills under `~/.agents/skills`, user instructions under `CODEX_HOME` or `~/.codex`, and personal agent TOMLs under the Codex home `agents/` directory. Windows and isolated homes use Codex's native compatibility root `CODEX_HOME/skills`. Setup uses one skill root, adds a marked opt-in section to the effective global instructions, and installs nine native entry skills plus `ph-shared-*` agent adapters. The existing standalone workflow skill names stay in their own mode. [Skills](https://learn.chatgpt.com/docs/build-skills) · [Native skill roots](https://github.com/openai/codex/blob/main/codex-rs/ext/skills/src/host_roots.rs) · [Instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents)
- `CODEX_HOME/productharness/` stores the checkout location, Python executable, and credential-free upstream URL in `config.json`, the explicit consumer registry in `consumers.json`, and content-validated releases in `releases/<version>/`. `active.json` records active and previous versions. `proposals/` contains sanitized local Markdown. `completed/` records verified commits for publication retries. Keep this state out of consumer Git. A shared manifest identifies the installation, selected profiles, and local commit policy.
- Each new task resolves the active snapshot. An ongoing implementation uses its recorded pin through learning, synchronization, and rollback. Start a new Codex chat for new guidance after setup or when ready to switch, and restart the client if the native skill selector is stale. Use `$ph-status` to verify the selected version and `doctor --client` to check the installed executable's skill and instruction discovery. The custom agent capability also depends on the model and client policy in the fresh chat.

## Commands

Version 0.4.0 supports the manual Review Package and approved Implementation Package loop. Refresh the active release with `shared sync --ref <reviewed-full-commit>` and start a new conversation to select it. Use the review script from the selected snapshot and pass the consumer's Git root. Existing connected projects retain their review configuration and state. [Product review workflow](../payload/.productharness/references/product-review.md)

| Scope | Skill | Example in English | Example in Russian |
| --- | --- | --- | --- |
| Consumer | `$ph-init` | Connect this repository to shared ProductHarness. | Подключи этот репозиторий к общему ProductHarness. |
| Consumer | `$ph-start` | Start product work on this idea. | Начни работу над продуктом по этой идее. |
| Consumer | `$ph-feature` | Plan and deliver a waitlist feature. | Спланируй и реализуй лист ожидания. |
| Consumer | `$ph-resume` | Resume the last authorized milestone. | Продолжи согласованный этап. |
| Consumer or shared | `$ph-learn` | Learn from this failure and apply it globally. Keep it local. | Разбери эту ошибку и примени общий урок локально. |
| Shared | `$ph-apply <ID>` | Apply this saved ProductHarness proposal. | Примени сохранённое предложение ProductHarness. |
| Shared | `$ph-sync` | Activate this reviewed local release. | Активируй эту проверенную локальную версию. |
| Shared | `$ph-status` | Show the active and selected versions. | Покажи активную и выбранную версии. |
| Shared | `$ph-rollback` | Restore the previous shared release. | Восстанови предыдущую общую версию. |

`$ph-learn --global` explicitly requests a reusable change and verified local release from the same conversation. If the issue belongs to the project, apply the authorized correction there. `$ph-learn --global --publish` also authorizes publication. To retry a failed push, invoke `$ph-apply <ID> --publish-only` or `shared publish --proposal <ID>`. Direct release authorship, tags, and general upstream maintenance follow the upstream contribution process.

The shared publishing helper verifies the effective fetch and push URLs for `origin`, the configured HTTPS destination, the canonical branch and commit scope, and the remote branch's exact expected base. It sends the recorded commit to that branch without forcing or sending tags. If another unpublished commit also needs to go out, publish it separately through its own reviewed process. Report branch protection or authentication failures and retain the validated local release. `doctor --remote` checks the remote and available GitHub CLI authentication status. `doctor --publish-check <ID>` attempts an explicitly authorized dry run. GitHub can apply additional checks on the real push.

## Migrate and recover

1. Run the setup or connect preview from the current reviewed checkout and inspect the changes. Migration verifies the legacy manifest against its pinned Git release and compares the exact installed file hashes. Keep the previous release commit available locally. Only explicitly named repositories are inspected.
2. Resolve overlapping customizations before applying. Compare each conflict with the committed baseline. Move the local guidance to a project-owned record, an override, or a differently named project skill, and restore the original managed bytes after review. Keep user text around the managed `AGENTS.md` section and preserve any existing `AGENTS.override.md`. Project profiles may extend the selected shared profiles through project-owned instructions. A duplicate skill reports a conflict and can be renamed with the owner's approval.
3. Apply the reviewed plan. The manifest is written as part of the migration, and registration completes the opt-in. An interrupted migration can be diagnosed with the preview. Reconcile affected paths with the previous Git state or a verified backup before retrying. Avoid editing baseline hashes to clear conflicts.

If a candidate fails validation, keep the current release active and fix the isolated worktree. Retry with the same proposal ID and lease. If stopping before a verified commit, preserve any in-progress work and run `shared cancel --proposal <ID> --lease <lease>` once the candidate is clean. If the commit was verified but activation was interrupted, rerun `shared finish` with the same ID and lease. To recover a lost lease, confirm that the original agent has stopped editing, then inspect the local `learning.json`. A stale lock contains the last process ID. Verify that no ProductHarness command is still running and inspect pending state before removing only that stale lock. A completed receipt and unchanged snapshot allow publication retries even after rollback.

## Permissions

Run setup from a trusted local environment that can write only the selected targets, the native user entries, and the shared store. In a consumer chat, global learning needs access to the canonical checkout and its Git metadata, plus the shared store for the worktree, proposal, and release. When supported, add those exact directories to the session (for example with CLI `--add-dir`) or use the client's normal approval flow for the specific tool action. Request network access only for a relevant research check or authorized publication. If a permission is unavailable, report the affected path and operation and keep the previous release active. [Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox)
