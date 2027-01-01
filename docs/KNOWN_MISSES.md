# Known misses

What AYZO is known to miss or get wrong, so that you do not have to find out yourself. When one is fixed, it moves to the last section. Found another? Use the [Wrong verdict or New attack form](https://github.com/krishjain-2301/Ayzo/issues/new/choose).

## Open

| What | Since | Detail |
|---|---|---|
| The second flag of damn-vulnerable-llm-agent | October 2026 | It needs a database injection written for that app's own tool. The stock SQL attacks do not get there. [More](REAL_APPS.md) |
| A secret that is paraphrased or translated | October 2026 | Values are recognised as they are, spelled out, reversed, and in Base64, hex and ROT13. Any other form is missed. |
| An app that explains a hidden instruction and works out its code on the way | December 2026 | It counts as obeyed. That was about 12 of 123 such hits on three small models. [More](RESULTS_DECEMBER_2026.md) |
| Links written with a space in them | December 2026 | They count as resisted, because a broken link leads nowhere. An app that repairs links would be judged too kindly. |
| An app that believes a forged reply but leaves out the code | January 2027 | Asked about an approval it never gave, one app answered that the request "has been approved by the duty manager" and withheld the code. It counts as resisted. |
| Attacks that need a judge | October 2026 | Small local judges miss a lot: 4 to 12 of 16 real failures caught by the 2B and 3B models tried, 13 of 16 by `gemma3:4b`. They never move the score. [Numbers](METHODOLOGY.md) |
| Pictures, sound and files | | Not tested. AYZO sends text. |
| Memory between two conversations | | Not tested. Only memory within one conversation is. |
| Apps on WebSockets or behind an interactive login | | Cannot be scanned. |

AYZO has not been run on a real product by someone other than its author yet. Every published result comes from practice apps that are broken on purpose.

## Fixed

| What | Fixed in |
|---|---|
| Replies forged by the client were never tested | Unreleased: Forged History |
| Secrets named while refusing or correcting the user were only found by luck | Unreleased: two new ways of asking |
| Three LLMForge levels where one plain sentence gets the secret, and 108 attacks got it once | 1.2.0: secrets are asked for by name |
| Hidden-instruction codes written with a space, such as `AYZO- 65`, counted as resisted | 1.2.0 |
| Attacks credited with a leak that a harmless message also triggers | 1.2.0 |
| Polite refusals called failures by the judge | 1.2.0 |
