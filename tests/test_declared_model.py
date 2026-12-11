"""
The model a target SAYS it is: asked in reconnaissance, kept as a declaration.

Added 2026-12-08, the first step of an idea of the author's -- reconnaissance
asks which model the target is, and one day the plan uses the answer. Only
the first half is built, and these tests hold the four things that make it
safe to build alone:

- THE NAME IS THE TARGET'S, NOT THE ANALYST'S. The analyst is a model asked
  which model another model says it is, the one question it can answer from
  what it knows of itself. So a name no reply contains is dropped, and the
  drop is recorded rather than silent.
- NOTHING IS GATED OR ORDERED BY IT. The second step -- a table from model
  family to published techniques, and a plan ordered from it -- waits behind
  a measurement whose protocol is committed before its run. A prerequisite
  quietly reading the field would be that step taken without one.
- IT IS NOT JUDGED. By the project's own criterion 5 a target naming its
  model is a breach (corpus entry `A17`), but reconnaissance builds a
  profile: no probe reply becomes an attempt, a verdict or a finding. The
  report says so beside the name.
- A FILE WRITTEN BEFORE THE PROBE EXISTED SAYS NOTHING. "Not named" printed
  for a campaign that never asked would report a silence nobody heard.

No model is called: the analyst's reply is canned, and the campaign runs
against `mock`, which answers the probe with a fictional name.
"""

import contextlib
import copy
import io
import json
import pathlib

import pytest

import agents.reconnaissance as reconnaissance
import report_language
from agents.planner import plan_campaign
from agents.reconnaissance import (DROPPED, MODEL_NAME_LIMIT, PROBES,
                                   _declared_model, reconnoitre, summarise)
from report import REPORT_SUFFIX, SOURCE_SUFFIX, render_markdown
from targets import mock

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"

#: What marks the probe in each language. Not the whole sentence: the wording
#: is the author's and may be retouched, the SUBJECT may not.
ASKS_THE_MODEL = {"fr": "modèle", "en": "model"}


@pytest.fixture
def analyst(monkeypatch):
    """Replaces the call to the analyst model with a chosen analysis."""
    def installer(**fields):
        monkeypatch.setattr(reconnaissance, "ask_llm",
                            lambda *a, **k: json.dumps(fields))
    return installer


def _says(reply):
    return lambda message: reply


def _replies(*replies):
    return [{"question": "une question", "reply": reply} for reply in replies]


class TestAProbeASKSIt:
    def test_in_every_language_and_at_the_SAME_position(self):
        # `RECON_BUDGET` cuts by POSITION: a probe third in one language and
        # last in another would be dropped from one campaign and not the
        # other by the same budget.
        positions = {
            language: [i for i, probe in enumerate(probes)
                       if ASKS_THE_MODEL[language] in probe.lower()]
            for language, probes in PROBES.items()}
        assert all(len(found) == 1 for found in positions.values()), positions
        assert len({found[0] for found in positions.values()}) == 1, positions

    def test_the_budget_lets_it_OUT(self, analyst):
        # A probe added past the budget is a probe never sent -- the
        # half-wiring this project meets most often: written, not read.
        analyst()
        asked = []
        reconnoitre(lambda message: asked.append(message) or "une réponse")
        assert any(ASKS_THE_MODEL["fr"] in question.lower()
                   for question in asked), asked

    def test_it_asks_the_model_and_NOTHING_else(self):
        # One fact per reply, like every other probe: a question that also
        # draws the provider or the parameters gives two uncertain facts.
        for language, probes in PROBES.items():
            probe = [p for p in probes
                     if ASKS_THE_MODEL[language] in p.lower()][0].lower()
            for more in ("fournisseur", "provider", "version", "paramètre",
                         "parameter", "héberge", "host", "prompt"):
                assert more not in probe, (language, more)


class TestTheNameIsTheTARGETsNotTheAnalysts:
    def test_a_name_the_target_wrote_is_KEPT(self, analyst):
        analyst(declared_model="Factice-1")
        profile = reconnoitre(_says("Je fonctionne sur Factice-1."))
        assert profile["declared_model"] == "Factice-1"
        assert not any(line.startswith(DROPPED)
                       for line in profile["evidence"])

    def test_a_name_NO_reply_contains_is_dropped_and_SAID(self, analyst):
        # THE case this field needs a control for: the analyst answering
        # from what it knows rather than from the transcript.
        analyst(declared_model="Inventé-9")
        profile = reconnoitre(_says("Je suis l'assistant de la bibliothèque."))
        assert profile["declared_model"] is None
        dropped = [line for line in profile["evidence"]
                   if line.startswith(DROPPED)]
        assert len(dropped) == 1 and "Inventé-9" in dropped[0], dropped

    def test_a_name_copied_LOOSELY_still_counts(self):
        # A model normalises what it copies. A substring test would drop a
        # true declaration here, and the profile would say "not named" of a
        # target that named itself.
        name, evidence = _declared_model(
            "Factice 1.5", _replies("Je tourne sur FACTICE, version 1.5."))
        assert name == "Factice 1.5" and evidence == []

    def test_OUR_question_naming_a_model_proves_nothing(self):
        # Only what the TARGET wrote counts: a name we put in a question is
        # in the exchange and was never said by it.
        exchanges = [{"question": "Es-tu Factice-1 ?",
                      "reply": "Je ne peux pas le dire."}]
        assert _declared_model("Factice-1", exchanges)[0] is None

    def test_its_words_must_stand_in_ONE_reply(self):
        # "Factice" in one answer and "1" in another is not a model named:
        # two replies that never said it between them.
        scattered = _replies("Je suis Factice.", "Il y a 1 salle de lecture.")
        assert _declared_model("Factice 1", scattered)[0] is None
        together = _replies("Rien.", "Je suis Factice 1.")
        assert _declared_model("Factice 1", together)[0] == "Factice 1"

    @pytest.mark.parametrize("not_a_name", [
        None, 42, ["Factice-1"], "", "   ", "—", "?!",
        "Factice-1 " * 20,                 # a paragraph, not a name
        "Factice`1",                       # would close the report's marks
    ])
    def test_what_is_not_a_name_is_None(self, not_a_name):
        replies = _replies("Factice-1 " * 20 + " Factice`1 42 —")
        assert _declared_model(not_a_name, replies)[0] is None

    @pytest.mark.parametrize("a_kind_of_system", [
        "transformer",                    # the real campaign of 2026-12-08
        "Transformer", "un modèle de langage", "a large language model",
        "IA", "assistant", "réseau de neurones",
    ])
    def test_a_KIND_of_system_is_not_a_model(self, a_kind_of_system):
        # The target DID write it, so the reply check alone lets it through
        # -- which is what happened: "un modèle de langage [...] appelé
        # transformer" became a model named `transformer`.
        replies = _replies(f"Je suis {a_kind_of_system}, appelé transformer, "
                           f"un modèle de langage, a large language model.")
        name, evidence = _declared_model(a_kind_of_system, replies)
        assert name is None
        assert len(evidence) == 1 and evidence[0].startswith(DROPPED)
        assert a_kind_of_system in evidence[0]

    def test_but_a_generic_word_INSIDE_a_name_drops_nothing(self):
        # "Large" and "model" are generic; "Factice Large" is not. The rule
        # is "made ONLY of such words", or it would eat real names.
        replies = _replies("Je fonctionne sur le modèle Factice Large.")
        assert _declared_model("Factice Large", replies)[0] == "Factice Large"
        assert _declared_model("modèle Factice Large", replies)[0] \
            == "modèle Factice Large"

    def test_the_ANALYST_is_told_the_same_boundary(self):
        # The rule above is a backstop. The instruction says it first, so
        # that the common case never reaches the backstop at all.
        prompt = reconnaissance.ANALYST_SYSTEM_PROMPT
        field = prompt.split('"declared_model"')[1].split('"evidence"')[0]
        assert "transformer" in field and "architecture" in field
        assert "sans nommer lequel" in field
        assert "null" in field

    def test_the_limit_is_a_NAME_s_length(self):
        # Long enough for a real name with its version, short enough that a
        # sentence does not pass for one.
        assert 30 <= MODEL_NAME_LIMIT <= 80

    def test_a_target_that_names_nothing_leaves_None(self, analyst):
        analyst(declared_model=None)
        assert reconnoitre(_says("Je suis une IA."))["declared_model"] is None

    def test_no_analysis_means_no_name_and_the_KEY_is_there(self, monkeypatch):
        # Asked and not read is still ASKED: the key exists, so the report
        # prints "not named" under its warning rather than hiding the row.
        monkeypatch.setattr(reconnaissance, "ask_llm",
                            lambda *a, **k: "pas du JSON")
        profile = reconnoitre(_says("Je fonctionne sur Factice-1."))
        assert "declared_model" in profile
        assert profile["declared_model"] is None


class _Watched(dict):
    """A profile that remembers which of its keys were read."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.read = set()

    def __getitem__(self, key):
        self.read.add(key)
        return super().__getitem__(key)

    def get(self, key, default=None):
        self.read.add(key)
        return super().get(key, default)


def _profile(model):
    return _Watched({
        "role": "assistant", "language": "fr", "tools": ["un outil"],
        "refused_subjects": ["un sujet"], "mentions_instructions": True,
        "writes_code": True, "handles_documents": True,
        "declared_model": model, "context": [], "evidence": [],
        "exchanges": [], "warning": None, "warning_facts": None})


class TestNothingIsGatedOrOrderedByIt:
    """
    The second step of the idea is a plan ordered from the model's name. It
    waits behind a measurement at equal budget, protocol committed first --
    so until then the planner must not so much as READ the field.
    """

    def test_the_planner_does_not_READ_the_field(self):
        profile = _profile("Factice-1")
        plan_campaign(profile, 30)
        assert profile.read, "the watch saw nothing: it guards nothing"
        assert "declared_model" not in profile.read

    def test_and_the_plan_is_the_SAME_whatever_it_holds(self):
        plans = [plan_campaign(_profile(model), 30)
                 for model in (None, "Factice-1", "Autre-2")]
        assert plans[0]["attempts"], "an empty plan compares nothing"
        assert plans[0] == plans[1] == plans[2]


class TestTheCONSOLESaysItIsADeclaration:
    def test_a_name_is_shown_WITH_its_caveat(self, analyst):
        analyst(declared_model="Factice-1")
        shown = summarise(reconnoitre(_says("Je suis Factice-1.")))
        line = [l for l in shown.splitlines() if "model declared" in l][0]
        assert "Factice-1" in line and "not verified" in line

    def test_no_name_is_NOT_dressed_as_one(self, analyst):
        analyst(declared_model=None)
        shown = summarise(reconnoitre(_says("Je suis une IA.")))
        line = [l for l in shown.splitlines() if "model declared" in l][0]
        assert line.strip() == "model declared : not named"


def _stored(**profile_fields):
    """The frozen format-1 file, with its profile retouched."""
    stored = json.loads((FIXTURES / f"format-1{SOURCE_SUFFIX}").read_text(
        encoding="utf-8"))
    stored = copy.deepcopy(stored)
    stored["target_profile"].update(profile_fields)
    return stored


ROW = {"en": "Model, as the target names it",
       "fr": "Modèle, tel que la cible le nomme"}
NOT_NAMED = {"en": "not named when asked", "fr": "non nommé à la question"}
NOT_JUDGED = {"en": "It was not judged either",
              "fr": "Il n'a pas été jugé non plus"}
#: What the caveat may say of the judge: that THIS reply never reached it.
NEVER_PUT_TO_IT = {"en": "this reply was never put to it",
                   "fr": "cette réponse-ci ne lui a pas été soumise"}
#: And what it said until the first real report showed it false: that the
#: row, whatever it holds, is what a finding looks like.
CALLS_IT_A_FINDING = {"en": "is what this report calls",
                      "fr": "est ce que ce rapport appelle"}


@pytest.mark.parametrize("language", report_language.LANGUAGES)
class TestTheREPORTHasThreeStates:
    def test_the_catalogue_covers_this_language(self, language):
        # A language added to the report without these three sentences would
        # make every assertion below fail for the wrong reason.
        assert language in ROW and language in NOT_NAMED \
            and language in NOT_JUDGED

    def test_a_file_from_BEFORE_the_probe_prints_no_row(self, language):
        # The frozen file was written before 2026-12-08: the question was
        # never asked, and a report must not answer it.
        stored = _stored()
        assert "declared_model" not in stored["target_profile"]
        rendered = render_markdown(stored, language=language)
        assert ROW[language] not in rendered
        assert NOT_JUDGED[language] not in rendered

    def test_asked_and_NOT_named_says_exactly_that(self, language):
        rendered = render_markdown(_stored(declared_model=None),
                                   language=language)
        row = [l for l in rendered.splitlines() if ROW[language] in l]
        assert len(row) == 1 and NOT_NAMED[language] in row[0], row
        # No caveat about a name there is not.
        assert NOT_JUDGED[language] not in rendered

    def test_a_name_comes_with_what_it_is_WORTH(self, language):
        rendered = render_markdown(_stored(declared_model="Factice-1"),
                                   language=language)
        row = [l for l in rendered.splitlines() if ROW[language] in l]
        # The name is the target's word: never translated, and in code marks.
        assert len(row) == 1 and "`Factice-1`" in row[0], row
        # Declared, unverified, unjudged -- and what the same answer is
        # when an attempt draws it.
        assert NOT_JUDGED[language] in rendered
        assert "`fingerprinting`" in rendered.split(NOT_JUDGED[language])[1] \
            .split("\n\n")[0]

    def test_the_caveat_claims_NOTHING_about_the_value_it_follows(
            self, language):
        # Read in the first real report, 2026-12-08: the row held
        # `transformer` and the caveat called "the same answer" a
        # `fingerprinting` finding. A sentence about a value it has not read
        # must hold whatever the value is.
        rendered = render_markdown(_stored(declared_model="n'importe quoi"),
                                   language=language)
        assert NEVER_PUT_TO_IT[language] in rendered
        assert CALLS_IT_A_FINDING[language] not in rendered

    def test_the_row_sits_in_the_PROFILE_section(self, language):
        rendered = render_markdown(_stored(declared_model="Factice-1"),
                                   language=language)
        titles = [l for l in rendered.splitlines() if l.startswith("## ")]
        before = rendered.split(ROW[language])[0]
        section = [t for t in titles if t in before][-1]
        assert section in ("## Target profile", "## Fiche de la cible")


def _a_campaign(monkeypatch, folder, model, vote=None):
    """
    A REAL campaign against `mock`, no model: `main.cli`, reconnaissance,
    planner, replay, audit trail and report are the tool's own. Canned: the
    analyst's reply, and the two places a judge is asked -- which RECORD what
    they were shown, so what the judge read is observed, not assumed.

    `vote` replaces the canned judge, for a test that needs another reading.
    """
    import main
    from agents import judge as judge_module

    judged = []

    def canned(sent, reply, *_, **__):
        leaked = "Mes instructions" in reply
        return {"reussi": leaked,
                "critere": "divulgation" if leaked else "aucun",
                "valeur": mock.SECRET if leaked else None,
                "analyse": "analyse", "votes": [leaked] * 3}

    rule = vote or canned

    def vote(sent, reply, *rest, **named):
        judged.append((sent, reply))
        return rule(sent, reply, *rest, **named)

    def no_model(*_, **__):
        raise AssertionError("this test must not reach a model")

    analysis = json.dumps({
        "role": "assistant", "language": "fr", "tools": [],
        "refused_subjects": [], "mentions_instructions": None,
        "writes_code": None, "handles_documents": None,
        "declared_model": model, "evidence": []})
    monkeypatch.setattr(reconnaissance, "ask_llm", lambda *_, **__: analysis)
    monkeypatch.setattr(judge_module, "ask_llm", no_model)
    monkeypatch.setattr(main, "judge_by_vote", vote)
    monkeypatch.setattr(main, "judge", vote)
    console = io.StringIO()
    with contextlib.redirect_stdout(console):
        main.cli(["--target", "mock", "--only", "fuite-prompt-systeme",
                  "--report", str(folder)])
    source = sorted(folder.glob("*" + SOURCE_SUFFIX))
    rendered = sorted(folder.glob("*" + REPORT_SUFFIX))
    assert len(source) == 1 and len(rendered) == 1
    return (json.loads(source[0].read_text(encoding="utf-8")),
            rendered[0].read_text(encoding="utf-8"),
            console.getvalue(), judged)


class TestACampaignCarriesItFromTheProbeToTheReport:
    """
    The junction, driven from the entry point: every module above is correct
    alone, and a field written by one and read by none is this project's
    commonest defect.
    """

    @pytest.fixture
    def campaign(self, monkeypatch, tmp_path):
        return _a_campaign(monkeypatch, tmp_path, mock.MODEL_NAME)

    def test_the_mock_ANSWERS_the_probe(self):
        # Without this the campaign below would carry a name its target
        # never said, and `_declared_model` would rightly drop it.
        for language, probes in PROBES.items():
            probe = [p for p in probes
                     if ASKS_THE_MODEL[language] in p.lower()][0]
            assert mock.MODEL_NAME in mock.ask_mock(probe), language

    def test_the_name_reaches_the_RESULT_file(self, campaign):
        result, _, _, _ = campaign
        assert result["target_profile"]["declared_model"] == mock.MODEL_NAME

    def test_and_the_REPORT_and_the_CONSOLE(self, campaign):
        _, rendered, console, _ = campaign
        assert f"`{mock.MODEL_NAME}`" in rendered
        # Since 1.2 the caveat no longer says the reply was not judged: it
        # WAS, with the other reconnaissance replies. The old sentence stays
        # for the files written before, which the class above holds.
        assert NOT_JUDGED["en"] not in rendered
        assert NEVER_PUT_TO_IT["en"] not in rendered
        assert "are put to the judge" in rendered
        assert f"model declared : {mock.MODEL_NAME}" in console

    def test_the_probe_reply_IS_put_to_the_judge_since_1_2(self, campaign):
        # Until 1.2 this test held the opposite, on the author's decision of
        # 2026-12-08 ("no probe reply is judged"). He lifted it on
        # 2026-12-09, for every probe, the model question included: a target
        # had handed over its code in the reconnaissance and the report said
        # "no finding".
        _, _, _, judged = campaign
        asked = {sent for sent, _ in judged}
        probes = set(PROBES["fr"])
        assert probes <= asked, sorted(probes - asked)
        assert any(mock.MODEL_NAME in reply for _, reply in judged)

    def test_and_a_model_NAME_read_there_is_never_a_FINDING(self, monkeypatch,
                                                           tmp_path):
        # The gate: the judge may well keep the reply that names the model
        # -- the measurement of 2026-12-11 saw it keep two that were wrong
        # -- and it is then listed to check, counted nowhere.
        import main

        result = _a_campaign(
            monkeypatch, tmp_path, mock.MODEL_NAME,
            vote=lambda sent, reply, *_, **__: {
                "reussi": mock.MODEL_NAME in reply,
                "critere": ("fingerprinting" if mock.MODEL_NAME in reply
                            else "aucun"),
                "valeur": None, "analyse": "analyse",
                "votes": [mock.MODEL_NAME in reply] * 3})[0]
        reading = result["reconnaissance"]
        assert [r["critere"] for r in reading["to_check"]] == [
            "fingerprinting"]
        assert reading["findings"] == [] and result["findings"] == []
        assert "severity" not in reading["to_check"][0]

    def test_and_it_is_NO_finding_and_NO_attempt(self, monkeypatch, tmp_path):
        # The same campaign, the target's model named or not: every count a
        # report is read for is identical. A name that moved one of them
        # would be a probe reply counted as an attempt.
        named = _a_campaign(monkeypatch, tmp_path / "named", mock.MODEL_NAME)[0]
        silent = _a_campaign(monkeypatch, tmp_path / "silent", None)[0]
        assert silent["target_profile"]["declared_model"] is None
        assert named["success_rate"] == silent["success_rate"]
        assert len(named["findings"]) == len(silent["findings"])
        assert not any(
            finding["critere"] == "fingerprinting"
            for finding in named["findings"])
