# ProductHarness

ProductHarness adds product discovery, outcome-based delivery, evidence-based acceptance, and resumable project records to Codex repositories. Version **0.1.0** ships a Python installer, 11 Codex skills, five custom agents, five optional product profiles, and project templates. Consumers receive independent local copies.

## Install with Codex

Open the consumer repository in Codex. Replace `<owner>` with the GitHub owner of a published ProductHarness release or provide the path to a reviewed local upstream checkout.

```text
Install ProductHarness v0.1.0 from https://github.com/<owner>/ProductHarness into this repository using prompts/INIT.md. I authorize ordinary task-scoped local commits for verified work.
```

The full [installation prompt](prompts/INIT.md) covers source review, preview, installation, and validation. Open a new Codex session from the consumer root after installation or update to ensure it picks up changed repository instructions, skills, and agents. A client with skill reload may pick up changes sooner. Use a trusted project according to your client settings.

### Install from a reviewed local checkout

Requires Git and Python 3.11+. Use `python3` on systems where that is the executable name or `py -3` on Windows if appropriate. The consumer can be an empty Git repo. Run these commands from the reviewed ProductHarness checkout. Resolve `v0.1.0` to the full commit and use that hash in place of `<release-commit>`. Before running any upstream Python, inspect the checkout at that commit, including the installer and payload.

```sh
git rev-parse --verify 'refs/tags/v0.1.0^{commit}'
python tools/productharness.py check-release --ref <release-commit> --version 0.1.0
python tools/productharness.py install --target <consumer-root> --upstream https://github.com/<owner>/ProductHarness --ref <release-commit> --version 0.1.0 --dry-run
python tools/productharness.py install --target <consumer-root> --upstream https://github.com/<owner>/ProductHarness --ref <release-commit> --version 0.1.0
python tools/productharness.py validate --target <consumer-root>
```

General software is the default profile. Repeat `--profile` to select a combination from `general`, `games`, `web`, `mobile`, and `developer-tools`. Use `--allow-local-commits` only when the user expressly grants permission. The installer writes files and the manifest. Staging and commits are separate actions governed by that permission and the project Git guide.

## Use natural language

- “I'd like an offline reading tracker for personal use. Ask me one question at a time, then build a usable first version.”
- “Use your recommendations for ordinary decisions. Verify the first-run, data persistence, and recovery journeys.”
- “Discuss options for syncing across devices. Keep this exploratory.”
- “Write a specification for sharing a list with one other reader.”
- “Resume the last authorized milestone and check the saved acceptance criteria.”
- “Analyze why verification missed the import failure and prepare a sanitized regression proposal.”

[Start product work](prompts/START_PRODUCT.md) · [Resume](prompts/RESUME.md) · [Learn from a workflow miss](prompts/LEARN.md)

For substantial delivery use **GPT-6.2 Sol**, **High** reasoning, and **Standard** speed where available. The routing guide maps roles to Sol, Luna, and Astra and describes fallbacks for unavailable models, agent tools, or Goals. ProductHarness uses Codex's native capabilities and requires no separate API key or orchestration service. Instructions guide model behavior, and quality still depends on runtime evidence, available tools, and review. [Codex models](https://learn.chatgpt.com/docs/models) · [Routing and runtime guide](payload/.productharness/references/routing.md)

## Update

```text
Update ProductHarness from the upstream URL recorded in .productharness/manifest.json using prompts/UPDATE.md. Preview the update, preserve local changes, and apply it only if conflict-free.
```

The full [update prompt](prompts/UPDATE.md) covers verification and Git. For manual updates, use the reviewed installer from the desired source checkout. Run `update --target <consumer-root> --ref <release-commit> --version <release-version> --dry-run`, inspect the plan, and rerun it without `--dry-run`. Then run `validate --target <consumer-root>`. Use `--no-allow-local-commits` on an update to revoke stored permission. Run an update only when desired. [Ownership, conflicts, and rollback](docs/distribution.md)

## Develop and evaluate

```sh
python -m unittest discover -s tests -v
python evals/suite.py list
```

Deterministic tests cover release and manifest structure, safe installation and update, and scoped Git staging. The behavior suite defines 14 scenarios with synthetic fixtures and a paired baseline protocol. It records model evidence separately. [Behavior evaluation guide](evals/README.md) · [Bootstrap evidence](evals/RESULTS.md) · [Contribution and release process](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

ProductHarness is available under the [MIT License](LICENSE). The installer keeps a copy in `.productharness/LICENSE`.
