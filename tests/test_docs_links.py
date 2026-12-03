"""
The README fits a page since 2026-11-30, and its reference sections live in
`docs/`. That move created a JUNCTION nothing guarded: every link between the
README and those pages, and between the pages themselves.

A relative link is right only from where it stands -- `docs/journal/` from
the README is `journal/` from a page of `docs/` -- and an anchor is right
only while a heading keeps its words. A broken one raises nothing, breaks no
test, and is the first thing a visitor clicks. So the links are SWEPT, and
followed: the file must exist, and the anchor must be a heading of that file.

No LLM call, no network: external links are not followed.
"""

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: Left out, with the reason: a dated record is true of its DATE and is never
#: rewritten, so a link it carries is not one this project maintains.
DATED_RECORDS = {"decisions.md", "review-chaine-2026-11-30.md"}

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _pages():
    """
    The README and the changelog, then every maintained page of `docs/`.

    The two at the root are named: the root also holds CLAUDE.md and the
    glossary, which are not pages a visitor navigates by. `docs/` is swept.
    """
    return [ROOT / "README.md", ROOT / "CHANGELOG.md"] + sorted(
        page for page in (ROOT / "docs").glob("*.md")
        if page.name not in DATED_RECORDS)


def _outside_code(text):
    """Drops fenced blocks: a `](...)` inside a code sample is not a link."""
    kept, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
            continue
        if not fenced:
            kept.append(line)
    return "\n".join(kept)


def _anchors(page):
    """The anchors GitHub derives from a page's headings."""
    found = set()
    for line in _outside_code(page.read_text(encoding="utf-8")).splitlines():
        if not line.startswith("#"):
            continue
        title = line.lstrip("#").strip()
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)   # link text
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        found.add(slug)
    return found


def _links(page):
    return [target for target in LINK.findall(
        _outside_code(page.read_text(encoding="utf-8")))
        if not re.match(r"[a-z]+:", target)]            # http:, mailto:


def test_the_sweep_finds_pages_and_links():
    # A sweep over nothing passes on nothing.
    pages = _pages()
    assert len(pages) >= 8, [page.name for page in pages]
    assert sum(len(_links(page)) for page in pages) >= 20


@pytest.mark.parametrize("page", _pages(), ids=lambda page: page.name)
def test_every_relative_link_LEADS_somewhere(page):
    broken = []
    for target in _links(page):
        path, _, anchor = target.partition("#")
        there = (page.parent / path).resolve() if path else page
        if not there.exists():
            broken.append(f"{target} -> no such file")
        elif anchor and there.suffix == ".md" \
                and anchor not in _anchors(there):
            broken.append(f"{target} -> no heading gives that anchor")
    assert not broken, (
        f"{page.relative_to(ROOT)} links nowhere: {broken}. A link is "
        f"relative to the page it stands in.")


def test_every_reference_page_is_REACHABLE_from_the_README():
    """
    A page nobody links is a page nobody reads: the README's index is the
    only way in, so every maintained page of `docs/` must be in it.
    """
    linked = {(ROOT / target.partition("#")[0]).resolve()
              for target in _links(ROOT / "README.md")}
    orphans = [page.name for page in _pages()[1:]
               if page.resolve() not in linked]
    assert not orphans, (
        f"docs/ holds {orphans}, which the README never links.")


def test_and_each_page_leads_BACK(tmp_path):
    # The way back is relative to where the page STANDS: `../README.md`
    # from `docs/`, `README.md` from the root, where the changelog is.
    for page in _pages()[1:]:
        back = "README.md" if page.parent == ROOT else "../README.md"
        assert back in _links(page), (
            f"{page.name} does not link back to the README it came from")
