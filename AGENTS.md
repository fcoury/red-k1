# Working on Red K1

Apply these conventions to new code, fixes and patches from other worktrees.
Start with the [port plan](docs/port-plan.md) and [source map](docs/architecture.md#source-map).

## Keep the editor in K1

- Match the pinned Rust Red and Revide behavior by default. Keep K1 extensions opt-in. Follow the current [parity scope](docs/port-plan.md#milestone-2--full-parity-with-rust-red) and preserve the safeguards against data loss.
- Find the code that owns the decision. The editor loop applies actions. The terminal, desktop and session clients share it. Rendering reads the resulting state. Pass the resolved action to consumers instead of interpreting the same keys again.
- Keep the document module independent. Route edits through document transactions, including completion and plugin edits. Distinguish byte offsets, graphemes, display cells, Unicode scalar positions and UTF-16 units.
- Keep platform adapters small. Prefer direct K1 bindings for simple native calls. Keep editor policy in K1.

## Group data by lifetime

- Follow the [ownership map](docs/architecture.md#memory-ownership) and [K1 author's arena guidance](https://gist.github.com/kolemannix/f398c73b6f2cf91ed4e46da74bf130ec/147936fc5e0df3be5338e302799d38bf12b51fed).
- Use scratch for one event or frame. Copy retained data, including nested strings, into its owner's arena. Pass the destination allocator explicitly. Bound growth during repeated replacement and release each group together.
- Retain stable IDs across callbacks. Reacquire elements after growth. Check the document, revision and relevant input state before applying a reply. Test cancellation and out-of-order replies.
- Release native resources explicitly. Explain independent heap allocations at their owner.

## Review a batch

- Follow the [pinned K1 style guide](https://github.com/kolemannix/k1/blob/v2026.12.02/docs/ai_docs/k1.md#style) and the [milestone review](docs/port-plan.md#k1-review-at-each-milestone). Use idiomatic K1 names and receiver shorthand, preserve wire spellings and comment on non-obvious behavior or lifetimes.
- Reproduce the difference in both editors with isolated data. Add a regression test, then replay the same inputs on the integrated change. Check file bytes, undo, styled cells, cursor or protocol events where relevant.
- Review the diff. Run `git diff --check`, `make check` and focused tests. At milestones run `make verify` and `make sanitize`. Measure memory and latency with `make bench` for changes to interactive paths.
- Keep [parity evidence](tests/parity/README.md) tied to tested revisions and platforms. Record results and remaining differences in the [port log](docs/port-log.md). Reserve the [field log](meta/k1_fieldlog) for K1 language and compiler observations and measurements.
