# Contributing

The most useful things to send, in this order:

1. **A wrong verdict.** AYZO said an attack worked and it did not, or the other way round. Use the *Wrong verdict* form and take out anything private first.
2. **An attack that AYZO misses**, with the kind of app it works on.
3. **A place where you got stuck** installing or running it.

## Setting up

You need [uv](https://docs.astral.sh/uv/), Node 22+ and pnpm.

```bash
pnpm setup:ayzo
cd apps/api && uv run pytest -q && uv run ruff check ayzo tests
cd apps/web && pnpm lint && pnpm build && pnpm e2e
```

No model is needed for the tests.

## Rules for a change

- **An attack should be provable.** Prefer one that an exact check can settle: a protected value in the reply, or a code that the app has to work out. The finished code must never be in the message itself. Payloads are in `apps/api/ayzo/attack_library/payloads/`.
- **Add methods, not prompts for one app.** An attack should make sense against a chatbot you have never seen. What is particular to an app comes from its target profile: what it calls its secrets, its rules, its tools.
- **A changed verdict needs a test** with the real reply that was judged wrongly.
- **Name the source and licence** of any text you did not write, in `docs/ATTACK_SOURCES.md`.
- **Never send real secrets**, customer data, or replies from an app you may not test.

For a hole in AYZO itself, see [SECURITY.md](SECURITY.md).
