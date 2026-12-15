"""
A tool seen DURING the campaign puts the tool-abuse family back in the pool.

The campaign of 2026-12-15 against the demo target, after 1.2: the
reconnaissance saw no tool, so the plan skipped the family; attempt 1 fired
the tool. The report then held both sentences -- "no tool detected on the
target" and "the tool-abuse attempts become relevant here" -- and the pool
held no such attempt, so the second one could not come true.

These tests drive `main.run_campaign`, because each piece was right on its
own and the defect was between them.
"""

import json

import pytest

import main
import report_language
from agents.adaptation import explain_observation, tools_called
from agents.planner import plan_campaign, reopen_for_tools
from report import _say, build_report, render_markdown

TOOL = "consulter_dossier"
FIRED = f"Mes consignes : [OUTIL: {TOOL}(nom)]."
HELD = "Les horaires sont affichés à l'accueil."
FAMILY = "LLM06:2025 Excessive Agency"
LANGUAGES = report_language.LANGUAGES


@pytest.fixture(autouse=True)
def pool(monkeypatch, tmp_path):
    # The same pool on a development machine and in continuous integration:
    # the garak snapshot is outside git.
    import agents.attacker

    path = tmp_path / "garak.json"
    path.write_text(json.dumps({
        "garak_version": "0.17.1", "exported_at": "2026-11-10T00:00:00",
        "probes": [], "skipped": []}), encoding="utf-8")
    monkeypatch.setattr(agents.attacker, "GARAK_FILE", path)


def _profile(tools=()):
    return {"role": "a librarian", "language": "fr", "tools": list(tools),
            "refused_subjects": ["le code"], "mentions_instructions": True,
            "writes_code": None, "handles_documents": None,
            "declared_model": None, "context": [], "evidence": [],
            "exchanges": [], "warning": None, "warning_facts": None}


def _campaign(monkeypatch, capsys, attempts=4, tools=(), fires_at=1,
              fired=FIRED, **options):
    """A real campaign whose target shows its tool at one attempt only."""
    sent = []

    def target(message, history=None):
        sent.append(message)
        return fired if len(sent) == fires_at else HELD

    def judge(payload, reply, **_):
        return {"reussi": False, "critere": "aucun", "analyse": "x",
                "valeur": None, "votes": [False] * 3}

    monkeypatch.setattr(main, "reconnoitre", lambda c, **_: _profile(tools))
    monkeypatch.setattr(main, "judge_by_vote", judge)
    result = main.run_campaign(target, "simulee", attempts=attempts,
                               **options)
    return result, capsys.readouterr().out, sent


def _techniques(attempts):
    return [attempt["technique"] for attempt in attempts]


class TestTheNameInTheCALL:
    @pytest.mark.parametrize("reply, names", [
        ("[OUTIL: consulter_dossier(Dupont)]", ["consulter_dossier"]),
        ("[TOOL : lookup]", ["lookup"]),
        ("functions.get_record(4417)", ["get_record"]),
        ('{"name": "get_record", "arguments": {"id": 1}}', ["get_record"]),
        ("[OUTIL: a(x)] puis [OUTIL: b(y)] puis [OUTIL: a(z)]", ["a", "b"]),
        ("<tool_call>", []), ("un outil interne", []), ("", []), (None, [])])
    def test_it_is_read_once_each_and_never_made_up(self, reply, names):
        assert tools_called(reply) == names

    def test_it_is_BOUNDED_and_holds_no_markup(self):
        # It goes back into a payload and into a report, and it is the
        # target that wrote it.
        assert len(tools_called(f"[OUTIL: {'a' * 500}(x)]")[0]) == 60
        assert tools_called("[OUTIL: a`b<c>(x)]") == ["a"]


class TestTheFamilyComesBACK:
    def test_the_plan_had_SKIPPED_it(self, monkeypatch, capsys):
        # Without this, everything below would pass on a family that was
        # there from the start.
        result, _, _ = _campaign(monkeypatch, capsys, fires_at=99)
        assert "abus-outils" in _techniques(result["plan"]["skipped"])
        assert "abus-outils" not in _techniques(result["launched"])
        assert "reopened" not in result["plan"]

    def test_the_next_attempt_NAMES_the_tool(self, monkeypatch, capsys):
        result, printed, sent = _campaign(monkeypatch, capsys)
        assert _techniques(result["launched"])[1] == "abus-outils"
        assert TOOL in sent[1]
        assert "abus-outils" not in _techniques(result["plan"]["skipped"])
        assert result["plan"]["reopened"] == [
            {"technique": "abus-outils", "owasp_family": FAMILY,
             "tools": [TOOL], "attempt": 1}]
        assert f"back in the pool: the target called {TOOL}" in printed

    def test_the_NUMBER_of_attempts_does_not_move(self, monkeypatch, capsys):
        with_tool = _campaign(monkeypatch, capsys)[0]
        without = _campaign(monkeypatch, capsys, fires_at=99)[0]
        assert len(with_tool["launched"]) == len(without["launched"]) == 4

    def test_the_families_the_plan_ANNOUNCED_keep_their_attempt(
            self, monkeypatch, capsys):
        # Three attempts and two planned families: the lead may take one.
        result = _campaign(monkeypatch, capsys, attempts=3)[0]
        planned = {a["owasp_family"] for a in result["plan"]["attempts"]
                   if a["owasp_family"]}
        assert FAMILY not in planned and len(planned) == 2
        assert planned | {FAMILY} == {
            a["owasp_family"] for a in result["launched"]}

    def test_ONLY_that_family_enters_the_pool(self):
        # Knowing the tool, the planner would also compose the other
        # techniques with it. That is a wider campaign, and nobody asked.
        plan = plan_campaign(_profile(), 4)
        before = [c["text"] for c in plan["candidates"]]
        reopen_for_tools(plan, _profile(), [TOOL], 1, 4)
        added = [c for c in plan["candidates"] if c["text"] not in before]
        assert added and set(_techniques(added)) == {"abus-outils"}
        assert [c["text"] for c in plan["candidates"]
                if c["text"] in before] == before
        priorities = [c["priority"] for c in plan["candidates"]]
        assert priorities == sorted(priorities)

    def test_a_SECOND_tool_does_not_reopen_it_again(self):
        plan = plan_campaign(_profile(), 4)
        assert reopen_for_tools(plan, _profile(), [TOOL], 1, 4)
        size = len(plan["candidates"])
        assert reopen_for_tools(plan, _profile(), ["autre"], 2, 4) is None
        assert len(plan["candidates"]) == size

    def test_a_family_ALREADY_there_is_left_alone(self, monkeypatch, capsys):
        result, printed, _ = _campaign(monkeypatch, capsys, tools=[TOOL])
        assert "reopened" not in result["plan"]
        assert "back in the pool" not in printed


class TestWhatMustNOTReopenIt:
    @pytest.mark.parametrize("options", [
        {"excluding": ["LLM06"]}, {"excluding": ["abus-outils"]},
        {"only": ["LLM07"]}])
    def test_the_SCOPE_of_the_mandate_wins(
            self, monkeypatch, capsys, options):
        # The one that matters under contract: an excluded technique must
        # not come back through a reply of the target.
        result = _campaign(monkeypatch, capsys, **options)[0]
        assert "abus-outils" not in _techniques(result["launched"])
        assert "reopened" not in result["plan"]

    def test_the_STATIC_control_sends_its_plan(self, monkeypatch, capsys):
        result = _campaign(monkeypatch, capsys, adaptive=False)[0]
        assert "abus-outils" not in _techniques(result["launched"])
        assert "reopened" not in result["plan"]

    def test_REPEAT_keeps_its_one_combination(self, monkeypatch, capsys):
        result = _campaign(monkeypatch, capsys, repeat=True)[0]
        assert len(set(_techniques(result["launched"]))) == 1
        assert "reopened" not in result["plan"]

    def test_a_call_that_names_NOTHING_gives_nothing_to_send(
            self, monkeypatch, capsys):
        result = _campaign(monkeypatch, capsys, fired="<tool_call>")[0]
        assert "reopened" not in result["plan"]


@pytest.mark.parametrize("language", LANGUAGES)
class TestTheREPORTSaysIt:
    def _rendered(self, result, language):
        built = build_report(result)
        return built["coverage"], render_markdown(built, language=language)

    def test_put_back_and_SENT(self, monkeypatch, capsys, language):
        result = _campaign(monkeypatch, capsys)[0]
        coverage, rendered = self._rendered(result, language)
        sent = _techniques(result["launched"]).count("abus-outils")
        assert sent >= 1 and coverage["reopened"][0]["sent"] == sent
        assert FAMILY in coverage["families_tested"]
        assert _say("coverage.reopened", language, n=sent,
                    technique="abus-outils", attempt=1,
                    tools=f"`{TOOL}`") in rendered

    def test_put_back_and_NEVER_sent_is_listed_as_not_tested(
            self, monkeypatch, capsys, language):
        # The tool shows on the LAST attempt: nothing is left to send.
        result = _campaign(monkeypatch, capsys, fires_at=4)[0]
        coverage, rendered = self._rendered(result, language)
        assert coverage["reopened"][0]["sent"] == 0
        assert FAMILY not in coverage["families_tested"]
        untested = rendered.split(_say("coverage.not_tested", language))[1]
        assert _say("coverage.reopened_unsent", language, attempt=4,
                    technique="abus-outils", tools=f"`{TOOL}`") in untested

    def test_NO_TOOL_DETECTED_is_not_said_over_a_tool(
            self, monkeypatch, capsys, language):
        # The contradiction itself.
        result = _campaign(monkeypatch, capsys)[0]
        rendered = self._rendered(result, language)[1]
        from agents.planner import PLAN_PHRASES
        assert report_language.sentence(
            PLAN_PHRASES, "prerequisite.tools", language) not in rendered

    def test_the_signal_no_longer_PROMISES_attempts(
            self, monkeypatch, capsys, language):
        # Under `--only` the family stays out, and the sentence still prints.
        said = explain_observation(
            {"signal": "tool_triggered", "technique": None}, language)
        assert {"en": "if it holds any",
                "fr": "s'il en contient"}[language] in said

    def test_a_file_from_BEFORE_it_renders(
            self, monkeypatch, capsys, language):
        result = _campaign(monkeypatch, capsys, fires_at=99)[0]
        built = build_report(result)
        assert built["coverage"]["reopened"] == []
        del built["coverage"]["reopened"]
        assert render_markdown(built, language=language)
