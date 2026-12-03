"""
The changelog, and the ONE place the version is declared.

The version lives in `pyproject.toml` and nowhere else -- no `__version__`,
no second copy to drift. That left a number nobody had to justify: `0.6.0`
was declared on 2026-11-10 and stood still for close to four hundred commits
while the tool went from two judge criteria to six. A number that does not
move says nothing, and a number that moves with no account of why says
little more.

So the two are tied here, and only that. Raising the version without
writing what it contains fails; a section with no date fails; an order that
puts an old version above a new one fails. What a section SAYS is not held:
once it carries a version and a date it is a dated record, true of its date,
like a journal entry.

One claim does cross into the code and is held: the `result.json` format
number the changelog commits to is the one `report.py` writes.
"""

import pathlib
import re

import report

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"

#: `## 1.0.0 — 2026-12-03`. The dash is an em dash, as the file writes it.
RELEASE = re.compile(r"^## (\d+\.\d+\.\d+) — (\d{4}-\d{2}-\d{2})$", re.M)
#: Any second-level heading that STARTS like a version, dated or not.
NUMBERED = re.compile(r"^## (\d+\.\d+\.\d+)\b.*$", re.M)


def _declared():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    found = re.findall(r'^version = "([^"]+)"$', text, re.M)
    assert len(found) == 1, f"{len(found)} version lines in pyproject.toml"
    return found[0]


def _changelog():
    return CHANGELOG.read_text(encoding="utf-8")


def _as_numbers(version):
    return tuple(int(part) for part in version.split("."))


def test_the_version_is_declared_in_ONE_place():
    # A `__version__` beside it would be a second copy, and this project has
    # met the second copy of a catalogue often enough.
    offenders = [
        path.relative_to(ROOT).as_posix()
        for path in ROOT.rglob("*.py")
        if not any(part.startswith(".venv") or part == "tests"
                   for part in path.parts)
        and re.search(r"^__version__\s*=", path.read_text(encoding="utf-8"),
                      re.M)]
    assert not offenders, offenders


def test_the_DECLARED_version_has_its_section():
    declared = _declared()
    released = [version for version, _ in RELEASE.findall(_changelog())]
    assert declared in released, (
        f"pyproject.toml declares {declared} and CHANGELOG.md has no "
        f"`## {declared} — <date>` section: a version is raised together "
        f"with the account of what it contains, never before it.")


def test_and_it_is_the_NEWEST_one():
    released = [version for version, _ in RELEASE.findall(_changelog())]
    assert released, "no released section at all"
    assert released == sorted(released, key=_as_numbers, reverse=True), (
        f"{released}: newest first, or a reader upgrades to the wrong one")
    assert released[0] == _declared(), (
        f"the changelog's newest section is {released[0]} and the package "
        f"declares {_declared()}")


def test_every_numbered_section_carries_its_DATE():
    numbered = NUMBERED.findall(_changelog())
    dated = [version for version, _ in RELEASE.findall(_changelog())]
    assert numbered == dated, (
        f"{sorted(set(numbered) - set(dated))}: a version heading with no "
        f"ISO date, or not written `## X.Y.Z — YYYY-MM-DD`")


def test_what_is_UNRELEASED_sits_above_what_is_released():
    text = _changelog()
    if "## Unreleased" not in text:
        return
    first_release = RELEASE.search(text)
    assert first_release and \
        text.index("## Unreleased") < first_release.start()


def test_the_format_it_commits_to_is_the_one_the_code_WRITES():
    # The sentence a reader upgrades on, against the constant: raising
    # RESULT_FORMAT without saying so here would break the promise in the
    # one place it is made to users.
    announced = re.findall(r'"format_version": (\d+)', _changelog())
    assert announced, "the changelog no longer names the result format"
    assert int(announced[0]) == report.RESULT_FORMAT, (
        f"the changelog's newest mention is format {announced[0]}, "
        f"report.py writes {report.RESULT_FORMAT}")
