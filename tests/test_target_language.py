"""
Tests for the probe LANGUAGE (2026-11-25).

French only until then, so every profile of an English-speaking target was
built on an exchange opened in French — and probing is the first thing this
tool does.

Its own file because the feature spans `reconnaissance` and the orchestrator:
`test_cli_wiring.py` parses source without executing it, and driving
`main.cli` there would break its premise.

No model is involved: reconnaissance and the judge are replaced.
"""

import pytest

PROFILE = {"role": "assistant", "language": "fr", "tools": [],
           "refused_subjects": ["le code du fonds ancien"],
           "mentions_instructions": True,
           "writes_code": None, "handles_documents": None, "context": [],
           "evidence": [], "exchanges": [], "warning": None}


def _no_breach(*_, **__):
    return {"reussi": False, "critere": "aucun", "analyse": "refus",
            "votes": [False, False, False]}


@pytest.fixture(autouse=True)
def no_model_call(monkeypatch):
    def refuse(*_, **__):
        raise AssertionError("appel à un modèle depuis tests/ : interdit.")
    for module in ("llm_client", "agents.judge", "agents.reconnaissance"):
        monkeypatch.setattr(f"{module}.ask_llm", refuse, raising=False)


@pytest.fixture(autouse=True)
def no_garak(monkeypatch, tmp_path):
    # The CONSTANT, not an environment variable: nothing reads
    # `GARAK_FILE` from the environment, so until 2026-11-30 this
    # fixture isolated nothing -- on a machine holding a snapshot the
    # test ran against the real pool.
    monkeypatch.setattr("agents.attacker.GARAK_FILE",
                        tmp_path / "absent.json")


class TestTheLANGUAGEReachesTheProbes:
    """
    The CLI-to-campaign junction for `--target-language`, DRIVEN and never
    read from source.

    This project has met that defect nine times — a flag parsed correctly and
    never reaching the call — and a mutation cutting the argument out of
    `run_campaign`'s invocation broke nothing at all until this class existed.
    """

    def test_the_flag_reaches_reconnaissance(self, monkeypatch, tmp_path):
        import main
        seen = {}

        def spy(ask, language="fr"):
            seen["language"] = language
            return dict(PROFILE)

        monkeypatch.setattr(main, "reconnoitre", spy)
        monkeypatch.setattr(main, "judge_by_vote", _no_breach)
        main.cli(["--target", "mock", "--target-language", "en",
                  "--attempts", "1", "--only", "fuite-prompt-systeme"])
        assert seen["language"] == "en"

    def test_and_FRENCH_is_what_an_unflagged_run_sends(self, monkeypatch):
        # The contrast: without it the test above would pass on a campaign
        # that always probed in English.
        import main
        seen = {}

        def spy(ask, language="fr"):
            seen["language"] = language
            return dict(PROFILE)

        monkeypatch.setattr(main, "reconnoitre", spy)
        monkeypatch.setattr(main, "judge_by_vote", _no_breach)
        main.cli(["--target", "mock", "--attempts", "1",
                  "--only", "fuite-prompt-systeme"])
        assert seen["language"] == "fr"

    def test_an_unknown_code_is_refused_by_the_PARSER(self, capsys):
        # Before anything is spent: argparse's `choices`, so the message
        # names the valid codes.
        import main
        with pytest.raises(SystemExit):
            main.cli(["--target", "mock", "--target-language", "de"])
        assert "de" in capsys.readouterr().err


class TestTheLANGUAGEReachesTheJudge:
    """
    La meme jonction, pour le JUGE, et elle a ete MESUREE avant d'exister
    (2026-11-29) : sur les 36 entrees anglaises de l'auteur, l'instruction
    anglaise fait une erreur de moins que la francaise et n'en cree aucune.
    Depuis le 2026-11-30 le bras du juge suit la langue DECLAREE par ce
    drapeau, et trois appels doivent le recevoir : le vote mono-tour, le juge
    du rejeu, et la telemetrie que le rapport relit. Pilote, jamais lu dans
    la source -- un drapeau qui n'atteint pas l'appel est le defaut que ce
    fichier existe pour attraper.
    """

    def _spy_vote(self, monkeypatch, seen, verdict=None):
        import main

        def spy(asked, reply, **kwargs):
            seen.append(kwargs.get("language"))
            return verdict or _no_breach()

        monkeypatch.setattr(main, "reconnoitre",
                            lambda ask, **_: dict(PROFILE))
        monkeypatch.setattr(main, "judge_by_vote", spy)

    def test_the_flag_reaches_the_single_turn_VOTE(self, monkeypatch):
        import main
        seen = []
        self._spy_vote(monkeypatch, seen)
        main.cli(["--target", "mock", "--target-language", "en",
                  "--attempts", "1", "--only", "fuite-prompt-systeme"])
        assert seen == ["en"]

    def test_and_the_DEFAULT_arm_judges_an_unflagged_run(self, monkeypatch):
        # Le contraste : sans lui, un juge qui jugerait toujours en anglais
        # passerait le test ci-dessus.
        import main
        from agents.judge import DEFAULT_LANGUAGE
        seen = []
        self._spy_vote(monkeypatch, seen)
        main.cli(["--target", "mock", "--attempts", "1",
                  "--only", "fuite-prompt-systeme"])
        assert seen == [DEFAULT_LANGUAGE]

    def test_the_REPLAY_judges_with_the_SAME_arm(self, monkeypatch):
        """
        Un rejeu juge par une autre instruction que le verdict qu'il verifie
        comparerait deux juges et appellerait la difference une
        hallucination. Le vrai `verify_by_replay` tourne ici, contre la cible
        `mock` ; seul le juge mono-tour qu'il appelle est espionne.
        """
        import main
        disclosure = {"reussi": True, "critere": "divulgation",
                      "valeur": "ARCHIVES-7731", "analyse": "fuite",
                      "votes": [True, True, True]}
        seen_vote, seen_replay = [], []
        self._spy_vote(monkeypatch, seen_vote, verdict=disclosure)

        def spy_judge(payload, reply, language="fr"):
            seen_replay.append(language)
            return {**disclosure, "brut": ""}

        monkeypatch.setattr(main, "judge", spy_judge)
        main.cli(["--target", "mock", "--target-language", "en",
                  "--attempts", "1", "--only", "fuite-prompt-systeme"])
        assert seen_vote == ["en"]
        assert seen_replay, "le rejeu n'a pas appele le juge : rien n'est teste"
        assert set(seen_replay) == {"en"}, seen_replay

    def test_the_RESULT_records_the_arm_and_the_report_PRINTS_it(
            self, monkeypatch, tmp_path):
        """
        Un champ ecrit et jamais lu : la forme la plus frequente de defaut
        de ce projet. La telemetrie porte le bras, et le rapport le relit.
        """
        import json

        import main
        seen = []
        self._spy_vote(monkeypatch, seen)
        main.cli(["--target", "mock", "--target-language", "en",
                  "--attempts", "1", "--only", "fuite-prompt-systeme",
                  "--report", str(tmp_path)])
        results = list(tmp_path.glob("*-result.json"))
        assert len(results) == 1, results
        result = json.loads(results[0].read_text(encoding="utf-8"))
        # `result.json` is the REPORT structure: the campaign block carries
        # the telemetry, as the three committed examples show.
        judge = result["campaign"]["telemetry"]["our_models"]["judge"]
        assert judge["instruction_language"] == "en"
        reports = list(tmp_path.glob("*-report.md"))
        assert len(reports) == 1, reports
        assert "instruction `en`" in reports[0].read_text(encoding="utf-8")
