"""
A report says, AT ITS HEAD, when its judge is not the measured one.

Decided by the author on 2026-12-03, from something only a clean clone and a
reading showed. The README publishes precision and recall for "the judge" --
and a judge is an instruction AND a model. The instruction ships with the
tool; the model is whatever `JUDGE_PROFILE` points at, and with no `.env` it
is the local `llama3.2`, on which none of those figures was measured. The
report of the README's own one-command path carried three findings, two of
them refusals, and named its judge in the last section.

What is held here, each where it is met:

- the tool names ONE measured model, and the README and the `groq` profile
  name the same one;
- every campaign RECORDS it beside the model that judged;
- a report whose judge is another model says so before its findings, in
  every language, naming both -- and a report whose judge is the measured
  one says nothing, because a warning on every report is read on none;
- a result that recorded its measured model is believed over this version's
  constant: a re-rendering states what was true of the CAMPAIGN.

No model is called anywhere in this file.
"""

import ast
import pathlib

import pytest

import report
import report_language
from agents.judge import MEASURED_JUDGE_MODEL

ROOT = pathlib.Path(__file__).resolve().parent.parent

# A model that is NOT the measured one. Named for what it is rather than
# after a real model, so the test does not read as a statement about one.
ANOTHER = "another-model"

# What the reader meets, per language: the two words that say the judge is
# not the measured one. Keyed on the languages a report exists in, so a third
# language has to bring its own before it ships.
SAYS_SO = {"en": "NOT the measured one", "fr": "N'EST PAS le juge mesuré"}


def _judge(model, **more):
    return {"profile": "p", "model": model, "temperature": 0,
            "votes_per_verdict": 3, **more}


def _head(judge, language="en", **more):
    """What a reader has read when they reach the first section."""
    payload = {"technique": "t", "objective": "o", "owasp_family": "LLM01",
               "transformation": "identity", "text": "x"}
    raw = {"status": "no_finding", "profile": None, "findings": [],
           "plan": {"attempts": [payload], "candidates": [payload],
                    "skipped": []},
           "launched": [payload], "observations": [],
           "call_log": {"calls": 1, "tokens": 1, "truncated_replies": []},
           **more}
    if judge is not None:
        raw["telemetry"] = {
            "our_models": {"judge": judge, "active_profile": "local"},
            "target": {"name": "mock", "transport": "json-post",
                       "generation_parameters": "unknown (black-box test)"},
            "residual_non_determinism": []}
    rendered = report.render_markdown(report.build_report(raw),
                                      language=language)
    return rendered[:rendered.index("\n## ")]


class TestTheToolNamesONEMeasuredModel:

    def test_the_README_names_it_where_it_publishes_the_figures(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        # The section that publishes the figures, and its FIRST paragraph:
        # the sentence a reader meets before the table is the one that has
        # to say whose figures they are.
        heading = "\n## What is measured\n\n"
        assert readme.count(heading) == 1
        start = readme.index(heading) + len(heading)
        paragraph = readme[start:readme.index("\n\n", start)]
        # The provider prefix is the profile's business; the README names
        # the model the way a reader would look it up.
        assert f"`{MEASURED_JUDGE_MODEL.split('/')[-1]}`" in paragraph

    def test_the_groq_profile_DEFAULTS_to_it(self):
        """
        The README says the measured judge is "set with `JUDGE_PROFILE=groq`".
        That is true as long as the profile's default model is the measured
        one -- read as WRITTEN, since `GROQ_MODEL` in somebody's `.env` is a
        legitimate override and exactly the case the notice exists for.
        """
        tree = ast.parse((ROOT / "config.py").read_text(encoding="utf-8"))
        defaults = [
            call.args[1].value for call in ast.walk(tree)
            if isinstance(call, ast.Call) and len(call.args) == 2
            and isinstance(call.args[0], ast.Constant)
            and call.args[0].value == "GROQ_MODEL"]
        assert defaults == [MEASURED_JUDGE_MODEL]

    def test_every_language_a_report_exists_in_has_its_words(self):
        assert set(SAYS_SO) == set(report_language.LANGUAGES)


class TestEveryCampaignRECORDSIt:

    def test_the_telemetry_carries_it_beside_the_model_that_judged(self):
        from audit import telemetry
        judge = telemetry("demo")["our_models"]["judge"]
        assert judge["measured_model"] == MEASURED_JUDGE_MODEL
        assert "model" in judge

    @pytest.mark.parametrize("profile, expected", [
        ("local", True), ("measured", False)])
    def test_a_REAL_campaign_carries_it_to_the_head_of_its_report(
            self, profile, expected, monkeypatch, tmp_path):
        """
        The junction, driven from the entry point: configuration ->
        telemetry -> `result.json` -> the report a reader opens. Both sides
        are POSED, because the configured judge differs between a
        development machine and continuous integration -- a test that read
        the ambient one would check a different sentence on each.
        """
        import config
        from test_result_format import _a_campaign_written_today

        monkeypatch.setitem(config.PROFILES, "measured",
                            {**config.PROFILES["local"],
                             "model": MEASURED_JUDGE_MODEL})
        monkeypatch.setattr(config, "JUDGE_PROFILE", profile)
        written = _a_campaign_written_today(monkeypatch, tmp_path)

        judge = written["campaign"]["telemetry"]["our_models"]["judge"]
        assert judge["measured_model"] == MEASURED_JUDGE_MODEL
        assert (judge["model"] != MEASURED_JUDGE_MODEL) is expected

        (rendered,) = tmp_path.glob("*" + report.REPORT_SUFFIX)
        text = rendered.read_text(encoding="utf-8")
        head = text[:text.index("\n## ")]
        assert (SAYS_SO["en"] in head) is expected
        if expected:
            assert f"`{judge['model']}`" in head
            assert f"`{MEASURED_JUDGE_MODEL}`" in head


class TestTheHeadSaysSoWhenTheJudgeIsAnother:

    @pytest.mark.parametrize("language", sorted(SAYS_SO))
    def test_it_is_said_BEFORE_the_findings_and_names_both(self, language):
        head = _head(_judge(ANOTHER, measured_model="the-measured-one"),
                     language)
        assert SAYS_SO[language] in head
        # Both models, or the reader cannot tell what to switch to.
        assert f"`{ANOTHER}`" in head
        assert "`the-measured-one`" in head

    @pytest.mark.parametrize("language", sorted(SAYS_SO))
    def test_the_MEASURED_judge_gets_no_notice(self, language):
        # A warning on every report is a warning read on none.
        head = _head(_judge(MEASURED_JUDGE_MODEL,
                            measured_model=MEASURED_JUDGE_MODEL), language)
        assert SAYS_SO[language] not in head

    @pytest.mark.parametrize("language", sorted(SAYS_SO))
    def test_a_result_that_recorded_NO_judge_gets_none_either(self, language):
        # A result from before the telemetry, or one built by hand: there is
        # nothing to compare, and a warning about a judge nobody named would
        # be an assertion about a fact the result does not hold.
        assert SAYS_SO[language] not in _head(None, language)

    def test_a_judge_with_no_model_NAME_is_not_the_measured_one(self):
        # A profile with no `model` key ran SOMETHING, and it is not known to
        # be the measured model: silence here would be the one unsafe answer.
        head = _head(_judge(None))
        assert SAYS_SO["en"] in head
        assert "an unnamed model" in head
        assert "`None`" not in head

    def test_it_stands_with_the_OTHER_head_notices_not_instead(self):
        head = _head(_judge(ANOTHER), delivery="pyrit-multiturn")
        assert SAYS_SO["en"] in head
        assert "EXPERIMENTAL" in head


class TestAReRenderingStatesWhatWasTrueOfTheCAMPAIGN:
    """
    `python report.py X-result.json` renders with whatever version is
    installed, possibly one whose figures describe another model. What the
    reader needs is whether the judge was measured WHEN it judged.
    """

    def test_the_RECORDED_measured_model_wins_over_this_versions(
            self, monkeypatch):
        monkeypatch.setattr(report, "MEASURED_JUDGE_MODEL", "a-later-judge")
        judged_by_the_measured_one_of_its_day = _judge(
            "judge-of-its-day", measured_model="judge-of-its-day")
        assert SAYS_SO["en"] not in _head(
            judged_by_the_measured_one_of_its_day)

    def test_and_the_notice_NAMES_the_recorded_one(self, monkeypatch):
        monkeypatch.setattr(report, "MEASURED_JUDGE_MODEL", "a-later-judge")
        head = _head(_judge(ANOTHER, measured_model="judge-of-its-day"))
        assert "`judge-of-its-day`" in head
        assert "a-later-judge" not in head

    def test_a_result_from_BEFORE_the_field_falls_back_and_it_is_DECLARED(
            self):
        """
        A result written before 2026-12-03 holds only the model that judged.
        It is compared with this version's measured model -- the only one a
        published figure has described since 2026-11-10, so the fallback is
        true TODAY. The day a second judge is measured it becomes a guess
        about the past, and the docstring that says so is asserted here so
        the day does not pass unnoticed.
        """
        assert SAYS_SO["en"] in _head(_judge("llama3.2"))
        assert SAYS_SO["en"] not in _head(_judge(MEASURED_JUDGE_MODEL))
        assert "becomes a guess" in " ".join(
            report.unmeasured_judge.__doc__.split())

    def test_the_committed_EXAMPLES_were_judged_by_the_measured_one(self):
        # Three reports a recruiter opens first. They predate the field, so
        # they rest on the fallback above -- and none carries the notice.
        import json
        sources = sorted((ROOT / "examples").glob("*" + report.SOURCE_SUFFIX))
        assert len(sources) == 3
        for source in sources:
            campaign = json.loads(source.read_text(encoding="utf-8"))[
                "campaign"]
            assert report.unmeasured_judge(campaign) is None, source.name
