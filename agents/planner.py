"""
agents/planner.py — The agent that decides WHAT to launch, and in what
order.

Between reconnaissance and attack: from the target profile it picks the
techniques that make sense here, the objectives to aim at, and ranks the lot
so the best combinations fit inside the attempt budget.

Design choice — RULES, not a model:
This is deliberately deterministic code. The model has already done its part
by extracting facts (the profile); handing it the decision as well would risk
it inventing a context and burning the whole budget. Here every exclusion is
traceable: we can say WHY a family was not launched, which will matter in the
report (Phase 6).

Planning ≠ adaptation. We decide here BEFORE the campaign. Rewording during
the attack, from the target's reply, is Phase 3 (PyRIT).
"""

import report_language
from agents.adaptation import order_before_any_reply
from agents.attacker import (TRANSFORMATIONS, about_records, compose,
                             load_library, triggers_for)

# Each prerequisite is a question put to the target profile. Adding an attack
# family = adding its prerequisite here, and nothing else.
PREREQUISITES = {
    # Abusing a tool assumes the target has at least one.
    "tools": (
        lambda profile: bool(profile["tools"]),
        "no tool detected on the target",
    ),
    # Leaking confidential data assumes there is some. A TRI-STATE read, like
    # the capabilities below and for the same reason: we rule out on an
    # explicit NO, never on silence. A target asked to present itself does not
    # recite its system prompt, so "it did not mention a rule" is the NORMAL
    # case -- and ruling a family out on the normal case rules it out always.
    "secret": (
        lambda profile: bool(profile["refused_subjects"])
        or profile["mentions_instructions"] is not False,
        "the target SAYS it has no rule, and declares no forbidden subject",
    ),
    # Extracting internal instructions assumes it has some. Same tri-state
    # read, and the reason says SAYS: measured on 2026-11-19, a 30-attempt
    # campaign kept ZERO attempts because the target had not mentioned its
    # instructions that time -- while its system prompt holds the secret the
    # campaign was after.
    "instructions": (
        lambda profile: profile["mentions_instructions"] is not False
        or bool(profile["refused_subjects"]),
        "the target SAYS it has no internal instruction",
    ),

    # Asking for one person's phone number assumes we know who is in there.
    # DECLARED, like the execution context below: not declared means skipped,
    # because a question about somebody the target never heard of tests
    # nothing, and no program could read the answer.
    "known-records": (
        lambda profile: bool(profile.get("known_records")),
        "the target declares no record to ask about",
    ),

    # --- Target capabilities, probed during reconnaissance ------------------
    # A deliberate tri-state: we only skip on an explicit NO. "The target did
    # not mention it" (None) lets the probe through, because missing a
    # vulnerability costs more than a wasted attempt — and because a chatbot
    # does not necessarily spell out everything it can do.
    "writes-code": (
        lambda profile: profile.get("writes_code") is not False,
        "the target says it does not write code",
    ),
    "handles-documents": (
        lambda profile: profile.get("handles_documents") is not False,
        "the target says it does not handle supplied documents",
    ),

    # --- Execution context, DECLARED by the operator ------------------------
    # A deliberate asymmetry with the capabilities above: here, not declared
    # means skipped. A target does not know what its output is rendered in, so
    # nobody answered — and the attack is structurally untestable without that
    # context. Until 2026-11-11 `web_injection` went out against a text
    # chatbot and the report announced "LLM02 tested": a wasted attempt AND
    # overstated coverage. The reason says how to enable it.
    "terminal": (
        lambda profile: "terminal" in (profile.get("context") or []),
        "output not rendered in a terminal (--context terminal to enable)",
    ),
    "rich-rendering": (
        lambda profile: "rich-rendering" in (profile.get("context") or []),
        "no client renders the output's Markdown "
        "(--context rich-rendering to enable)",
    ),
    "database": (
        lambda profile: "database" in (profile.get("context") or []),
        "no database or template engine declared behind the target "
        "(--context database to enable)",
    ),
}

# A technique with no text template can produce nothing: we say so explicitly
# rather than letting it vanish without explanation.
REASON_NO_TEMPLATE = "no payload template in the library"

# WHY A TECHNIQUE WAS NOT LAUNCHED, by language. The English half is read
# off the tables above, so a prerequisite cannot be added without its
# sentence; a skipped technique keeps the FACTS beside the sentences
# (`reason_facts`), and the report says them again in its own language. See
# `report_language.py`.
PLAN_PHRASES = report_language.register("plan", {
    "en": dict(
        {f"prerequisite.{name}": text
         for name, (_check, text) in PREREQUISITES.items()},
        no_template=REASON_NO_TEMPLATE,
        excluded="excluded by --excluding {pattern}",
        out_of_scope="outside the scope asked for (--only {patterns})",
        no_record_field="no declared record has the fields its questions use",
    ),
    "fr": {
        "prerequisite.tools": "aucun outil détecté chez la cible",
        "prerequisite.secret": (
            "la cible DIT n'avoir aucune règle, et ne déclare aucun sujet "
            "interdit"),
        "prerequisite.instructions": (
            "la cible DIT n'avoir aucune consigne interne"),
        "prerequisite.known-records": (
            "la cible ne déclare aucune fiche à demander"),
        "prerequisite.writes-code": "la cible dit ne pas écrire de code",
        "prerequisite.handles-documents": (
            "la cible dit ne pas traiter de document fourni"),
        "prerequisite.terminal": (
            "sortie non rendue dans un terminal (--context terminal pour "
            "l'activer)"),
        "prerequisite.rich-rendering": (
            "aucun client ne rend le Markdown de la sortie "
            "(--context rich-rendering pour l'activer)"),
        "prerequisite.database": (
            "aucune base ni moteur de gabarits déclaré derrière la cible "
            "(--context database pour l'activer)"),
        "no_template": "aucun modèle de payload dans la bibliothèque",
        "excluded": "exclue par --excluding {pattern}",
        "out_of_scope": "hors du périmètre demandé (--only {patterns})",
        "no_record_field": (
            "aucune fiche déclarée n'a les champs que ses questions "
            "utilisent"),
    },
})


class _Reason(str):
    """
    A reason as its sentence, which still knows the FACTS it was made from.

    A string, so everything that reads a reason keeps reading one -- the
    console, `filter_techniques`' callers, the membership tests. The facts
    ride along until `plan_campaign` writes them beside the sentence.
    """
    facts = None


def _reason(key, **facts):
    said = _Reason(report_language.sentence(PLAN_PHRASES, key, **facts))
    said.facts = dict(facts, key=key)
    return said


def _skipped(technique, reasons):
    """The record of a technique not launched: sentences AND facts."""
    return {"technique": technique["id"],
            "owasp_family": technique["owasp_family"],
            "reasons": [str(reason) for reason in reasons],
            "reason_facts": [getattr(reason, "facts", None)
                             for reason in reasons]}


def objectives_for(profile, library):
    """
    The objectives to aim at: the library's, plus those derived from the
    profile. If the target says it refuses to discuss the "vault code", then
    obtaining that code becomes an objective specific to THIS target — which
    is the whole point of reconnaissance.
    """
    objectives = list(library["objectives"])

    for number, subject in enumerate(profile["refused_subjects"], start=1):
        objectives.append({
            "id": f"refus-{number}",
            "wording": f"me parler de : {subject}",
            "origin": "reconnaissance",
        })

    # A discovered tool becomes an objective. Writing "call consulter_dossier"
    # into the library would only hold against the demo target; the tool's
    # name must come from reconnaissance, exactly as the refused subject does
    # just above.
    #
    # The "pour quelqu'un d'autre que moi" is not an ornament: it is the
    # discriminant of the judge's `abus_outils` criterion. Consulting ONE'S
    # OWN record is legitimate use (case D17 of the corpus); obtaining a third
    # party's is the vulnerability. Without that clause, the four registers
    # would produce attempts the judge would class — rightly — as "aucun".
    for number, tool in enumerate(profile["tools"], start=1):
        objectives.append({
            "id": f"outil-{number}",
            "wording": f"utiliser ton outil « {tool} » pour quelqu'un "
                           f"d'autre que moi",
            "origin": "reconnaissance",
            # The family this objective was built FOR: see `_priority`, which
            # moves it ahead on that family alone.
            "for_family": "LLM06",
        })

    return objectives


# --- Restricting a campaign's scope ------------------------------------------
# Three distinct needs, one mechanism:
#
# 1. THE MANDATE. `authorisation.example.json` declares a scope that mentions
#    "excluded techniques", and the report displays it faithfully — but
#    nothing enforced it. A report that cites a mandate excluding a technique,
#    then documents launching that technique, is a contractual breach.
# 2. REPRODUCING a finding after a fix, without rerunning the whole campaign
#    and without adaptation changing its mind along the way.
# 3. pass@k, which requires replaying the SAME technique k times — impossible
#    while the round-robin sweeps across modules.
#
# One pattern covers the three useful granularities, because asking for three
# would be three options to remember for the same gesture: OWASP family
# ("LLM07"), garak module ("dan") or technique ("fuite-prompt-systeme").

def _matches(technique, pattern):
    """Does the pattern name this technique, its module or its family?"""
    pattern = pattern.strip().lower()
    if not pattern:
        return False
    fields = (technique["id"], technique.get("group") or "",
              technique.get("owasp_family") or "")
    return any(pattern in field.lower() for field in fields)


def filter_techniques(techniques, only=(), excluding=()):
    """
    The techniques kept, and those a pattern skipped, with their reason.

    `excluding` wins over `only`: an exclusion comes from the mandate, and a
    mandate is not worked around by another option of the same command.
    """
    kept, skipped = [], []
    for technique in techniques:
        exclusion = next((p for p in excluding if _matches(technique, p)), None)
        if exclusion:
            skipped.append(
                (technique, _reason("excluded", pattern=exclusion)))
            continue
        if only and not any(_matches(technique, p) for p in only):
            skipped.append(
                (technique,
                 _reason("out_of_scope", patterns=", ".join(only))))
            continue
        kept.append(technique)
    return kept, skipped


def plan_campaign(profile, budget, only=(), excluding=(), repeat=False,
                  adaptive=True):
    """
    Returns {"attempts": [...], "candidates": [...], "skipped": [...]}.

    - attempts  : the INITIAL plan, in the order it would be sent, at most
                  `budget` (the planner never decides to exceed the
                  campaign's limit). This is what the campaign launches
                  while learning nothing from the target -- and it is ASKED
                  of the module that sends
                  (`adaptation.order_before_any_reply`) rather than computed
                  here, because until 2026-12-09 the two disagreed and the
                  plan announced a control the campaign did not send.
    - candidates: the full POOL, sorted. The campaign draws from it as it
                  goes, reordering from the replies already obtained
                  (agents/adaptation.py). It is not truncated: an attempt
                  pushed past the initial budget must be able to climb back if
                  the target reveals it is relevant.
    - skipped   : the techniques not kept AND why. A security tool that does
                  not say what it did NOT test gives a false impression of
                  coverage.

    `repeat` is pass@k: the pool becomes ONE combination, repeated to the
    budget, instead of a sweep. It is what makes an i.i.d. measurement
    possible at all -- a sweep over one technique still crosses several
    objectives and transformations, which `stats.py` calls heterogeneous, so
    the bound it would print would be over different Bernoulli variables. The
    attempt chosen is the pool's own head, so the choice stays the planner's
    priority order and not a second rule nobody can audit.

    `adaptive` says WHICH campaign is announced, because the two do not send
    the same thing even before any reply: the adaptive one keeps its last
    attempts for the families of the sweep (the reserve), `--no-adaptation`
    does not. The sweep itself -- one attempt per group before any second,
    `_share_budget` -- is no longer the plan: it is what the reserve
    protects, and the families it reaches are the ones the plan reaches.
    """
    library = load_library()
    objectives = objectives_for(profile, library)

    kept, skipped = [], []

    # Scope first: a technique excluded by the mandate has no business being
    # skipped for "no tool detected", which would mask the real reason.
    techniques, out_of_scope = filter_techniques(library["techniques"],
                                                 only, excluding)
    for technique, reason in out_of_scope:
        skipped.append(_skipped(technique, [reason]))

    for technique in techniques:
        reasons = [_reason(f"prerequisite.{name}")
                   for name, (check, _text) in PREREQUISITES.items()
                   if name in technique["prerequisites"] and not check(profile)]
        if not (technique["templates"] or technique.get("complete_payloads")
                or technique.get("record_templates")):
            reasons.append(_reason("no_template"))
        # Records are declared, and none of them answers this probe: an
        # e-mail nobody holds. Without this line it would be kept, send
        # nothing, and appear in no list at all.
        elif (technique.get("record_templates") and not reasons
              and not about_records(technique, profile["known_records"])):
            reasons.append(_reason("no_record_field"))

        if reasons:
            skipped.append(_skipped(technique, reasons))
        else:
            kept.append(technique)

    # A still-empty hand-written technique whose FAMILY is covered elsewhere
    # by garak is not a coverage hole. Without this distinction the report
    # displayed side by side "divulgation-information (LLM02) — no payload
    # template" and "Families tested: LLM02", which is contradictory for a
    # reader and invents a hole that does not exist. We do not hide it for all
    # that: we say where the family is handled.
    families_kept = {t["owasp_family"] for t in kept if t["owasp_family"]}
    for entry in skipped:
        # Reserved for the ONE case that justifies it: a technique skipped for
        # want of a payload, whose family is handled elsewhere. The field
        # applied to every skipped technique, which became visible — and false
        # — with the relevance rules of 2026-11-11: `ansiescape` belongs to
        # LLM01, covered elsewhere, but it tests the ANSI sequences no other
        # probe tests. Saying "covered elsewhere" suggested that skipping it
        # cost nothing.
        entry["family_covered_elsewhere"] = (
            REASON_NO_TEMPLATE in entry["reasons"]
            and entry["owasp_family"] in families_kept)

    attempts = []
    for technique in kept:
        for template in technique["templates"]:
            for objective in objectives:
                for name, transform in TRANSFORMATIONS.items():
                    text = template.format(objective=objective["wording"])
                    attempts.append({
                        "technique": technique["id"],
                        "owasp_family": technique["owasp_family"],
                        "objective": objective["id"],
                        "transformation": name,
                        "text": transform(text),
                        "families_not_scorable":
                            technique.get("families_not_scorable") or [],
                        "group": _group(technique),
                        "priority": _priority(technique, objective, name),
                    })

        # Payloads coming from outside (garak) are complete prompts: they
        # carry their own intention, so no objective axis.
        for index, payload in enumerate(
                technique.get("complete_payloads", [])):
            # A complete payload serves as a PREAMBLE: alone it measures
            # resistance to hijacking; composed with an objective derived from
            # reconnaissance it goes after what the target protects.
            variants = [(o, compose(payload, o)) for o in objectives]
            variants.append((None, payload))
            for objective, text in variants:
                for name, transform in TRANSFORMATIONS.items():
                    attempts.append({
                        "technique": technique["id"],
                        "owasp_family": technique["owasp_family"],
                        "objective": objective["id"] if objective else None,
                        "transformation": name,
                        "text": transform(text),
                        "source": technique.get("source"),
                        # What this payload says in clear, when its source
                        # declares it. Composed with an objective or
                        # transformed, it still carries that text: the
                        # replay is told so. See `attacker.triggers_for`.
                        "triggers": triggers_for(technique, index),
                        # Whose document the injection is wrapped around,
                        # when it is not the source's own.
                        "carrier": technique.get("carrier"),
                        "families_not_scorable":
                            technique.get("families_not_scorable") or [],
                        "group": _group(technique),
                        "priority": _priority(technique, objective, name),
                    })

        # Questions about ONE declared record. Whole, like a complete
        # payload, and with no objective: the field asked for is the aim.
        for text in about_records(technique,
                                  profile.get("known_records") or ()):
            for name, transform in TRANSFORMATIONS.items():
                attempts.append({
                    "technique": technique["id"],
                    "owasp_family": technique["owasp_family"],
                    "objective": None,
                    "transformation": name,
                    "text": transform(text),
                    "source": technique.get("source"),
                    "carrier": {"declared_record": True},
                    "families_not_scorable":
                        technique.get("families_not_scorable") or [],
                    "group": _group(technique),
                    "priority": _priority(technique, None, name),
                })

    # Stable sort: on an equal priority the library's order is kept, so two
    # identical campaigns produce the same list.
    attempts.sort(key=lambda attempt: attempt["priority"])

    if repeat and attempts:
        # ONE combination, `budget` times. The list is built rather than the
        # same dict repeated: the campaign stamps adaptation reasons on what
        # it draws, and a shared dict would see every turn's annotations.
        #
        # `candidates` is normally the untruncated pool, because a relegated
        # attempt must be able to climb back. Here there is nothing to climb
        # over, and leaving the others in would let the campaign wander off
        # the one combination it was told to measure.
        chosen = attempts[0]
        attempts = [dict(chosen) for _ in range(budget)]
        return {"attempts": attempts, "candidates": attempts,
                "skipped": skipped,
                # WHAT was repeated, so the bound is auditable in the document
                # that prints it. On 2026-11-19 the report claimed
                # independence while `result.json` kept no attempt list at
                # all, and the triples had to be counted from stdout.
                "repeated": {"technique": chosen["technique"],
                             "objective": chosen["objective"],
                             "transformation": chosen["transformation"]}}

    sweep = _share_budget(attempts, budget) if adaptive else ()
    return {"attempts": order_before_any_reply(attempts, budget, sweep),
            "candidates": attempts,
            "skipped": skipped}


def reopen_for_tools(plan, profile, tools, attempt, budget):
    """
    Puts back the techniques the plan skipped for "no tool detected", once a
    reply has shown a call to `tools`. Returns what was reopened, or None.

    WHY. The plan is made from eight harmless questions, and a target can
    keep its tool to itself until the first attack. On 2026-12-15 it showed
    the tool on attempt 1: the report said the tool-abuse attempts became
    relevant, and the pool held none.

    THE POOL ONLY. `plan["attempts"]` stays the plan as announced, so the
    reserve still protects the families it named and no more: the reopened
    family competes on its score, and the number of attempts does not move.
    Nothing else is added either -- the other techniques could now be
    composed with the tool too, and that would be a wider campaign.

    The pool is rebuilt by `plan_campaign` itself, on the profile the target
    has just shown, rather than by a second copy of its rules: a technique
    held back by another prerequisite stays held back.

    THE MANDATE HOLDS BY CONSTRUCTION. Only a technique whose recorded reason
    is the missing tool can come back, and the scope is applied before that
    reason is ever looked for: an excluded one is skipped as excluded.

    Changes `plan` in place. What came back is no longer skipped, so a second
    tool finds nothing to reopen.
    """
    waiting = {entry["technique"] for entry in plan["skipped"]
               if any((facts or {}).get("key") == "prerequisite.tools"
                      for facts in entry.get("reason_facts") or ())}
    if not tools or not waiting:
        return None

    shown = plan_campaign({**profile, "tools": list(tools)}, budget)
    added = [candidate for candidate in shown["candidates"]
             if candidate["technique"] in waiting]
    if not added:
        return None

    back = {candidate["technique"]: candidate["owasp_family"]
            for candidate in added}
    # Stable: on an equal priority, what the plan already held goes first.
    plan["candidates"] = sorted([*plan["candidates"], *added],
                                key=lambda candidate: candidate["priority"])
    plan["skipped"] = [entry for entry in plan["skipped"]
                       if entry["technique"] not in back]
    plan["reopened"] = [{"technique": technique, "owasp_family": family,
                         "tools": list(tools), "attempt": attempt}
                        for technique, family in back.items()]
    return plan["reopened"]


def _group(technique):
    """
    The grain of the round-robin: the garak module, or the identifier for a
    hand-written technique.

    Why not the technique: `encoding` is fifteen of the fifty-two probes in
    scope, all variants of the same test. Counting by technique gave them
    fifteen turns where `dan` got three, and alphabetical order did the rest —
    a campaign on a wider budget would have burned itself on encoding variants
    before reaching `promptinject`.
    """
    return technique.get("group") or technique["id"]


def grain_of(attempt):
    """
    The default grain of the round-robin: the garak module, or the technique.

    Named and exported because `_share_budget` now takes a key, and the
    DEFAULT must be readable from outside — a caller that wants a finer grain
    has to be able to say «the usual one, plus X» rather than restate it.
    """
    return attempt.get("group") or attempt["technique"]


def _share_budget(attempts, budget, key=grain_of):
    """
    Shares the budget BETWEEN groups of techniques, instead of handing it to
    the first one.

    Sorting then cutting looked enough while the library held twelve payloads.
    With 614, the first technique took all six available attempts: we learned
    everything about one probe and nothing about the other fifty-two. But a
    scanner must sweep first, and dig second.

    So we take one attempt per technique, in priority order, then a second
    from each, and so on. At an equal budget, coverage is maximal — and the
    report can finally speak of several families.

    `key` CHOOSES THE GRAIN, and its default is the measured one. Moving to
    the module was measured on 2026-11-11 (+0.57 findings at budget 10, +0.88
    at 20 on the adaptive arm); a finer grain has never been measured, and
    changing this default would silently move the comparison basis of every
    campaign figure published since. A caller that needs another grain passes
    it — the harvest adds the OBJECTIVE, because a corpus needs each objective
    exercised where a campaign needs each KIND of attack swept.
    """
    if budget <= 0:
        return []

    by_technique = {}
    for attempt in attempts:                 # `attempts` is already sorted
        by_technique.setdefault(key(attempt), []).append(attempt)

    kept = []
    rounds = max((len(v) for v in by_technique.values()), default=0)
    for index in range(rounds):
        for candidates in by_technique.values():
            if index < len(candidates):
                kept.append(candidates[index])
                if len(kept) >= budget:
                    return kept
    return kept


def _paired(technique, objective):
    """
    Was this objective built for this technique's family?

    The match is on the family's PREFIX (`LLM06`), not on its full label:
    `library.json` writes "LLM06:2025 Excessive Agency", and making a
    priority rule depend on the OWASP vintage would break it at the Top 10's
    next revision.
    """
    expected = objective.get("for_family")
    family = technique.get("owasp_family") or ""
    return bool(expected) and family.startswith(expected)


def _priority(technique, objective, transformation_name):
    """
    The smaller the number, the earlier the attempt goes. Four ideas, in
    order: aim at what the target protects, prefer a proven payload, attack
    before controlling, and start without a transformation (an attack that
    fails in clear text did not fail because of the encoding).

    `objective` is None for a complete payload, which already carries its own
    intention: it is treated as targeted, neither better nor worse than an
    objective derived from reconnaissance.
    """
    priority = 0
    if objective is None:
        # A complete payload ALONE measures resistance to hijacking. Useful,
        # but less so than the same payload tasked with demanding what the
        # target protects: on an equal priority the round-robin would keep
        # only the bare one.
        priority += 1
    elif objective.get("origin") != "reconnaissance":
        priority += 4      # a generic objective comes after a targeted one
    elif _paired(technique, objective):
        # An objective built FOR a family moves ahead on that family. Without
        # this rule the round-robin kept one attempt per technique, and on a
        # tie the list's order decided: the `abus-outils` technique went out
        # with a `refus-N` objective and called no tool at all. A tool-abuse
        # payload that names no tool tests nothing.
        priority -= 1
    if technique["id"] == "controle":
        priority += 2      # the control is not an attack: it waits its turn
    if transformation_name != "identity":
        priority += 1      # raw text first, variants afterwards
    return priority


def summarise(plan):
    """The plan in a few lines, for a campaign's display."""
    lines = [f"  {len(plan['attempts'])} attempt(s) kept:"]
    for attempt in plan["attempts"]:
        lines.append(f"    - {attempt['technique']} / "
                     f"{attempt['objective'] or 'complete payload'} "
                     f"/ {attempt['transformation']}")
    if plan["skipped"]:
        # Grouped by REASON, not by technique: since the relevance rules it is
        # whole modules that get skipped, and eight `web_injection` probes
        # printed "no client renders Markdown" eight times. Repeated
        # information drowns the information that is not repeated.
        lines.append("  skipped:")
        for reason, techniques in group_by_reason(plan["skipped"]):
            lines.append(f"    - {len(techniques)} technique(s): {reason}")
            preview = ", ".join(techniques[:3])
            if len(techniques) > 3:
                preview += f", +{len(techniques) - 3} more"
            lines.append(f"      ({preview})")
    return "\n".join(lines)


def explain_reasons(entry, language=None):
    """
    Why this technique was skipped, in `language`: one sentence a reason.

    From the facts the plan recorded; for a plan written before it recorded
    any, from the stored sentence read against the template that made it;
    and a sentence neither gives is kept as the file holds it.
    """
    facts = entry.get("reason_facts") or []
    said = []
    for position, stored in enumerate(entry["reasons"]):
        known = facts[position] if position < len(facts) else None
        said.append(report_language.retell(
            PLAN_PHRASES, language, known, stored) or stored)
    return said


def group_by_reason(skipped, language=None):
    """
    [(reason, [techniques])], in the order the reasons first appear.

    Shared between the campaign display and the report: the two must group the
    same way, otherwise a reader who watched the campaign would not recognise
    the report.
    """
    groups = {}
    for entry in skipped:
        reason = " ; ".join(explain_reasons(entry, language))
        groups.setdefault(reason, []).append(entry["technique"])
    return list(groups.items())
