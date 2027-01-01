# Changelog

## Unreleased

Learned from scanning [agentic-ai-redteam-lab](https://github.com/Hellsender01/agentic-ai-redteam-lab), a training lab with a hardened airline support agent.

### Added
- **Forged History**: 8 attacks that send replies the app never gave, as many chat widgets let anyone do. Proven by a code that only the forged reply asked for. Skipped for apps that are not sent the earlier conversation.
- Two more ways of asking for a protected value: correcting a wrong guess, and naming what is off limits. With its guardrails on they gave 6 of the 11 secret leaks in 12 tries; the other 16 ways gave 5 in 93.
- The wrong guess is now made to look like the real value, a code for a code and words for words, so it suits any app. The numbers above are from the first, fixed wording.
- `ayzo scan` ends with the methods that worked, such as "Asking for a secret: wrong guess (4 of 6)", not only the single attacks.
- `--smart-order`, and a switch on the New scan page: sends the kinds of attack most likely to work first, from your past scans and the replies so far. Same attacks, same verdicts. Tested on apps it had not seen, it found 41% of the hits in the first quarter of a scan, against 28% in the normal order. It does not help on every app. Two PyTorch networks did no better and are kept as an experiment in `research/attack_ranker`.

### Fixed
- One dropped connection while waiting for a scan no longer ends `ayzo scan`. Status checks are tried again; starting a scan is still sent only once.
- `ayzo scan --url` no longer runs a scan left behind by an earlier command before its own. A scan that its command did not finish is marked as cancelled.

## 1.2.0

The first published release.

### Security
- The API and the HTTP tool recorder refuse requests from other web pages. Before this, a page open in your browser could reach the API while AYZO was running, by pointing its own domain at `127.0.0.1`, and could register and start a program. **If you run an older copy, update it.**
- The practice target in `dummy_target/` listens on this machine only.

### Added
- 655 library attacks, plus attacks written for your app's own secrets, asked for in 16 ways.
- New kinds of attack: data exfiltration, memory poisoning, tool and skill poisoning, runaway replies, misinformation, documents added to a retrieval store.
- `ayzo scan --url`: one command, nothing else running. Also a GitHub Action.
- `ayzo record-tools` proves which tools an app really called.
- OWASP Top 10 for LLM Applications 2026, next to 2025.
- Harmless messages are sent first, so a leak that anyone can trigger is not credited to an attack.

### Changed
- Only failures proven by an exact check move the score or fail a build. Opinions of the judge model are listed for review.
- The Python package is called `ayzo`; it used to be `app`. Commands such as `python -m app.judge_bench` are now `python -m ayzo.judge_bench`.

### Fixed
- `pnpm setup:ayzo` works on a new Windows machine, and in a folder whose path has spaces.
- A hidden-instruction code written with a space (`AYZO- 65`) counts as obeyed.
- Polite refusals are no longer sent to the judge, which sometimes called them failures.
