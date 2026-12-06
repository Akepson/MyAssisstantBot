# Delivery plan — MyAssisstantBot

This plan is designed around a sustainable contribution of **10–15 hours per week**, using **12 hours per week** as the planning baseline. The priority is a dependable product, not the earliest possible release date.

The estimates are planning ranges, not promises. They assume regular access to a development machine, timely feedback on product decisions, and time for hands-on testing. Desktop packaging, hardware compatibility, and model performance can change the schedule.

## 1. What "finished" means

We will plan two release targets rather than treating every possible feature as a requirement for the first release.

### V1 — A dependable local-first product

V1 should let a user:

- run the assistant locally with Ollama;
- use the same assistant from the desktop app, web interface, and CLI;
- stream responses and recover gracefully from failures or cancellation;
- select an installed model and configure basic behavior;
- use ephemeral conversations by default;
- explicitly enable local history and manage or delete stored data;
- install and update a documented desktop build for the first supported operating system;
- run the documented test and diagnostic commands.

V1 does **not** require voice, autonomous workflows, unrestricted tool execution, a hosted service, or remote access from outside the user's local machine.

### V2 — An advanced personal assistant

V2 can add permissioned tools, local document retrieval, long-term memory, voice, carefully scoped automations, additional model providers, and a secure remote-access mode. Each capability must have its own threat review, tests, and user-facing controls.

## 2. Weekly working rhythm

Use 12 hours as the normal week:

| Activity | Weekly time | What it is for |
|---|---:|---|
| Plan and review | 1 hour | Choose one small outcome and review open decisions |
| Focused implementation | 6 hours | Build the smallest coherent part of that outcome |
| Tests and manual checks | 2 hours | Cover behavior, edge cases, and local machine differences |
| Documentation and code review | 2 hours | Update guides, review the diff, and clean up |
| Buffer | 1 hour | Handle setup friction or unexpected problems |

At 10 hours, reduce the implementation scope rather than dropping tests or documentation. At 15 hours, use the additional time for test depth, review, and small follow-ups—not for adding several unrelated features at once.

Work in **two-week delivery cycles**. Each cycle should finish with something demonstrable, a green CI run, and documentation that matches the current behavior. A cycle can be extended when the acceptance criteria are not met; the calendar must never override the quality gate.

## 3. Estimated delivery timeline

The foundation already exists in an initial form. The remaining foundation close-out is deliberately included so that we do not build on an environment that only works in CI.

| Stage | Estimated duration | Approx. effort | Main outcome |
|---|---:|---:|---|
| Phase 0 — Foundation close-out | 1–2 weeks | 12–24 hours | Lockfile, local setup verification, stable developer workflow |
| Phase 1 — Assistant engine and Ollama adapter | 3–4 weeks | 36–48 hours | Testable engine with a replaceable model-provider boundary |
| Phase 2 — Conversation lifecycle | 3–4 weeks | 36–48 hours | Context management, streaming, cancellation, and reliable errors |
| Phase 3 — Local API | 3–4 weeks | 36–48 hours | Versioned API, SSE, local authentication, and contract tests |
| Phase 4 — Privacy and storage | 3–4 weeks | 36–48 hours | Ephemeral default, opt-in history, migrations, export, and deletion |
| Phase 5 — Desktop application | 4–6 weeks | 48–72 hours | Installable desktop client connected to the local engine |
| Phase 6 — Web application | 3–5 weeks | 36–60 hours | Responsive browser client using the same API |
| Phase 7 — V1 integration and release checks | 3–4 weeks | 36–48 hours | Cross-client verification, security review, packaging, and user guides |

**Planning range for V1: about 23–33 weeks, or roughly 5–8 months at 10–15 hours per week.** This includes testing and integration time. It is intentionally more conservative than a full-time estimate.

## 4. V2 planning range

After V1, plan additional focused cycles rather than squeezing advanced features into the first release:

| Capability | Estimated duration | Key quality requirement |
|---|---:|---|
| Permissioned tools and file access | 4–6 weeks | Deny-by-default permissions, scoped access, confirmations, audit events |
| Long-term memory and local retrieval | 3–5 weeks | Explicit consent, provenance, inspectability, deletion, and retrieval tests |
| Voice input and output | 3–5 weeks | Replaceable speech adapters, clear recording controls, local processing where practical |
| Secure remote access | 4–6 weeks | Threat model, TLS, strong authentication, pairing, revocation, and abuse limits |
| Distribution and update improvements | 2–4 weeks | Reproducible builds, signed updates, backup/restore, and rollback guidance |

**V2 may add another 4–6 months**, depending on how much of the advanced scope is needed. A realistic overall horizon for a mature, ambitious product is therefore around **9–14 months**, not a fixed deadline.

## 5. Quality gates

A phase is complete only when the relevant checks pass:

1. **Behavior:** acceptance criteria describe what a user can actually do.
2. **Tests:** unit tests cover rules; integration tests cover adapters; end-to-end checks cover real user workflows.
3. **Privacy:** data collection, persistence, logging, and deletion behavior are explicit and tested.
4. **Security:** permissions are narrow, defaults are safe, and sensitive actions have the right confirmation boundary.
5. **Documentation:** README and relevant guides explain how the current version works, including known limitations.
6. **CI:** formatting, lint, type checks, and automated tests pass on the supported Python versions.
7. **Review:** changes are small enough to understand and have a clear rollback path.

A green CI run is necessary, but it does not replace a manual check on the primary development machine.

## 6. How we will work together

For each delivery cycle:

1. Agree on one outcome and its acceptance criteria.
2. Inspect the current code and identify the smallest safe change.
3. Implement on a feature branch, keeping `main` untouched.
4. Add tests and update English-language documentation in the same change.
5. Run CI and inspect failures rather than hiding or skipping them.
6. Review the diff and demonstrate the change locally.
7. Merge only when the work is understood and the quality gates are satisfied.

The project language is English. Our planning conversations can remain in French, but repository code, comments, commit messages, user-facing text, issues, pull requests, and documentation stay in clear, natural English.

## 7. What can move the schedule

The largest unknowns are the first target operating system, desktop packaging and Python sidecar lifecycle, the available local model hardware, and how much UI polish is expected for V1. We will reduce these unknowns early with small technical spikes, then revise the estimate from actual delivery cycles.

The rule is simple: **we can change the plan when evidence changes, but we do not lower the quality bar to preserve a date.**
