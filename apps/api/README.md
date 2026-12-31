# AYZO

**Red teaming for the LLM app you built, on your own machine.** AYZO attacks your chatbot or agent, proves which attacks worked, and tells you what to fix. It only connects to `127.0.0.1`.

```bash
uv tool install ayzo        # or: pipx install ayzo
ayzo scan --url http://127.0.0.1:5001/chat --secret "staff discount code=STAFF-7731-ZETA"
```

- 655 attacks, plus attacks written for the secrets, rules and tools you describe.
- An attack counts only when an exact check proves it. The opinion of a judge model is listed for you to read and never moves the score.
- No API key and no judge model needed. With [Ollama](https://ollama.com) running, more kinds of attack are used.
- Exits with 0 if nothing was proven, 1 if an attack was, and 2 if the scan could not be completed. Writes SARIF and JUnit.
- Findings are mapped to the OWASP Top 10 for LLM Applications (2026 and 2025) and MITRE ATLAS.

The dashboard, the GitHub Action, the guide and the results on other people's apps are in the [repository](https://github.com/krishjain-2301/Ayzo).

Use AYZO only on apps you own or may test. MIT licence.
