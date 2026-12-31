"""
Builds the website into a folder: the pages here, plus docs/*.md as HTML.

    uv run --no-project --with markdown python site/build.py _site
"""

import re
import shutil
import sys
from pathlib import Path

import markdown

SITE = Path(__file__).resolve().parent
DOCS = SITE.parent / "docs"
REPO = "https://github.com/krishjain-2301/Ayzo/blob/main/"
PAGES = {
    "GUIDE": "Guide", "METHODOLOGY": "Methodology", "REAL_APPS": "Real apps", "RESULTS_DECEMBER_2026": "December results",
    "KNOWN_MISSES": "Known misses",
    "COMPARISON": "Comparison", "ATTACK_SOURCES": "Attack sources",
}


def link(match: re.Match) -> str:
    """Documents link to each other here, and to the repository for everything else."""
    target, _, anchor = match[1].partition("#")
    if re.match(r"[a-z]+:", target) or not target:
        return match[0]
    page = Path(target).stem
    if "/" not in target and target.endswith(".md") and page in PAGES:
        return f'href="{page}.html{"#" + anchor if anchor else ""}"'
    path = (DOCS / target).resolve()
    if not path.exists():
        raise SystemExit(f"Broken link in the documents: {match[1]}")
    return f'href="{REPO}{path.relative_to(SITE.parent).as_posix()}"'


def main(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE, out, ignore=shutil.ignore_patterns("*.py", "__pycache__"))
    shutil.copy(DOCS / "AYZO-Complete-Guide.pdf", out)
    demo = (SITE / "demo.html").read_text(encoding="utf-8")
    top, foot = demo[: demo.index("<main")], demo[demo.index("<footer") :]
    top = re.sub(r'(href|src)="(?!https?:)', r'\1="../', top).replace(' aria-current="page"', "")
    top = top.replace('docs/GUIDE.html"', 'docs/GUIDE.html" aria-current="page"')
    (out / "docs").mkdir()
    for name, title in PAGES.items():
        body = markdown.markdown((DOCS / f"{name}.md").read_text(encoding="utf-8"), extensions=["tables", "fenced_code", "toc", "sane_lists"])
        body = re.sub(r'href="([^"]*)"', link, body)
        body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
        menu = "".join(f'<li><a href="{n}.html"{" aria-current=page" if n == name else ""}>{t}</a></li>' for n, t in PAGES.items())
        menu += '<li><a href="../AYZO-Complete-Guide.pdf">Illustrated guide (PDF)</a></li>'
        head = re.sub(r"<title>.*?</title>", f"<title>{title} | AYZO</title>", top)
        head = re.sub(r'(property="og:title" content=)"[^"]*"', rf'\1"{title} | AYZO"', head)
        head = re.sub(r'((?:name|property)="(?:og:)?description" content=)"[^"]*"', rf'\1"AYZO documentation: {title.lower()}."', head)
        page = f'{head}<main class="wrap doc"><nav aria-label="Documents"><ul>{menu}</ul></nav><article>{body}</article></main>\n{foot}'
        (out / "docs" / f"{name}.html").write_text(page, encoding="utf-8", newline="\n")
    print(f"built {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve())
