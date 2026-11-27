# Routing and runtime capabilities

Use the native agent picker and project custom agents where available. Select **GPT-6.2 Sol**, **High** reasoning, and **Standard** speed for the parent on substantial delivery. Choose a lighter setting for simple work when appropriate. ProductHarness leaves the parent model, speed, trust settings, permissions, and concurrency settings to the client and project owner.

| Role | Preferred model | Effort | When to use |
| --- | --- | --- | --- |
| Parent | `gpt-6.2-sol` | high | Coordinates delivery and performs ordinary work |
| `ph-implementation` | `gpt-6.2-sol` | high | A separately verifiable increment has a distinct owner |
| `ph-review` | `gpt-6.2-sol` | medium | A fresh correctness and integration pass is worthwhile |
| `ph-exploration` | `gpt-6-luna` | high | A bounded repository question needs targeted evidence |
| `ph-architecture` | `gpt-6.2-astra` | high | A consequential design decision needs another perspective |
| `ph-acceptance` | `gpt-6.2-astra` | high | A consequential outcome needs independent evidence-based review |

Delegate only if authorized by the runtime and likely to change the result. Default to one helper at a time. Use at most two concurrent helpers for independent work with clear boundaries. Keep delegation flat. Send the task, acceptance criterion, relevant paths or artifact links, commands, scope limits, and expected output. Prefer small context packets and avoid sharing secrets. Track actual tokens, duration, or credits when exposed. A roughly 5–10% Astra token share is a soft objective across suitable work. Evaluate usage per accepted outcome.

If a role or preferred model is unavailable, do the work in the parent with the appropriate skill or use a verified equivalent within the same or lower usage class. Disclose substitutions. Use explicit user authorization before a more expensive substitution. For a fresh acceptance pass without a helper, start from the original contract and runtime evidence and report that it was self-reviewed. If skill auto-discovery is unavailable, read the relevant installed `SKILL.md` directly. If structured questions are unavailable, use the conversational format.

## Native Goals

Use Goals for bounded work with a clear finish line that may need multiple turns. The required authorization and actual capability depend on the surface. If this session exposes a native creation tool and policy allows activation for the user request, use it. Otherwise give a single copyable command when the client supports the slash command:

```text
/goal Deliver <bounded outcome> verified by <observable checks> while preserving <scope and constraints>. If blocked, record the evidence and the exact input needed.
```

Fill all placeholders with this project's details. A client with neither capability can still use ordinary delivery and resume from the repository record. Save the outcome, checks, next action, and limits independently of any Goal. Respect budget, interruption, and pause. Mark complete only when the checks support it.

References verified 2026-11-27. [Codex models and availability](https://learn.chatgpt.com/docs/models) · [Native subagents and project configuration](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Using Goals in Codex](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex) · [Codex skills](https://learn.chatgpt.com/docs/build-skills)
