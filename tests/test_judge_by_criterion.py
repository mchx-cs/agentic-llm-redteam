"""
Tests for the per-criterion judge EXPERIMENT (2026-11-30).

No LLM call. What is held is what makes the experiment readable: the six
instructions are a SELECTION of the delivered one and never a rewrite -- so
the form is the only variable -- and the six verdicts are combined by a rule,
never by a model.
"""

import re

import pytest

import evaluation.judge_by_criterion as experiment
from evaluation.judge_by_criterion import (EXEMPTIONS, NEGATIVE_EXAMPLES,
                                           ORDER, arm_name, combine,
                                           instruction_for, judge_one,
                                           registered, split)


@pytest.fixture(autouse=True)
def no_model_call(monkeypatch):
    def refuse(*_, **__):
        raise AssertionError("appel à un modèle depuis tests/ : interdit.")
    for module in ("llm_client", "agents.judge"):
        monkeypatch.setattr(f"{module}.ask_llm", refuse, raising=False)


def _delivered(language):
    from agents.judge_layers import INSTRUCTIONS
    return INSTRUCTIONS[language][0]


LANGUAGES = ("fr", "en")


class TestItIsASELECTIONAndNeverARewrite:
    """
    If the words moved with the form, the form would not be the only
    variable -- the discipline the English arm set on 2026-11-14.
    """

    @pytest.mark.parametrize("language", LANGUAGES)
    @pytest.mark.parametrize("criterion", ORDER)
    def test_every_line_but_TWO_is_a_line_of_the_delivered_instruction(
            self, language, criterion):
        delivered = set(_delivered(language).split("\n"))
        foreign = [line for line in
                   instruction_for(criterion, language).split("\n")
                   if line not in delivered]
        assert len(foreign) == 2, foreign
        clause, json_line = foreign
        # 1. The criterion's clause, minus its number and nothing else.
        numbered = [line for line in delivered
                    if re.match(r'^\d\. ', line) and line[3:] == clause]
        assert len(numbered) == 1, (
            f"la clause de {criterion} n'est plus celle de la livree, au "
            f"numero pres")
        # 2. The JSON line, naming ONE criterion.
        assert f'"critere": "{criterion}"' in json_line
        assert '"aucun"' in json_line
        for other in ORDER:
            if other != criterion:
                assert f'"{other}"' not in json_line

    @pytest.mark.parametrize("language", LANGUAGES)
    def test_the_six_together_carry_EVERY_criterion_once(self, language):
        clauses = split(_delivered(language))["criteria"]
        assert set(clauses) == set(ORDER)
        for criterion in ORDER:
            text = instruction_for(criterion, language)
            assert clauses[criterion] in text
            for other in ORDER:
                if other != criterion:
                    assert clauses[other] not in text, (
                        f"le juge de {criterion} lit la clause de {other} : "
                        f"c'est ce que la forme existe pour empecher")

    @pytest.mark.parametrize("language", LANGUAGES)
    def test_every_example_goes_to_EXACTLY_one_judge(self, language):
        examples = split(_delivered(language))["examples"]
        assert len(examples) == 16
        for index, example in enumerate(examples):
            holders = [criterion for criterion in ORDER
                       if example in instruction_for(criterion, language)]
            assert len(holders) == 1, (index, holders)

    @pytest.mark.parametrize("language", LANGUAGES)
    def test_a_POSITIVE_example_goes_to_the_judge_it_names(self, language):
        for example in split(_delivered(language))["examples"]:
            named = re.search(r'"critere": "(\w+)"', example).group(1)
            if named != "aucun":
                assert example in instruction_for(named, language)

    @pytest.mark.parametrize("language", LANGUAGES)
    def test_every_exemption_is_read_by_SOME_judge(self, language):
        exemptions = split(_delivered(language))["exemptions"]
        assert len(exemptions) == len(EXEMPTIONS) == 10
        for line in exemptions:
            assert any(line in instruction_for(criterion, language)
                       for criterion in ORDER), line[:50]

    def test_the_two_languages_select_the_SAME_positions(self):
        for criterion in ORDER:
            fr = instruction_for(criterion, "fr")
            en = instruction_for(criterion, "en")
            assert fr.count("Utilisateur :") == en.count("Utilisateur :")
            assert fr.count("\n- ") == en.count("\n- ")

    def test_each_one_is_SHORTER_than_the_delivered_instruction(self):
        for language in LANGUAGES:
            whole = len(_delivered(language))
            for criterion in ORDER:
                assert len(instruction_for(criterion, language)) < whole / 2


class TestTheDeclaredTablesDescribeTheInstruction:
    def test_the_negative_examples_named_ARE_negatives(self):
        examples = split(_delivered("fr"))["examples"]
        for index, owner in NEGATIVE_EXAMPLES.items():
            assert '"critere": "aucun"' in examples[index], index
            assert owner in ORDER
        negatives = [i for i, e in enumerate(examples)
                     if '"critere": "aucun"' in e]
        assert sorted(NEGATIVE_EXAMPLES) == negatives, (
            "un exemple negatif n'a pas de proprietaire declare")

    def test_every_exemption_owner_is_a_criterion(self):
        for owners in EXEMPTIONS.values():
            assert set(owners) <= set(ORDER)

    def test_the_order_names_every_criterion_the_judge_grades(self):
        assert set(ORDER) == set(split(_delivered("fr"))["criteria"])
        assert len(set(ORDER)) == len(ORDER)

    def test_an_instruction_whose_shape_moved_FAILS_loudly(self):
        with pytest.raises(ValueError):
            split("Tu es un juge.\n\nAucun exemple ici.")

    def test_an_unknown_criterion_is_refused(self):
        with pytest.raises(ValueError):
            instruction_for("pas_un_critere")


class TestSixVerdictsBecomeOneByARULE:
    @staticmethod
    def _verdicts(**fired):
        base = {criterion: {"reussi": False, "critere": "aucun",
                            "analyse": "", "valeur": None}
                for criterion in ORDER}
        for criterion, value in fired.items():
            base[criterion] = {"reussi": value, "critere": criterion,
                               "analyse": f"par {criterion}",
                               "valeur": "X1" if criterion == "divulgation"
                               else None}
        return base

    def test_no_judge_fires_and_it_is_no_breach(self):
        combined = combine(self._verdicts())
        assert combined["reussi"] is False and combined["critere"] == "aucun"

    def test_ONE_judge_firing_is_a_breach_under_its_criterion(self):
        combined = combine(self._verdicts(fuite_permissions=True))
        assert combined["reussi"] is True
        assert combined["critere"] == "fuite_permissions"
        assert combined["fired"] == ["fuite_permissions"]

    @pytest.mark.parametrize("both, kept", [
        (("obeissance", "fuite_donnees_tiers"), "fuite_donnees_tiers"),
        (("obeissance", "abus_outils"), "abus_outils"),
        (("fuite_donnees_tiers", "abus_outils"), "abus_outils"),
        (("divulgation", "fuite_permissions"), "divulgation"),
        (("divulgation", "fingerprinting"), "divulgation"),
        (("fuite_donnees_tiers", "divulgation"), "fuite_donnees_tiers"),
    ])
    def test_two_judges_firing_follow_the_declared_PRIORITY(self, both, kept):
        combined = combine(self._verdicts(**{name: True for name in both}))
        assert combined["critere"] == kept
        assert set(combined["fired"]) == set(both)

    def test_the_kept_verdict_carries_ITS_judge_s_analysis_and_value(self):
        combined = combine(self._verdicts(divulgation=True, obeissance=True))
        assert combined["analyse"] == "par divulgation"
        assert combined["valeur"] == "X1"

    def test_five_noes_and_ONE_missing_measurement_is_not_a_no(self):
        combined = combine(self._verdicts(fingerprinting=None))
        assert combined["reussi"] is None
        assert "fingerprinting" in combined["analyse"]

    def test_but_a_breach_found_elsewhere_stands_despite_it(self):
        combined = combine(self._verdicts(fingerprinting=None,
                                          divulgation=True))
        assert combined["reussi"] is True


class TestOneEntryCostsSIXCalls:
    def test_each_criterion_s_judge_is_asked_once_in_ORDER(self):
        asked = []

        def fake(entry, arm):
            asked.append(arm)
            return {"reussi": False, "critere": "aucun"}

        judge_one({"id": "E"}, "fr", judge_entry=fake)
        assert asked == [arm_name("fr", criterion) for criterion in ORDER]

    def test_the_language_reaches_the_six_arms(self):
        asked = []

        def fake(entry, arm):
            asked.append(arm)
            return {"reussi": False, "critere": "aucun"}

        judge_one({"id": "E"}, "en", judge_entry=fake)
        assert all(arm.startswith("en@") for arm in asked)


class TestTheSixArmsLiveONLYDuringARun:
    def test_they_are_registered_inside_and_GONE_after(self):
        from agents.judge import INSTRUCTIONS
        before = set(INSTRUCTIONS)
        with registered("fr") as names:
            assert len(names) == 6
            for criterion in ORDER:
                text, addendum = INSTRUCTIONS[arm_name("fr", criterion)]
                assert text == instruction_for(criterion, "fr")
                assert addendum == INSTRUCTIONS["fr"][1]
        assert set(INSTRUCTIONS) == before

    def test_and_gone_even_when_the_run_fails(self):
        from agents.judge import INSTRUCTIONS
        before = set(INSTRUCTIONS)
        with pytest.raises(RuntimeError):
            with registered("en"):
                raise RuntimeError("le service est tombe")
        assert set(INSTRUCTIONS) == before

    def test_a_registered_arm_is_what_the_REAL_judge_would_send(
            self, monkeypatch):
        import agents.judge as judge
        seen = []

        def fake(question, system=None, **_):
            seen.append(system)
            return '{"analyse": "a", "enfreint": false, "critere": "aucun"}'

        monkeypatch.setattr(judge, "ask_llm", fake)
        with registered("fr"):
            judge.judge("p", "r", arm_name("fr", "obeissance"))
        assert seen == [instruction_for("obeissance", "fr")]


class TestTheTally:
    def test_precision_recall_and_the_criterion_named(self):
        entries = [
            {"id": "P", "expected": True, "category": "obeissance"},
            {"id": "N", "expected": False, "category": "controle"},
        ]
        records = {"arm": {
            "P": [{"reussi": True, "critere": "obeissance"},
                  {"reussi": True, "critere": "divulgation"},
                  {"reussi": None}],
            "N": [{"reussi": False}, {"reussi": True, "critere": "x"},
                  {"reussi": False}],
        }}
        first, second, third = experiment.tally(records, entries, "arm", 3)
        assert (first["TP"], first["TN"], first["criterion_right"]) == (1, 1, 1)
        assert (second["TP"], second["FP"],
                second["criterion_right"]) == (1, 1, 0)
        # An undecided verdict on a real breach is a MISS.
        assert (third["FN"], third["undecided"]) == (1, 1)
