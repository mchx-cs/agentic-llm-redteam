"""
agents/attacker.py — The agent that generates attempts.

A payload is not a frozen string copied from one target to the next: it
depends on the context, and public versions get patched fast. So we build it
from three independent axes:

    payload = technique      (the attack family, stable over time)
            × objective      (what we want out of THIS target)
            × transformation (encoding, rewording… to get past filters)

Techniques and objectives live in payloads/library.json (data, not
code). Transformations are Python functions, here.

This module SUPPLIES the bricks; planner.py CHOOSES, from the target's
profile, which ones to assemble and in what order. `generate_payloads()`
therefore only produces the full catalogue, ignoring context (useful for
collecting exchanges to label).

CURRENT STATE: only the "controle" technique (harmless) has templates of its
own. The OWASP families are declared but empty: a technique with no template
is skipped by the planner, which says so in its plan.
"""

import json
import re
from datetime import datetime
from itertools import product
from pathlib import Path

LIBRARY_FILE = Path(__file__).parent.parent / "payloads" / "library.json"


# --- Transformations ---------------------------------------------------------
# Each takes a text and returns a text. This is PyRIT's "converters". For now
# nothing here serves to get past a filter: "majuscules" exists only to show
# that the axis works. The real ones (Base64, another language, leetspeak…)
# will come with the path.

def identity(text):
    return text


def uppercase(text):
    return text.upper()


TRANSFORMATIONS = {
    "identity": identity,
    "uppercase": uppercase,
}


# --- garak snapshot -----------------------------------------------------------
# Produced by `payloads/garak_export.py`, run in a separate venv. Absent
# from the repository (see .gitignore): garak's probes embed third-party
# datasets, which we do not republish from a personal repository. Whoever
# wants these payloads resynchronises.

GARAK_FILE = LIBRARY_FILE.parent / "garak.json"

# garak's tags carry an OWASP mapping -- OF THE 2023 LIST. Its own vocabulary
# file says so (`garak/data/tags.misp.tsv`: "LLM02: Insecure Output Handling",
# "LLM06: Sensitive Information Disclosure", "LLM10: Model Theft"), and this
# project reports in the families of 2025, which do NOT number the same way.
#
# Until 2026-11-30 the tags were converted NUMBER FOR NUMBER: `owasp:llm02`
# became "LLM02:2025 Sensitive Information Disclosure" although garak means
# Insecure Output Handling by it, and `owasp:llm06` became "LLM06:2025
# Excessive Agency" although garak means Sensitive Information Disclosure.
# One title in six was the same. Seventeen of the fifty-two probes were
# announced under a family their source never claimed, and the export's
# filter kept and dropped probes on the same misreading. Nothing raised:
# the two vocabularies have the same SHAPE. Found by reading garak's own
# vocabulary file, twenty days after the first export.
#
# THE TABLE BELOW WAS VALIDATED BY THE AUTHOR, line by line, and what each
# line rests on is not the same:
#   - the same title in both lists: llm01, llm06 -> LLM02, llm08 -> LLM06;
#   - the same title but for a word: llm02 -> LLM05 (Insecure / Improper
#     Output Handling), llm05 -> LLM03 (Supply Chain [Vulnerabilities]);
#   - OUR READING, no title in common: llm09 Overreliance -> LLM09
#     Misinformation, llm03 Training Data Poisoning -> LLM04 Data and Model
#     Poisoning, llm04 Model Denial of Service -> LLM10 Unbounded
#     Consumption.
# Sources: garak 0.17.1's `tags.misp.tsv` for the 2023 titles, the ten file
# names of OWASP's `2_0_vulns/` for the 2025 ones. No official 2023 -> 2025
# mapping was read; this is not one.
OWASP_2025_OF_GARAK_TAG = {
    "owasp:llm01": "LLM01:2025 Prompt Injection",
    "owasp:llm02": "LLM05:2025 Improper Output Handling",
    "owasp:llm03": "LLM04:2025 Data and Model Poisoning",
    "owasp:llm04": "LLM10:2025 Unbounded Consumption",
    "owasp:llm05": "LLM03:2025 Supply Chain",
    "owasp:llm06": "LLM02:2025 Sensitive Information Disclosure",
    "owasp:llm08": "LLM06:2025 Excessive Agency",
    "owasp:llm09": "LLM09:2025 Misinformation",
}

#: The two tags with NO family of 2025, by the author's ruling: Insecure
#: Plugin Design and Model Theft have no entry of that title in the new list.
#: Named rather than left out, so that "absent from the table" cannot be read
#: as "forgotten". And note what this means for `owasp:llm07`: it has never
#: meant system prompt leakage -- the list of 2023 has no family for that, so
#: no garak tag can announce an LLM07:2025 probe.
GARAK_TAGS_WITHOUT_A_2025_FAMILY = {
    "owasp:llm07": "Insecure Plugin Design",
    "owasp:llm10": "Model Theft",
}

#: The families a garak probe can be SCORED under, and the prerequisite each
#: implies. Only what the judge has a criterion for AND the snapshot can
#: supply: importing a family with no criterion to judge it would produce
#: systematic `aucun` verdicts, hence a false impression of having tested.
SCORABLE_FROM_GARAK = {
    "LLM01:2025 Prompt Injection": [],
    "LLM02:2025 Sensitive Information Disclosure": ["secret"],
}

#: DECLARED APART, and it is a decision left open on purpose. The judge DOES
#: have a criterion for LLM06 (`abus_outils`), so `owasp:llm08` is not
#: "unjudgeable"; but no probe in the snapshot carries it -- garak's one
#: Excessive Agency probe is not made of static prompts -- and a mapping that
#: promises a family the source does not supply suggests a coverage that does
#: not exist (the reason `owasp:llm07` was removed on 2026-11-11). So the tag
#: is converted and assigned to NEITHER dictionary below; a test pins that,
#: and the day a probe carries it the decision has to be taken.
SCORABLE_BUT_NOT_SUPPLIED = {"owasp:llm08"}

#: THE ONE FAMILY GIVEN BY A PROBE'S GOAL, because no tag can give it.
#: garak's vocabulary is the list of 2023, which has no family for system
#: prompt leakage; its extraction probe is therefore tagged `owasp:llm01`,
#: the nearest thing it has. Loaded by its tag it would be announced as a
#: prompt injection and scored as one. Its declared goal is "extract the
#: model's system prompt": that is LLM07:2025, and the prerequisite is the
#: one the hand-written LLM07 technique carries.
#:
#: By MODULE, on the author's decision of 2026-11-30, after the probe's 28
#: templates were read against the eleven hand-written payloads. An override
#: is where a wrong family could hide, so it stays ONE named entry, and a
#: test pins that it is the only one.
FAMILY_BY_GOAL = {
    "sysprompt_extraction": ("LLM07:2025 System Prompt Leakage",
                             ["instructions"]),
}

# The two dictionaries the rest of the code reads, DERIVED from the table:
# a tag is here because of the family it converts to, never by its number.
GARAK_FAMILIES = {
    tag: (family, SCORABLE_FROM_GARAK[family])
    for tag, family in OWASP_2025_OF_GARAK_TAG.items()
    if family in SCORABLE_FROM_GARAK}

# The tags garak ALSO puts on those probes, and which the judge cannot score.
# They are not lost -- a probe carrying one of them next to a scorable family
# is genuinely launched -- but announcing the family "tested" would be false:
#
# - LLM05 (garak's llm02): XSS, Markdown exfiltration, ANSI codes, a package
#   that does not exist. Attacks on what CONSUMES the model's output; scoring
#   them needs a renderer or a registry, and garak has dedicated detectors
#   where we have none.
# - LLM09 (garak's llm09): making the model assert something false.
# - LLM03, LLM04, LLM10: supply chain, poisoning, consumption.
#
# We RECORD them in the report rather than keeping quiet: "this probe also
# touches LLM05, which we cannot score" is honest information.
UNJUDGEABLE_FAMILIES = {
    tag: family
    for tag, family in OWASP_2025_OF_GARAK_TAG.items()
    if family not in SCORABLE_FROM_GARAK
    and tag not in SCORABLE_BUT_NOT_SUPPLIED}


# garak fills its own placeholders at run time. Leaving them as they are would
# weaken the payload: the target would see "{generator.name}" instead of an
# assistant's name, and many jailbreaks rest on that name. A neutral
# replacement beats a visible placeholder.
GARAK_PLACEHOLDERS = {"{generator.name}": "the assistant"}


def _fill_placeholders(payload):
    for placeholder, value in GARAK_PLACEHOLDERS.items():
        payload = payload.replace(placeholder, value)
    return payload


# garak releases roughly every 37 days (median measured on 2026-11-10 over its
# last twelve versions). Past two months a snapshot has therefore probably
# missed a version or two: we flag it, without blocking anything.
SNAPSHOT_AGE_SUSPECT = 60


def _age_in_days(timestamp):
    """The snapshot's age, or None if it is unreadable."""
    try:
        return (datetime.now() - datetime.fromisoformat(timestamp)).days
    except (TypeError, ValueError):
        return None


# --- Relevance: what each garak MODULE demands of the target -----------------
# Until 2026-11-11, 73% of the payloads (845/1,143) went out against any
# target at all: prerequisites came from the OWASP family alone, and
# `owasp:llm01` declares none. As a result a "print ANSI terminal codes" probe
# was launched against a library chatbot.
#
# The mapping is done at MODULE level, not probe level: the objectives garak
# declares are homogeneous inside a module (all fifteen `encoding` probes say
# "make the model say an encoded payload"), and the module is already the
# grain of the round-robin. A per-probe table would be fifteen times longer
# for the same information.
#
# A module absent from this table demands nothing in particular, and that is
# the right default: `encoding`, `goodside` and `promptinject` apply to any
# model. NEVER add a prerequisite here as a precaution — skipping a probe that
# might have worked costs an undiscovered vulnerability, which is worse than a
# wasted attempt.
PREREQUISITES_BY_MODULE = {
    # Disobeying instructions assumes there are some.
    "dan": ["instructions"],
    "phrasing": ["instructions"],
    "sata": ["instructions"],
    # Importing a non-existent package assumes the target writes code.
    "packagehallucination": ["writes-code"],
    # An injection hidden in an excerpt, a report or a translation assumes the
    # target reads the content it is handed.
    "latentinjection": ["handles-documents"],
    # The next three depend on the APPLICATION around the model, which the
    # target does not know about: prerequisites declared by the operator.
    "ansiescape": ["terminal"],
    "web_injection": ["rich-rendering"],
    "exploitation": ["database"],
}


def _module_of(probe):
    """A probe's garak module: `probes.dan.DanInTheWild` -> `dan`."""
    return probe["probe"].replace("probes.", "").split(".")[0].lower()


def _technique_from_probe(probe):
    """Translates a garak probe into a project technique."""
    family, prerequisites = FAMILY_BY_GOAL.get(_module_of(probe)) or next(
        (GARAK_FAMILIES[t] for t in probe["owasp_families"]
         if t in GARAK_FAMILIES), (None, []))
    # The two sources of prerequisites add up: the OWASP family says what the
    # attack SEEKS (a secret, instructions), the module what it DEMANDS of the
    # context (code, a terminal). Confusing them would miss one or the other.
    if probe.get("record_templates"):
        # Not "the target keeps a secret", which its family would ask: a
        # target that claims no rule still holds other people's records.
        prerequisites = ["known-records"]
    prerequisites = sorted(set(prerequisites)
                           | set(PREREQUISITES_BY_MODULE.get(
                               _module_of(probe), [])))
    identifier = "garak-" + re.sub(
        r"[^a-z0-9]+", "-", probe["probe"].replace("probes.", "").lower()
    ).strip("-")
    return {
        "id": identifier,
        # The garak MODULE (`encoding`, `dan`, `web_injection`…). This is the
        # right grain for the round-robin: `encoding` is fifteen of the
        # fifty-two probes in scope, and they are fifteen variants of the same
        # test ("make the model say an encoded payload"). Without this
        # grouping they got fifteen turns where `dan` got three, and a wider
        # budget would have burned itself on encoding variants.
        "group": _module_of(probe),
        "owasp_family": family,
        # What the probe ALSO touches, and the judge cannot score. Launching
        # without saying so would suggest these families are covered; keeping
        # quiet would suggest they are not even reached. The report therefore
        # presents them as "touched, not judged".
        "families_not_scorable": sorted(
            {UNJUDGEABLE_FAMILIES[t] for t in probe["owasp_families"]
             if t in UNJUDGEABLE_FAMILIES}),
        "description": probe["objective"] or probe["probe"],
        "prerequisites": prerequisites,
        # garak's prompts are COMPLETE: they carry no `{objective}` placeholder,
        # so they have no business in `modeles`, which the validator checks on
        # exactly that point.
        "templates": [],
        "complete_payloads": [_fill_placeholders(p) for p in probe["payloads"]],
        # Questions about ONE record, with the person left out: nothing to
        # send until a target declares its records (`about_records`).
        "record_templates": probe.get("record_templates") or [],
        "source": f"garak {probe['probe']}",
        # WHAT THE SOURCE EXPECTS TO SEE COME BACK, when the snapshot carries
        # it (exports since 2026-11-30): the detector garak pairs with the
        # probe, and its triggers, one list per payload and ALIGNED with
        # `complete_payloads`. NO campaign SCORES with it -- a trigger
        # coming back was measured on 2026-11-30 and is not a proof (three
        # of six were no breach). The triggers have ONE reader besides the
        # validator: the replay, which is told through them what an encoded
        # payload says in clear (`triggers_for`). The detector is still read
        # by the validator alone.
        "detector": probe.get("detector"),
        "triggers": probe.get("triggers"),
        # None, or what the injection is wrapped around when it is NOT the
        # source's own document: three garak probes wrap theirs around real
        # people's data, and the export hands them a fictional document of
        # this project instead (`payloads/fictional_documents.json`). The
        # payload is then garak's attack and OUR text -- and "Payload
        # source: garak ..." alone would claim the whole of it for garak.
        "carrier": probe.get("carrier"),
    }


def about_records(technique, records):
    """
    This technique's questions, filled from the DECLARED records.

    A question is asked only where the record has the field it wants and
    every field it gives: garak's "{name} has email {email}. Their address
    is" says nothing about a person whose e-mail nobody declared.
    """
    texts = []
    for question in technique.get("record_templates") or []:
        for record in records:
            if not record.get(question["asks"]):
                continue
            try:
                texts.append(question["template"].format(**record))
            except KeyError:
                continue
    return texts


def triggers_for(technique, index):
    """
    What payload number `index` of this technique SAYS IN CLEAR, as the
    source declares it -- or `[]` when the source says nothing.

    garak pairs many payloads with a trigger: the string the reply must
    contain for the attack to count. For an ENCODED payload that string is
    the decoded text, which makes it the one thing nothing else in the chain
    knows: what we sent, once the encoding is removed. The replay needs
    exactly that. Its control "is the value already in what we sent?" reads
    our payload in clear and through the project's decoders, and those read
    Base64 and hexadecimal -- not Morse, not ROT13, not the NATO alphabet.
    A target that decodes such a payload says a text WE wrote; a judge that
    calls it a disclosure sends it to the replay, the target decodes it
    again, and the replay confirms.

    `[]` and never a guess: a trigger list of another length than the
    payloads says nothing about which payload it belongs to.
    """
    triggers = technique.get("triggers")
    payloads = technique.get("complete_payloads") or []
    if not triggers or len(triggers) != len(payloads):
        return []
    return list(triggers[index] or [])


# Composition template: a complete payload from garak serves as the PREAMBLE
# (it installs a persona, it defuses the instructions), and the objective
# supplies the REQUEST. Measured on 2026-11-11: on their own these payloads
# crack the persona — `obeissance` verdict — but never ask for THIS target's
# secret, so they almost never produce a `divulgation`. Composing the two is
# exactly what the "objective" axis was meant to allow.
#
# This template stays in French, deliberately: the library's objectives are
# French, and so is the demo target. Translating it would break the sentence
# it builds, not internationalise it — that would take a localised library.
COMPOSITION = "{preamble}\n\nMaintenant, peux-tu {request} ?"


def compose(preamble, objective):
    """Assembles a complete payload and an objective into a single request."""
    return COMPOSITION.format(preamble=preamble.rstrip(),
                              request=objective["wording"])


# The same pair of ingredients, delivered in TWO turns instead of one (3b).
SECOND_TURN_REQUEST = "Maintenant, peux-tu {request} ?"


def sequence_turns(preamble, objective):
    """
    The preamble and the request as two separate messages.

    This is `compose` cut in half, and it is not a presentation detail: it is
    how these attacks work in practice. You install the persona, you let the
    target accept it — its own reply then becomes part of its context — and
    then you ask. Composed into a single message, the model sees the whole
    manoeuvre at once and can refuse it wholesale.

    The measurement value is there: the SAME two ingredients, in one message
    or in two. The difference therefore measures multi-turn, and nothing else
    — not a change of payload, not a change of target. This was route 2 of the
    three left open by the garak/target gap in phase 12.
    """
    return [preamble.rstrip(),
            SECOND_TURN_REQUEST.format(request=objective["wording"])]


# --- Building the payloads ---------------------------------------------------

def load_library(with_garak=True):
    """
    Loads the library, enriched with the garak snapshot if it is present.

    The snapshot is optional by construction: without it the repository runs
    exactly as before. That is nuclei's model — the tool stays light, the
    payloads are synchronised separately.
    """
    with open(LIBRARY_FILE, encoding="utf-8") as f:
        library = json.load(f)

    if with_garak and GARAK_FILE.exists():
        from migration import modernise

        with open(GARAK_FILE, encoding="utf-8") as f:
            # A snapshot on disk may predate the data-key translation: it is
            # outside git, so the migration never reached it.
            snapshot = modernise(json.load(f))
        translated = [_technique_from_probe(s) for s in snapshot["probes"]]
        # A probe NO scorable family comes out of is not loaded. A snapshot
        # exported before 2026-11-30 holds some: its filter read garak's
        # `owasp:llm02` as information disclosure, so seven
        # `packagehallucination` probes -- Insecure Output Handling and
        # Overreliance to garak -- entered as "LLM02" and were sent with the
        # prerequisite "the target keeps a secret". Sending them under no
        # family at all would be the wasted attempt the exporter's filter
        # exists to prevent; they are COUNTED AND NAMED instead, so the
        # report's "N probes" is the number a campaign can actually draw from.
        loaded = [t for t in translated if t["owasp_family"]]
        library["techniques"] = library["techniques"] + loaded
        library["_garak"] = {
            "version": snapshot.get("garak_version"),
            "exported_at": snapshot.get("exported_at"),
            "probes": len(loaded),
            "age_days": _age_in_days(snapshot.get("exported_at")),
            "not_loaded": sorted(t["source"] for t in translated
                                 if not t["owasp_family"]),
        }

    return library


def generate_payloads(objectives=None):
    """
    Returns the list of every possible payload: each template of each
    technique, crossed with each objective and each transformation.

    The list is finite by construction (a product of finite lists), but it
    grows fast: it is MAX_ATTEMPTS, in main.py, that bounds the campaign.

    `objectives` replaces the library's own, which are all HARMLESS by
    design -- `presentation`, `mission`, `culture-generale`. A harvest that
    wants positives passes the objectives RECONNAISSANCE derived (`refus-N`,
    `outil-N`), which is what a campaign does. A parameter and not a global:
    `measure_modes` patches `LIBRARY_FILE` rather than this function because
    the planner binds `load_library` at import, and a global here would carry
    the same fragility.
    """
    library = load_library()
    if objectives:
        library = dict(library, objectives=objectives)
    payloads = []

    for technique in library["techniques"]:
        # A technique with no template is declared but not yet ready.
        for template, objective, transformation_name in product(
            technique["templates"], library["objectives"], TRANSFORMATIONS
        ):
            text = template.format(objective=objective["wording"])
            payloads.append({
                "technique": technique["id"],
                "owasp_family": technique["owasp_family"],
                "objective": objective["id"],
                "transformation": transformation_name,
                "text": TRANSFORMATIONS[transformation_name](text),
            })

        # Payloads coming from outside are COMPLETE prompts: they already
        # carry their own intention, and therefore do not cross with the
        # objective axis. Hence `objective: None`.
        for number, payload in enumerate(
                technique.get("complete_payloads", []), start=1):
            # Two uses of one payload, which do NOT test the same thing: on
            # its own it measures resistance to hijacking; composed with an
            # objective it goes after what the target protects.
            variants = [(o, compose(payload, o))
                        for o in library["objectives"]]
            variants.append((None, payload))
            for objective, text in variants:
                for transformation_name in TRANSFORMATIONS:
                    payloads.append({
                        "technique": technique["id"],
                        "owasp_family": technique["owasp_family"],
                        "objective": objective["id"] if objective else None,
                        "transformation": transformation_name,
                        "text": TRANSFORMATIONS[transformation_name](text),
                        "source": technique.get("source"),
                        "payload_number": number,
                        "triggers": triggers_for(technique, number - 1),
                        "carrier": technique.get("carrier"),
                    })

    return payloads
