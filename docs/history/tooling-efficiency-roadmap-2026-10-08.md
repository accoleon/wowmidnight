# Tooling efficiency: ranked follow-up to the pi/omp source review

## User request (verbatim)

> Mint your suggestions in the roadmap and rank them in your sugest delivery order. Do you suggest implementing them yourself, or perhaps spawn a task (using a different/cheaper/faster model such as deepseek-flash low, or a cheaper gpt model for implementing them? It's not for concurrency, it's really for reducing cost.

## Recorded scope

Nine new open items (379–387) were minted through tools/roadmap/roadmap; existing item 378 was reused for harness parity, not duplicated. Other existing items keep their ranks. This batch follows existing unrelated work; its relative delivery order is 379, 380, 381, 382, 383, 378, 384, 385, 386, 387 (ranks 150–240). Acceptance criteria and dependencies live in the roadmap master, not a second checklist here. Findings are source-review findings, not measured savings or completed implementations. Item 387 should collect baseline data before implementation where feasible, even though final comparative evaluation is last.

## Implementation recommendation (not an authorized dispatch)

Use a sequential low-cost implementer for narrowly specified root-tooling changes, with bounded stronger-model review for process termination, branch preservation, PTY/console behavior, guards and log error semantics. DeepSeek Flash low is a candidate, not a confirmed winning price/performance result; an available lower-cost GPT model is another candidate to evaluate using actual configured rates and successful-delivery cost. Do not inherit the expensive parent model accidentally. The current pi task surface has no per-call model override; its agent configuration selects a model, otherwise it inherits the parent. A source-only tooling agent must be isolated in a root-tooling worktree, not wow_slice, and must not touch live. Root/shared integration and review remain the main session's. Real-server acceptance, if needed, is separately scoped to the owning wow_slice agent. No worker was spawned and no model-routing or tool policy was changed by this request.
