# Twiggy Genie — Module Planning Index

Detailed per-module implementation plans under `docs/plans/`, derived from [MASTER_PLAN.md](file:///d:/twiggie_ginie/MASTER_PLAN.md), [DECISIONS.md](file:///d:/twiggie_ginie/DECISIONS.md), and [TASK_BREAKDOWN.md](file:///d:/twiggie_ginie/TASK_BREAKDOWN.md).

> **Note:** These files are **planning specifications only**. No source code has been written.

## Module Plan Directory

| Module | Plan File | Wave | Phase | Upstream Deps | Mode | Requirements Covered |
|---|---|---:|---|---|---|---|
| **MOD-00** | [MOD-00-foundation-and-dataset.md](file:///d:/twiggie_ginie/docs/plans/MOD-00-foundation-and-dataset.md) | 1 | Phase 0 | — | Sequential | Public Repo Contract, Dataset Setup |
| **MOD-01** | [MOD-01-database-schema-and-seeding.md](file:///d:/twiggie_ginie/docs/plans/MOD-01-database-schema-and-seeding.md) | 2 | Phase 1 | `MOD-00` | Sequential | M1–M5 & G2 Data Foundation |
| **MOD-02** | [MOD-02-guardrails-and-geo.md](file:///d:/twiggie_ginie/docs/plans/MOD-02-guardrails-and-geo.md) | 2 | Phase 1 / M5 Core | `MOD-01` | Sequential | M2 (ETA), M5 (Guardrails, Sanitizer) |
| **MOD-03** | [MOD-03-auth-profile-and-eval-token.md](file:///d:/twiggie_ginie/docs/plans/MOD-03-auth-profile-and-eval-token.md) | 3 | Phase 2 | `MOD-02` | Sequential | M1, Eval Token Contract |
| **MOD-04** | [MOD-04-catalog-and-search-api.md](file:///d:/twiggie_ginie/docs/plans/MOD-04-catalog-and-search-api.md) | 3 | Phase 2 | `MOD-03` | Sequential | M2 (Search, Menus, ETA) |
| **MOD-05** | [MOD-05-cart-orders-and-preferences.md](file:///d:/twiggie_ginie/docs/plans/MOD-05-cart-orders-and-preferences.md) | 3 | Phase 2 | `MOD-04` | Sequential | M2, M5 (Turn/₹2k Gates), G2 |
| **MOD-06** | [MOD-06-simulator-and-sse.md](file:///d:/twiggie_ginie/docs/plans/MOD-06-simulator-and-sse.md) | 3 | Phase 2 | `MOD-05` | Sequential | M2 (Simulator), G3 (SSE) |
| **MOD-07** | [MOD-07-mcp-server.md](file:///d:/twiggie_ginie/docs/plans/MOD-07-mcp-server.md) | 4 | Phase 3 | `MOD-06` | **Parallel w/ MOD-08** | M3, MCP Contract (8 + 2 Tools) |
| **MOD-08** | [MOD-08-frontend-bff-and-core-pages.md](file:///d:/twiggie_ginie/docs/plans/MOD-08-frontend-bff-and-core-pages.md) | 4 | Phase 4a | `MOD-03`–`MOD-06` | **Parallel w/ MOD-07** | M1, M2, G3 BFF Plumbing |
| **MOD-09** | [MOD-09-genie-agent-and-guards.md](file:///d:/twiggie_ginie/docs/plans/MOD-09-genie-agent-and-guards.md) | 5 | Phase 4b | `MOD-07`, `MOD-08` | Sequential | M4, M5 (Turn Guards), G1, G2 |
| **MOD-10** | [MOD-10-genie-workspace-ui.md](file:///d:/twiggie_ginie/docs/plans/MOD-10-genie-workspace-ui.md) | 6 | Phase 4c | `MOD-09` | **Parallel w/ MOD-11** | M4, G1, G2, G3 UI |
| **MOD-11** | [MOD-11-eval-harness-and-adversarial.md](file:///d:/twiggie_ginie/docs/plans/MOD-11-eval-harness-and-adversarial.md) | 6 | Phase 5 | `MOD-09` | **Parallel w/ MOD-10** | M6 (40 Intents + 6 Adversarial) |
| **MOD-12** | [MOD-12-deployment-and-submission.md](file:///d:/twiggie_ginie/docs/plans/MOD-12-deployment-and-submission.md) | 7 | Phase 6 | `MOD-10`, `MOD-11` | Sequential | Deployment, Public Repo, README |

## Uniform Structure of Each Plan
Every module plan contains:
1. **Responsibilities & Boundaries** (in-scope vs. out-of-scope)
2. **Dependencies & Contracts** (upstream consumed vs. downstream exposed)
3. **Detailed Task Plan** (`T-XX.1`…`T-XX.N`)
4. **Deliverables** (exact file paths and responsibilities)
5. **Testing & Acceptance Criteria** (unit, integration, concurrency/security, manual/external)
6. **Module Risks & Mitigations**
