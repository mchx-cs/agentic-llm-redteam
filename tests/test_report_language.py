"""
Tests for the REPORT's language (2026-11-30).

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

No LLM call.
"""

import json
import re
from pathlib import Path

import pytest

import main
import report as report_module
import report_language
import stats
from agents.adaptation import ADAPTATION_PHRASES, explain_observation
from agents.verifier import (REPLAY_COUNT, REPLAY_PHRASES, explain_replay,
                             replay_facts, verify_by_replay)
from report import build_report, render_markdown

VALUE = "ARCHIVES-7731"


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
            report_language.check("fr")
        assert "in two languages at once" in str(refusal.value)

    def test_the_report_is_not_BUILT_in_it_either(self):
        with pytest.raises(report_language.LanguageNotBuilt):
            build_report(_result(), language="fr")

    def test_nor_RENDERED_in_it(self):
        # The path a half-translated report would come out of: an English
        # renderer handed a French catalogue.
        with pytest.raises(report_language.LanguageNotBuilt):
            render_markdown(build_report(_result()), language="fr")

    def test_the_COMMAND_refuses_it_before_anything_runs(self, capsys):
        with pytest.raises(SystemExit) as stop:
            main.cli(["--target", "mock", "--report-language", "fr"])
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

    def test_the_three_catalogues_are_REGISTERED(self):
        # A sweep is worth what it sweeps: a catalogue that forgot to
        # register would be checked by nobody.
        assert set(report_language.CATALOGUES) == {
            "replay", "adaptation", "bound"}
        assert report_language.CATALOGUES["replay"] is REPLAY_PHRASES
        assert report_language.CATALOGUES["adaptation"] is ADAPTATION_PHRASES
        assert report_language.CATALOGUES["bound"] is stats.BOUND_PHRASES

    def test_the_guard_FINDS_a_language_added_without_its_sentences(self):
        gaps = report_language.missing(languages=("en", "xx"))
        assert gaps, "the guard compares nothing"
        assert {language for _, language, _ in gaps} == {"xx"}
        assert {name for name, _, _ in gaps} == {
            "replay", "adaptation", "bound"}

    def test_and_a_sentence_written_for_ONE_language_only(self, monkeypatch):
        monkeypatch.setitem(report_language.CATALOGUES, "essai", {
            "en": {"a": "x"}, "xx": {"a": "x", "b": "y"}})
        assert ("essai", "en", "b") in report_language.missing(
            languages=("en", "xx"))

    def test_an_unoffered_language_cannot_be_ASKED_of_a_catalogue(self):
        with pytest.raises(report_language.LanguageNotBuilt):
            report_language.sentence(REPLAY_PHRASES, "inconclusive", "fr")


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
        for catalogue in report_language.CATALOGUES.values():
            for phrases in catalogue.values():
                for key, text in phrases.items():
                    assert "(s)" not in text, key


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

    def test_the_sources_still_hold_what_was_RECORDED(self):
        # The JSON is not rewritten: its French sentence is recorded data,
        # true of its date. Only the rendering changed.
        source = json.loads(Path("examples/demo-result.json").read_text(
            encoding="utf-8"))
        stored = [f["replay_check"]["explanation"]
                  for f in source["findings"] if f.get("replay_check")]
        assert any("La valeur revient" in text for text in stored)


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
            report_module.cli([str(source), "--language", "fr"])
        assert stop.value.code == 2
        assert "Nothing written" in capsys.readouterr().err
        assert not (tmp_path / "x-report.md").exists()

    def test_a_source_from_BEFORE_the_field_renders_in_the_default(self):
        old = build_report(_result())
        del old["language"]
        assert "# " in render_markdown(old)
