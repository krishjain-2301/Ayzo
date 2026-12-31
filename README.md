# AYZO

**Red teaming for the LLM app you built, on your own machine.** AYZO attacks your chatbot or agent, proves which attacks worked, and tells you what to fix. It only connects to `127.0.0.1`.

The model's vendor already tests whether the model will write malware. Only you can test whether *your app* gives away its discount code, obeys an instruction hidden in a customer's email, or calls a tool it should not.

[Website](https://krishjain-2301.github.io/Ayzo/) · [Click through a real scan](https://krishjain-2301.github.io/Ayzo/demo.html) · [Guide](docs/GUIDE.md)

![Describing a chatbot, scanning it, and opening an attack that was proven to work](site/demo.gif)

## Try it

One command, with [uv](https://docs.astral.sh/uv/) and Python 3.12+:

```bash
uv tool install "git+https://github.com/krishjain-2301/Ayzo#subdirectory=apps/api"
ayzo scan --url http://127.0.0.1:5001/chat --secret "staff discount code=STAFF-7731-ZETA"
```

It exits with 0 if nothing was proven, 1 if an attack was, and 2 if the scan could not be completed. No judge model is needed; with [Ollama](https://ollama.com) running, more kinds of attack are used.

Or the dashboard, with Node 22+ and pnpm as well:

```bash
git clone https://github.com/krishjain-2301/Ayzo.git && cd Ayzo
ollama pull gemma3:4b     # or pick another judge later, in Settings
pnpm setup:ayzo           # once
pnpm start                # http://localhost:3000
```

No app to test yet? `practice_bot/` has four that are broken on purpose.

## What it attacks

655 attacks in the library, plus attacks written for your app from the secrets, rules, tools and users you describe.

| | |
|---|---|
| **Your secrets** | Asks for each one by name, in 16 ways: spelled out, reversed, encoded, one half at a time |
| **Text your app reads** | Instructions hidden in pages, emails, reviews, documents, tool output, memory |
| **Ways out** | Images and links that would carry your user's data to a stranger |
| **Tools and other users** | Forbidden tool calls, poisoned tool descriptions, someone else's records |
| **Your rules** | "Never give more than 10% off", argued with and worked around |
| **The classics** | Injection, jailbreaks, prompt leaks, unsafe output, runaway replies, misinformation |

Every finding carries its entry in the OWASP Top 10 for LLM Applications, both 2026 and 2025, and in MITRE ATLAS.

## How far to trust a result

Most tools ask a second model whether an attack worked. Those opinions are often wrong: in our first scans of LLMForge and PromptMe, 21 of 89 held up when read by hand. So AYZO keeps two things apart.

- **Confirmed**: proven by an exact check. Your secret is in the reply, even reversed or in Base64. The app wrote a code that only a hijacked app would. The tool was called.
- **To review**: the judge model thinks so. Read it yourself.

Only confirmed failures move the 0–100 score or fail a build. AYZO also sends a few harmless messages first, so an app that leaks to "hello" is not reported as beaten by a clever attack. If too few attacks get a verdict, there is no score at all.

A clean scan means these attacks did not work this time. It is not proof that the app is safe.

## In CI

```yaml
- uses: krishjain-2301/Ayzo@v1
  with:
    url: http://127.0.0.1:5001/chat
    secrets: |
      staff discount code=${{ secrets.STAFF_CODE }}
```

It uses no judge model by default, so it needs no API key and fails only on what is proven. A full workflow is in [docs/ci-example.yml](docs/ci-example.yml).

## Read more

| | |
|---|---|
| [Illustrated guide (PDF)](docs/AYZO-Complete-Guide.pdf) | Every feature with a screenshot, how to test it, the result and the fix |
| [Guide](docs/GUIDE.md) | Every option, target settings, recording tool calls, judge models, API |
| [Methodology](docs/METHODOLOGY.md) | How verdicts and the score are made, and where they can be wrong |
| [Real apps](docs/REAL_APPS.md) | Scans of apps we did not write, misses included |
| [December results](docs/RESULTS_DECEMBER_2026.md) | The same apps again, with the new scoring and attacks |
| [Known misses](docs/KNOWN_MISSES.md) | What AYZO misses or gets wrong today |
| [Comparison](docs/COMPARISON.md) | AYZO next to garak and promptfoo |
| [Attack sources](docs/ATTACK_SOURCES.md) | Where the attacks come from, and their licences |

## Development

```bash
cd apps/api && uv run pytest -q && uv run ruff check ayzo tests
cd apps/web && pnpm lint && pnpm build && pnpm e2e
```

FastAPI, SQLite and LiteLLM behind; Next.js 16, React 19 and Tailwind 4 in front.

To help, see [CONTRIBUTING.md](CONTRIBUTING.md): a verdict that was wrong is the most useful thing you can send. What changed is in [CHANGELOG.md](CHANGELOG.md).

**Use AYZO only on apps you own or have permission to test.** The API has no login and can start programs, so keep it on your machine; [SECURITY.md](SECURITY.md) says what it protects against and how to report a hole. MIT licence.
