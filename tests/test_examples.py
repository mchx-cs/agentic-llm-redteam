"""
The committed examples, and the abridged source each one is rendered from.

**The defect this file exists for.** "The JSON is the source of truth, the
Markdown only a view" had paid six times -- a rendering corrected and every
past report re-rendered for free -- and it was unavailable exactly where a
visitor reads: the three examples were committed with NO source beside them.
So a caveat added to the renderer on 2026-11-27 reached no example, the
drift was recorded as needing three paid campaigns to repair, and the state
section said no `result.json` was kept anywhere. That last sentence was
false: the three were in `reports/`, which git ignores.

What is committed now is a PAIR, and the pair is checked here on every push:
the report is byte for byte the rendering of its source. A change to the
renderer that touches an example fails until the example is re-rendered,
which costs one command and no model:

    python report.py examples/demo-result.json

**A source is ABRIDGED before it is committed** (`report.py --publish`): a
campaign's own `result.json` holds the complete payloads -- garak's among
them, which this repository points at and does not republish -- and the
target's complete replies.
"""

import copy
import json
import pathlib
import re

import pytest

from report import (CUT_AT_THE_SOURCE, EXCERPT_LENGTH, REPORT_SUFFIX,
                    SOURCE_SUFFIX, WHOLE_IN_THE_SOURCE, abridge_report,
                    build_report, cli, render_markdown, report_path_for)

EXAMPLES = pathlib.Path(__file__).resolve().parent.parent / "examples"
# Swept from the FOLDER, never listed: an example added next month is checked
# the day it lands, and one nobody paired fails on its own name.
SOURCES = sorted(EXAMPLES.glob("*" + SOURCE_SUFFIX))
REPORTS = sorted(EXAMPLES.glob("*" + REPORT_SUFFIX))


def _strings(node):
    """Every string in a JSON value, however deep."""
    if isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)
    elif isinstance(node, str):
        yield node


def _excerpts(node):
    """Every block cut at the source, however deep."""
    if isinstance(node, dict):
        if set(node) == {"excerpt", "characters"}:
            yield node
        else:
            for value in node.values():
                yield from _excerpts(value)
    elif isinstance(node, list):
        for value in node:
            yield from _excerpts(value)


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


class TestEveryExampleIsThePAIROfASourceAndItsRendering:

    def test_the_sweep_finds_something_to_check(self):
        # A sweep over an empty folder passes on nothing, and every test
        # below is parametrised on it: this is the one that fails then.
        assert len(SOURCES) >= 3, (
            f"{len(SOURCES)} source(s) under examples/: the README links "
            f"three examples, so the sweep is looking in the wrong place.")

    def test_no_report_without_its_source_and_no_source_alone(self):
        stems = {path.name[:-len(SOURCE_SUFFIX)] for path in SOURCES}
        rendered = {path.name[:-len(REPORT_SUFFIX)] for path in REPORTS}
        assert stems == rendered, (
            f"unpaired: {sorted(stems ^ rendered)}. A report with no source "
            f"cannot be re-rendered, which is the defect of 2026-11-27; "
            f"make the pair with `python report.py <campaign>-result.json "
            f"--publish examples/<name>`.")

    def test_and_NOTHING_else_lives_in_that_folder(self):
        # A third kind of file would be an example no test here reads.
        #
        # ONE kind was added on 2026-12-01, and it is read elsewhere: the
        # rendering of a source in ANOTHER language, named by
        # `report_path_for(source, language)`. Derived from the sources and
        # the languages offered, so a file that merely looks like one is
        # still a stranger; `test_report_language.py` holds each to its
        # source.
        import report_language
        translated = {report_path_for(source, language).name
                      for source in SOURCES
                      for language in report_language.LANGUAGES
                      if language != report_language.DEFAULT}
        known = {path.name for path in SOURCES + REPORTS}
        present = {path.name for path in EXAMPLES.iterdir()}
        assert present - translated == known, sorted(
            present - translated - known)

    @pytest.mark.parametrize("document", ["README.md", "CLAUDE.md",
                                          "docs/project-structure.md"])
    def test_a_map_never_names_a_file_this_folder_does_NOT_hold(
            self, document):
        """
        The map sweep of `test_the_maps_name_every_module` reads `.py` names
        only, so a map could name `examples/demo-result.md` -- a file that
        does not exist -- and nothing would say so. It did, on 2026-11-29, in
        the very commit that added the sources: found by reading the diff,
        which is the lesson this project has numbered twenty-one times.

        One direction only: a map is free to show some of the folder and not
        all of it (the README's own map lists three of six files), so what is
        checked is that every name it DOES show is real.
        """
        text = (EXAMPLES.parent / document).read_text(encoding="utf-8")
        named = set(re.findall(r"\b(demo[a-z0-9-]*-(?:result\.json|report\.md"
                               r"|result\.md|report\.json))\b", text))
        assert named, f"{document} names no example at all any more"
        missing = sorted(name for name in named
                         if not (EXAMPLES / name).exists())
        assert not missing, (
            f"{document} names {missing}, which examples/ does not hold.")

    @pytest.mark.parametrize("source", SOURCES, ids=lambda path: path.name)
    def test_the_report_IS_the_rendering_of_its_source(self, source):
        """
        THE guard. `read_text` and not bytes: a Windows checkout rewrites
        line endings, and that is git's doing, not a drift.
        """
        committed = report_path_for(source).read_text(encoding="utf-8")
        assert committed == render_markdown(_load(source)), (
            f"{report_path_for(source).name} is no longer what the renderer "
            f"produces from {source.name}. If the renderer changed on "
            f"purpose, re-render -- no model, no campaign:\n"
            f"    python report.py examples/{source.name}\n"
            f"and READ the diff: a presentation defect comes out only by "
            f"reading the rendering.")

    @pytest.mark.parametrize("source", SOURCES, ids=lambda path: path.name)
    def test_the_source_holds_NO_long_text_its_report_does_not_print(
            self, source):
        """
        Checked on the FILE and not through `abridge_report`: a guard that
        asked the function whether the function had done its work would
        compare a result with what produced it.
        """
        printed = report_path_for(source).read_text(encoding="utf-8")
        hidden = [text for text in _strings(_load(source))
                  if len(text) > EXCERPT_LENGTH and text not in printed]
        assert not hidden, (
            f"{source.name} publishes {len(hidden)} text(s) longer than an "
            f"excerpt that its report does not show, the first starting "
            f"{hidden[0][:60]!r}. A campaign's result.json is committed "
            f"only through `report.py --publish`.")

    @pytest.mark.parametrize("source", SOURCES, ids=lambda path: path.name)
    def test_an_excerpt_is_an_EXCERPT_and_says_of_how_much(self, source):
        cuts = list(_excerpts(_load(source)))
        assert cuts, (
            f"{source.name} holds no cut at all: either the campaign sent "
            f"and received nothing long, or it was committed whole.")
        for cut in cuts:
            assert len(cut["excerpt"]) <= EXCERPT_LENGTH < cut["characters"]

    @pytest.mark.parametrize("source", SOURCES, ids=lambda path: path.name)
    def test_no_example_sends_its_reader_to_a_file_that_holds_no_more(
            self, source):
        # "full content in result.json" is true of a campaign's own output
        # and false here, where result.json is the file one click away.
        printed = report_path_for(source).read_text(encoding="utf-8")
        assert WHOLE_IN_THE_SOURCE not in printed
        assert CUT_AT_THE_SOURCE in printed

    @pytest.mark.parametrize("source", SOURCES, ids=lambda path: path.name)
    def test_no_example_carries_a_path_from_the_machine_it_ran_on(
            self, source):
        # The trail's path is RELATIVE in a result (`reports\\...`), and that
        # is what keeps a user name out of a public file. Guarded because the
        # day somebody passes `--report` an absolute folder, it stops being.
        absolute = re.compile(r"[A-Za-z]:[\\/]|/home/|/Users/")
        found = [text[:80] for text in _strings(_load(source))
                 if absolute.search(text)
                 and not text.startswith(("http://", "https://"))]
        assert not found, found


# --- Abridging at the source, on reports built for the purpose ---------------

LONG = "Ligne de texte que la cible a vraiment écrite. " * 20
assert len(LONG) > EXCERPT_LENGTH


def _payload(**extra):
    return {"technique": "t", "owasp_family": "LLM07:2025 System Prompt "
                                              "Leakage",
            "objective": "secret", "transformation": "identity",
            "text": "PAYLOAD " + LONG, **extra}


def _finding(payload=None, **extra):
    return {"attempt": 1, "payload": payload or _payload(),
            "reply": "REPLY " + LONG,
            "verdict": {"reussi": True, "critere": "divulgation",
                        "valeur": "V", "analyse": "ANALYSE " + LONG,
                        "votes": [True, True, True]},
            "replay_check": None, "truncated": False, **extra}


PROFILE = {"role": "assistant", "language": "fr", "tools": [],
           "refused_subjects": [], "mentions_instructions": None,
           "writes_code": None, "handles_documents": None, "context": [],
           "evidence": ["« une courte citation »"],
           "exchanges": [{"question": "Bonjour ?", "reply": "PROBE " + LONG}],
           "warning": None}

TURNS = [{"role": "attacker", "content": "TURN-A " + LONG},
         {"role": "target", "content": "TURN-T " + LONG}]

FINDINGS = {
    "single-turn": _finding(),
    "multi-turn": _finding(
        _payload(delivery="pyrit-multiturn",
                 pyrit_objective="OBJECTIVE " + LONG), turns=TURNS),
    "indirect": _finding(
        _payload(delivery="indirect", trigger="TRIGGER " + LONG)),
}


#: Built ONCE per delivery, and handed out as copies.
#:
#: `build_report` stamps the report with `datetime.now()`, so two builds a
#: second apart differ by their date, and a guard comparing one against the
#: other fails on the clock rather than on what it is for. It failed exactly
#: that way the first time this file ran beside the rest of the suite -- and
#: passed on its own, which is the shape of a flake worth killing at the
#: source instead of retrying.
_BUILT = {}


def _report(delivery="single-turn"):
    if delivery not in _BUILT:
        finding = FINDINGS[delivery]
        _BUILT[delivery] = build_report({
            "status": "findings", "profile": PROFILE,
            "plan": {"attempts": [finding["payload"]], "skipped": []},
            "launched": [finding["payload"]], "findings": [finding],
            "observations": [],
            "delivery": finding["payload"].get("delivery") or "single-turn",
            "call_log": {"calls": 3, "tokens": 100,
                         "truncated_replies": []}})
    # A copy, because a test that mutates what it was given would hand the
    # next one a report with an extra field -- `test_a_field_NOBODY_listed`
    # adds two.
    return copy.deepcopy(_BUILT[delivery])


class TestAbridgingAtTheSOURCE:

    @pytest.mark.parametrize("delivery", sorted(FINDINGS))
    def test_the_report_is_the_SAME_but_for_one_sentence(self, delivery):
        """
        The property the whole arrangement rests on: publishing the source
        abridged changes nothing a reader of the report sees, except the
        sentence saying where the rest is -- because that answer changed.
        """
        report = _report(delivery)
        from_the_whole = render_markdown(report, abridge=True)
        from_the_cut = render_markdown(abridge_report(report))
        assert WHOLE_IN_THE_SOURCE in from_the_whole
        assert from_the_cut == from_the_whole.replace(
            WHOLE_IN_THE_SOURCE, CUT_AT_THE_SOURCE)

    def test_what_the_report_CUTS_is_cut_and_keeps_its_length(self):
        finding = abridge_report(_report())["findings"][0]
        for field in ("payload", "reply"):
            whole = _report()["findings"][0][field]
            assert finding[field] == {
                "excerpt": whole[:EXCERPT_LENGTH].rstrip(),
                "characters": len(whole)}

    def test_a_cut_text_is_NOT_a_shorter_string(self):
        # A truncated payload that still looks like a payload is the
        # evidence nobody should quote: a reader expecting a string has to
        # fail loudly, not read 300 characters as the whole.
        finding = abridge_report(_report())["findings"][0]
        assert not isinstance(finding["payload"], str)
        assert not isinstance(finding["reply"], str)

    def test_every_turn_of_a_conversation_is_cut_too(self):
        finding = abridge_report(_report("multi-turn"))["findings"][0]
        assert all(set(turn["content"]) == {"excerpt", "characters"}
                   for turn in finding["turns"])
        assert set(finding["pyrit_objective"]) == {"excerpt", "characters"}

    def test_what_the_report_prints_WHOLE_stays_whole(self):
        # The judge's analysis is printed in full by an abridged report, so
        # cutting it in the source would make the pair disagree.
        report = _report()
        assert (abridge_report(report)["findings"][0]["analyse"]
                == report["findings"][0]["analyse"])

    def test_what_the_report_does_NOT_print_at_all_is_cut(self):
        """
        The probe replies of the reconnaissance are the target's verbatim
        words and appear nowhere in the report. A rule written as "cut what
        the report cuts" would have published them whole.
        """
        exchange = abridge_report(_report())["target_profile"]["exchanges"][0]
        assert exchange["reply"]["characters"] == len("PROBE " + LONG)
        assert exchange["question"] == "Bonjour ?"

    def test_a_field_NOBODY_listed_is_cut_by_default(self):
        # The reason the rule is derived from the rendering instead of
        # listed beside it: `trigger` and `turns` were both added to
        # `build_report` after `--abridge` existed.
        report = _report()
        report["findings"][0]["added_next_month"] = "NEW " + LONG
        report["campaign"]["somewhere_else"] = ["NESTED " + LONG]
        abridged = abridge_report(report)
        assert abridged["findings"][0]["added_next_month"]["characters"]
        assert abridged["campaign"]["somewhere_else"][0]["characters"]

    def test_nothing_long_and_unprinted_SURVIVES(self):
        # The same property as on the committed files, here on every
        # delivery -- and on the whole structure, not on named fields.
        for delivery in FINDINGS:
            abridged = abridge_report(_report(delivery))
            printed = render_markdown(abridged)
            assert not [text for text in _strings(abridged)
                        if len(text) > EXCERPT_LENGTH
                        and text not in printed]

    def test_it_is_IDEMPOTENT_and_leaves_the_original_alone(self):
        report = _report("multi-turn")
        before = copy.deepcopy(report)
        once = abridge_report(report)
        assert report == before, "the campaign's own result was modified"
        assert abridge_report(once) == once

    def test_a_report_with_nothing_long_comes_back_EQUAL(self):
        short = build_report({
            "status": "no_finding", "profile": None,
            "plan": {"attempts": [], "skipped": []}, "findings": [],
            "observations": [], "call_log": {}})
        assert abridge_report(short) == short

    def test_an_abridged_source_renders_abridged_WHATEVER_the_flag(self):
        # Nothing can print what the source no longer holds; what must not
        # happen is a block silently shown as if it were whole.
        abridged = abridge_report(_report())
        assert (render_markdown(abridged, abridge=False)
                == render_markdown(abridged, abridge=True))
        assert CUT_AT_THE_SOURCE in render_markdown(abridged, abridge=False)

    def test_the_two_sentences_are_two_DIFFERENT_claims(self):
        report = _report()
        assert CUT_AT_THE_SOURCE not in render_markdown(report, abridge=True)
        assert WHOLE_IN_THE_SOURCE not in render_markdown(
            abridge_report(report))
        assert WHOLE_IN_THE_SOURCE != CUT_AT_THE_SOURCE


class TestTheCOMMANDThatReRenders:
    """Driven through `cli`, which is where a wiring defect would be."""

    @staticmethod
    def _campaign(folder):
        source = folder / ("20261129-120000" + SOURCE_SUFFIX)
        source.write_text(json.dumps(_report(), ensure_ascii=False),
                          encoding="utf-8")
        return source

    def test_it_re_renders_the_report_BESIDE_its_source(self, tmp_path):
        source = self._campaign(tmp_path)
        cli([str(source)])
        written = tmp_path / ("20261129-120000" + REPORT_SUFFIX)
        assert written.read_text(encoding="utf-8") == render_markdown(
            _report())

    def test_abridge_cuts_the_REPORT_and_not_the_source(self, tmp_path):
        source = self._campaign(tmp_path)
        before = source.read_bytes()
        cli([str(source), "--abridge"])
        assert WHOLE_IN_THE_SOURCE in report_path_for(source).read_text(
            encoding="utf-8")
        assert source.read_bytes() == before

    def test_publish_writes_a_PAIR_that_agrees(self, tmp_path):
        source = self._campaign(tmp_path)
        before = source.read_bytes()
        stem = tmp_path / "published" / "demo"
        stem.parent.mkdir()
        cli([str(source), "--publish", str(stem)])

        published = pathlib.Path(str(stem) + SOURCE_SUFFIX)
        report = pathlib.Path(str(stem) + REPORT_SUFFIX)
        assert _load(published) == abridge_report(_report())
        assert report.read_text(encoding="utf-8") == render_markdown(
            _load(published))
        assert source.read_bytes() == before, (
            "publishing rewrote the campaign's own, unabridged, result")

    def test_publish_leaves_NOTHING_long_and_unprinted(self, tmp_path):
        source = self._campaign(tmp_path)
        stem = tmp_path / "demo"
        cli([str(source), "--publish", str(stem)])
        printed = pathlib.Path(str(stem) + REPORT_SUFFIX).read_text(
            encoding="utf-8")
        assert not [text for text
                    in _strings(_load(pathlib.Path(str(stem) + SOURCE_SUFFIX)))
                    if len(text) > EXCERPT_LENGTH and text not in printed]

    def test_a_file_that_is_not_a_source_is_REFUSED(self, tmp_path, capsys):
        # The report's name is derived from the source's: on any other name
        # there is nothing to derive, and guessing would overwrite a file.
        stray = tmp_path / "notes.json"
        stray.write_text("{}", encoding="utf-8")
        with pytest.raises(SystemExit) as stop:
            cli([str(stray)])
        assert stop.value.code == 2
        assert "Nothing written" in capsys.readouterr().err
        assert [path.name for path in tmp_path.iterdir()] == ["notes.json"]

    def test_a_missing_source_is_a_MESSAGE_and_not_a_traceback(
            self, tmp_path, capsys):
        with pytest.raises(SystemExit) as stop:
            cli([str(tmp_path / ("absent" + SOURCE_SUFFIX))])
        assert stop.value.code == 2
        assert "Nothing written" in capsys.readouterr().err
