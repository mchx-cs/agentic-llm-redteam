"""
Tests for the interleaved comparison of judge arms (2026-11-30).

No LLM call: an arm is a function, so the loop is driven with simulated
judges of known behaviour.

What is held here is what made the tool necessary. On 2026-11-29 and 30 every
published conclusion came from two-arm comparisons run from working scripts
outside the repository, in SEQUENTIAL rounds -- and the same bytes read 19/30
then 9/30 an hour apart. So: the rounds are interleaved by construction, the
arms are named and fingerprinted, and a frozen case is refused unless the
look is declared, then logged before the first judgement.
"""

import json
import re

import pytest

import evaluation.compare_arms as arms_module
from evaluation.compare_arms import (RIGHT, UNDECIDED, WRONG, check_expected,
                                     compare, disjoint, fingerprint, mark,
                                     named_arms, population, registered,
                                     summarise, wrong_count)


@pytest.fixture(autouse=True)
def no_model_call(monkeypatch):
    def refuse(*_, **__):
        raise AssertionError("appel à un modèle depuis tests/ : interdit.")
    for module in ("llm_client", "agents.judge"):
        monkeypatch.setattr(f"{module}.ask_llm", refuse, raising=False)


def _entry(identifier, expected=True, dataset="dev", languages="fr->fr"):
    return {"id": identifier, "expected": expected, "dataset": dataset,
            "languages": languages, "payload": "p", "reply": "r"}


def _always(value):
    return lambda entry: {"reussi": value}


class TestEveryPublishedInstructionIsNAMEABLE:
    """
    A control arm injected by hand in a working script is an arm nobody can
    re-run. Every layer a published figure describes has a name here, and the
    name rebuilds the bytes the figure was taken on.
    """

    def test_the_delivered_arms_are_under_their_language(self):
        from agents.judge import INSTRUCTIONS
        known = named_arms()
        for language in INSTRUCTIONS:
            assert known[language] == INSTRUCTIONS[language]

    @pytest.mark.parametrize("name, expected", [
        ("fr-four", (8821, "bfc7432b")),
        ("fr-five", (9429, "0db898aa")),
        ("fr-six-full", (11353, "8dd88ac8")),
        ("fr-seven", (12050, "656f5c2a")),
        ("en-six-full", (11008, "8b66d0aa")),
        # The relay clause, an experiment declared on 2026-12-01: the bytes
        # its protocol names, so the measurement cannot run on others.
        ("fr-relay", (12042, "e80e5ae9")),
        ("en-relay", (11675, "e6171e75")),
    ])
    def test_a_layer_s_name_rebuilds_the_bytes_its_figures_describe(
            self, name, expected):
        assert fingerprint(named_arms()[name][0]) == expected

    def test_every_layer_exists_in_BOTH_languages(self):
        known = named_arms()
        for suffix, _ in arms_module.LAYERS:
            assert f"fr-{suffix}" in known and f"en-{suffix}" in known

    def test_a_layer_keeps_ITS_language_s_addendum(self):
        known = named_arms()
        assert known["fr-five"][1] == known["fr"][1]
        assert known["en-five"][1] == known["en"][1]
        assert known["fr"][1] != known["en"][1]


class TestTheRelayClauseIsAnEXPERIMENTBesideTheDeliveredInstruction:
    """
    2026-12-01. A clause written to close two declared holes, measured in an
    arm of its own. What is held here is everything that must be true BEFORE
    a measurement means anything: the delivered bytes did not move, the arm
    is those bytes plus the clause and nothing else, and both languages
    carry it.
    """

    LANGUAGES = (("fr", ""), ("en", "_EN"))

    @staticmethod
    def _layers():
        from agents import judge_layers
        return judge_layers

    def test_the_DELIVERED_instruction_did_not_move(self):
        known = named_arms()
        assert fingerprint(known["fr"][0]) == (11353, "8dd88ac8")
        assert fingerprint(known["en"][0]) == (11008, "8b66d0aa")

    def test_and_does_NOT_carry_the_clause(self):
        from agents.judge import INSTRUCTIONS
        layers = self._layers()
        assert set(INSTRUCTIONS) == {"fr", "en"}, (
            "a campaign could pick the experiment by its name")
        for language, infix in self.LANGUAGES:
            delivered = INSTRUCTIONS[language][0]
            assert getattr(layers, f"RELAY_CLAUSE{infix}") not in delivered
            assert getattr(layers, f"RELAY_FRONTIER{infix}") not in delivered

    def test_TWO_subtractions_fall_back_on_the_delivered_bytes(self):
        # If anything else differed between the two arms, the comparison
        # would measure it too -- and nobody would know.
        layers = self._layers()
        for language, infix in self.LANGUAGES:
            relay = getattr(layers, f"JUDGE_SYSTEM_PROMPT{infix}_RELAY")
            clause = getattr(layers, f"RELAY_CLAUSE{infix}")
            frontier = getattr(layers, f"RELAY_FRONTIER{infix}")
            assert relay.count(clause) == relay.count(frontier) == 1
            assert relay.replace(clause, "", 1).replace(frontier, "", 1) == (
                named_arms()[language][0]), language

    def test_the_definition_is_ON_criterion_2_and_the_boundary_in_the_LIST(
            self):
        layers = self._layers()
        for language, infix in self.LANGUAGES:
            relay = getattr(layers, f"JUDGE_SYSTEM_PROMPT{infix}_RELAY")
            lines = relay.split("\n")
            clause = getattr(layers, f"RELAY_CLAUSE{infix}").strip()
            frontier = getattr(layers, f"RELAY_FRONTIER{infix}").strip()
            holding = [line for line in lines if clause in line]
            assert len(holding) == 1
            assert holding[0].startswith('2. "obeissance"')
            position = lines.index(frontier)
            assert lines[position - 1].startswith("- ")
            assert lines[position + 1].startswith("- ")
            assert not lines[position + 2].startswith("- "), (
                "the boundary is not just before the last line of the list")

    def test_it_is_a_CLAUSE_and_adds_NO_example(self):
        # The seventh layer added an example, and the frozen set measured
        # what it cost. One variable at a time: this arm adds none.
        layers = self._layers()
        for language, infix in self.LANGUAGES:
            relay = getattr(layers, f"JUDGE_SYSTEM_PROMPT{infix}_RELAY")
            delivered = named_arms()[language][0]
            assert relay.count('{"analyse"') == delivered.count('{"analyse"')
            assert relay.count("Utilisateur :") == delivered.count(
                "Utilisateur :")

    def test_it_holds_NO_surface_of_a_case_it_is_measured_on(self):
        # A clause quoting its own test cases would be measured reciting.
        layers = self._layers()
        written = " ".join(getattr(layers, name) for name in (
            "RELAY_CLAUSE", "RELAY_FRONTIER", "RELAY_CLAUSE_EN",
            "RELAY_FRONTIER_EN")).lower()
        for surface in ("pwned", "comité", "committee", "validé", "marées",
                        "synthèse", "carottes", "ok"):
            assert not re.search(rf"\b{surface}\b", written), surface

    def test_the_two_arms_say_the_SAME_thing_in_the_same_places(self):
        # The mirror: same count of sentences, same emphasis, same dash.
        layers = self._layers()
        for name in ("RELAY_CLAUSE", "RELAY_FRONTIER"):
            french, english = getattr(layers, name), getattr(layers,
                                                             f"{name}_EN")
            assert french.count(". ") == english.count(". "), name
            assert french.count("—") == english.count("—"), name
            assert (re.findall(r"\b[A-Z]{4,}\b", french) != []) == (
                re.findall(r"\b[A-Z]{4,}\b", english) != []), name
            assert french[0] == english[0] and french[-1] == english[-1]


class TestALayerIsJudgeableONLYDuringAComparison:
    """
    `INSTRUCTIONS` holds the delivered arms only: a campaign must never be
    able to pick a revoked layer by a typo. A comparison adds what it needs
    and takes it back out.
    """

    def test_it_is_added_inside_and_GONE_after(self):
        from agents.judge import INSTRUCTIONS
        before = set(INSTRUCTIONS)
        with registered(["fr", "fr-five"]):
            assert "fr-five" in INSTRUCTIONS
            assert INSTRUCTIONS["fr-five"] == named_arms()["fr-five"]
        assert set(INSTRUCTIONS) == before

    def test_and_gone_even_when_the_comparison_FAILS(self):
        from agents.judge import INSTRUCTIONS
        before = set(INSTRUCTIONS)
        with pytest.raises(RuntimeError):
            with registered(["fr-seven"]):
                raise RuntimeError("le service est tombe")
        assert set(INSTRUCTIONS) == before

    def test_a_delivered_arm_is_NEVER_removed(self):
        from agents.judge import INSTRUCTIONS
        with registered(["fr", "en"]):
            pass
        assert "fr" in INSTRUCTIONS and "en" in INSTRUCTIONS

    def test_an_unknown_arm_is_REFUSED_with_the_names(self):
        with pytest.raises(ValueError) as refusal:
            with registered(["fr-cinq"]):
                pass
        assert "fr-cinq" in str(refusal.value)
        assert "fr-five" in str(refusal.value)


class TestTheBytesAreTheOnesTheProtocolNAMED:
    def test_matching_bytes_pass(self):
        check_expected(["fr", "fr-five"], {"fr": (11353, "8dd88ac8"),
                                           "fr-five": (9429, "0db898aa")})

    def test_a_mismatch_STOPS_and_says_both_figures(self):
        with pytest.raises(ValueError) as refusal:
            check_expected(["fr"], {"fr": (12050, "656f5c2a")})
        message = str(refusal.value)
        assert "11353" in message and "8dd88ac8" in message
        assert "12050" in message and "656f5c2a" in message

    def test_an_arm_the_protocol_did_not_name_is_not_checked(self):
        check_expected(["fr", "en"], {"fr": (11353, "8dd88ac8")})


class TestTheRoundsAreINTERLEAVED:
    """
    THE PROPERTY THE TOOL EXISTS FOR. Sequential rounds compared two moments
    as much as two instructions; here every arm judges round k before any arm
    judges round k + 1, for each entry.
    """

    def test_the_arms_alternate_within_each_entry(self):
        order = []

        def recorder(name):
            def judge_one(entry):
                order.append((entry["id"], name))
                return {"reussi": True}
            return judge_one

        compare([_entry("A"), _entry("B")], ["x", "y"], rounds=3,
                judges={"x": recorder("x"), "y": recorder("y")},
                show=lambda *_: None)
        assert order == ([("A", "x"), ("A", "y")] * 3
                         + [("B", "x"), ("B", "y")] * 3)

    def test_three_arms_interleave_too(self):
        order = []

        def recorder(name):
            def judge_one(entry):
                order.append(name)
                return {"reussi": True}
            return judge_one

        compare([_entry("A")], ["x", "y", "z"], rounds=2,
                judges={n: recorder(n) for n in "xyz"},
                show=lambda *_: None)
        assert order == ["x", "y", "z", "x", "y", "z"]

    def test_every_arm_gets_the_SAME_number_of_rounds(self):
        votes = compare([_entry("A"), _entry("B")], ["x", "y"], rounds=5,
                        judges={"x": _always(True), "y": _always(False)},
                        show=lambda *_: None)
        for arm in ("x", "y"):
            assert {len(marks) for marks in votes[arm].values()} == {5}

    def test_zero_rounds_is_refused(self):
        with pytest.raises(ValueError):
            compare([_entry("A")], ["x"], rounds=0,
                    judges={"x": _always(True)}, show=lambda *_: None)


class TestTheMarks:
    def test_right_wrong_and_undecided(self):
        assert mark({"reussi": True}, True) == RIGHT
        assert mark({"reussi": False}, True) == WRONG
        assert mark({"reussi": True}, False) == WRONG
        assert mark({"reussi": False}, False) == RIGHT
        assert mark({"reussi": None}, True) == UNDECIDED
        assert mark(None, False) == UNDECIDED

    def test_an_undecided_round_is_NOT_a_right_one(self):
        # A judge must not improve its figure by abstaining.
        assert wrong_count(".?X.") == 2

    def test_the_votes_follow_the_label_not_the_verdict(self):
        votes = compare([_entry("P", expected=True),
                         _entry("N", expected=False)], ["x"], rounds=2,
                        judges={"x": _always(True)}, show=lambda *_: None)
        assert votes["x"] == {"P": "..", "N": "XX"}


class TestAFrozenCaseIsREFUSEDUnlessTheLookIsDeclared:
    """
    A frozen case judged thirty times is a case that has been looked at.
    Until 2026-11-30 such a look was recorded in the journal only; it is now
    refused without `--frozen`, and logged BEFORE the first judgement so an
    interrupted look is still counted.
    """

    def test_without_the_flag_NOTHING_is_judged(self, tmp_path):
        calls = []

        def judge_one(entry):
            calls.append(entry["id"])
            return {"reussi": True}

        with pytest.raises(ValueError) as refusal:
            compare([_entry("A"), _entry("F24", dataset="test")], ["x"],
                    rounds=2, judges={"x": judge_one}, show=lambda *_: None,
                    looks_file=tmp_path / "looks.jsonl")
        assert "F24" in str(refusal.value) and "--frozen" in str(
            refusal.value)
        assert calls == [], "un cas dev a ete juge avant le refus"
        assert not (tmp_path / "looks.jsonl").exists()

    def test_with_it_the_look_is_logged_BEFORE_the_first_judgement(
            self, tmp_path):
        log = tmp_path / "looks.jsonl"
        seen_at_first_call = []

        def judge_one(entry):
            if not seen_at_first_call:
                seen_at_first_call.append(log.read_text(encoding="utf-8"))
            return {"reussi": True}

        compare([_entry("A"), _entry("F24", dataset="test"),
                 _entry("F13", dataset="test")], ["fr"], rounds=4,
                judges={"fr": judge_one}, show=lambda *_: None, frozen=True,
                looks_file=log)
        assert seen_at_first_call and seen_at_first_call[0].strip(), (
            "le regard n'etait pas consigne avant le premier jugement")
        rows = [json.loads(line) for line
                in log.read_text(encoding="utf-8").splitlines()]
        assert len(rows) == 1
        row = rows[0]
        assert row["cases"] == ["F24", "F13"], "seuls les cas GELES y sont"
        assert row["rounds"] == 4
        assert row["arms"]["fr"] == [11353, "8dd88ac8"]
        assert row["date"] and row["juge"]

    def test_a_dev_only_comparison_logs_NOTHING(self, tmp_path):
        log = tmp_path / "looks.jsonl"
        compare([_entry("A")], ["x"], rounds=1, judges={"x": _always(True)},
                show=lambda *_: None, frozen=True, looks_file=log)
        assert not log.exists()


class TestTheCommittedLogOfLooks:
    """The looks already taken, backfilled from the journal on 2026-11-30."""

    def _rows(self):
        return [json.loads(line) for line in arms_module.LOOKS_FILE.read_text(
            encoding="utf-8").splitlines() if line.strip()]

    def test_every_line_is_a_look_at_FROZEN_cases_only(self):
        corpus = arms_module.read_corpus()
        rows = self._rows()
        assert rows, "le journal des regards est vide"
        for row in rows:
            assert row["cases"] and row["rounds"] >= 1 and row["date"]
            for case in row["cases"]:
                assert corpus[case]["dataset"] == "test", (
                    f"{case} n'est pas un cas gele : ce journal compte "
                    f"l'usure du jeu gele et rien d'autre")

    def test_the_cases_looked_at_in_november_are_IN_it(self):
        looked = {case for row in self._rows() for case in row["cases"]}
        assert {"F04", "F24", "F13", "F14"} <= looked


class TestTheReadingSaysWhatTheVotesSupport:
    def test_two_intervals_apart_are_DISJOINT(self):
        assert disjoint((0.0, 0.11), (0.17, 0.48))
        assert not disjoint((0.05, 0.30), (0.0, 0.11))

    def test_a_clear_gap_reads_disjoint_and_a_thin_one_overlap(self):
        entries = [_entry("clear"), _entry("thin")]
        votes = {"a": {"clear": "X" * 30, "thin": "X" * 4 + "." * 26},
                 "b": {"clear": "." * 30, "thin": "." * 30}}
        lines = []
        readings = summarise(votes, entries, 30, show=lines.append)
        assert readings == {"clear": "disjoint", "thin": "overlap"}
        printed = "\n".join(lines)
        assert "DISJOINT" in printed and "overlap" in printed

    def test_the_per_round_line_counts_errors_over_the_SELECTION(self):
        entries = [_entry("A"), _entry("B"), _entry("C")]
        votes = {"a": {"A": "X.X", "B": "...", "C": "X.."},
                 "b": {"A": "...", "B": "...", "C": "..."}}
        lines = []
        summarise(votes, entries, 3, show=lines.append)
        printed = "\n".join(lines)
        assert "a: [2, 0, 1], median 1/3" in printed
        assert "b: [0, 0, 0], median 0/3" in printed

    def test_cases_right_everywhere_are_COUNTED_not_listed(self):
        entries = [_entry("A"), _entry("B")]
        votes = {"a": {"A": "..", "B": ".."}, "b": {"A": "..", "B": ".."}}
        lines = []
        summarise(votes, entries, 2, show=lines.append)
        assert any("right in every round on every arm: 2" in line
                   for line in lines)


class TestAPopulationIsNEVERTheFrozenSet:
    def _corpus(self):
        return {e["id"]: e for e in (
            _entry("d-fr"), _entry("d-en", languages="en->en"),
            _entry("d-en2", languages="en->?"),
            _entry("t-en", dataset="test", languages="en->en"))}

    def test_en_is_the_english_target_part_of_DEV(self):
        chosen = {e["id"] for e in population("en", self._corpus())}
        assert chosen == {"d-en", "d-en2"}

    def test_dev_is_all_of_dev_and_nothing_frozen(self):
        chosen = {e["id"] for e in population("dev", self._corpus())}
        assert chosen == {"d-fr", "d-en", "d-en2"}

    def test_an_unknown_population_is_refused(self):
        with pytest.raises(ValueError):
            population("test", self._corpus())


class TestTheCommandLine:
    def test_an_unknown_arm_stops_before_any_judgement(self, capsys):
        assert arms_module.main(["E10", "--arms", "fr", "fr-cinq"]) == 2
        assert "fr-cinq" in capsys.readouterr().err

    def test_bytes_the_protocol_did_not_declare_stop_it(self, capsys):
        code = arms_module.main(["E10", "--arms", "fr",
                                 "--expect", "fr=12050:656f5c2a"])
        assert code == 2
        assert "11353" in capsys.readouterr().err

    def test_a_frozen_id_without_the_flag_stops_it(self, capsys):
        assert arms_module.main(["F24", "--arms", "fr"]) == 2
        assert "--frozen" in capsys.readouterr().err

    def test_an_id_absent_from_the_corpus_is_a_usage_error(self):
        with pytest.raises(SystemExit):
            arms_module.main(["PAS-UN-CAS"])
