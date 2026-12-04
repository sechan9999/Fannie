"""Finish the GitHub Pages build: copy shared assets, stamp the landing build, and add
description / canonical / Open Graph / Twitter card / favicon tags to every page.

    python pages/finalize.py _site
"""
from __future__ import annotations

import html
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

SITE = os.environ.get("SITE_URL", "https://sechan9999.github.io/Fannie/")
HERE = Path(__file__).resolve().parent
PAGES = {
    "": ("Mortgage GenAI prototypes",
         "Four working demos: the model proposes values with citations, deterministic rules and release gates "
         "decide, and people confirm. Fair lending, fraud detection, model swaps and AI disclosure review on synthetic data."),
    "sgfairlending/": ("SGFairLending · Selling Guide rules × fair-lending release gate",
                       "Release gate for an LLM document reader feeding Selling Guide-style rules: compares decisions "
                       "with gold by subgroup and traces each loan to rule hits and cited source spans."),
    "fraudlens/": ("FraudLens · cross-lender fraud investigator queue",
                   "Fraud rings no single lender can see, ranked across 12 lenders. Every fact links to its source span; "
                   "only an investigator can confirm fraud."),
    "modelswap/": ("ModelSwap · can we swap the model today?",
                   "Golden-set evaluation of challenger models against the incumbent, with a swap gate that blocks any "
                   "category regression or rise in hallucination."),
    "aidisclosure/": ("AI Disclosure Review Desk · hash-chained audit log",
                      "Review lender AI-use disclosures against governance criteria; every model call and human decision "
                      "is a hash-chained audit event, and determinations can be rebuilt from the log alone."),
}


def head_tags(path: str, title: str, desc: str) -> str:
    url, img = SITE + path, SITE + "og.png"
    t, d = html.escape(title, quote=True), html.escape(desc, quote=True)
    return "\n".join([
        f'<meta name="description" content="{d}">',
        f'<link rel="canonical" href="{url}">',
        f'<link rel="icon" href="{SITE}favicon.svg" type="image/svg+xml">',
        '<meta name="theme-color" content="#2f4fa8">',
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="Mortgage GenAI prototypes">',
        f'<meta property="og:title" content="{t}">',
        f'<meta property="og:description" content="{d}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:image" content="{img}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:image:alt" content="Documents, LLM proposes, verify quote, rules decide, human confirms, audit log">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{t}">',
        f'<meta name="twitter:description" content="{d}">',
        f'<meta name="twitter:image" content="{img}">',
    ]) + "\n"


def finalize(site: Path) -> None:
    for name in ("favicon.svg", "og.png", "404.html"):
        shutil.copy(HERE / name, site / name)
    shutil.copy(HERE / "index.html", site / "index.html")
    sha = os.environ.get("GITHUB_SHA", "")[:7]
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") + (f" · {sha}" if sha else "")
    for path, (title, desc) in PAGES.items():
        f = site / path / "index.html"
        text = f.read_text(encoding="utf-8")
        if 'rel="canonical"' in text:
            raise SystemExit(f"{f}: already finalized")
        if text.count("</title>") != 1:
            raise SystemExit(f"{f}: expected exactly one </title>")
        text = text.replace("</title>", "</title>\n" + head_tags(path, title, desc), 1)
        f.write_text(text.replace("__BUILT__", stamp) if path == "" else text, encoding="utf-8")
    (site / ".nojekyll").touch()


if __name__ == "__main__":
    finalize(Path(sys.argv[1] if len(sys.argv) > 1 else "_site"))
    print("finalized", sys.argv[1:] or ["_site"])
