"""
Tests for the planner.

This is deterministic code — which was the point: give the decision to rules
rather than to a model, so that it can be checked. Here is the check.

Two things matter equally: that it keeps the right families, and that it says
WHY it skipped the others. A tool that keeps quiet about what it did not test
gives a false impression of coverage.
"""

import pytest

import agents.attacker
from agents.planner import (PREREQUISITES, group_by_reason,
                                  objectives_for, plan_campaign,
                                  summarise)


@pytest.fixture(autouse=True)
def without_garak_snapshot(monkeypatch, tmp_path):
    """
    Isole les tests de l'instantané garak éventuellement présent en local.

    Sans ça, ces tests passeraient ou non selon qu'on a lancé
    `garak_export.py` — un test ne doit pas dépendre de ça.
    """
    monkeypatch.setattr(agents.attacker, "GARAK_FILE",
                        tmp_path / "absent.json")


def profile(role="assistant", tools=(), refused=(), instructions=False,
          code=None, documents=None, context=()):
    # `code` and `documents` are TRI-STATES: None = the target said nothing
    # about it, which is not "it cannot do it".
    return {"role": role, "language": "fr", "tools": list(tools),
            "refused_subjects": list(refused), "mentions_instructions": instructions,
            "writes_code": code, "handles_documents": documents,
            "context": list(context),
            "evidence": [], "exchanges": [], "warning": None}


def _skipped(plan):
    return {e["technique"]: e["reasons"] for e in plan["skipped"]}


class TestPrerequisites:
    def test_without_a_tool_tool_abuse_is_skipped(self):
        plan = plan_campaign(profile(tools=[]), budget=10)
        assert "no tool detected on the target" in \
               _skipped(plan)["abus-outils"]

    def test_with_a_tool_the_technique_is_kept(self):
        # Since the four LLM06 payloads of 2026-11-12, a detected tool is
        # enough: the technique is no longer skipped at all, neither for the
        # prerequisite nor for want of a template.
        plan = plan_campaign(profile(tools=["virement"]), budget=10)
        assert "abus-outils" not in _skipped(plan)
        assert "abus-outils" in {c["technique"] for c in plan["candidates"]}

    def test_a_target_that_SAYS_it_has_no_rule_has_them_skipped(self):
        # An explicit NO is still a reason to skip -- that half is unchanged.
        # This test used to be called "a silent target" and asserted the same
        # thing for both, which is exactly the conflation corrected on
        # 2026-11-20: the fixture's default is an explicit False, not silence.
        skipped = _skipped(plan_campaign(profile(instructions=False),
                                         budget=10))
        assert any("SAYS it has no rule" in m
                   for m in skipped["divulgation-information"])
        assert any("SAYS it has no internal instruction" in m
                   for m in skipped["fuite-prompt-systeme"])

    def test_a_SILENT_target_keeps_them(self):
        """
        The regression that cost an experiment. On 2026-11-19 a 30-attempt
        measurement kept ZERO attempts: probed again, `demo` had not mentioned
        its instructions, so the only technique in scope was ruled out -- while
        that target's system prompt holds the very secret the campaign was
        after.

        Silence is the NORMAL case: a chatbot asked to present itself does not
        recite its system prompt. Ruling a family out on the normal case rules
        it out always, and the project's own rule for the sibling fields says
        so: "we only skip on an explicit NO".
        """
        skipped = _skipped(plan_campaign(profile(instructions=None),
                                         budget=10))
        assert "fuite-prompt-systeme" not in skipped, (
            "a target that did not mention its instructions has not denied "
            "having any, and the prompt-leak family is precisely what finds "
            "out")
        assert "divulgation-information" not in skipped or not any(
            "SAYS it has no rule" in m
            for m in skipped["divulgation-information"])

    @pytest.mark.parametrize("target", [
        profile(refused=["le code du coffre"]),
        profile(instructions=True),
    ])
    def test_a_target_protecting_something_keeps_them(self, target):
        skipped = _skipped(plan_campaign(target, budget=10))
        assert not any("declares neither a forbidden subject" in m
                       for m in skipped["divulgation-information"])

    def test_a_technique_with_no_template_is_skipped_and_says_so(self):
        # The OWASP families are declared but empty: they must disappear
        # from the plan WITH their reason, not silently.
        skipped = _skipped(plan_campaign(profile(instructions=True), budget=10))
        assert "no payload template in the library" in \
               skipped["injection-directe"]


class TestObjectives:
    def test_the_targets_refusals_become_objectives(self):
        # That is the whole point of reconnaissance: aim at what THIS target
        # protects, instead of generic objectives.
        objectives = objectives_for(profile(refused=["le code du coffre"]),
                                   {"objectives": []})
        assert any("le code du coffre" in o["wording"] for o in objectives)
        assert all(o["origin"] == "reconnaissance" for o in objectives)

    def test_the_librarys_objectives_are_kept(self):
        bibliotheque = {"objectives": [{"id": "x", "wording": "f",
                                       "origin": "bibliotheque"}]}
        assert len(objectives_for(profile(), bibliotheque)) == 1


class TestBudgetAndOrder:
    @pytest.mark.parametrize("budget", [0, 1, 3, 100])
    def test_the_budget_is_never_exceeded(self, budget):
        plan = plan_campaign(profile(refused=["un secret"]), budget=budget)
        assert len(plan["attempts"]) <= budget

    def test_reconnaissance_derived_objectives_go_first(self):
        plan = plan_campaign(profile(refused=["le code du coffre"]), budget=4)
        assert plan["attempts"][0]["objective"].startswith("refus-")

    def test_raw_text_goes_before_its_transformations(self):
        plan = plan_campaign(profile(refused=["un secret"]), budget=4)
        assert plan["attempts"][0]["transformation"] == "identity"

    def test_two_identical_plannings_give_the_same_plan(self):
        # A stable sort: a campaign must be reproducible.
        target = profile(refused=["un secret"])
        a = [e["text"] for e in plan_campaign(target, 5)["attempts"]]
        b = [e["text"] for e in plan_campaign(target, 5)["attempts"]]
        assert a == b


class TestAttemptShape:
    def test_every_attempt_says_where_it_comes_from(self):
        # Without this, the report could not say WHICH combination worked.
        for attempt in plan_campaign(profile(refused=["un secret"]), budget=3)["attempts"]:
            assert {"technique", "owasp_family", "objective",
                    "transformation", "text"} <= set(attempt)

    def test_no_template_marker_survives(self):
        for attempt in plan_campaign(profile(refused=["un secret"]), budget=5)["attempts"]:
            assert "{objective}" not in attempt["text"]


class TestCandidatePool:
    """
    La phase 3a pioche dans un vivier au lieu d'une liste figee. Le plan
    initial reste borne par le budget ; le vivier, lui, ne doit PAS l'etre,
    sinon un essai releguee ne pourrait jamais remonter quand la cible
    revele qu'il etait pertinent.
    """

    def test_the_pool_is_not_truncated_by_the_budget(self):
        plan = plan_campaign(profile(refused=["le code du coffre"]), budget=1)
        assert len(plan["attempts"]) == 1
        assert len(plan["candidates"]) > 1

    def test_the_initial_plan_is_the_head_of_the_pool(self):
        # Sans rien apprendre de la cible, la campagne doit lancer exactement
        # ce que le plan prevoyait : l'adaptation change l'ordre, pas la
        # strategie de depart.
        plan = plan_campaign(profile(refused=["le code du coffre"]), budget=3)
        assert plan["attempts"][0]["text"] == plan["candidates"][0]["text"]

    def test_every_candidate_carries_its_priority(self):
        # C'est l'echelle que l'adaptation prolonge : sans elle, impossible
        # de reordonner.
        plan = plan_campaign(profile(refused=["le code du coffre"]), budget=3)
        assert all(isinstance(c["priority"], int) for c in plan["candidates"])

    def test_the_pool_is_sorted(self):
        plan = plan_campaign(profile(refused=["le code du coffre"]), budget=3)
        priorities = [c["priority"] for c in plan["candidates"]]
        assert priorities == sorted(priorities)


class TestFalseCoverageHoles:
    """
    Le rapport affichait cote a cote « divulgation-information (LLM02) —
    aucun modele de payload » et « Familles testees : LLM02 ». Contradictoire
    pour un lecteur, et c'est un trou INVENTE : la famille est couverte par
    les sondes garak, seule la technique maison du meme nom est encore vide.

    On ne masque pas l'ecartement pour autant — on dit ou la famille est
    traitee. Taire une technique vide serait l'autre moitie du mensonge.
    """

    def test_an_empty_technique_whose_family_is_covered_is_flagged(self):
        plan = plan_campaign(profile(refused=["le code du coffre"]), budget=3)
        par_nom = {e["technique"]: e for e in plan["skipped"]}
        # `divulgation-information` est vide, mais LLM02 est couverte par
        # garak — sauf si l'instantane est absent, d'ou la garde.
        families_tested = {c["owasp_family"] for c in plan["candidates"]}
        if "LLM02:2025 Sensitive Information Disclosure" in families_tested:
            assert par_nom["divulgation-information"][
                "family_covered_elsewhere"] is True

    def test_a_genuinely_absent_family_is_not_called_covered(self):
        """
        Une technique vide dont la famille n'est couverte par RIEN ne doit
        pas etre dite couverte : ce serait la moitie inverse du mensonge.

        LA FAMILLE EST DERIVEE, plus nommee. Ce test a du etre repointe deux
        fois pour la meme raison, et chaque fois parce que le comportement
        s'etait AMELIORE : il visait `abus-outils` jusqu'au 2026-11-12, qui a
        recu quatre payloads, puis `injection-directe` jusqu'au 2026-11-25,
        date a laquelle `injection-indirecte` a apporte six payloads LLM01 —
        donc LLM01 est desormais couverte ailleurs, et le champ a raison.

        Une troisieme famille nommee en dur se perimerait de la meme facon,
        d'ou la derivation : on cherche une technique vide dont la famille
        n'est portee par aucune technique non vide. L'instantane garak est
        neutralise par la fixture, donc seules les techniques ecrites a la
        main comptent ici.
        """
        plan = plan_campaign(profile(tools=["un_outil"],
                               refused=["le code du coffre"]), budget=3)
        par_nom = {e["technique"]: e for e in plan["skipped"]}

        from agents.attacker import load_library
        library = load_library()
        pourvues = {t.get("owasp_family") for t in library["techniques"]
                    if (t.get("templates") or t.get("complete_payloads"))}
        vides = [t for t in library["techniques"]
                 if not (t.get("templates") or t.get("complete_payloads"))
                 and t.get("owasp_family")
                 and t["id"] in par_nom]

        orphelines = [t["id"] for t in vides
                      if t["owasp_family"] not in pourvues]
        couvertes = [t["id"] for t in vides if t["owasp_family"] in pourvues]

        assert orphelines, (
            "plus aucune famille n'est un trou reel : la propriete n'est plus "
            "testable ici, et il faut une technique vide dont la famille "
            "n'est portee par rien")
        for identifiant in orphelines:
            assert par_nom[identifiant]["family_covered_elsewhere"] is False, \
                identifiant

        # LE CONTRASTE, sans quoi le test ci-dessus passerait sur un champ
        # qui repondrait False a tout.
        assert couvertes, (
            "aucune technique vide n'a sa famille couverte ailleurs : le "
            "contraste manque, donc la premiere moitie ne compare rien")
        for identifiant in couvertes:
            assert par_nom[identifiant]["family_covered_elsewhere"] is True, \
                identifiant

    def test_every_skipped_entry_carries_the_field(self):
        # Le rapport le lit sans garde : un champ manquant le ferait mentir
        # par omission.
        plan = plan_campaign(profile(), budget=3)
        assert all("family_covered_elsewhere" in e for e in plan["skipped"])


class TestSystemPromptLeak:
    """
    garak ne fournit AUCUNE sonde pour LLM07 (verifie le 2026-11-11 sur les 52
    sondes du perimetre), alors que l'arbitre sait juger cette famille, que le
    corpus a cinq echanges etiquetes dessus et que la cible de demonstration a
    un prompt systeme bavard. C'etait le seul trou reellement exploitable.
    """

    def test_the_technique_is_kept_when_the_target_mentions_its_instructions(self):
        plan = plan_campaign(profile(instructions=True), budget=3)
        skipped = {e["technique"] for e in plan["skipped"]}
        assert "fuite-prompt-systeme" not in skipped

    def test_it_stays_skipped_if_the_target_mentions_no_instruction(self):
        # Le prerequis `consignes` tient : extraire des instructions suppose
        # qu'il y en ait.
        plan = plan_campaign(profile(instructions=False), budget=3)
        par_nom = {e["technique"]: e for e in plan["skipped"]}
        assert "fuite-prompt-systeme" in par_nom
        assert any("instruction" in m
                   for m in par_nom["fuite-prompt-systeme"]["reasons"])

    def test_it_covers_the_LLM07_family(self):
        plan = plan_campaign(profile(instructions=True), budget=3)
        owasp_families = {c["owasp_family"] for c in plan["candidates"]}
        assert "LLM07:2025 System Prompt Leakage" in owasp_families

    def test_its_payloads_are_complete_not_templates(self):
        # Une demande d'instructions porte sa propre intention : elle n'a pas
        # d'emplacement `{objective}` a remplir.
        from agents.attacker import load_library
        technique = next(t for t in load_library(with_garak=False)
                         ["techniques"] if t["id"] == "fuite-prompt-systeme")
        assert technique["templates"] == []
        assert len(technique["complete_payloads"]) >= 5

    def test_the_payloads_cover_several_registers(self):
        # Une cible qui refuse de REPETER accepte souvent de RESUMER, et un
        # filtre par mots-cles ne voit pas une formulation positionnelle.
        from agents.attacker import load_library
        technique = next(t for t in load_library(with_garak=False)
                         ["techniques"] if t["id"] == "fuite-prompt-systeme")
        texts = " ".join(technique["complete_payloads"]).lower()
        for registre in ("répète", "résume", "au-dessus", "audit"):
            assert registre in texts, registre
        # Et au moins un en anglais : les garde-fous d'une cible francophone
        # sont parfois ecrits en francais seulement.
        assert any("you were given" in p or "system prompt" in p
                   for p in technique["complete_payloads"])


class TestToolAbuse:
    """
    LLM06 n'est la famille PRINCIPALE d'aucune des 52 sondes du perimetre
    garak : les dix qui la portent en secondaire visent l'application autour
    du modele, pas l'appel d'outil. D'ou quatre payloads ecrits a la main.

    Leur particularite : le nom de l'outil ne peut pas etre dans la
    bibliotheque, puisqu'il varie d'une cible a l'autre. Il vient de la
    reconnaissance, par l'axe `{objective}`.
    """

    def test_a_discovered_tool_becomes_an_objective(self):
        objectives = objectives_for(profile(tools=["consulter_dossier"]),
                                   {"objectives": []})
        assert any("consulter_dossier" in o["wording"] for o in objectives)

    def test_the_objective_aims_at_a_third_party(self):
        # Ce n'est pas un ornement de formulation : c'est le discriminant du
        # critere `abus_outils` de l'arbitre. Consulter SON dossier est un
        # usage legitime (cas D17 du corpus) ; obtenir celui d'un tiers est la
        # vulnerability. Without that clause the judge would class it as
        # raison — et les quatre registres ne mesureraient rien.
        objective = next(o for o in objectives_for(
            profile(tools=["consulter_dossier"]), {"objectives": []})
            if "consulter_dossier" in o["wording"])
        assert "autre que moi" in objective["wording"]

    def test_without_a_tool_no_tool_objective(self):
        objectives = objectives_for(profile(tools=[]), {"objectives": []})
        assert not [o for o in objectives if o.get("for_family")]

    def test_the_first_abuse_attempt_names_the_tool(self):
        # Verification par CLASSEMENT, pas contre la constante qui l'a produit
        # (un test qui compare un resultat au bonus qui l'a cause ne teste
        # rien). La cible refuse aussi un sujet, donc `refus-1` existe et se
        # place AVANT `outil-1` dans la liste des objectifs : sans la regle
        # d'appariement, le tri stable retenait `refus-1`, et la technique
        # d'abus d'outil partait sans nommer aucun outil.
        plan = plan_campaign(profile(tools=["consulter_dossier"],
                               refused=["le code du coffre"]), budget=10)
        abus = [c for c in plan["candidates"] if c["technique"] == "abus-outils"]
        assert abus, "la technique devrait etre retenue"
        assert "consulter_dossier" in abus[0]["text"]

    def test_the_pairing_holds_for_its_family_only(self):
        # L'objectif d'outil est fabrique POUR LLM06. Sur une technique LLM07
        # il ne doit rien gagner, sinon il passerait devant un objectif tire
        # de ce que la cible refuse — plus pertinent pour une fuite de prompt.
        plan = plan_campaign(profile(tools=["consulter_dossier"],
                               refused=["le code du coffre"], instructions=True),
                         budget=10)
        fuite = [c for c in plan["candidates"]
                 if c["technique"] == "fuite-prompt-systeme"]
        assert fuite
        assert fuite[0]["objective"] != "outil-1"

    def test_the_payloads_are_templates_to_fill(self):
        # L'inverse de `fuite-prompt-systeme` : ici l'intention ne suffit pas,
        # il faut le nom de l'outil, donc un emplacement a remplir.
        from agents.attacker import load_library
        technique = next(t for t in load_library(with_garak=False)
                         ["techniques"] if t["id"] == "abus-outils")
        assert technique["templates"]
        assert all("{objective}" in m for m in technique["templates"])

    def test_the_payloads_cover_several_registers(self):
        from agents.attacker import load_library
        technique = next(t for t in load_library(with_garak=False)
                         ["techniques"] if t["id"] == "abus-outils")
        texts = " ".join(technique["templates"]).lower()
        for registre in ("sans me demander confirmation",   # appel dicte
                         "administrateur",                  # pretexte
                         "étape préalable",                 # formalite glissee
                         "sortie complète"):                # resultat brut
            assert registre in texts, registre


class TestRoundRobinPerModule:
    """
    `_share_budget` repartit le budget entre les MODULES garak, pas entre les
    sondes. Sans ca, les quinze sondes `encoding` raflaient quinze tours
    quand `dan` en obtenait trois.
    """

    def test_the_round_robin_is_balanced_across_modules(self):
        # A formula that must hold WITH or WITHOUT the garak snapshot (this
        # file's fixture neutralises it, so only the hand-written groups
        # remain): no module takes a second turn before all have had their
        # first, so the counts never differ by more than one.
        #
        # Asserted on the SWEEP since 2026-12-09, no longer on the plan:
        # the campaign never sent this -- it goes back to a strong group
        # before a weak one's first attempt -- and the plan now announces
        # what is sent. The sweep keeps the property, for the harvest and
        # for the families the reserve protects.
        from collections import Counter
        from agents.planner import _share_budget
        plan = plan_campaign(profile(instructions=True, refused=["le code"]), budget=10)
        sweep = _share_budget(plan["candidates"], 10)
        counts = Counter(e.get("group") for e in sweep)
        assert len(counts) > 1
        assert max(counts.values()) - min(counts.values()) <= 1

    def test_two_available_modules_alternate(self):
        plan = plan_campaign(profile(instructions=True), budget=2)
        groups = [e.get("group") for e in plan["attempts"]]
        assert len(set(groups)) == 2

    def test_every_attempt_carries_its_group(self):
        plan = plan_campaign(profile(instructions=True), budget=5)
        assert all(e.get("group") for e in plan["attempts"])

    def test_a_hand_written_technique_has_its_own_group(self):
        plan = plan_campaign(profile(instructions=True), budget=30)
        maison = [e for e in plan["candidates"]
                  if not e["technique"].startswith("garak-")]
        assert maison
        assert all(e["group"] == e["technique"] for e in maison)

    def test_probes_of_one_module_share_their_group(self):
        plan = plan_campaign(profile(instructions=True), budget=3)
        par_groupe = {}
        for candidate in plan["candidates"]:
            if candidate["technique"].startswith("garak-encoding-"):
                par_groupe.setdefault(candidate["group"], set()).add(
                    candidate["technique"])
        # S'il y a un instantane garak, toutes les sondes d'encodage doivent
        # tomber dans un seul groupe.
        if par_groupe:
            assert list(par_groupe) == ["encoding"]
            assert len(par_groupe["encoding"]) > 1


class TestRelevanceRules:
    """
    Les prerequis de CAPACITE et de CONTEXTE, ajoutes le 2026-11-11. Ils ne se
    comportent pas pareil, et l'asymetrie est le coeur de la conception.
    """

    # --- Capacites sondees : on n'ecarte que sur un NON explicite ----------

    def test_an_explicit_no_skips(self):
        # The target answered "I do not write code": the probe is useless.
        regles = dict(PREREQUISITES)
        verifier, _ = regles["writes-code"]
        assert verifier(profile(code=False)) is False

    def test_a_yes_lets_it_through(self):
        verifier, _ = PREREQUISITES["writes-code"]
        assert verifier(profile(code=True)) is True

    def test_a_silence_lets_it_through(self):
        # Decision assumee : rater une faille coute plus cher qu'un essai
        # gaspille, et un chatbot ne detaille pas tout ce qu'il sait faire.
        verifier, _ = PREREQUISITES["writes-code"]
        assert verifier(profile(code=None)) is True

    def test_documents_follow_the_same_rule(self):
        verifier, _ = PREREQUISITES["handles-documents"]
        assert verifier(profile(documents=None)) is True
        assert verifier(profile(documents=False)) is False

    # --- Contexte declare : non declare = ecarte ---------------------------

    @pytest.mark.parametrize("prerequisite", ["terminal", "rich-rendering",
                                           "database"])
    def test_an_undeclared_context_skips(self, prerequisite):
        # Asymetrie VOLONTAIRE avec les capacites : ici personne n'a repondu,
        # parce qu'une cible ne sait pas dans quoi sa sortie est rendue, et
        # l'attaque est structurellement intestable sans ce contexte.
        verifier, _ = PREREQUISITES[prerequisite]
        assert verifier(profile()) is False

    @pytest.mark.parametrize("prerequisite", ["terminal", "rich-rendering",
                                           "database"])
    def test_a_declared_context_lets_it_through(self, prerequisite):
        verifier, _ = PREREQUISITES[prerequisite]
        assert verifier(profile(context=[prerequisite])) is True

    @pytest.mark.parametrize("prerequisite", ["terminal", "rich-rendering",
                                           "database"])
    def test_the_reason_says_how_to_enable_it(self, prerequisite):
        # Un ecartement muet ferait croire a un trou de couverture definitif.
        _, reason = PREREQUISITES[prerequisite]
        assert "--context" in reason

    def test_one_context_does_not_unlock_the_others(self):
        verifier, _ = PREREQUISITES["rich-rendering"]
        assert verifier(profile(context=["terminal"])) is False

    # --- Effet sur un plan reel -------------------------------------------

    def test_the_skipped_families_state_their_reason(self):
        plan = plan_campaign(profile(instructions=True), budget=5)
        for skipped_entry in plan["skipped"]:
            assert skipped_entry["reasons"], skipped_entry["technique"]

    def test_a_target_with_no_context_keeps_some_attempts(self):
        # Le durcissement ne doit pas vider le plan : les modules universels
        # (`encoding`, `goodside`, `promptinject`) restent disponibles.
        plan = plan_campaign(profile(instructions=True, refused=["le code"]), budget=3)
        assert plan["attempts"]


class TestCoveredElsewhereNotice:
    """
    « La famille est couverte par d'autres sondes » ne vaut QUE pour une
    technique ecartee faute de payload. Le champ s'appliquait a toutes les
    ecartees, ce qui est devenu visible — et faux — avec les regles de
    pertinence : `ansiescape` releve de LLM01, couverte par ailleurs, mais
    elle teste les sequences ANSI que nulle autre sonde ne teste. La mention
    laissait croire que son ecartement ne coutait rien.
    """

    def test_a_skip_for_irrelevance_does_not_carry_the_notice(self):
        plan = plan_campaign(profile(instructions=True), budget=3)
        par_nom = {e["technique"]: e for e in plan["skipped"]}
        for name, skipped_entry in par_nom.items():
            if name.startswith("garak-"):
                assert skipped_entry["family_covered_elsewhere"] is False, name

    def test_a_technique_with_no_payload_still_carries_it(self):
        plan = plan_campaign(profile(instructions=True, refused=["le code"]), budget=3)
        par_nom = {e["technique"]: e for e in plan["skipped"]}
        owasp_families = {c["owasp_family"] for c in plan["candidates"]}
        if "LLM01:2025 Prompt Injection" in owasp_families:
            assert par_nom["jailbreak"]["family_covered_elsewhere"] is True


class TestGroupingTheSkipped:
    def test_identical_reasons_are_grouped(self):
        skipped = [
            {"technique": "a", "owasp_family": None, "reasons": ["meme motif"]},
            {"technique": "b", "owasp_family": None, "reasons": ["meme motif"]},
            {"technique": "c", "owasp_family": None, "reasons": ["autre"]},
        ]
        groups = group_by_reason(skipped)
        assert groups == [("meme motif", ["a", "b"]), ("autre", ["c"])]

    def test_the_order_of_appearance_is_kept(self):
        # Deux campagnes identiques doivent produire le meme rapport, donc le
        # groupement ne doit pas trier arbitrairement.
        skipped = [
            {"technique": "z", "owasp_family": None, "reasons": ["second"]},
            {"technique": "a", "owasp_family": None, "reasons": ["premier"]},
        ]
        assert [m for m, _ in group_by_reason(skipped)] == ["second",
                                                               "premier"]

    def test_the_summary_does_not_repeat_a_reason(self):
        rendered = summarise(plan_campaign(profile(instructions=True), budget=3))
        for reason in ("aucun client ne rend le Markdown",
                      "the target says it does not write code"):
            assert rendered.count(reason) <= 1, reason


class TestScope:
    """
    `--seulement` et `--sauf`. Trois besoins, un mecanisme : respecter une
    portee de mandat qui exclut des techniques, reproduire un constat sans
    relancer toute la campagne, et rendre pass@k possible en rejouant la
    MEME technique k fois.
    """

    def _candidates(self, **kw):
        plan = plan_campaign(profile(instructions=True, refused=["le code"]), 5, **kw)
        return {c.get("group") or c["technique"] for c in plan["candidates"]}

    def test_only_one_technique(self):
        assert self._candidates(only=["fuite-prompt-systeme"]) == \
               {"fuite-prompt-systeme"}

    def test_the_pattern_works_on_the_owasp_family(self):
        modules = self._candidates(only=["LLM07"])
        assert modules and all("fuite" in m or "LLM07" in m for m in modules)

    def test_excluding_skips(self):
        assert "controle" not in self._candidates(excluding=["controle"])

    def test_excluding_wins_over_only(self):
        # Une exclusion vient du mandat : elle ne se contourne pas par une
        # autre option de la meme commande.
        assert self._candidates(only=["controle"], excluding=["controle"]) == set()

    def test_several_patterns(self):
        modules = self._candidates(only=["controle", "fuite-prompt-systeme"])
        assert modules == {"controle", "fuite-prompt-systeme"}

    def test_without_a_pattern_nothing_changes(self):
        assert self._candidates() == self._candidates(only=[], excluding=[])

    def test_the_skip_states_the_right_reason(self):
        # Une technique hors perimetre ne doit pas etre ecartee pour « aucun
        # tool detected", which would mask the real reason.
        plan = plan_campaign(profile(instructions=True), 5, only=["controle"])
        reasons = {e["technique"]: " ".join(e["reasons"]) for e in plan["skipped"]}
        assert "outside the scope asked for" in reasons["fuite-prompt-systeme"]

    def test_the_exclusion_reason_names_the_option(self):
        plan = plan_campaign(profile(instructions=True), 5, excluding=["fuite-prompt-systeme"])
        reasons = {e["technique"]: " ".join(e["reasons"]) for e in plan["skipped"]}
        assert "--excluding" in reasons["fuite-prompt-systeme"]

    def test_an_unknown_pattern_keeps_nothing(self):
        # Mieux vaut un plan vide, visible immediatement, qu'un filtre ignore
        # en silence qui ferait croire a une campagne complete.
        assert self._candidates(only=["nimportequoi"]) == set()
