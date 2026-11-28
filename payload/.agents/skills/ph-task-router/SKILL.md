---
name: ph-task-router
description: Select ProductHarness mode and task tier for new product work, scoped changes, and resumption.
---

# Task Router

1. Read the user request and only relevant project context. Honor explicit mode and scope.
2. Choose **Discuss** for exploration or advice, without code changes. Choose **Discover** for a specification, with implementation awaiting authorization. Choose **Deliver** for an authorized outcome. Choose **Resume** for an existing objective and recover its last authorized mode using `$ph-project-resume`.
3. Assign a tier. T0 is a direct edit and focused check. T1 is a standard change with a short plan and targeted validation. T2 involves multiple systems or uncertain integration, so use a structured plan and fresh review. T3 sets product direction or affects consequential user journeys, so use adaptive discovery, architecture review where risk warrants it, and product acceptance.
4. Use `$ph-product-discovery` for Discover. For T2–T3 Deliver use `$ph-autonomous-delivery`, opening discovery for unresolved product choices and architecture for consequential design risk. Resume through the recovery step above before routing what remains.
5. For T0–T1, work directly by default. For T2–T3, open `.productharness/references/routing.md` only if delegation, model selection, or Goals needs a decision. For domain questions load only applicable installed profiles from the manifest. Reassess tier when evidence changes scope.
6. In Deliver mode classify the milestone for product review from its actual change scope, including focused user-facing changes. Use `.productharness/references/product-review.md` to plan evidence and produce the applicable export after implementing and verifying the milestone.

Output the selected workflow through the next useful action. State the mode or tier to the user only when it clarifies work or boundaries. Routing is complete when the next action matches intent, authorization, and risk.
