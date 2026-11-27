---
name: ph-product-architecture
description: Choose an architecture for consequential integration, data, scale, compatibility, or product constraints.
---

# Product Architecture

Trace user journeys through the current system and identify ownership, contracts, dependencies, state transitions, and failure paths. Compare feasible options only where the choice has meaningful cost. Include reuse, operating burden, migration or compatibility, performance, data integrity, privacy, and reversibility when applicable. Prefer the smallest design that satisfies the completion contract. Document why it fits and what evidence would overturn it.

For a consequential decision use the routing guide to decide whether to request an architecture consultation. Give the reviewer the constraints, alternatives, specific question, and relevant source pointers. Preserve the parent's responsibility for the decision.

Output a decision record and a design with boundaries, invariants, failure and recovery behavior, migration where applicable, and a verification approach. Finish when each risky contract has an owner and check, or when a genuine decision blocker is recorded.
