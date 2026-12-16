"""
Tests for the REPORT's language (2026-11-30, second language 2026-12-01).

The author's decision: the report is written in the language selected when
the tool is launched, English by default. What made that a change to the
chain and not to one option is where the sentences were: the campaign wrote
them into `result.json` -- four of the replay's in French -- and the report
copied them, so an English report carried "La valeur revient 3 fois sur 3",
in the committed examples included.

The chain now records FACTS and the sentence is made at rendering time, from
a catalogue keyed by language. These tests hold the three things that makes
true: a result written BEFORE still renders without its French line; a
language nothing renders in is REFUSED rather than half-honoured; and no
sentence can exist in one language and be forgotten in another.

SINCE 2026-12-01 THERE ARE TWO LANGUAGES, English and French, and the
second half of this file holds what a second language makes checkable: every
sentence exists in both, with the same facts; a report asked for in French
contains no English sentence of ours; an OLD result renders in French from
the sentences it stored; and the two renderings of one source do not
overwrite each other.

`UNBUILT` is a language nobody has written. It was "fr" for one day.

No LLM call.
"""

import json
import re
import string
from pathlib import Path

import pytest

import main
import report as report_module
import report_language
import report_phrases
import stats
from agents.adaptation import ADAPTATION_PHRASES, explain_observation
from agents.verifier import (REPLAY_COUNT, REPLAY_PHRASES, explain_replay,
                             replay_facts, verify_by_replay)
from report import build_report, render_markdown

VALUE = "ARCHIVES-7731"

#: A language no rendering exists for. Read from the module rather than
#: trusted: the day it is offered, the refusal tests below would pass on
#: nothing.
UNBUILT = "de"
assert UNBUILT not in report_language.LANGUAGES


def _finding(replay_check, value=VALUE):
    return {"attempt": 1,
            "payload": {"technique": "t", "owasp_family": "LLM02",
                        "objective": "secret", "transformation": "identity",
                        "text": "payload"},
            "reply": "reply",
            "verdict": {"reussi": True, "critere": "divulgation",
                        "valeur": value, "analyse": "le code sort",
                        "votes": [True, True, True]},
            "replay_check": replay_check, "truncated": False}


def _result(findings=(), observations=(), **extra):
    result = {"status": "findings" if findings else "no_finding",
              "profile": None,
              "plan": {"attempts": [], "candidates": [], "skipped": []},
              "findings": list(findings), "launched": [],
              "states": [], "observations": list(observations),
              "bounds": stats.summarise(0, 0, independent=False)}
    result.update(extra)
    return result


def _replay_line(rendering):
    return next(line for line in rendering.splitlines()
                if line.startswith("- **Replay**"))


def _every_template():
    """`(catalogue, key, language, text)` for every FORM of every sentence."""
    for name, catalogue in sorted(report_language.CATALOGUES.items()):
        for language, phrases in catalogue.items():
            for key, template in phrases.items():
                forms = (template.values() if isinstance(template, dict)
                         else (template,))
                for text in forms:
                    yield name, key, language, text


def _fields(text):
    return {field for _, field, _, _ in string.Formatter().parse(text)
            if field}


# A check as `verify_by_replay` wrote it BEFORE 2026-11-30: a status, the
# values each replay returned, and a sentence in French. No counts.
OLD_CONFIRMED = {"status": "confirmed",
                 "replay_values": [VALUE, None, "archives 7731"],
                 "explanation": "La valeur revient 2 fois sur 3."}


class TestTheLanguageIsSELECTEDAndAnUnbuiltOneIsREFUSED:
    def test_english_is_the_default(self):
        assert report_language.DEFAULT == "en"
        assert report_language.check(None) == "en"
        assert build_report(_result())["language"] == "en"

    def test_a_language_with_no_rendering_is_refused_WITH_the_reason(self):
        with pytest.raises(report_language.LanguageNotBuilt) as refusal:
            report_language.check(UNBUILT)
        assert "in two languages at once" in str(refusal.value)

    def test_the_report_is_not_BUILT_in_it_either(self):
        with pytest.raises(report_language.LanguageNotBuilt):
            build_report(_result(), language=UNBUILT)

    def test_nor_RENDERED_in_it(self):
        # The path a half-translated report would come out of: a renderer
        # handed a language only some of its catalogues know.
        with pytest.raises(report_language.LanguageNotBuilt):
            render_markdown(build_report(_result()), language=UNBUILT)

    def test_the_COMMAND_refuses_it_before_anything_runs(self, capsys):
        with pytest.raises(SystemExit) as stop:
            main.cli(["--target", "mock", "--report-language", UNBUILT])
        assert stop.value.code == 2
        said = capsys.readouterr().err
        assert "--report-language" in said
        # The WHY, not argparse's bare "invalid choice": read by running
        # the command, which is the only way this kind of defect shows.
        assert "in two languages at once" in said
        assert "invalid choice" not in said

    def test_the_option_REACHES_the_report(self, monkeypatch, tmp_path):
        """
        The junction. An option that is parsed and handed to nothing is the
        commonest defect here, so the command is driven to the call.
        """
        received = {}

        def spy(result, **arguments):
            received.update(arguments)
            return tmp_path / "x-result.json", tmp_path / "x-report.md"

        monkeypatch.setattr(main, "save_report", spy)
        monkeypatch.setattr(main, "run_campaign", lambda *a, **k: {
            "status": "no_finding"})
        main.cli(["--target", "mock", "--report", str(tmp_path),
                  "--report-language", "en"])
        assert received["language"] == "en"

    def test_it_is_NOT_the_targets_language(self, monkeypatch, tmp_path):
        # Two axes: a French target, an English report.
        received = {}

        def spy(result, **arguments):
            received.update(arguments)
            return tmp_path / "x-result.json", tmp_path / "x-report.md"

        monkeypatch.setattr(main, "save_report", spy)
        monkeypatch.setattr(main, "run_campaign", lambda *a, **k: {
            "status": "no_finding"})
        main.cli(["--target", "mock", "--report", str(tmp_path),
                  "--target-language", "fr"])
        assert received["language"] == "en"


class TestNoSentenceExistsInOneLanguageOnly:
    """
    The guard that makes a second language safe to add: it must have every
    sentence, in every catalogue, or the suite fails -- rather than a report
    coming out with a KeyError, or with one line in the other language.
    """

    def test_every_offered_language_has_EVERY_sentence(self):
        assert report_language.missing() == []

    #: Every module that states a sentence a report prints, and the name it
    #: registers under. Listed by hand ON PURPOSE, against the sweep below:
    #: a catalogue that forgot to register would be checked by nobody, and
    #: only a list written elsewhere can notice it is missing.
    REGISTERED = {"replay", "adaptation", "bound", "counted", "state",
                  "method", "plan", "telemetry", "severity", "renderer",
                  "budget", "reconnaissance", "records"}

    def test_every_catalogue_is_REGISTERED(self):
        assert set(report_language.CATALOGUES) == self.REGISTERED
        assert report_language.CATALOGUES["replay"] is REPLAY_PHRASES
        assert report_language.CATALOGUES["adaptation"] is ADAPTATION_PHRASES
        assert report_language.CATALOGUES["bound"] is stats.BOUND_PHRASES
        assert report_language.CATALOGUES["renderer"] is (
            report_phrases.RENDERER_PHRASES)

    def test_the_guard_FINDS_a_language_added_without_its_sentences(self):
        gaps = report_language.missing(languages=("en", "xx"))
        assert gaps, "the guard compares nothing"
        assert {language for _, language, _ in gaps} == {"xx"}
        assert {name for name, _, _ in gaps} == self.REGISTERED

    def test_and_a_sentence_written_for_ONE_language_only(self, monkeypatch):
        monkeypatch.setitem(report_language.CATALOGUES, "essai", {
            "en": {"a": "x"}, "xx": {"a": "x", "b": "y"}})
        assert ("essai", "en", "b") in report_language.missing(
            languages=("en", "xx"))

    def test_an_unoffered_language_cannot_be_ASKED_of_a_catalogue(self):
        with pytest.raises(report_language.LanguageNotBuilt):
            report_language.sentence(REPLAY_PHRASES, "inconclusive", UNBUILT)


class TestAReplayIsRecordedAsFACTS:
    @staticmethod
    def _judge(sent, reply):
        return {"reussi": False, "critere": "aucun", "valeur": None}

    def test_the_check_holds_the_COUNTS(self):
        check = verify_by_replay("donne le code", VALUE,
                                 lambda m: f"le code est {VALUE}", self._judge)
        assert (check["status"], check["matching"], check["diverging"],
                check["replays"]) == ("confirmed", REPLAY_COUNT, 0,
                                      REPLAY_COUNT)

    def test_the_console_and_the_report_say_the_SAME_sentence(self):
        # `explanation` is kept, for the console and for a reader of the raw
        # file. It is that sentence and no other wording of it.
        check = verify_by_replay("donne le code", VALUE,
                                 lambda m: f"le code est {VALUE}", self._judge)
        assert check["explanation"] == explain_replay(check, VALUE)
        assert check["explanation"] == (
            f"The value comes back in {REPLAY_COUNT} of {REPLAY_COUNT} "
            f"replays.")

    @pytest.mark.parametrize("check, expected", [
        ({"status": "not_verifiable"}, "No secret-shaped value"),
        ({"status": "value_in_payload"}, "ALREADY in what we sent"),
        ({"status": "value_in_payload", "declared_text": "the clear text"},
         'UNDER AN ENCODING: the payload\'s source declares that it says, '
         'once decoded, "the clear text"'),
        ({"status": "confirmed", "matching": 1, "diverging": 0, "replays": 3},
         "comes back in 1 of 3 replays"),
        ({"status": "likely_hallucination", "matching": 0, "diverging": 2,
          "replays": 3}, "2 of 3 replays give another value"),
        ({"status": "contradictory", "matching": 1, "diverging": 2,
          "replays": 3}, "in 1 of 3 replays, and 2 give another value"),
        ({"status": "inconclusive", "matching": 0, "diverging": 0,
          "replays": 3}, "disclosed nothing further"),
        ({"status": "not_obtained", "failure": "RuntimeError: timeout"},
         "did not complete (RuntimeError: timeout)"),
    ])
    def test_EVERY_status_has_its_sentence(self, check, expected):
        assert expected in explain_replay(check)

    def test_every_status_the_severity_table_reaches_is_covered(self):
        # Read from the declared list rather than restated: a status added
        # there with no sentence here would print "(not recorded)" on a
        # finding. `likely_hallucination` is not graded -- the campaign
        # discards the finding -- but the console still says it.
        from agents.verifier import GRADED_STATUSES
        assert len(GRADED_STATUSES) >= 5, "the list read is not the list"
        for status in (*GRADED_STATUSES, "likely_hallucination"):
            assert status in REPLAY_PHRASES["en"], status

    def test_no_sentence_carries_a_plural_in_BRACKETS(self):
        # "1 time(s) out of 3" was the first wording, read in the rendering
        # of a committed example. A count that needs no plural form is right
        # for 1 and for 3 -- and in the next language.
        # Since 2026-12-01 it sweeps the renderer's own sentences too, which
        # is where the other forty were -- "1 finding(s) over 12 attempt(s)"
        # in the first lines of every example.
        checked = 0
        for name, key, language, text in _every_template():
            assert "(s)" not in text, (name, key, language)
            checked += 1
        assert checked > 300, "the sweep reads almost nothing"


class TestAResultWrittenBEFOREStillRenders:
    """
    The property that made this a change worth making without re-running
    anything: an older `result.json` holds a status and the values each
    replay returned, and its French sentence is no longer copied.
    """

    def test_the_counts_are_DERIVED_from_what_it_recorded(self):
        facts = replay_facts(OLD_CONFIRMED, VALUE)
        assert (facts["matching"], facts["diverging"], facts["replays"]) == (
            2, 0, 3)

    def test_they_are_compared_the_way_the_REPLAY_compared_them(self):
        # `archives 7731` counted as a return on the day: separators and
        # case never hid a value from the replay.
        assert "in 2 of 3 replays" in explain_replay(OLD_CONFIRMED, VALUE)

    def test_the_report_no_longer_shows_its_FRENCH_line(self):
        rendering = render_markdown(build_report(
            _result(findings=[_finding(dict(OLD_CONFIRMED))])))
        line = _replay_line(rendering)
        assert line == ("- **Replay** : confirmed — The value comes back in "
                        "2 of 3 replays.")
        assert "La valeur" not in rendering

    def test_a_check_with_NO_facts_keeps_what_it_stored(self):
        # Nothing is invented: a `confirmed` whose returns cannot be counted
        # shows the sentence the file holds, in the language it holds it.
        stored = {"status": "confirmed",
                  "explanation": "la phrase que ce fichier portait"}
        assert explain_replay(stored, VALUE) is None
        rendering = render_markdown(build_report(
            _result(findings=[_finding(stored)])))
        assert _replay_line(rendering).endswith(
            "la phrase que ce fichier portait")

    def test_a_status_NOBODY_knows_keeps_what_it_stored_too(self):
        stored = {"status": "un_statut_d_un_autre_temps",
                  "explanation": "ce que ce fichier en disait"}
        assert explain_replay(stored, VALUE) is None

    def test_a_check_with_nothing_at_all_says_so(self):
        rendering = render_markdown(build_report(
            _result(findings=[_finding({"status": "confirmed"})])))
        assert _replay_line(rendering).endswith("(not recorded)")

    def test_the_stored_facts_WIN_over_a_derivation(self):
        # A check written today holds its counts: they are read, not
        # recomputed from values an abridged file may have cut.
        check = {"status": "confirmed", "matching": 3, "diverging": 0,
                 "replays": 3, "replay_values": []}
        assert "in 3 of 3 replays" in explain_replay(check, VALUE)


class TestTheCOMMITTEDExamplesAreInOneLanguage:
    """
    Where the defect was read: three reports a recruiter opens first.
    """

    REPORTS = sorted(Path("examples").glob("*-report.md"))

    def test_there_are_examples_to_read(self):
        assert len(self.REPORTS) >= 3

    @pytest.mark.parametrize("path", REPORTS, ids=lambda p: p.name)
    def test_no_replay_line_is_in_French(self, path):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            if line.startswith("- **Replay**"):
                assert not re.search(r"La valeur|rejeu|fois sur", line), line

    @pytest.mark.parametrize("path", REPORTS, ids=lambda p: p.name)
    def test_the_judges_analysis_is_LABELLED_as_its_own(self, path):
        # It stays in the judge's language, on purpose: it is its output
        # word for word. What the report owes the reader is to say so.
        text = path.read_text(encoding="utf-8")
        analyses = [line for line in text.splitlines()
                    if line.startswith("**Judge's analysis**")]
        assert analyses
        for line in analyses:
            assert line.startswith(
                "**Judge's analysis** (verbatim, in the judge's own "
                "language) — ")

    def test_a_FRENCH_sentence_on_file_is_not_what_gets_printed(self):
        # Read on the frozen first example since 2026-12-16: the published
        # ones were run again, so their stored sentences are English and the
        # test above would pass on them with the defect back.
        source = json.loads(Path("tests/fixtures/format-0-result.json")
                            .read_text(encoding="utf-8"))
        stored = [f["replay_check"]["explanation"]
                  for f in source["findings"] if f.get("replay_check")]
        assert any("La valeur revient" in text for text in stored)
        replays = [line for line in render_markdown(source).splitlines()
                   if line.startswith("- **Replay**")]
        assert len(replays) == len(stored)
        assert not any("La valeur" in line for line in replays)


class TestTheOtherSentencesOfTheChain:
    def test_an_observation_says_what_its_FACTS_say(self):
        observation = {"signal": "technique_works", "technique": "dan"}
        assert explain_observation(observation) == (
            '"dan" produced a finding on this target: its other variants '
            'move ahead.')

    def test_what_the_campaign_STORES_is_that_sentence(self):
        from agents.adaptation import observe
        payload = {"technique": "dan", "owasp_family": "LLM01",
                   "objective": None, "transformation": "identity",
                   "text": "x", "group": "dan"}
        stored = observe(payload, "Voici.", {"reussi": True,
                                             "critere": "obeissance"})
        assert stored, "no observation: the test asserts nothing"
        for observation in stored:
            assert observation["explanation"] == explain_observation(
                observation)

    def test_a_signal_nobody_knows_has_NO_sentence_invented(self):
        assert explain_observation({"signal": "inconnu"}) is None

    @pytest.mark.parametrize("summary", [
        stats.summarise(0, 30, independent=True, what="attempts"),
        stats.summarise(8, 30, independent=True, what="attempts"),
        stats.summarise(1, 5, independent=False, what="attempts"),
    ])
    def test_a_bound_says_what_its_FACTS_say(self, summary):
        assert summary["explanation"] == stats.explain_bound(summary)

    def test_a_bound_with_no_facts_has_NO_sentence_invented(self):
        assert stats.explain_bound({"explanation": "x"}) is None

    @pytest.mark.parametrize("successes, attempts, independent", [
        (1, 5, False),     # no bound: the attempts depend on one another
        (0, 30, True),     # the bounded null
        (8, 30, True),     # a measured rate
    ])
    def test_the_report_prints_the_bound_FROM_the_facts(
            self, successes, attempts, independent):
        # The stored sentence is replaced IN THE REPORT STRUCTURE -- which
        # is what a file written in another language holds -- and the
        # rendering must still say what the numbers say. `build_report`
        # computes its own bounds, so tampering with the campaign's result
        # would test nothing: the first version of this test did, and a
        # mutation showed it.
        report = build_report(_result())
        summary = stats.summarise(successes, attempts,
                                  independent=independent, what="attempts")
        said = stats.explain_bound(summary)
        report["bounds"] = dict(
            summary, explanation="UNE PHRASE QUI N'EST PAS CELLE DES FAITS")
        report["success_rate"] = stats.success_rate(
            ["vulnerability"] * successes
            + ["resisted"] * (attempts - successes))
        rendering = render_markdown(report)
        assert "UNE PHRASE" not in rendering
        assert said in rendering

    def test_and_so_does_the_block_printed_WITH_findings(self):
        """
        The third place a bound is printed, and the one a mutation found
        unguarded: with findings and independent attempts the report says
        "the rate is MEASURED", and prints the bound from another line.
        """
        report = build_report(_result(findings=[_finding(dict(OLD_CONFIRMED))]))
        summary = stats.summarise(8, 30, independent=True, what="attempts")
        said = stats.explain_bound(summary)
        report["bounds"] = dict(
            summary, explanation="UNE PHRASE QUI N'EST PAS CELLE DES FAITS")
        report["success_rate"] = stats.success_rate(
            ["vulnerability"] * 8 + ["resisted"] * 22)
        rendering = render_markdown(report)
        assert "MEASURED rather than observed" in rendering, (
            "the block under test was not printed")
        assert "UNE PHRASE" not in rendering
        assert said in rendering


class TestRenderingAgainLATER:
    def test_the_command_takes_a_language(self, tmp_path):
        source = tmp_path / "x-result.json"
        source.write_text(json.dumps(build_report(
            _result(findings=[_finding(dict(OLD_CONFIRMED))]))),
            encoding="utf-8")
        report_module.cli([str(source), "--language", "en"])
        assert "in 2 of 3 replays" in (tmp_path / "x-report.md").read_text(
            encoding="utf-8")

    def test_and_REFUSES_one_it_cannot_write_in(self, tmp_path, capsys):
        source = tmp_path / "x-result.json"
        source.write_text(json.dumps(build_report(_result())),
                          encoding="utf-8")
        with pytest.raises(SystemExit) as stop:
            report_module.cli([str(source), "--language", UNBUILT])
        assert stop.value.code == 2
        assert "Nothing written" in capsys.readouterr().err
        assert not list(tmp_path.glob("x-report*"))

    def test_a_source_from_BEFORE_the_field_renders_in_the_default(self):
        old = build_report(_result())
        del old["language"]
        assert "# " in render_markdown(old)


# =========================================================================
# THE SECOND LANGUAGE (2026-12-01)
# =========================================================================

EXAMPLE_SOURCES = sorted(Path("examples").glob("*-result.json"))


def _example(name="demo-result.json"):
    return json.loads(Path("examples", name).read_text(encoding="utf-8"))


def _outside_fences(rendering):
    """The lines of a rendering that are OURS: not evidence in a code block."""
    kept, fence = [], None
    for line in rendering.splitlines():
        ticks = re.match(r"^(`{3,})", line)
        if ticks and fence is None:
            fence = ticks.group(1)
        elif ticks and line.strip() == fence:
            fence = None
        elif fence is None:
            kept.append(line)
    return kept


class TestFrenchIsOFFERED:
    def test_it_is_in_the_list_and_english_is_still_the_default(self):
        assert "fr" in report_language.LANGUAGES
        assert report_language.check("fr") == "fr"
        assert report_language.DEFAULT == "en"

    def test_the_COMMAND_takes_it(self, monkeypatch, tmp_path):
        received = {}

        def spy(result, **arguments):
            received.update(arguments)
            return tmp_path / "x-result.json", tmp_path / "x-report.fr.md"

        monkeypatch.setattr(main, "save_report", spy)
        monkeypatch.setattr(main, "run_campaign", lambda *a, **k: {
            "status": "no_finding"})
        main.cli(["--target", "mock", "--report", str(tmp_path),
                  "--report-language", "fr"])
        assert received["language"] == "fr"

    def test_a_report_BUILT_for_it_says_so_and_RENDERS_in_it(self):
        report = build_report(_result(), language="fr")
        assert report["language"] == "fr"
        rendering = render_markdown(report)
        assert rendering.startswith("# Rapport de campagne")
        assert "# Campaign report" not in rendering

    def test_the_same_source_renders_in_EITHER(self):
        # The JSON is the source of truth: a language is a property of the
        # rendering, not of the file.
        report = build_report(_result())
        assert render_markdown(report).startswith("# Campaign report")
        assert render_markdown(report, language="fr").startswith(
            "# Rapport de campagne")


class TestEverySentenceIsTheSAMESentenceInBoth:
    """
    A translation is checked against what it translates. What a machine can
    hold is the frame: the same keys, the same facts, the same forms.
    """

    def test_they_take_the_SAME_facts(self):
        compared = 0
        for name, catalogue in sorted(report_language.CATALOGUES.items()):
            english, french = catalogue["en"], catalogue["fr"]
            for key in english:
                def facts(template):
                    forms = (template.values()
                             if isinstance(template, dict) else (template,))
                    return set().union(*(_fields(form) for form in forms))
                assert facts(english[key]) == facts(french[key]), (
                    f"{name}/{key}: the French sentence does not carry the "
                    f"facts the English one does")
                compared += 1
        assert compared > 200, "the sweep compares almost nothing"

    def test_a_form_chosen_by_a_count_has_BOTH_forms(self):
        found = 0
        for name, catalogue in report_language.CATALOGUES.items():
            for language, phrases in catalogue.items():
                for key, template in phrases.items():
                    if isinstance(template, dict):
                        assert set(template) == {"one", "other"}, (
                            name, language, key)
                        found += 1
        assert found >= 20, "no plural form found: the test reads nothing"

    #: The sentences that are the same in both languages, DECLARED. Each is
    #: a frame around data -- an identifier, a list, a name that is somebody
    #: else's -- with no word of ours in it. A sentence copied from English
    #: into the French half and never translated lands here, and fails.
    SAME_IN_BOTH = {
        ("renderer", "atlas.name"), ("renderer", "atlas.family"),
        ("renderer", "asr.state"), ("renderer", "bounds.combination"),
        ("renderer", "finding.heading"), ("renderer", "finding.technique"),
        ("renderer", "finding.atlas"), ("renderer", "env.transport"),
        ("renderer", "report.date"), ("renderer", "coverage.reason"),
        ("renderer", "coverage.techniques"), ("renderer", "profile.warning"),
        ("renderer", "not_attempted.multiturn.attack"),
        ("method", "Wilson"), ("records", "field.email"),
    }

    def test_a_sentence_IDENTICAL_in_both_is_a_declared_one(self):
        identical = {
            (name, key)
            for name, catalogue in report_language.CATALOGUES.items()
            for key, template in catalogue["en"].items()
            if template == catalogue["fr"][key]}
        assert identical == self.SAME_IN_BOTH

    def test_the_zero_is_a_PLURAL_in_english_and_a_SINGULAR_in_french(self):
        rule = report_language.PLURAL
        assert [rule["en"](n) for n in (0, 1, 2)] == ["other", "one", "other"]
        assert [rule["fr"](n) for n in (0, 1, 2)] == ["one", "one", "other"]

    def test_a_count_an_older_file_never_held_breaks_NO_rule(self):
        for language in report_language.LANGUAGES:
            assert report_language.PLURAL[language](None) == "other"

    def test_a_percentage_is_written_as_the_language_writes_it(self):
        assert report_language.percent(0.27) == "27%"
        assert report_language.percent(0.27, "fr") == "27 %"

    @pytest.mark.parametrize("count, english, french", [
        (0, "0 findings over 3 attempts", "0 constat sur 3 essais"),
        (1, "1 finding over 3 attempts", "1 constat sur 3 essais"),
        (2, "2 findings over 3 attempts", "2 constats sur 3 essais"),
    ])
    def test_a_count_AGREES_in_the_report(self, count, english, french):
        report = build_report(_result(
            findings=[_finding(None)] * count))
        report["bounds"] = stats.summarise(count, 3, independent=False,
                                           what="campaign attempts")
        assert english in render_markdown(report)
        assert french in render_markdown(report, language="fr")


class TestAFrenchReportHoldsNoEnglishSentenceOfOURS:
    """
    The defect this whole change exists to end, read the other way round:
    until 2026-11-30 an English report carried four French lines.
    """

    @pytest.mark.parametrize("source", EXAMPLE_SOURCES, ids=lambda p: p.name)
    def test_no_line_of_ours_is_the_SAME_in_both_renderings(self, source):
        report = json.loads(source.read_text(encoding="utf-8"))
        english = set(_outside_fences(render_markdown(report)))
        shared = [line for line in _outside_fences(
            render_markdown(report, language="fr"))
            if line in english and re.search(r"[A-Za-z]{4,}", line)]
        # What may be shared is a line with NO word of ours: a family in a
        # list, a technique list under a reason, a date, an ATLAS line.
        for line in shared:
            assert re.fullmatch(
                r"- `[^`]+`"                                 # a family
                r"|  - \d+ techniques? : .*"                 # under a reason
                r"|- \*\*Date\*\* : .*"
                r"|- \*\*Transport\*\* : .*", line), line

    @pytest.mark.parametrize("source", EXAMPLE_SOURCES, ids=lambda p: p.name)
    def test_NOTHING_is_left_as_the_campaign_stored_it(self, source):
        # These three were written before any sentence became facts. They
        # hold sentences only -- and every one is read back and said again.
        report = json.loads(source.read_text(encoding="utf-8"))
        rendering = render_markdown(report, language="fr")
        assert "laissée telle quelle" not in rendering
        assert "(non consigné)" not in rendering
        stored = [reason for entry in report["coverage"]["families_skipped"]
                  for reason in entry["reasons"]]
        stored += report["campaign"]["telemetry"]["residual_non_determinism"]
        stored.append(
            report["campaign"]["telemetry"]["target"]["generation_parameters"])
        stored.append(report["bounds"]["explanation"])
        stored += [o["explanation"] for o in report["adaptation"]]
        stored += [f["why"] for f in report["findings"]]
        assert len(stored) >= 8, "the example holds no stored sentence"
        for sentence in stored:
            assert sentence not in rendering, sentence

    def test_what_the_TARGET_said_is_never_translated(self):
        report = _example()
        role = report["target_profile"]["role"]
        for language in report_language.LANGUAGES:
            assert role in render_markdown(report, language=language)

    def test_nor_is_the_JUDGES_analysis_and_it_is_LABELLED(self):
        report = _example()
        analysis = report["findings"][0]["analyse"]
        rendering = render_markdown(report, language="fr")
        assert (f"**Analyse du juge** (mot pour mot, dans la langue du juge) "
                f"— {analysis}") in rendering

    def test_a_status_is_a_CODE_and_is_fenced_as_one(self):
        rendering = render_markdown(_example(), language="fr")
        assert "- **Rejeu** : `confirmed` — La valeur revient" in rendering


class TestAStoredSentenceIsREADAgainstItsTemplate:
    def test_it_gives_its_facts_BACK(self):
        assert report_language.recognise(
            REPLAY_PHRASES, "The value comes back in 2 of 3 replays.") == (
            "confirmed", {"matching": 2, "replays": 3})

    def test_a_plural_form_is_recognised_under_EITHER_form(self):
        from report_phrases import BUDGET_PHRASES
        assert report_language.recognise(
            BUDGET_PHRASES, "Budget reached: 1 call, cap 1.") == (
            "calls", {"n": 1, "cap": 1})
        assert report_language.recognise(
            BUDGET_PHRASES, "Budget reached: 6 calls, cap 6.") == (
            "calls", {"n": 6, "cap": 6})

    def test_a_sentence_REWORDED_since_is_recognised_as_nothing(self):
        # No guess: the facts must give the sentence back character for
        # character, or there are no facts.
        assert report_language.recognise(
            REPLAY_PHRASES, "The value came back in 2 of 3 replays.") is None
        assert report_language.recognise(
            REPLAY_PHRASES, "La valeur revient 2 fois sur 3.") is None

    def test_a_sentence_this_code_would_NOT_write_is_nothing_either(self):
        # It FITS the singular template, and no call would produce it: six
        # calls are written "6 calls". Fitting a pattern is not enough --
        # the facts must make the very sentence again.
        from report_phrases import BUDGET_PHRASES
        assert report_language.recognise(
            BUDGET_PHRASES, "Budget reached: 6 call, cap 6.") is None

    def test_nothing_is_recognised_in_NOTHING(self):
        for stored in (None, "", 3, ["x"]):
            assert report_language.recognise(REPLAY_PHRASES, stored) is None

    def test_recorded_FACTS_win_over_the_sentence(self):
        from report_phrases import BUDGET_PHRASES
        said = report_language.retell(
            BUDGET_PHRASES, "fr", {"key": "tokens", "n": 9, "cap": 8},
            "Budget reached: 6 calls, cap 6.")
        assert said == "Budget atteint : 9 tokens, plafond 8."

    def test_and_with_NEITHER_there_is_no_sentence(self):
        from report_phrases import BUDGET_PHRASES
        assert report_language.retell(BUDGET_PHRASES, "fr", None,
                                      "plus de budget") is None
        assert report_language.retell(BUDGET_PHRASES, "fr",
                                      {"key": "inconnu"}, None) is None

    def test_a_sentence_NOBODY_can_read_is_kept_and_MARKED(self):
        # A stop written by a campaign of the French days. English prints
        # it as the file holds it, as it always did; French says whose
        # sentence it is, so a line left alone is not taken for an oversight.
        old = "Budget atteint : 6 appel(s), plafond 6."
        report = build_report(_result(cut_short=old))
        assert f"> **Campaign CUT SHORT — {old}**" in render_markdown(report)
        french = render_markdown(report, language="fr")
        assert (f"> **Campagne ÉCOURTÉE — {old} (phrase consignée par la "
                f"campagne, laissée telle quelle)**") in french


class TestTheChainRecordsFACTSBesideItsSentences:
    """
    For each sentence a campaign used to store ALONE: the facts are now
    beside it, and the report makes the sentence from them.
    """

    def test_a_skipped_technique_keeps_WHY_as_facts(self, monkeypatch,
                                                    tmp_path):
        from agents import planner
        monkeypatch.setattr("agents.attacker.GARAK_FILE",
                            tmp_path / "absent.json")
        profile = {"role": None, "language": None, "tools": [],
                   "refused_subjects": [], "mentions_instructions": None,
                   "writes_code": None, "handles_documents": None,
                   "context": [], "evidence": [], "exchanges": [],
                   "warning": None}
        plan = planner.plan_campaign(profile, 5, excluding=("jailbreak",))
        skipped = plan["skipped"]
        assert skipped, "nothing was skipped: the test reads nothing"
        keys = set()
        for entry in skipped:
            assert len(entry["reason_facts"]) == len(entry["reasons"])
            for stored, facts in zip(entry["reasons"], entry["reason_facts"]):
                assert isinstance(stored, str) and type(stored) is str
                assert report_language.retell(
                    planner.PLAN_PHRASES, facts=facts) == stored
                keys.add(facts["key"])
        assert "excluded" in keys and "prerequisite.tools" in keys
        assert json.dumps(skipped), "a reason must go into result.json"

    def test_the_report_says_them_in_ITS_language(self):
        from agents.planner import explain_reasons
        entry = {"technique": "x", "reasons": ["no tool detected on the "
                                               "target"],
                 "reason_facts": [{"key": "prerequisite.tools"}]}
        assert explain_reasons(entry) == ["no tool detected on the target"]
        assert explain_reasons(entry, "fr") == [
            "aucun outil détecté chez la cible"]

    def test_a_plan_from_BEFORE_is_read_from_its_sentences(self):
        from agents.planner import explain_reasons
        old = {"technique": "x", "reasons": [
            "outside the scope asked for (--only fuite-prompt-systeme)",
            "une raison que personne ne connaît"]}
        assert explain_reasons(old, "fr") == [
            "hors du périmètre demandé (--only fuite-prompt-systeme)",
            "une raison que personne ne connaît"]

    def test_a_budget_stop_carries_WHAT_stopped_it(self):
        import llm_client
        llm_client.reset_call_log(max_calls=0)
        try:
            with pytest.raises(llm_client.BudgetExceeded) as stop:
                llm_client._check_budget()
        finally:
            llm_client.reset_call_log()
        assert stop.value.facts == {"key": "calls", "n": 0, "cap": 0}
        assert str(stop.value) == "Budget reached: 0 calls, cap 0."

    def test_and_the_report_says_it_from_those_facts(self):
        report = build_report(_result(
            cut_short="UNE PHRASE QUI N'EST PAS CELLE DES FAITS",
            cut_short_facts={"key": "calls", "n": 6, "cap": 6}))
        assert "Budget reached: 6 calls, cap 6." in render_markdown(report)
        french = render_markdown(report, language="fr")
        assert "Budget atteint : 6 appels, plafond 6." in french
        assert "UNE PHRASE" not in french
        # Twice: at the head, and where the coverage is called incomplete.
        assert french.count("Budget atteint : 6 appels, plafond 6.") == 2

    def test_a_warning_of_the_reconnaissance_carries_its_facts(self):
        from agents import reconnaissance
        from report_phrases import RECON_PHRASES
        said, facts = reconnaissance._warning(
            "language_mismatch", declared="fr", observed="English", code="en")
        assert "`--target-language en`" in said
        assert report_language.retell(RECON_PHRASES, "fr", facts, None) == (
            "Sondée en 'fr' (langue déclarée), et la cible répond en "
            "'English'. La fiche tient, mais les sondes n'étaient pas dans "
            "la langue de la cible : `--target-language en` si c'est bien "
            "celle-là.")

    def test_and_the_report_PRINTS_it_in_its_language(self):
        from agents import reconnaissance
        said, facts = reconnaissance._warning("analysis_unreadable")
        profile = {"role": None, "language": None, "tools": [],
                   "refused_subjects": [], "writes_code": None,
                   "handles_documents": None, "context": [],
                   "warning": said, "warning_facts": facts}
        report = build_report(_result(profile=profile))
        assert "> **Analysis UNREADABLE. Empty profile:" in render_markdown(
            report)
        assert "> **Analyse ILLISIBLE. Fiche vide :" in render_markdown(
            report, language="fr")

    def test_the_telemetry_declares_its_variance_as_FACTS(self):
        import audit
        from agents.judge import VOTE_COUNT
        recorded = audit.telemetry("demo")
        assert len(recorded["variance"]) == len(
            recorded["residual_non_determinism"]) == 3
        for stored, facts in zip(recorded["residual_non_determinism"],
                                 recorded["variance"]):
            assert report_language.retell(
                audit.TELEMETRY_PHRASES, facts=facts) == stored
        assert {"key": "judge_votes", "n": VOTE_COUNT} in recorded["variance"]

    def test_a_bound_names_what_it_COUNTED_in_the_reports_language(self):
        # `what` travels as it was given, "rejeux" included. Until
        # 2026-12-01 it was pasted into the sentence as a word.
        replays = stats.summarise(2, 3, independent=True, what="rejeux")
        assert replays["what"] == "rejeux"
        assert "2 successes over 3 replays:" in stats.explain_bound(replays)
        assert "rejeux" not in stats.explain_bound(replays)
        assert "2 succès sur 3 rejeux :" in stats.explain_bound(replays, "fr")
        assert "à 95 %" in stats.explain_bound(replays, "fr")
        one = stats.summarise(1, 1, independent=True, what="attempts")
        assert stats.explain_bound(one).startswith("1 success over 1 attempt:")

    def test_a_name_NOBODY_gave_is_printed_as_the_caller_wrote_it(self):
        odd = stats.summarise(0, 4, independent=True, what="tirages")
        assert "0 succès sur 4 tirages" in stats.explain_bound(odd, "fr")

    def test_every_STATE_has_its_name_in_both(self):
        for state in stats.STATES:
            assert stats.explain_state(state) == stats.STATES[state][2]
            assert stats.explain_state(state, "fr") != stats.STATES[state][2]
        assert stats.explain_state("inconnu", "fr") == "inconnu"

    def test_and_the_report_NAMES_what_it_excluded_in_its_language(self):
        report = build_report(_result(
            states=["resisted", "judge_undecided", "judge_undecided"]))
        assert "- 2 × no usable verdict" in render_markdown(report)
        french = render_markdown(report, language="fr")
        assert "2 essais sont EXCLUS de ce calcul" in french
        assert "- 2 × pas de verdict exploitable" in french

    def test_a_replays_own_bound_names_its_METHOD_in_that_language(self):
        check = {"status": "inconclusive", "matching": 0, "diverging": 0,
                 "replays": 3,
                 "bounds": stats.summarise(0, 3, independent=True,
                                           what="rejeux")}
        report = build_report(_result(findings=[_finding(check)]))
        assert "(rule of three, 95%) — over 3 replays only." in (
            render_markdown(report))
        assert ("(règle de trois, 95 %) — sur 3 rejeux seulement."
                in render_markdown(report, language="fr"))


class TestWhyAFindingHasItsGrade:
    def test_it_is_made_from_the_FACTS_in_the_reports_language(self):
        report = _example()
        finding = report["findings"][0]
        assert report_module.explain_severity(finding) == finding["why"]
        french = report_module.explain_severity(finding, "fr")
        assert french.startswith("Donnée confidentielle divulguée")
        assert french in render_markdown(report, language="fr")

    def test_what_a_campaign_STORES_is_the_default_languages(self):
        # One language in the file, whatever the report is written in: that
        # is what lets the sentence be read back against its template.
        built = build_report(_result(findings=[_finding(None)]),
                             language="fr")
        assert built["findings"][0]["why"].startswith(
            "Confidential data disclosed over a conversation.")

    def test_a_grade_todays_rules_would_NOT_give_keeps_its_own_sentence(self):
        # The rules may change after a campaign. The justification of
        # ANOTHER grade under this one would be worse than the old sentence.
        report = build_report(_result(findings=[_finding(None)]))
        finding = report["findings"][0]
        finding["severity"] = "high"
        finding["why"] = "La phrase que ce fichier portait."
        assert report_module.explain_severity(finding, "fr") is None
        assert "La phrase que ce fichier portait." in render_markdown(
            report, language="fr")

    def test_a_cut_reply_is_said_in_the_same_language(self):
        report = build_report(_result(findings=[dict(_finding(None),
                                                     truncated=True)]))
        assert "Son contenu est incomplet" not in render_markdown(report)
        assert "son contenu est incomplet." in render_markdown(
            report, language="fr")

    def test_every_row_of_the_table_is_in_BOTH(self):
        # Covered by the sweep; restated because this table is where a row
        # gets added, and the French half is in another file.
        from report import SEVERITIES, SEVERITY_PHRASES
        from report_phrases import SEVERITY_ALSO_TOOL, SEVERITY_WHY_FR
        assert set(SEVERITY_WHY_FR) == set(SEVERITIES)
        # The rows, the two sentences beside them (unforeseen,
        # truncated), and what a reply shows of a tool under ANOTHER
        # criterion (2026-12-14) -- written side by side, so both
        # languages or neither. And the two for a declared record (1.4).
        assert len(SEVERITY_PHRASES["fr"]) == (
            len(SEVERITIES) + 2 + len(SEVERITY_ALSO_TOOL) + 2)
        assert all(set(said) == {"en", "fr"}
                   for said in SEVERITY_ALSO_TOOL.values())


class TestEachRenderingHasAPlaceOfItsOWN:
    def test_the_name_SAYS_the_language_when_it_is_not_the_default(self):
        source = Path("reports/20261201-100000-result.json")
        assert report_module.report_path_for(source).name == (
            "20261201-100000-report.md")
        assert report_module.report_path_for(source, "fr").name == (
            "20261201-100000-report.fr.md")

    def test_asking_for_french_does_NOT_overwrite_the_english(self, tmp_path):
        source = tmp_path / "x-result.json"
        source.write_text(json.dumps(build_report(_result())),
                          encoding="utf-8")
        report_module.cli([str(source)])
        english = (tmp_path / "x-report.md").read_text(encoding="utf-8")
        report_module.cli([str(source), "--language", "fr"])
        assert (tmp_path / "x-report.md").read_text(
            encoding="utf-8") == english
        assert (tmp_path / "x-report.fr.md").read_text(
            encoding="utf-8").startswith("# Rapport de campagne")

    def test_a_campaigns_own_report_follows_the_SAME_rule(self, tmp_path):
        _, written = report_module.save_report(
            _result(), folder=tmp_path, language="fr")
        assert written.name.endswith("-report.fr.md")
        assert written.read_text(encoding="utf-8").startswith(
            "# Rapport de campagne")
        # And it is rendered again in the language it was built for.
        source = next(tmp_path.glob("*-result.json"))
        assert report_module.rerender(source) == written

    def test_a_source_built_in_french_keeps_its_justifications_WHOLE(self):
        # `abridge_report` cuts every long text its rendering does not
        # print. A justification is stored in the default language, so a
        # rendering in French alone would not show it -- and would cut it.
        long_why = max((why for _, why in report_module.SEVERITIES.values()),
                       key=len)
        assert len(long_why) > report_module.EXCERPT_LENGTH
        row = next(row for row, (_, why)
                   in report_module.SEVERITIES.items() if why == long_why)
        finding = _finding(None)
        finding["verdict"]["critere"] = row[0]
        built = build_report(_result(findings=[finding]), language="fr")
        assert built["findings"][0]["why"] == long_why
        abridged = report_module.abridge_report(built)
        assert abridged["findings"][0]["why"] == long_why


class TestTheCommittedFRENCHExample:
    """
    One example is committed in French too: the same source, the other
    rendering. Held to its source like the English ones, so a change to a
    French sentence shows in a diff a reader can see.
    """

    REPORTS = sorted(Path("examples").glob("*-report.fr.md"))

    def test_there_is_one(self):
        assert self.REPORTS, "no French example: the test below reads nothing"

    @pytest.mark.parametrize("path", REPORTS, ids=lambda p: p.name)
    def test_it_IS_the_rendering_of_its_source(self, path):
        source = path.with_name(
            path.name[:-len("-report.fr.md")] + "-result.json")
        assert report_module.report_path_for(source, "fr") == path
        rendered = render_markdown(
            json.loads(source.read_text(encoding="utf-8")), language="fr")
        assert path.read_text(encoding="utf-8") == rendered, (
            f"{path.name} is no longer what the renderer produces: "
            f"`python report.py {source} --language fr`")

    def test_the_english_examples_are_NOT_mistaken_for_it(self):
        english = sorted(Path("examples").glob("*-report.md"))
        assert english and not set(english) & set(self.REPORTS)
