# Security

## Report a hole in AYZO

Please report it privately: open the repository's **Security** tab and choose **Report a vulnerability**. Do not open a public issue. Say what an attacker could do and how to repeat it. You will get an answer within a week.

Only the newest release gets fixes.

## What AYZO protects against, and what it does not

AYZO runs on your machine, has no login, and can start the app you tell it to test. So:

- It listens on `127.0.0.1` only. Never put its API on a network or behind a public address.
- It refuses requests from web pages other than its own dashboard, and requests addressed to any other host name.
- It sends attacks only to `127.0.0.1`. A judge model from an online provider does receive the attacks and your app's replies. Use a local model or `--judge none` if they must not leave the machine.
- Provider keys and request headers are stored encrypted, with the key in a file next to them. That keeps them out of backups and screenshots. It does not stop someone who can read your files.
- Any program already running under your account can use AYZO's API.

## Use it only where you may

Test apps that you own, or have written permission to test. The attack texts are published so that developers can defend against them.
