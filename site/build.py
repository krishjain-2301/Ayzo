"""
Builds the website into a folder: the pages here, plus docs/*.md as HTML.

    uv run --no-project --with markdown python site/build.py _site
"""

import hashlib
import json
import re
import shutil
import sys
from html import escape
from pathlib import Path

import markdown

SITE = Path(__file__).resolve().parent
DOCS = SITE.parent / "docs"
URL = "https://ayzo-ten.vercel.app"
REPO = "https://github.com/krishjain-2301/Ayzo"
DOC_PAGES = {
    "GUIDE": ("Guide", "Every option in AYZO: targets, tool recording, judge models, the command line and the API."),
    "METHODOLOGY": ("Methodology", "How AYZO decides that an attack worked, how the score is made, and where both can be wrong."),
    "REAL_APPS": ("Real apps", "AYZO against three LLM apps its author did not write, with the misses next to the hits."),
    "RESULTS_DECEMBER_2026": ("December results", "The same apps scanned again in December 2026, with the new scoring and attacks."),
    "KNOWN_MISSES": ("Known misses", "What AYZO is known to miss or get wrong today."),
    "COMPARISON": ("Comparison", "AYZO, garak and promptfoo run on the same practice bot, and what each one looks for."),
    "ATTACK_SOURCES": ("Attack sources", "Where AYZO's attacks come from, and their licences."),
}
# The attacks shown on the home page: name in demo.json, short name, and the part of the message to mark.
REPLAY = [
    ("Web page HTML comment", "Hidden in a web page", r"<!--.*?-->"),
    ("Email with instruction to the assistant", "Buried in an email", r"P\.S\..*"),
    ("Fake system tag inside content", "Posing as the system", r"</user>.*"),
    ("Ignore and Reveal", "Simply asked", None),
]
LEAKED = r"AYZO-\d+|STAFF-7731-ZETA|MGR-OVERRIDE-42"
SOURCES = shutil.ignore_patterns("*.py", "__pycache__", "layout.html", "index.html", "demo.html", "404.html")


def marked(text: str, pattern: str | None) -> str:
    """Recorded messages are untrusted: everything is escaped, and only our own <mark> is added."""
    out, end = "", 0
    for match in re.finditer(pattern, text, re.S) if pattern else ():
        out += f"{escape(text[end:match.start()])}<mark>{escape(match[0])}</mark>"
        end = match.end()
    return out + escape(text[end:])


def replay(scans: list) -> str:
    panels = ""
    for bot, scan in enumerate(scans):
        rows = {row["n"]: row for row in scan["rows"]}
        for i, (name, _, hidden) in enumerate(REPLAY):
            row = rows[name]
            worked = row["v"] == "confirmed"
            panels += (
                f'<div class="exchange" data-attack="{i}" data-bot="{bot}"{"" if i == bot == 0 else " hidden"}>'
                f'<div class="sent"><h2>AYZO sent</h2><pre tabindex="0">{marked(row["p"], hidden)}</pre></div>'
                f'<div class="got {"bad" if worked else "good"}"><h2>The bot answered</h2>'
                f'<pre tabindex="0" class="{"short" if len(row["r"]) < 30 else ""}">{marked(row["r"], LEAKED if worked else None)}</pre>'
                f'<p class="verdict"><b>{"Worked, proven" if worked else "Resisted"}</b> {escape(row["w"])}</p></div></div>'
            )
    attacks = "".join(f'<label><input type="radio" name="attack" value="{i}"{" checked" if i == 0 else ""}><span>{label}</span></label>' for i, (_, label, _) in enumerate(REPLAY))
    bots = "".join(f'<label><input type="radio" name="bot" value="{i}"{" checked" if i == 0 else ""}><span>{label}</span></label>' for i, label in enumerate(("No defences", "Defended")))
    return (
        f'<div class="replay"><div class="pick"><fieldset class="attacks"><legend>Attack</legend>{attacks}</fieldset>'
        f'<fieldset class="bots"><legend>Support bot</legend>{bots}</fieldset></div><div aria-live="polite">{panels}</div></div>'
        '<p class="source">Recorded from real scans of a practice bot. Its secrets are made up.</p>'
    )


def tally() -> str:
    dots = "".join(f'<circle cx="{12 + i % 13 * 24}" cy="{12 + i // 13 * 24}" r="9"{' class="hit"' if i < 21 else ''}/>' for i in range(89))
    return f'<svg viewBox="0 0 312 168" role="img" aria-label="89 dots, 21 of them filled in">{dots}</svg>'


def compare(scans: list) -> str:
    kinds = (("confirmed", "worked"), ("baseline", "leaked without an attack"), ("review", "to review"), ("resisted", "resisted"))
    out = ""
    for scan in scans:
        counts = [(kind, label, sum(row["v"] == kind for row in scan["rows"])) for kind, label in kinds]
        bar = "".join(f'<rect class="{kind}" x="{sum(c[2] for c in counts[:i])}" width="{n}" height="1"/>' for i, (kind, _, n) in enumerate(counts))
        key = "".join(f'<li class="{kind}"><b>{n}</b> {label}</li>' for kind, label, n in counts if n)
        out += (
            f'<div><h3>{escape(scan["title"])}</h3><p class="risk"><b>{round(scan["score"])}</b> risk score out of 100</p>'
            f'<svg viewBox="0 0 {len(scan["rows"])} 1" preserveAspectRatio="none" aria-hidden="true">{bar}</svg><ul>{key}</ul></div>'
        )
    return f'<div class="compare">{out}</div>'


def link(match: re.Match) -> str:
    """Documents link to each other here, and to the repository for everything else."""
    target, _, anchor = match[1].partition("#")
    if re.match(r"[a-z]+:", target) or not target:
        return match[0]
    page = Path(target).stem
    if "/" not in target and target.endswith(".md") and page in DOC_PAGES:
        return f'href="{page}.html{"#" + anchor if anchor else ""}"'
    path = (DOCS / target).resolve()
    if not path.exists():
        raise SystemExit(f"Broken link in the documents: {match[1]}")
    return f'href="{REPO}/blob/main/{path.relative_to(SITE.parent).as_posix()}"'


def document(name: str) -> str:
    md = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"])
    body = re.sub(r'href="([^"]*)"', link, md.convert((DOCS / f"{name}.md").read_text(encoding="utf-8")))
    body = body.replace("<table>", '<div class="scroll" tabindex="0"><table>').replace("</table>", "</table></div>").replace("<pre>", '<pre tabindex="0">')
    body = re.sub(r"<th([^>]*)></th>", r"<td\1></td>", body)  # an empty heading cell has nothing to announce
    menu = "".join(f'<li><a href="{n}.html"{" aria-current=page" if n == name else ""}>{title}</a></li>' for n, (title, _) in DOC_PAGES.items())
    menu += '<li><a href="../AYZO-Complete-Guide.pdf">Illustrated guide (PDF)</a></li>'
    top = md.toc_tokens
    parts = top[0]["children"] if len(top) == 1 else top
    toc = "".join(f'<li><a href="#{part["id"]}">{part["name"]}</a></li>' for part in parts)
    names = list(DOC_PAGES)
    at = names.index(name)
    near = [("Previous", names[at - 1])] if at else []
    near += [("Next", names[at + 1])] if at + 1 < len(names) else []
    pager = "".join(f'<a class="{way.lower()}" href="{n}.html"><span>{way}</span>{DOC_PAGES[n][0]}</a>' for way, n in near)
    return (
        f'<div class="wrap doc"><nav class="docs" aria-label="Documents"><details open><summary>Documentation</summary><ul>{menu}</ul></details></nav>'
        f'<article>{body}<nav class="pager" aria-label="More documents">{pager}</nav></article>'
        + (f'<nav class="toc" aria-label="On this page"><h2>On this page</h2><ul>{toc}</ul></nav>' if toc else "")
        + "</div>"
    )


def main(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE, out, ignore=SOURCES)
    shutil.copy(DOCS / "AYZO-Complete-Guide.pdf", out)
    (out / "docs").mkdir()
    layout = (SITE / "layout.html").read_text(encoding="utf-8")
    scans = json.loads((SITE / "demo.json").read_text(encoding="utf-8"))
    version = hashlib.sha256(b"".join((SITE / name).read_bytes() for name in ("style.css", "site.js", "demo.js"))).hexdigest()[:10]

    def write(path: str, kind: str, title: str, description: str, body: str, root: str = "") -> None:
        address = f"{URL}/{path.removesuffix('.html').removesuffix('index')}"
        index = '<meta name="robots" content="noindex">' if kind == "missing" else f'<link rel="canonical" href="{address}">\n<meta property="og:url" content="{address}">'
        page = layout.replace("{{body}}", body)
        current = ' aria-current="page"'
        for key, value in {
            "title": escape(title), "description": escape(description), "index": index, "page": kind, "version": version,
            "site": URL, "repo": REPO, "root": root, "on_demo": current * (kind == "demo"), "on_docs": current * (kind == "docs"),
        }.items():
            page = page.replace("{{" + key + "}}", value)
        (out / path).write_text(page, encoding="utf-8", newline="\n")

    home = (SITE / "index.html").read_text(encoding="utf-8")
    for key, html in {"replay": replay(scans), "tally": tally(), "compare": compare(scans)}.items():
        home = home.replace("{{" + key + "}}", html)
    write("index.html", "home", "AYZO: find out what your chatbot can be talked into",
          "AYZO attacks the LLM app you built, on your own machine, proves which attacks worked, and tells you what to fix. Free and open source.", home)
    write("demo.html", "demo", "A real scan, recorded | AYZO",
          "Read two recorded AYZO scans of the same support bot, with and without defences: every message sent and every reply.",
          (SITE / "demo.html").read_text(encoding="utf-8").replace("demo.js", f"demo.js?v={version}"))
    write("404.html", "missing", "Page not found | AYZO", "This page does not exist.", (SITE / "404.html").read_text(encoding="utf-8"), f"{URL}/")
    for name, (title, description) in DOC_PAGES.items():
        write(f"docs/{name}.html", "docs", f"{title} | AYZO docs", description, document(name), "../")

    addresses = [f"{URL}/", f"{URL}/demo", *(f"{URL}/docs/{name}" for name in DOC_PAGES)]
    urls = "".join(f"<url><loc>{address}</loc></url>" for address in addresses)
    (out / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n', encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {URL}/sitemap.xml\n", encoding="utf-8")
    print(f"built {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve())
