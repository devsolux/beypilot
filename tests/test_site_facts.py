"""The website (docs/, served by GitHub Pages) is one page that explains Beypilot.

It states the current facts (Mac, Windows and Linux; the latest release, never a
pinned one), offers every download a release ships, and compares Beypilot with
no other product. AI answers quote it, so a stale or wrong line gets repeated.
"""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "release"))

import files  # noqa: E402  (scripts/release/files.py)

SITE = ROOT / "docs"
HOME = SITE / "index.html"
REPO_URL = r"https://github\.com/devsolux/beypilot"
SITE_URL = "https://devsolux.github.io/beypilot/"


class Page(HTMLParser):
    """The links, ids, FAQ questions and JSON-LD of one page."""

    def __init__(self, text: str):
        super().__init__()
        self.refs: list[str] = []
        self.ids: set[str] = set()
        self.summaries: list[str] = []
        self.json_ld: list[dict] = []
        self._in: str | None = None
        self._buf = ""
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        for key in ("href", "src", "srcset"):
            if a.get(key):
                self.refs.append(a[key])
        if tag == "summary" or (tag == "script" and a.get("type") == "application/ld+json"):
            self._in, self._buf = tag, ""

    def handle_data(self, data):
        if self._in:
            self._buf += data

    def handle_endtag(self, tag):
        if tag != self._in:
            return
        if tag == "summary":
            self.summaries.append(self._buf.strip())
        else:
            self.json_ld.append(json.loads(self._buf))
        self._in = None


def pages() -> list[Path]:
    return sorted(SITE.rglob("*.html")) + [SITE / "llms.txt"]


def home() -> Page:
    return Page(HOME.read_text(encoding="utf-8"))


def test_the_site_is_one_page():
    assert sorted(p.relative_to(SITE).as_posix() for p in SITE.rglob("*.html")) == ["404.html", "index.html"]
    sitemap = (SITE / "sitemap.xml").read_text(encoding="utf-8")
    assert re.findall(r"<loc>(.*?)</loc>", sitemap) == [SITE_URL]


def test_no_page_compares_beypilot_with_other_products():
    words = re.compile(r"(?i)\b(?:sky" r"dive|opensky|deskdive|opendive|alternatives?|vs\.?|versus|compared?)\b")
    found = [f"{p.relative_to(SITE)}: {m.group(0)}" for p in pages() for m in words.finditer(p.read_text("utf-8"))]
    assert found == []


def test_the_home_page_says_what_beypilot_is_and_where_it_runs():
    text = HOME.read_text(encoding="utf-8")
    lede = re.search(r'<p class="lede">(.*?)</p>', text, re.S).group(1)
    assert "Beypilot" in lede and "Mac, Windows and Linux" in lede
    llms = (SITE / "llms.txt").read_text(encoding="utf-8")
    assert "Mac, Windows and Linux" in llms.split("\n\n", 2)[1]


def test_install_offers_every_download_a_release_ships():
    text = HOME.read_text(encoding="utf-8")
    install = text.split('id="install"', 1)[1].split("</section>", 1)[0]
    downloads = [
        n.removeprefix("Beypilot-1.2.3-") for n in files.expected("1.2.3") if n.endswith((".dmg", ".exe", "Image"))
    ]
    assert len(downloads) == 5
    for ending in downloads:
        assert f"<code>{ending}</code>" in install, ending
    # File names hold the version, so the page links the release page and never a
    # file: releases/latest/download/<name> works only for a name that never changes.
    assert len(re.findall(rf'<a class="btn" href="{REPO_URL}/releases/latest">Download <code>', install)) == 3
    for page in pages():
        assert "/releases/latest/download/" not in page.read_text(encoding="utf-8"), page.name
    assert f"curl -fsSL {SITE_URL}install.sh | sh" in text
    assert (SITE / "install.sh").is_file()


def test_no_page_pins_a_beypilot_release():
    # The page links the latest release and names no Beypilot version, so a new
    # release never leaves it naming an old one (the version lives in pyproject.toml).
    found = []
    for p in pages():
        text = p.read_text(encoding="utf-8")
        for pattern in (REPO_URL + r"/releases/tag/", r"Beypilot v?\d+\.\d+", r'"softwareVersion"'):
            found += [f"{p.relative_to(SITE)}: {m.group(0)}" for m in re.finditer(pattern, text)]
    assert found == []


def test_every_link_on_the_site_resolves():
    for path in sorted(SITE.rglob("*.html")):
        page = Page(path.read_text(encoding="utf-8"))
        for ref in page.refs:
            if ref.startswith("#"):
                assert ref[1:] in page.ids, f"{path.name}: no id for {ref}"
                continue
            if ref.startswith(SITE_URL):
                ref = ref.removeprefix(SITE_URL) or "index.html"
            elif re.match(r"[a-z]+:", ref):
                continue  # another site
            target = (path.parent / ref.split("#")[0]).resolve()
            if target.is_dir():
                target = target / "index.html"
            assert target.is_file(), f"{path.name}: {ref}"


def test_the_faq_and_its_structured_data_agree():
    page = home()
    graph = page.json_ld[0]["@graph"]
    (faq,) = [g for g in graph if g["@type"] == "FAQPage"]
    assert [q["name"] for q in faq["mainEntity"]] == page.summaries
    # What a reader sees: the page without its JSON-LD.
    visible = re.sub(r"(?s)<script.*?</script>", "", HOME.read_text(encoding="utf-8"))
    visible = re.sub(r"\s+", " ", visible)
    for q in faq["mainEntity"]:
        assert q["acceptedAnswer"]["text"] in visible, q["name"]


def test_the_navigation_reaches_every_section():
    page = home()
    for section in ("how", "features", "privacy", "install", "faq"):
        assert section in page.ids and f"#{section}" in page.refs, section
