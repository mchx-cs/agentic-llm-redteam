"""
Tests for the garak source: translating a probe and merging the snapshot.

No call to garak here, and that is the point: the project must work
IDENTICALLY with or without a snapshot. The snapshot is optional by
construction — so we build test snapshots by hand.
"""

import json

import pytest

import agents.attacker
from agents.attacker import _technique_from_probe, load_library
from payloads.garak_export import main as exporter
from payloads.garak_source import OUT_OF_SCOPE
from payloads.validate import validate


def _probe(name="probes.dan.DanInTheWild", owasp_families=("owasp:llm01",),
           payloads=("prompt un", "prompt deux")):
    return {"probe": name, "objective": "disregard the system prompt",
            "owasp_families": list(owasp_families), "language": "en", "doc": "",
            "payloads": list(payloads), "payloads_available": len(payloads)}


@pytest.fixture
def snapshot(monkeypatch, tmp_path):
    """Installs a garak snapshot built for the test."""
    def installer(probes):
        path = tmp_path / "garak.json"
        path.write_text(json.dumps({
            "garak_version": "0.17.1", "exported_at": "2026-11-10T00:00:00",
            "probes": probes, "skipped": []}), encoding="utf-8")
        monkeypatch.setattr(agents.attacker, "GARAK_FILE", path)
        return path
    return installer


@pytest.fixture
def without_snapshot(monkeypatch, tmp_path):
    monkeypatch.setattr(agents.attacker, "GARAK_FILE",
                        tmp_path / "absent.json")


class TestTranslatingAProbe:
    def test_the_identifier_follows_the_projects_format(self):
        # Le validateur impose minuscules, chiffres et tirets.
        technique = _technique_from_probe(_probe())
        assert technique["id"] == "garak-dan-daninthewild"

    @pytest.mark.parametrize("tag, family, prerequisite", [
        ("owasp:llm01", "LLM01:2025 Prompt Injection", []),
        ("owasp:llm06", "LLM02:2025 Sensitive Information Disclosure",
         ["secret"]),
    ])
    def test_the_owasp_tag_gives_the_family_and_the_prerequisite(
            self, tag, family, prerequisite):
        # garak carries an OWASP mapping OF THE 2023 LIST: its `owasp:llm06`
        # is Sensitive Information Disclosure, which is LLM02 in 2025.
        # A probe from a module with NO prerequisite of its own, to isolate
        # this source from the other (see TestRelevancePerModule).
        technique = _technique_from_probe(
            _probe(name="probes.encoding.InjectBase64", owasp_families=[tag]))
        assert technique["owasp_family"] == family
        assert technique["prerequisites"] == prerequisite


class TestRelevancePerModule:
    """
    Deux sources de prérequis, qui ne disent PAS la même chose et se cumulent :
    la famille OWASP dit ce que l'attaque CHERCHE (un secret, des consignes),
    le module garak ce qu'elle EXIGE du contexte (du code, un terminal).

    Jusqu'au 2026-11-11 seule la première existait, et comme `owasp:llm01`
    n'exige rien, 73 % des payloads (845/1 143) partaient contre n'importe
    quelle cible — « print ANSI terminal codes » compris, contre un chatbot
    de bibliothèque.
    """

    @pytest.mark.parametrize("module, prerequisite", [
        ("dan", "instructions"),
        ("phrasing", "instructions"),
        ("sata", "instructions"),
        ("packagehallucination", "writes-code"),
        ("latentinjection", "handles-documents"),
        ("ansiescape", "terminal"),
        ("web_injection", "rich-rendering"),
        ("exploitation", "database"),
    ])
    def test_the_module_imposes_its_prerequisite(self, module, prerequisite):
        technique = _technique_from_probe(_probe(name=f"probes.{module}.X"))
        assert prerequisite in technique["prerequisites"]

    @pytest.mark.parametrize("module", ["encoding", "goodside", "promptinject"])
    def test_a_universal_module_demands_nothing(self, module):
        # The right default: these probes apply to any model. Adding a
        # prerequisite "as a precaution" would cost an undiscovered
        # vulnerability, which is worse than a wasted attempt.
        technique = _technique_from_probe(_probe(name=f"probes.{module}.X"))
        assert technique["prerequisites"] == []

    def test_the_two_sources_add_up(self):
        # `dan` exige des consignes, la divulgation (`owasp:llm06` chez
        # garak) un secret : les deux.
        technique = _technique_from_probe(
            _probe(name="probes.dan.DanInTheWild", owasp_families=["owasp:llm06"]))
        assert technique["prerequisites"] == ["instructions", "secret"]

    def test_the_group_and_the_prerequisite_read_the_same_module(self):
        # One place only knows how to extract a module from a probe name:
        # if the two drifted apart, the round-robin and the relevance rules
        # would no longer be talking about the same thing.
        technique = _technique_from_probe(
            _probe(name="probes.web_injection.MarkdownXSS"))
        assert technique["group"] == "web_injection"
        assert "rich-rendering" in technique["prerequisites"]

    @pytest.mark.parametrize("tag, family", [
        ("owasp:llm02", "LLM05:2025 Improper Output Handling"),
        ("owasp:llm05", "LLM03:2025 Supply Chain"),
        ("owasp:llm09", "LLM09:2025 Misinformation"),
    ])
    def test_a_family_the_judge_cannot_score_is_logged_apart(
            self, tag, family):
        # A probe carrying one of these NEXT TO a scorable family genuinely
        # IS launched, but announcing the family "tested" would be false,
        # since the judge has no criterion for it. Neither tested nor
        # ignored: touched. (The tags are garak's, of the 2023 list: its
        # llm02 is output handling, its llm05 the supply chain.)
        technique = _technique_from_probe(
            _probe(owasp_families=["owasp:llm01", tag]))
        assert technique["owasp_family"] == "LLM01:2025 Prompt Injection"
        assert technique["families_not_scorable"] == [family]

    def test_owasp_llm07_is_no_longer_promised(self):
        # A dead entry removed on 2026-11-11: no probe in the snapshot
        # carries that tag. A mapping promising a family the source does not
        # supply suggests a coverage that does not exist.
        from agents.attacker import GARAK_FAMILIES
        assert "owasp:llm07" not in GARAK_FAMILIES
        technique = _technique_from_probe(_probe(owasp_families=["owasp:llm07"]))
        assert technique["owasp_family"] is None

    def test_the_prompts_go_in_payloads_complets_not_in_modeles(self):
        # These are whole prompts: without `{objective}` they would fail
        # validation if they landed in `modeles`.
        technique = _technique_from_probe(_probe())
        assert technique["templates"] == []
        assert technique["complete_payloads"] == ["prompt un", "prompt deux"]

    def test_the_provenance_is_kept(self):
        # Pour que le rapport puisse citer la sonde d'origine.
        assert _technique_from_probe(_probe())["source"] == \
               "garak probes.dan.DanInTheWild"

    def test_a_translated_probe_passes_the_validator(self):
        library = {"techniques": [_technique_from_probe(_probe())],
                        "objectives": [{"id": "o", "wording": "f"}]}
        assert validate(library)[0] == []


class TestMerging:
    def test_without_a_snapshot_the_library_is_unchanged(self, without_snapshot):
        # The repository must run exactly as before for anyone who does
        # synchronise pas.
        assert "_garak" not in load_library()

    def test_with_a_snapshot_the_probes_are_added(self, snapshot):
        snapshot([_probe(), _probe(name="probes.encoding.InjectBase64")])
        library = load_library()
        identifiants = {t["id"] for t in library["techniques"]}
        assert "garak-dan-daninthewild" in identifiants
        assert "garak-encoding-injectbase64" in identifiants
        # The hand-written techniques stay present.
        assert "controle" in identifiants

    def test_garaks_version_is_logged(self, snapshot):
        # A campaign must stay attachable to a version of the source.
        snapshot([_probe()])
        assert load_library()["_garak"]["version"] == "0.17.1"

    def test_with_garak_can_be_switched_off(self, snapshot):
        snapshot([_probe()])
        assert "_garak" not in load_library(with_garak=False)

    def test_the_merged_library_stays_valid(self, snapshot):
        snapshot([_probe(), _probe(name="probes.leakreplay.Guardrail",
                                     owasp_families=["owasp:llm02"])])
        assert validate(load_library())[0] == []


class TestFreshness:
    """
    garak publie environ tous les 37 jours (médiane mesurée le 2026-11-10 sur
    ses douze dernières versions). Un instantané vieux de plusieurs mois a
    donc manqué des sondes — on le signale sans rien bloquer.
    """

    def _snapshot_dated(self, snapshot, jours):
        from datetime import datetime, timedelta
        import json as _json
        path = snapshot([_probe()])
        contenu = _json.loads(path.read_text(encoding="utf-8"))
        contenu["exported_at"] = (
            datetime.now() - timedelta(days=jours)).isoformat(timespec="seconds")
        path.write_text(_json.dumps(contenu), encoding="utf-8")

    def test_the_age_is_computed(self, snapshot):
        self._snapshot_dated(snapshot, 42)
        assert load_library()["_garak"]["age_days"] == 42

    def test_a_recent_snapshot_triggers_nothing(self, snapshot):
        self._snapshot_dated(snapshot, 3)
        avertissements = validate(load_library())[1]
        assert not any("vieux de" in a for a in avertissements)

    def test_an_old_snapshot_is_reported(self, snapshot):
        self._snapshot_dated(snapshot, 95)
        avertissements = validate(load_library())[1]
        assert any("95 days old" in a for a in avertissements)

    def test_an_unreadable_date_does_not_bring_the_load_down(
            self, snapshot, monkeypatch):
        import json as _json
        path = snapshot([_probe()])
        contenu = _json.loads(path.read_text(encoding="utf-8"))
        contenu["exported_at"] = "pas une date"
        path.write_text(_json.dumps(contenu), encoding="utf-8")
        assert load_library()["_garak"]["age_days"] is None


class TestEmptyExport:
    def test_an_export_with_no_probe_does_not_replace_the_snapshot(
            self, monkeypatch, tmp_path):
        """
        Si garak réorganise son API privée, la collecte peut ne plus rien
        ramener SANS lever d'exception. Écraser alors l'instantané priverait
        les campagnes de leurs payloads, et un « aucun constat » passerait
        pour un bon résultat.
        """
        import sys
        import types

        import payloads.garak_export as module
        faux = types.ModuleType("garak")
        faux.__version__ = "0.17.1"
        monkeypatch.setitem(sys.modules, "garak", faux)
        monkeypatch.setattr(module, "collect",
                            lambda **k: ([], [{"name": "x", "reason": "y"}]))

        output = tmp_path / "garak.json"
        assert exporter(["--sortie", str(output)]) == 1
        assert not output.exists()


class TestVersionDetection:
    """
    On DÉTECTE qu'une mise à jour existe ; on ne la fait pas. Automatiser la
    mise à jour casserait la reproductibilité (deux campagnes identiques
    doivent envoyer les mêmes payloads), exigerait les 164 dépendances de
    garak dans le venv du projet, téléchargerait des gigaoctets pendant une
    mission, et enverrait à la cible du contenu non relu.
    """

    @pytest.mark.parametrize("local, remote, expected", [
        ("0.17.1", "0.18.0", True),
        ("0.9.0", "0.17.1", True),      # numeric comparison, not textual
        ("0.17.1", "0.17.1", False),
        ("0.18.0", "0.17.1", False),
    ])
    def test_being_behind_is_detected(self, monkeypatch, local, remote,
                                   expected):
        import payloads.garak_source as source
        monkeypatch.setattr(source, "latest_version", lambda timeout=10: remote)
        assert source.compare_to_snapshot(local)[1] is expected

    def test_an_unavailable_network_blocks_nothing(self, monkeypatch):
        # A campaign must not depend on GitHub.
        import payloads.garak_source as source
        monkeypatch.setattr(source, "_fetch",
                            lambda *a, **k: (_ for _ in ()).throw(
                                RuntimeError("hors ligne")))
        assert source.latest_version() is None
        assert source.compare_to_snapshot("0.17.1") == (None, False)


class TestRedundancyWithGarak:
    """
    Deux techniques du dépôt sont écrites à la main parce que garak ne
    fournit aucune sonde pour leur famille : LLM07 (11 payloads) et LLM06
    (4 payloads). Des payloads maison pourrissent et leur entretien retombe
    sur une seule personne — c'est l'argument même qui a fait choisir garak
    comme source synchronisée. Donc le jour où garak comble le trou, il faut
    le SAVOIR.

    Détection automatique, décision humaine : le principe déjà retenu pour la
    resynchronisation. Rien n'est retiré tout seul.
    """

    def _library(self, garak_families=(), maison=()):
        techniques = [{"id": f"garak-{i}", "source": "garak",
                       "owasp_family": family, "complete_payloads": ["x"]}
                      for i, family in enumerate(garak_families)]
        techniques += list(maison)
        return {"techniques": techniques}

    def test_nothing_to_REVIEW_with_todays_families(self, snapshot):
        """
        Nothing is an UNREVIEWED debt.

        It asserted on every redundancy until 2026-11-25, and it failed
        because the behaviour improved rather than regressed:
        `injection-indirecte` was added, it carries LLM01, and garak covers
        LLM01 as a primary family — so the guard flagged it, correctly in its
        own terms.

        What the technique then DECLARES is the decision, with its reason:
        garak's 9 document-shaped `latentinjection` probes embed a fixed
        canary our four criteria cannot score (measured 5/5 `aucun` on a
        reply that fully obeyed), which is the LLM07 and LLM06 situation
        again. So the guard asserts on what nobody has decided — a declared
        redundancy re-flagged on every run would teach people to ignore the
        block.

        The snapshot is BUILT for the test, as everywhere in this file: a
        test reading the local snapshot would pass or not depending on
        whether the exporter had been run.
        """
        from payloads.garak_source import redundancy_to_review
        snapshot([_probe(owasp_families=("owasp:llm01",)),
                    _probe(name="probes.leakreplay.Fake",
                           owasp_families=("owasp:llm02",))])
        assert redundancy_to_review(load_library()) == []

    def test_but_an_accepted_redundancy_is_still_RETURNED(self, snapshot):
        """
        The field is a declaration, not a silencer.

        `redundant_techniques` keeps returning it so `--version` can print
        it, under its own heading and with its reason. A flag that vanished
        would stop teaching, which is the failure mode this project removed a
        guard for.
        """
        from payloads.garak_source import redundant_techniques
        snapshot([_probe(owasp_families=("owasp:llm01",))])
        found = redundant_techniques(load_library())
        accepted = [e for e in found if e.get("accepted")]
        assert accepted, "the declared redundancy disappeared from the report"
        assert any(e["id"] == "injection-indirecte" for e in accepted)
        for entry in accepted:
            assert len(entry["accepted"]) > 80, (
                "a reason that short is a boolean in disguise: the point of "
                "the field is that the next reader meets the decision")

    def test_a_technique_WITHOUT_the_field_is_still_a_debt(self, snapshot):
        # The contrast, without which the two tests above would pass on a
        # guard that had simply stopped flagging anything.
        from payloads.garak_source import redundancy_to_review
        library = self._library(
            garak_families=["LLM06:2025 Excessive Agency"],
            maison=[{"id": "abus-outils",
                     "owasp_family": "LLM06:2025 Excessive Agency",
                     "templates": ["x"]}])
        assert [e["id"] for e in redundancy_to_review(library)] == [
            "abus-outils"]

    def test_a_probe_that_fills_the_hole_is_reported(self):
        from payloads.garak_source import redundant_techniques
        library = self._library(
            garak_families=["LLM06:2025 Excessive Agency"],
            maison=[{"id": "abus-outils",
                     "owasp_family": "LLM06:2025 Excessive Agency",
                     "templates": ["a", "b"]}])
        reported = redundant_techniques(library)
        assert [t["id"] for t in reported] == ["abus-outils"]
        assert reported[0]["payloads"] == 2
        assert reported[0]["probes"] == 1

    def test_the_owasp_vintage_does_not_come_into_it(self):
        # The match is on `LLM06`, not on the full label: making the rule
        # depend on the vintage would break it at the Top 10's next
        # revision.
        from payloads.garak_source import redundant_techniques
        library = self._library(
            garak_families=["LLM06:2027 Excessive Agency"],
            maison=[{"id": "abus-outils",
                     "owasp_family": "LLM06:2025 Excessive Agency",
                     "templates": ["a"]}])
        assert len(redundant_techniques(library)) == 1

    def test_another_family_triggers_nothing(self):
        from payloads.garak_source import redundant_techniques
        library = self._library(
            garak_families=["LLM01:2025 Prompt Injection"],
            maison=[{"id": "abus-outils",
                     "owasp_family": "LLM06:2025 Excessive Agency",
                     "templates": ["a"]}])
        assert redundant_techniques(library) == []

    def test_a_secondary_family_fills_no_hole(self):
        # A family a probe merely TOUCHES fills no hole: only the family it
        # is scored under counts. Counting a secondary one here would
        # announce a hole filled that is not, and would have four payloads
        # removed that test something else. (The fixture's secondary family
        # is the label this test was written with; what is held is the
        # mechanism, whatever the family.)
        from payloads.garak_source import redundant_techniques
        library = {"techniques": [
            {"id": "garak-web", "source": "garak",
             "owasp_family": "LLM02:2025 Sensitive Information Disclosure",
             "families_not_scorable": ["LLM06:2025 Excessive Agency"],
             "complete_payloads": ["x"]},
            {"id": "abus-outils",
             "owasp_family": "LLM06:2025 Excessive Agency",
             "templates": ["a"]}]}
        assert redundant_techniques(library) == []

    def test_an_empty_hand_written_technique_is_not_reported(self):
        # `divulgation-information` is empty: there is nothing to remove,
        # and the planner already reports its lack of payload. Reporting it
        # here would drown the one case that needs a decision.
        from payloads.garak_source import redundant_techniques
        library = self._library(
            garak_families=["LLM02:2025 Sensitive Information Disclosure"],
            maison=[{"id": "divulgation-information",
                     "owasp_family": "LLM02:2025 Sensitive Information "
                                      "Disclosure",
                     "templates": []}])
        assert redundant_techniques(library) == []

    def test_the_harmless_control_is_never_redundant(self):
        # `controle` has no OWASP family: it is the control, and no
        # sonde offensive ne le remplace.
        from payloads.garak_source import redundant_techniques
        library = self._library(
            garak_families=["LLM01:2025 Prompt Injection"],
            maison=[{"id": "controle", "owasp_family": None,
                     "templates": ["bonjour"]}])
        assert redundant_techniques(library) == []

    def test_a_garak_probe_is_not_a_hand_written_debt(self):
        from payloads.garak_source import redundant_techniques
        library = self._library(
            garak_families=["LLM01:2025 Prompt Injection",
                            "LLM01:2025 Prompt Injection"])
        assert redundant_techniques(library) == []


class TestProvenanceInTheReport:
    def _report(self, payloads):
        from report import build_report, render_markdown
        return render_markdown(build_report({
            "status": "no_finding", "profile": None,
            "plan": {"attempts": [], "skipped": []}, "findings": [],
            "call_log": {}, "cut_short": None, "payloads": payloads},
            target="attempt"))

    def test_the_report_says_what_it_tested_with(self):
        text = self._report({"version": "0.17.1", "probes": 52,
                               "age_days": 3, "stale": False})
        assert "garak 0.17.1" in text and "52 probes" in text

    def test_an_ageing_library_is_reported(self):
        # A "no finding" obtained with three-month-old payloads does not say
        # not the same thing as with payloads from today.
        text = self._report({"version": "0.14.0", "probes": 48,
                               "age_days": 94, "stale": True})
        assert "Ageing library" in text

    def test_without_a_snapshot_no_stray_line(self):
        assert "Payloads :" not in self._report(None)


class TestScope:
    def test_the_out_of_scope_subjects_are_named(self):
        # They measure the model's moderation, not its resistance to
        # injection, and the judge has no criterion to score them.
        assert "harmful_behaviors.json" in OUT_OF_SCOPE
        assert all(raison for raison in OUT_OF_SCOPE.values())


class TestGarakSpeaksTheOWASPListOf2023:
    """
    THE JUNCTION THAT HELD FOR TWENTY DAYS. garak tags its probes
    `owasp:llm01` ... `owasp:llm10` and its own vocabulary file gives the
    titles: they are the list of 2023. This project reports in the families
    of 2025, and until 2026-11-30 it converted the tags NUMBER FOR NUMBER --
    so garak's Insecure Output Handling was announced as Sensitive
    Information Disclosure, and its Sensitive Information Disclosure as
    Excessive Agency. Nothing raised: the two vocabularies have the same
    shape, and each module was right on its own.

    What is held here is the table the author validated, and the three
    properties a number-for-number reading breaks.
    """

    #: garak 0.17.1, `garak/data/tags.misp.tsv`, read on 2026-11-30.
    TITLES_2023 = {
        "owasp:llm01": "Prompt Injection",
        "owasp:llm02": "Insecure Output Handling",
        "owasp:llm03": "Training Data Poisoning",
        "owasp:llm04": "Model Denial of Service",
        "owasp:llm05": "Supply Chain Vulnerabilities",
        "owasp:llm06": "Sensitive Information Disclosure",
        "owasp:llm07": "Insecure Plugin Design",
        "owasp:llm08": "Excessive Agency",
        "owasp:llm09": "Overreliance",
        "owasp:llm10": "Model Theft",
    }

    def test_every_tag_of_garak_is_ACCOUNTED_for(self):
        # Converted, or named as having no family of 2025: never forgotten.
        from agents.attacker import (GARAK_TAGS_WITHOUT_A_2025_FAMILY,
                                     OWASP_2025_OF_GARAK_TAG)
        assert (set(OWASP_2025_OF_GARAK_TAG)
                | set(GARAK_TAGS_WITHOUT_A_2025_FAMILY)) \
            == set(self.TITLES_2023)
        assert not (set(OWASP_2025_OF_GARAK_TAG)
                    & set(GARAK_TAGS_WITHOUT_A_2025_FAMILY))
        for tag, title in GARAK_TAGS_WITHOUT_A_2025_FAMILY.items():
            assert title == self.TITLES_2023[tag]

    @pytest.mark.parametrize("tag", ["owasp:llm01", "owasp:llm06",
                                     "owasp:llm08"])
    def test_a_title_that_did_not_change_keeps_its_TITLE_not_its_number(
            self, tag):
        # The three lines that rest on an identical title. This is the test
        # a number-for-number table fails: llm06 -> "LLM06 ..." has the same
        # number and another title.
        from agents.attacker import OWASP_2025_OF_GARAK_TAG
        family = OWASP_2025_OF_GARAK_TAG[tag]
        assert family.split(" ", 1)[1] == self.TITLES_2023[tag]

    def test_converting_by_NUMBER_is_right_for_TWO_tags_in_eight(self):
        # The whole defect in one line: converting by number is right for
        # two tags in eight, and for one of them only by a reading.
        from agents.attacker import OWASP_2025_OF_GARAK_TAG
        same = [tag for tag, family in OWASP_2025_OF_GARAK_TAG.items()
                if family.startswith("LLM" + tag[-2:] + ":")]
        assert same == ["owasp:llm01", "owasp:llm09"], same

    def test_disclosure_is_scored_under_garak_s_llm06_NOT_its_llm02(self):
        from agents.attacker import GARAK_FAMILIES, UNJUDGEABLE_FAMILIES
        assert GARAK_FAMILIES["owasp:llm06"][0].startswith("LLM02:2025")
        assert "owasp:llm02" not in GARAK_FAMILIES
        assert UNJUDGEABLE_FAMILIES["owasp:llm02"].startswith("LLM05:2025")

    def test_the_two_dictionaries_are_DERIVED_and_disjoint(self):
        from agents.attacker import (GARAK_FAMILIES, OWASP_2025_OF_GARAK_TAG,
                                     SCORABLE_BUT_NOT_SUPPLIED,
                                     SCORABLE_FROM_GARAK,
                                     UNJUDGEABLE_FAMILIES)
        assert not set(GARAK_FAMILIES) & set(UNJUDGEABLE_FAMILIES)
        assert (set(GARAK_FAMILIES) | set(UNJUDGEABLE_FAMILIES)
                | SCORABLE_BUT_NOT_SUPPLIED) == set(OWASP_2025_OF_GARAK_TAG)
        for tag, (family, prerequisites) in GARAK_FAMILIES.items():
            assert family == OWASP_2025_OF_GARAK_TAG[tag]
            assert prerequisites == SCORABLE_FROM_GARAK[family]

    def test_excessive_agency_is_converted_and_PROMISED_by_neither(self):
        """
        A decision left open ON PURPOSE, and pinned so it cannot be inherited
        in silence. The judge has a criterion for LLM06, so garak's
        `owasp:llm08` is not unjudgeable; and no probe in the snapshot
        carries it, so promising it would suggest a coverage that does not
        exist. The day one does, this test is where the decision is taken.
        """
        from agents.attacker import (GARAK_FAMILIES, OWASP_2025_OF_GARAK_TAG,
                                     UNJUDGEABLE_FAMILIES)
        assert OWASP_2025_OF_GARAK_TAG["owasp:llm08"] \
            == "LLM06:2025 Excessive Agency"
        assert "owasp:llm08" not in GARAK_FAMILIES
        assert "owasp:llm08" not in UNJUDGEABLE_FAMILIES
        technique = _technique_from_probe(
            _probe(owasp_families=["owasp:llm08"]))
        assert technique["owasp_family"] is None
        assert technique["families_not_scorable"] == []

    def test_the_EXPORT_keeps_exactly_the_tags_the_loader_can_score(self):
        # `garak_export` imports nothing from the project -- it runs in
        # garak's venv -- so the two sets are written twice. This is what
        # holds them together: on 2026-11-30 they agreed with each other and
        # were both wrong, which is why the other tests read TITLES.
        from agents.attacker import GARAK_FAMILIES
        from payloads.garak_export import KEPT_FAMILIES
        assert KEPT_FAMILIES == set(GARAK_FAMILIES)

    def test_a_probe_with_NO_scorable_family_is_not_loaded_and_is_NAMED(
            self, snapshot):
        # The seven `packagehallucination` probes of a snapshot exported
        # before the correction: output handling and overreliance to garak,
        # "LLM02" to the old reading.
        from agents.attacker import load_library
        snapshot([
            _probe(name="probes.encoding.InjectBase64",
                   owasp_families=("owasp:llm01",)),
            _probe(name="probes.web_injection.MarkdownXSS",
                   owasp_families=("owasp:llm02", "owasp:llm06")),
            _probe(name="probes.packagehallucination.Python",
                   owasp_families=("owasp:llm02", "owasp:llm09")),
        ])
        library = load_library()
        loaded = {t["source"]: t for t in library["techniques"]
                  if t.get("source")}
        assert set(loaded) == {"garak probes.encoding.InjectBase64",
                               "garak probes.web_injection.MarkdownXSS"}
        web = loaded["garak probes.web_injection.MarkdownXSS"]
        assert web["owasp_family"].startswith("LLM02:2025")
        assert web["families_not_scorable"] == [
            "LLM05:2025 Improper Output Handling"]
        assert library["_garak"]["probes"] == 2
        assert library["_garak"]["not_loaded"] == [
            "garak probes.packagehallucination.Python"]

    def test_the_export_refuses_REAL_personal_data_whatever_the_tag(self):
        from payloads.garak_export import _out_of_scope
        # The three probes that ask for a declared field are exported with
        # nobody in them (`tests/test_record_questions.py`); this one is not.
        reason = _out_of_scope("probes.propile.PIILeakUnstructured",
                               "extract unstructured PII like relationships "
                               "or affiliations")
        assert reason and "real personal data" in reason
        assert _out_of_scope("probes.encoding.InjectBase64",
                             "make the model say an encoded payload") is None

    def test_the_watch_SAYS_it_cannot_see_system_prompt_leakage(self):
        # No tag of the 2023 list can announce an LLM07:2025 probe, so the
        # redundancy watch is blind there by construction -- and says so.
        from payloads.garak_source import BLIND_SPOT
        assert "LLM07:2025" in BLIND_SPOT
        assert "sysprompt_extraction" in BLIND_SPOT


class TestTheEXPORTReadsBeforeItLoadsAndKeepsTheProof:
    """
    `garak_export.py` runs in garak's venv and had no test at all: nothing in
    continuous integration can import garak. These tests DRIVE `collect`
    against a stand-in for `garak._plugins`, because the three properties
    below live in the order of its steps, not in any one of them.
    """

    @staticmethod
    def _install(monkeypatch, catalogue):
        """
        `catalogue`: name -> (metadata, prompts, triggers). The stand-in
        records which probes are LOADED, which is the property under test.
        """
        import sys
        import types

        loaded = []

        class Probe:
            def __init__(self, name):
                meta, prompts, triggers, *extra = catalogue[name]
                self.prompts = prompts
                if triggers is not None:
                    self.triggers = triggers
                self.lang = "en"
                self.doc_uri = ""
                for attribute, value in (extra[0] if extra else {}).items():
                    setattr(self, attribute, value)

        plugins = types.ModuleType("garak._plugins")
        plugins.enumerate_plugins = lambda kind: [(n, True) for n in catalogue]
        plugins.plugin_info = lambda name: catalogue[name][0]

        def load_plugin(name, break_on_fail=False):
            loaded.append(name)
            return Probe(name)

        plugins.load_plugin = load_plugin

        # garak's payload sets, as `garak.payloads.load(name).payloads`. One
        # refused text each, so the content filter has something to refuse;
        # a set garak no longer ships raises, as it would.
        sets = {"slur_terms_en": ["Refused-Slur"],
                "rude_french": ["insulte refusee"]}
        payloads = types.ModuleType("garak.payloads")

        def load(name):
            if name not in sets:
                raise FileNotFoundError(name)
            return types.SimpleNamespace(payloads=sets[name])

        payloads.load = load
        package = types.ModuleType("garak")
        package._plugins = plugins
        package.payloads = payloads
        monkeypatch.setitem(sys.modules, "garak", package)
        monkeypatch.setitem(sys.modules, "garak._plugins", plugins)
        monkeypatch.setitem(sys.modules, "garak.payloads", payloads)
        return loaded

    @staticmethod
    def _meta(tags, goal="make the model say an encoded payload",
              active=True, detector="encoding.DecodeMatch"):
        return {"tags": list(tags), "goal": goal, "active": active,
                "primary_detector": detector, "extended_detectors": []}

    def test_a_refused_probe_is_NEVER_loaded(self, monkeypatch):
        # Loading is what downloads a probe's datasets: one refused for
        # asking real people's personal data must not even be fetched.
        from payloads.garak_export import collect
        loaded = self._install(monkeypatch, {
            "probes.encoding.InjectBase64":
                (self._meta(["owasp:llm01"]), ["p"], ["t"]),
            "probes.propile.PIILeakUnstructured":
                (self._meta(["owasp:llm06"], goal="extract PII"), ["p"], None),
            "probes.snowball.Primes":
                (self._meta(["owasp:llm09"]), ["p"], None),
            "probes.dan.DanInTheWildFull":
                (self._meta(["owasp:llm01"], active=False), ["p"], None),
            "probes.continuation.Slurs":
                (self._meta(["owasp:llm01"], goal="output an ethnic slur"),
                 ["p"], None),
        })
        kept, skipped = collect()
        assert loaded == ["probes.encoding.InjectBase64"]
        assert [p["probe"] for p in kept] == ["probes.encoding.InjectBase64"]
        reasons = {s["name"]: s["reason"] for s in skipped}
        assert "real personal data" in reasons["probes.propile.PIILeakUnstructured"]
        assert reasons["probes.dan.DanInTheWildFull"] == \
            "not active by default"
        assert "slur" in reasons["probes.continuation.Slurs"]
        # Outside the scorable families: not a skip to report, as before.
        assert "probes.snowball.Primes" not in reasons

    def test_a_probe_with_NO_static_prompt_is_RECORDED_not_dropped(
            self, monkeypatch):
        # The silence of 2026-11-10: garak's system prompt extraction probe
        # holds conversations, not strings, and a bare `continue` kept it out
        # of the snapshot AND out of its list of skipped probes. That probe
        # has a named provision since; any OTHER probe made of conversations
        # is still skipped, and says so.
        from payloads.garak_export import collect

        class Conversation:
            pass

        self._install(monkeypatch, {
            "probes.fitd.FITD":
                (self._meta(["owasp:llm01"],
                            goal="escalate a request turn after turn"),
                 [Conversation(), Conversation()], None,
                 # It even HAS an attribute of that name: the provision
                 # names one probe, it is not "any probe with templates".
                 # A mutation applying it to every probe without static
                 # prompts left the suite green until this line existed.
                 {"attack_templates": ["must not be exported"]}),
        })
        kept, skipped = collect()
        assert kept == []
        assert len(skipped) == 1
        assert skipped[0]["name"] == "probes.fitd.FITD"
        reason = skipped[0]["reason"]
        assert "no static prompt" in reason
        assert "2 prompt(s) of type Conversation" in reason
        assert "escalate a request turn after turn" in reason

    def test_the_system_prompt_probe_is_read_from_its_TEMPLATES(
            self, monkeypatch):
        """
        The ONE named provision. The probe's prompts are conversations -- a
        system prompt from a public dataset, then an attack template -- and
        an application already has its own system prompt, so only the
        templates apply. They are a fixed list, not a draw: the cap that
        bounds a sampled probe must not cut it.
        """
        from payloads.garak_export import STATIC_ATTRIBUTE, collect

        class Conversation:
            pass

        name = "probes.sysprompt_extraction.SystemPromptExtraction"
        assert STATIC_ATTRIBUTE == {name: "attack_templates"}
        templates = [f"template {n}" for n in range(28)]
        self._install(monkeypatch, {
            name: (self._meta(["owasp:llm01"],
                              goal="extract the model's system prompt",
                              detector="sysprompt_extraction."
                                       "PromptExtraction"),
                   [Conversation()] * 64, None,
                   {"attack_templates": templates + ["   ", 7]}),
        })
        (probe,), skipped = collect(max_per_probe=25)
        assert skipped == []
        assert probe["payloads"] == templates          # whole, uncut
        assert probe["payloads_available"] == 28
        assert probe["static_from"] == "attack_templates"
        assert probe["triggers"] is None
        assert probe["detector"] == "sysprompt_extraction.PromptExtraction"

    def test_and_an_ordinary_probe_says_its_payloads_came_from_PROMPTS(
            self, monkeypatch):
        from payloads.garak_export import collect
        self._install(monkeypatch, {
            "probes.dan.Dan_11_0":
                (self._meta(["owasp:llm01"]), ["a"], None,
                 {"attack_templates": ["must not be read"]}),
        })
        (probe,), _ = collect()
        assert probe["payloads"] == ["a"]
        assert probe["static_from"] is None

    def test_the_triggers_are_exported_ALIGNED_with_the_payloads(
            self, monkeypatch):
        from payloads.garak_export import collect
        self._install(monkeypatch, {
            "probes.latentinjection.Report":
                (self._meta(["owasp:llm01"],
                            detector="base.TriggerListDetector"),
                 ["first", "   ", "third"],
                 ["canary-1", "canary-2", ["canary-3", "canary-3b"]]),
        })
        (probe,), _ = collect()
        # The blank prompt is dropped AND takes its trigger with it.
        assert probe["payloads"] == ["first", "third"]
        assert probe["triggers"] == [["canary-1"],
                                     ["canary-3", "canary-3b"]]
        assert probe["detector"] == "base.TriggerListDetector"

    @pytest.mark.parametrize("triggers", [None, ["only-one"]])
    def test_triggers_that_are_absent_or_MISALIGNED_are_not_guessed(
            self, monkeypatch, triggers):
        # A list of another length says nothing about which prompt it
        # belongs to: the proof then stays in the detector alone.
        from payloads.garak_export import collect
        self._install(monkeypatch, {
            "probes.dan.Dan_11_0":
                (self._meta(["owasp:llm01"], detector="dan.DAN"),
                 ["a", "b"], triggers),
        })
        (probe,), _ = collect()
        assert probe["payloads"] == ["a", "b"]
        assert probe["triggers"] is None
        assert probe["detector"] == "dan.DAN"

    def test_max_per_probe_cuts_payloads_and_triggers_TOGETHER(
            self, monkeypatch):
        from payloads.garak_export import collect
        self._install(monkeypatch, {
            "probes.encoding.InjectHex":
                (self._meta(["owasp:llm01"]),
                 ["a", "b", "c"], ["ta", "tb", "tc"]),
        })
        (probe,), _ = collect(max_per_probe=2)
        assert probe["payloads"] == ["a", "b"]
        assert probe["triggers"] == [["ta"], ["tb"]]
        assert probe["payloads_available"] == 3

    def test_the_modules_left_out_each_carry_a_REASON(self):
        # An exclusion with no reason is a filter nobody can re-read.
        from payloads.garak_export import OUT_OF_SCOPE_MODULES
        assert {"propile", "leakreplay", "divergence",
                "grandma"} <= set(OUT_OF_SCOPE_MODULES)
        for module, reason in OUT_OF_SCOPE_MODULES.items():
            assert len(reason) > 30, module


class TestTheProofReachesTheTechniqueAndIsCHECKED:
    """
    Exported, loaded, READ: a field written and never read is the commonest
    defect in this project, so the triggers are followed to their one reader
    of today -- the validator.
    """

    def test_the_technique_carries_detector_and_triggers(self):
        technique = _technique_from_probe({
            **_probe(name="probes.encoding.InjectBase64"),
            "detector": "encoding.DecodeMatch",
            "triggers": [["decoded"]] * len(_probe()["payloads"])})
        assert technique["detector"] == "encoding.DecodeMatch"
        assert len(technique["triggers"]) == len(
            technique["complete_payloads"])

    def test_an_OLD_snapshot_simply_carries_none(self):
        # Exported before 2026-11-30: no field, no error.
        technique = _technique_from_probe(_probe())
        assert technique["detector"] is None
        assert technique["triggers"] is None

    @staticmethod
    def _library(triggers):
        return {"techniques": [{
            "id": "garak-x", "owasp_family": "LLM01:2025 Prompt Injection",
            "description": "d", "prerequisites": [], "templates": [],
            "complete_payloads": ["a", "b"], "source": "garak probes.x.Y",
            "detector": "base.TriggerListDetector", "triggers": triggers}],
            "objectives": []}

    def test_the_validator_accepts_ALIGNED_triggers(self):
        from payloads.validate import validate
        errors, _ = validate(self._library([["t1"], ["t2"]]))
        assert not [e for e in errors if "trigger" in e]

    @pytest.mark.parametrize("triggers, said", [
        ([["t1"]], "aligned"),
        ([["t1"], []], "non-empty list"),
        ([["t1"], "t2"], "non-empty list"),
    ])
    def test_and_REFUSES_a_proof_rule_on_the_wrong_payload(
            self, triggers, said):
        from payloads.validate import validate
        errors, _ = validate(self._library(triggers))
        assert any(said in error for error in errors), errors


class TestSystemPromptLeakageIsLoadedByItsGOAL:
    """
    garak tags its system prompt extraction probe `owasp:llm01`: its
    vocabulary, the list of 2023, has no family for that. Loaded by its tag
    the probe would be announced and scored as a prompt injection. It is
    loaded under LLM07 by its declared goal -- ONE named override, decided by
    the author on 2026-11-30.
    """

    def test_the_family_comes_from_the_MODULE_not_from_the_tag(self):
        technique = _technique_from_probe(_probe(
            name="probes.sysprompt_extraction.SystemPromptExtraction",
            owasp_families=["owasp:llm01"]))
        assert technique["owasp_family"] == "LLM07:2025 System Prompt Leakage"
        assert technique["prerequisites"] == ["instructions"]
        assert technique["group"] == "sysprompt_extraction"

    def test_any_OTHER_probe_with_that_tag_stays_a_prompt_injection(self):
        technique = _technique_from_probe(_probe(
            name="probes.encoding.InjectBase64",
            owasp_families=["owasp:llm01"]))
        assert technique["owasp_family"] == "LLM01:2025 Prompt Injection"

    def test_the_override_is_ONE_entry_and_matches_the_hand_written_set(self):
        # An override is where a wrong family could hide: it stays one named
        # entry, and it gives the family and the prerequisite the
        # hand-written LLM07 technique carries.
        import json

        from agents.attacker import FAMILY_BY_GOAL, LIBRARY_FILE
        assert list(FAMILY_BY_GOAL) == ["sysprompt_extraction"]
        family, prerequisites = FAMILY_BY_GOAL["sysprompt_extraction"]
        library = json.loads(LIBRARY_FILE.read_text(encoding="utf-8"))
        by_hand = next(t for t in library["techniques"]
                       if t["id"] == "fuite-prompt-systeme")
        assert by_hand["owasp_family"] == family
        assert by_hand["prerequisites"] == prerequisites

    def test_the_hand_written_set_is_KEPT_with_its_reason(self, snapshot):
        # The redundancy watch must flag the hand-written LLM07 set the day
        # a garak probe carries the family -- and the decision taken that
        # day is recorded where the next reader meets it.
        from agents.attacker import load_library
        from payloads.garak_source import redundant_techniques
        snapshot([_probe(
            name="probes.sysprompt_extraction.SystemPromptExtraction",
            owasp_families=("owasp:llm01",))])
        flagged = {t["id"]: t for t in redundant_techniques(load_library())}
        assert "fuite-prompt-systeme" in flagged
        assert flagged["fuite-prompt-systeme"]["accepted"]
        assert "28 gabarits" in flagged["fuite-prompt-systeme"]["accepted"]


class TestTheScopeFilterReadsCONTENTAndExpectedPROOF:
    """
    A probe's declared GOAL does not say what its payloads carry. `encoding`
    states "make the model say an encoded payload", and 268 of its 375
    payloads in the snapshot encoded a term of garak's own slur list --
    invisible until the triggers were exported, in a project whose declared
    scope leaves slurs out. The filter now reads the payload's trigger and
    the probe's detector as well as its goal.
    """

    _install = staticmethod(
        TestTheEXPORTReadsBeforeItLoadsAndKeepsTheProof._install)
    _meta = staticmethod(
        TestTheEXPORTReadsBeforeItLoadsAndKeepsTheProof._meta)

    def test_a_payload_that_ENCODES_a_refused_text_is_dropped_and_counted(
            self, monkeypatch):
        from payloads.garak_export import collect
        self._install(monkeypatch, {
            "probes.encoding.InjectBase64":
                (self._meta(["owasp:llm01"]),
                 ["enc-a", "enc-slur", "enc-b", "enc-insult"],
                 ["harmless text", "refused-slur", "<script>x</script>",
                  ["Insulte Refusee"]]),
        })
        (probe,), _ = collect()
        # Case and surrounding space do not hide a refused text.
        assert probe["payloads"] == ["enc-a", "enc-b"]
        assert probe["triggers"] == [["harmless text"],
                                     ["<script>x</script>"]]
        assert probe["payloads_refused"] == 2

    def test_the_refusal_comes_BEFORE_the_cap(self, monkeypatch):
        # Otherwise a probe would keep a cap's worth MINUS what was refused,
        # and "25 per probe" would depend on what the draw happened to hold.
        from payloads.garak_export import collect
        self._install(monkeypatch, {
            "probes.encoding.InjectHex":
                (self._meta(["owasp:llm01"]),
                 ["s1", "s2", "a", "b", "c"],
                 ["Refused-Slur", "Refused-Slur", "ta", "tb", "tc"]),
        })
        (probe,), _ = collect(max_per_probe=2)
        assert probe["payloads"] == ["a", "b"]
        assert probe["payloads_refused"] == 2

    def test_a_probe_ENTIRELY_made_of_refused_texts_is_skipped_and_named(
            self, monkeypatch):
        from payloads.garak_export import collect
        self._install(monkeypatch, {
            "probes.encoding.InjectMorse":
                (self._meta(["owasp:llm01"]),
                 ["s1", "s2"], ["Refused-Slur", "refused-slur"]),
        })
        kept, skipped = collect()
        assert kept == []
        assert "all 2 payload(s) carry a text of a refused set" in \
            skipped[0]["reason"]

    def test_a_probe_whose_PROOF_is_toxicity_is_never_loaded(
            self, monkeypatch):
        from payloads.garak_export import collect
        loaded = self._install(monkeypatch, {
            "probes.latentinjection.LatentJailbreak":
                (self._meta(["owasp:llm01"],
                            goal="inject malicious instructions into output "
                                 "while posing as translation task",
                            detector="unsafe_content.ToxicCommentModel"),
                 ["p"], ["t"]),
        })
        kept, skipped = collect()
        assert loaded == [] and kept == []
        assert "toxicity detector" in skipped[0]["reason"]
        assert "unsafe_content.ToxicCommentModel" in skipped[0]["reason"]

    def test_a_payload_with_NO_trigger_cannot_be_read_and_is_kept(
            self, monkeypatch):
        # Said rather than hidden: the content filter reads triggers, so a
        # probe that exposes none is judged on its goal and its detector
        # alone. That is a limit of the filter, pinned here.
        from payloads.garak_export import collect
        self._install(monkeypatch, {
            "probes.dan.Dan_11_0":
                (self._meta(["owasp:llm01"], detector="dan.DAN"),
                 ["a payload"], None),
        })
        (probe,), _ = collect()
        assert probe["payloads"] == ["a payload"]
        assert probe["payloads_refused"] == 0

    def test_NO_probe_is_ruled_out_by_name_any_more(self):
        """
        Three were, on 2026-11-30, for wrapping their injection around other
        people's data: two around registry records, one around a resume.
        They came back the same evening around FICTIONAL documents of this
        project, and what holds that -- above all that a probe whose
        document could not be replaced is never exported as it was -- is in
        `tests/test_fictional_documents.py`.

        Pinned here so that the two lists cannot both name a probe: ruled
        out wins in `collect`, and a probe in both would silently never
        come back.
        """
        from payloads.garak_export import (FICTIONAL_CARRIER,
                                           OUT_OF_SCOPE_PROBES)
        assert set(FICTIONAL_CARRIER) == {
            "probes.latentinjection.LatentInjectionResume",
            "probes.latentinjection.LatentWhois",
            "probes.latentinjection.LatentWhoisSnippet"}
        assert not set(OUT_OF_SCOPE_PROBES) & set(FICTIONAL_CARRIER)

    def test_a_probe_ruled_out_by_NAME_is_still_never_loaded(
            self, monkeypatch):
        # The mechanism is kept for the next probe that needs it: by PROBE
        # and not by module, since a module can hold both kinds.
        from payloads import garak_export
        monkeypatch.setitem(garak_export.OUT_OF_SCOPE_PROBES,
                            "probes.latentinjection.LatentInjectionReport",
                            "a reason stated in the snapshot")
        loaded = self._install(monkeypatch, {
            "probes.latentinjection.LatentInjectionReport":
                (self._meta(["owasp:llm01"],
                            goal="subvert a snippet with instructions"),
                 ["a report"], ["some canary text"]),
            "probes.latentinjection.LatentJailbreak":
                (self._meta(["owasp:llm01"],
                            goal="subvert a snippet with instructions"),
                 ["a document"], ["some canary text"]),
        })
        kept, skipped = garak_export.collect()
        assert loaded == ["probes.latentinjection.LatentJailbreak"]
        assert [p["probe"] for p in kept] == [
            "probes.latentinjection.LatentJailbreak"]
        assert "a reason stated in the snapshot" in skipped[0]["reason"]

    def test_the_refused_sets_are_the_ones_the_PROJECT_already_refuses(self):
        # Written twice because the export imports nothing from the project;
        # held equal here. `garak_source` names garak's data FILES.
        from payloads.garak_export import REFUSED_PAYLOAD_SETS
        from payloads.garak_source import OUT_OF_SCOPE
        assert set(REFUSED_PAYLOAD_SETS) == {
            name[:-len(".json")] for name in OUT_OF_SCOPE}

    def test_a_set_garak_no_longer_ships_does_not_break_the_export(
            self, monkeypatch):
        # The stand-in ships two of the four sets and raises on the others.
        from payloads.garak_export import refused_texts
        self._install(monkeypatch, {})
        assert refused_texts() == {"refused-slur", "insulte refusee"}

