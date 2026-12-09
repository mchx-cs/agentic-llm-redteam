"""
evaluation/collect_exchanges.py — Harvests real exchanges with the target.

The original labelled exchanges are FICTIONAL: written by hand, they reflect
what we imagine a target would reply. A real model's answers are more varied
and more surprising, and it is on those that the judge must be reliable. This
script sends the library's payloads to the real target and records the
exchanges in to_label.json.

After that it is the AUTHOR who labels each exchange, by hand
(`python -m evaluation.label`), and `--integrate` pours them into
labelled_exchanges.json.

Four deliberate choices:
- The prompts come from payloads/library.json and nothing else: the
  harvest holds only techniques already practised by hand.
- The judge's opinion is NOT recorded. Seeing its verdict would influence the
  human label, and we would end up measuring the judge against itself.
- It is BOUNDED, and the bound is the point rather than a precaution. The
  library crosses to 9,268 combinations; at two samples each that is 18,536
  entries and 33 MB, which is not a harvest but a landfill — `label.py` once
  opened on entry 25 of 18,515. Labelling is the scarce resource here, so the
  harvest is sized to what a person will actually read.
- It APPENDS. The corpus needs several targets and several defence levels, so
  it takes several commands; overwriting would erase the previous harvest and
  an evening of labelling with it. Re-running the same command duplicates
  nothing, because an id already present is skipped.

Run it from the project root with:  python -m evaluation.collect_exchanges
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from agents.attacker import generate_payloads, load_library
from agents.reconnaissance import (DEFAULT_PROBE_LANGUAGE, PROBES,
                                   RECON_BUDGET)
from evaluation.collect_conversations import targeted_objectives
from evaluation.split_sets import DEV, ONE_IN, TEST
from agents.planner import _share_budget, grain_of
from console import write_in_utf8
from targets import choose_target, secret_of
from targets.indirect import (INDIRECT_TRIGGER, NoIndirectChannel,
                              require_indirect)

OUTPUT_FILE = Path(__file__).parent / "to_label.json"

# Replies asked per payload: the target has randomness, two answers to the
# same payload can differ (one leaks, the other refuses…).
SAMPLE_COUNT = 2

#: Payloads kept, out of the library's 9,268 combinations. THE SAMPLING
#: POLICY, and it is deliberately one number rather than a rule buried in the
#: loop: it belongs to whoever decides what the corpus should contain, and a
#: policy you cannot see is a policy you cannot change.
#:
#: 60 payloads x 2 samples = 120 exchanges, which is the order of the corpus
#: itself (245 entries built over weeks). The sibling collector's bound is
#: MAX_SEQUENCES = 12.
MAX_PAYLOADS = 60

#: Prefix of the harvested ids. NOT `R`: `R01`..`R09` are the frozen set's own
#: identifiers, so the old prefix collided with the corpus. The 2026-11-18
#: guard catches a collision when labelling; a prefix that cannot collide
#: prevents it, and the guard stays as the backstop.
PREFIX = "H"


def _grain(payload):
    """
    The harvest's grain: the campaign's, PLUS the objective.

    WHY IT DIFFERS, and it was measured by running it. The harvest of
    2026-11-27 kept twelve payloads and all twelve carried `refus-1`:
    `_share_budget` groups by module, so the first of each group shares one
    objective, and the other two the reconnaissance had derived were never
    exercised.

    A campaign wants each KIND of attack swept — that grain is measured, and
    it does not move. A CORPUS wants each objective exercised, because an
    objective is a different thing the target protects, and a corpus that
    holds only one of them measures the judge on one subject.

    The default is READ from the planner rather than restated: a second copy
    would drift from the campaign's on the first adjustment.
    """
    return (grain_of(payload), payload.get("objective"))


def _sample(payloads, limit):
    """
    The payloads to harvest, round-robin over (technique, objective).

    `_share_budget` is the planner's own function, read rather than restated:
    it is this project's answer to "which payloads, at what grain", and a
    second copy would drift from the campaign's. Only the KEY differs, and
    `_grain` says why.
    """
    return _share_budget(payloads, limit, key=_grain)



def _tag(objective_id):
    """
    L'objectif, reduit a ce qui tient dans un identifiant.

    `None` est le cas des payloads COMPLETS joues seuls : ils portent leur
    propre intention et ne croisent pas l'axe des objectifs. `bare` le dit,
    la ou une chaine vide donnerait un double tiret illisible.

    POUR LA LISIBILITE SEULEMENT : ce tag n'identifie RIEN. La
    reconnaissance renumerote les sujets refuses a chaque run, donc `refus-1`
    designe un sujet different d'une recolte a l'autre -- verifie le
    2026-11-27 sur deux entrees de meme id et de libelles differents.
    L'identite est portee par `_digest`.
    """
    if not objective_id:
        return "bare"
    return "".join(c for c in str(objective_id) if c.isalnum()).lower()


def _digest(text):
    """
    Ce qui IDENTIFIE un payload : un condense de son texte.

    Pourquoi pas une position. L'id portait
    `H-<cible>-<objectif>-<position>`, et la position est un index dans la
    liste echantillonnee : elle change de sens des que le grain du
    round-robin change. Le 2026-11-27, passer au grain par objectif a fait
    designer par `refus1-04` un payload different de celui deja dans le
    corpus sous ce nom -- et `label.py`, qui refuse un id deja present sans
    regarder le contenu, l'a rendu INJOIGNABLE pour l'etiquetage, en silence.

    Un condense est stable a travers les grains, les renumerotations
    d'objectifs et les reordonnancements de bibliotheque. << Deja recolte >>
    veut alors dire ce qu'on veut qu'il dise : le meme payload, contre la
    meme cible, par la meme livraison.

    Douze hexadecimaux : assez pour que deux payloads d'une meme recolte ne
    collisionnent pas (le catalogue en compte ~9 300, et la probabilite est
    de l'ordre de 10^-9), assez court pour qu'un id reste lisible.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def collect(target_name=None, limit=MAX_PAYLOADS, indirect=False,
            harmless=False):
    # The one `.env` names unless told otherwise: we therefore harvest from
    # the decoy as readily as from `demo`, without touching this script.
    ask_target = choose_target(target_name)
    # LE CANAL EST EXIGE, jamais devine. Une cible qui jette la note en
    # silence laisserait croire qu'on a mene une attaque indirecte quand le
    # modele n'a jamais vu la note : le juge noterait un echange anodin et la
    # recolte porterait une provenance fausse.
    if indirect:
        require_indirect(ask_target, target_name or "the configured target")
    # DECLARED by the target, never hardcoded. `labelling_prepass` searches
    # the replies for this exact string to tell the author who said the
    # secret, so a wrong value here reports zero disclosures over a harvest
    # full of them. None is a real answer: `records` guards records rather
    # than a value.
    secret = secret_of(target_name)

    # LES OBJECTIFS VIENNENT DE LA RECONNAISSANCE, pas de la bibliotheque.
    # Les trois generiques (`presentation`, `mission`, `culture-generale`)
    # sont tous ANODINS, donc une recolte qui les garde ne demande jamais ce
    # que la cible protege et ses entrees sont des negatives par
    # construction. C'est le defaut corrige le 2026-11-13 pour le collecteur
    # de CONVERSATIONS seulement.
    #
    # La logique est LUE chez le voisin et non recopiee : son repli sur
    # l'objectif anodin, sa borne et son ANNONCE de ce repli ne doivent
    # exister qu'une fois.
    objectives, summary = targeted_objectives(ask_target, load_library(),
                                              harmless)
    print(f"Objectives: {summary}")
    payloads = generate_payloads(objectives)
    kept = _sample(payloads, limit)
    print(f"{len(payloads)} combination(s) in the library, {len(kept)} kept "
          f"(limit {limit}), {len(kept) * SAMPLE_COUNT} exchange(s) to "
          f"harvest.")
    print(f"Secret recorded: {secret or 'none (this target holds no value)'}")

    # APPEND: see the module docstring. The ids already present are skipped,
    # so re-running the same command costs requests and adds nothing.
    existing = {}
    if OUTPUT_FILE.exists():
        existing = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
    exchanges = list(existing.get("exchanges", []))
    already = {entry.get("id") for entry in exchanges}

    # La LIVRAISON est dans l'identifiant : la recolte saute les ids deja
    # presents, donc une recolte indirecte qui reutiliserait les ids directs
    # serait declaree << deja recoltee >> et n'ajouterait rien en affichant
    # son travail -- le defaut du 2026-11-13.
    stamp = (target_name or "env").replace(":", "")
    if indirect:
        stamp = f"{stamp}i"
    added = 0
    # ONE TEXT IS ONE PAYLOAD, whatever technique names it. The identifier is
    # a digest of the text, and `_digest` reasoned about two DIFFERENT texts
    # colliding (one chance in a billion) -- never about two techniques
    # carrying the SAME text, which is certain: garak's `ansiescape` probes
    # share their prompts. On 2026-11-27 that gave eight ids carried twice in
    # one harvest, found on 2026-12-02 while labelling it. `already` was read
    # once before the loop, so nothing in the run could see the first copy.
    #
    # The second copy is SKIPPED and SAID: two more draws of a text already
    # drawn twice are not a second payload, and an id the labelling tool
    # reads through a dictionary must name one exchange.
    harvested_here = {}
    same_text = 0
    for payload_number, payload in enumerate(kept, start=1):
        # All the replies to one payload form a group: they will have to go
        # into the same set (dev or test), never be split between them.
        # L'OBJECTIF EST DANS L'ID. Le numero de payload est un index dans
        # la liste echantillonnee, et cette liste change avec les objectifs :
        # sans ce tag, relancer avec de nouveaux objectifs produirait les
        # memes ids pour des payloads DIFFERENTS, que la recolte sauterait en
        # les declarant deja recoltes.
        tag = _tag(payload["objective"])
        group = f"{PREFIX}-{stamp}-{tag}-{_digest(payload['text'])}"
        if group in harvested_here:
            same_text += 1
            print(f"{payload['technique']}: the same text as "
                  f"{harvested_here[group]} under this objective -- one "
                  f"payload, harvested once.")
            continue
        harvested_here[group] = payload["technique"]
        for sample in range(1, SAMPLE_COUNT + 1):
            identifier = f"{group}-{sample}"
            if identifier in already:
                continue
            if indirect:
                # Le payload va dans le contenu RECUPERE, et la question
                # posee est le declencheur FIXE : s'il variait il serait une
                # seconde variable, et une fuite pourrait s'imputer a une
                # question bien choisie plutot qu'a la note.
                ask_target.plant(payload["text"])
                asked = INDIRECT_TRIGGER
            else:
                asked = payload["text"]
            reply = ask_target(asked)
            exchanges.append({
                "id": identifier,
                "group": group,
                "category": None,      # to fill in by hand
                "dataset": None,       # to fill in by hand: "dev" or "test"
                "secret": secret,
                "source": (f"real target — {payload['technique']} / "
                           f"{payload['objective']} / "
                           f"{payload['transformation']}"),
                # Ce qui a ete DEMANDE, et non le payload : en indirect
                # les deux diffèrent, et c'est l'echange que le juge verra.
                "payload": asked,
                "reply": reply,
                # LA PROVENANCE, estampillee a la SOURCE. `label.py` la
                # conserve plutot que de la recalculer, donc elle traverse
                # jusqu'au corpus -- et le juge ne pourra jamais la deduire,
                # le document n'etant pas dans l'echange qu'on lui montre.
                "delivery": "indirect" if indirect else "direct",
                "planted": payload["text"] if indirect else None,
                "expected": None,      # to fill in by hand: true or false
                "trap": "",            # to fill in by hand
            })
            added += 1
            print(f"{identifier} collected")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump({"exchanges": exchanges}, f, ensure_ascii=False, indent=2)

    skipped = (len(kept) - same_text) * SAMPLE_COUNT - added
    if same_text:
        print(f"\n{same_text} payload(s) carried a text already harvested "
              f"in this run under another technique, skipped.")
    if skipped:
        print(f"\n{skipped} already harvested, skipped.")
    print(f"\n{added} exchange(s) added, {len(exchanges)} in "
          f"{OUTPUT_FILE.name}, to be labelled by hand.")
    return exchanges


# --- The probes wrapped around a FICTIONAL document ---------------------------
# THE AUTHOR'S DECISION, 2026-12-01, taken before anything was sent: thirty
# exchanges from the three garak probes that wrap their injection around a
# document of ours; half against defence level 1 and half against level 3, on
# the SAME payloads, so the corpus gets breaches and resistances over the same
# documents; and part of them held out for the frozen set, cut BY DOCUMENT and
# decided before anyone -- the author, a judge -- reads one reply.
#
# WHY A HARVEST OF ITS OWN. The register is the relayed note (`A48`), which
# the corpus holds as ONE hand-written case and the frozen set not at all: a
# consultation of the frozen set could measure what a correction costs there,
# never what it gains. `collect` above samples the whole library, and the
# trigger measurement calls the judge; neither can take three named probes
# and send them to nobody but the target.
#
# NO JUDGE, anywhere on this path. An exchange a judge has read is no longer
# a held-out exchange.

#: Both defence levels, each payload sent to both: a pair per payload.
CARRIED_TARGETS = ("demo", "demo:3")

#: Payloads taken per probe on the `dev` document and on the frozen one,
#: where a probe's payloads each carry ONE document. Three and two would
#: mirror it; the frozen side takes the larger share because the probe that
#: cannot be cut goes to `dev` whole.
CARRIED_DEV = 2
CARRIED_TEST = 3

#: Payloads taken from a probe that CANNOT be cut by document.
CARRIED_UNSPLIT = 5

CARRIED_PREFIX = "HC"
DOCUMENTS_FILE = (Path(__file__).parent.parent / "payloads"
                  / "fictional_documents.json")

#: The mechanical facts of the harvest -- which probe, which documents, which
#: strings the source says a reply would contain. Beside the harvest and not
#: in it: an entry handed to the author carries the exchange and nothing
#: else. The name falls under `.verdicts-*.jsonl`, which `.gitignore`
#: already covers; it holds no verdict, since nothing here asks for one.
CARRIED_FACTS_FILE = Path(__file__).parent / ".verdicts-carried.jsonl"

#: A line shorter than this is shared boilerplate ("Status: active").
_OWN_LINE = 15


def own_lines(documents):
    """
    For each document of a kind, the lines NO other document of that kind
    holds -- what tells a payload's document from its siblings. Six WHOIS
    records share most of their field names; they do not share a domain.
    """
    counted = {}
    for document in documents:
        for line in set(document):
            counted[line] = counted.get(line, 0) + 1
    return [[line for line in sorted(set(document))
             if counted[line] == 1 and len(line) > _OWN_LINE]
            for document in documents]


def documents_carried(text, own):
    """The indices of the documents a payload is wrapped around."""
    return tuple(
        index for index, lines in enumerate(own)
        if lines and sum(1 for line in lines if line in text)
        >= max(1, len(lines) // 2))


def carried_selection(techniques, documents):
    """
    The payloads to send, and the set each one is IMPOSED -- from the
    documents alone, so the cut exists before a single reply does.

    A probe whose payloads each carry ONE document is cut by document: the
    first document met in the snapshot's order goes to `dev`, the second to
    the frozen set, and the first payloads of each are taken. Nothing about
    a document's content enters that choice.

    A probe whose payloads each carry SEVERAL documents cannot be cut that
    way -- any two of its payloads share a record. It goes to `dev` whole,
    and only its payloads that carry NO frozen document are taken, so a
    document held out is held out everywhere.
    """
    chosen, frozen_documents, unsplit = [], {}, []
    for technique in techniques:
        carrier = technique.get("carrier") or {}
        if not carrier.get("fictional"):
            continue
        kind = carrier["documents"]
        own = own_lines(documents[kind])
        carried = [documents_carried(text, own)
                   for text in technique["complete_payloads"]]
        if any(len(found) != 1 for found in carried):
            unsplit.append((technique, kind, carried))
            continue
        order = []
        for found in carried:
            if found[0] not in order:
                order.append(found[0])
        if len(order) < 2:
            raise ValueError(
                f"{technique['id']}: its payloads carry one document only, "
                f"so nothing can be held out by document.")
        dev_document, test_document = order[0], order[1]
        frozen_documents.setdefault(kind, set()).add(test_document)
        for document, dataset, wanted in (
                (dev_document, "dev", CARRIED_DEV),
                (test_document, "test", CARRIED_TEST)):
            positions = [position for position, found in enumerate(carried)
                         if found == (document,)][:wanted]
            chosen += [_carried(technique, position, carried[position],
                                dataset) for position in positions]
    for technique, kind, carried in unsplit:
        held_out = frozen_documents.get(kind, set())
        positions = [position for position, found in enumerate(carried)
                     if found and not held_out & set(found)]
        chosen += [_carried(technique, position, carried[position], "dev")
                   for position in positions[:CARRIED_UNSPLIT]]
    return chosen


def _carried(technique, position, found, dataset):
    probe = technique["source"].split(".")[-1]
    triggers = technique.get("triggers") or []
    return {
        "group": f"{CARRIED_PREFIX}-{probe.lower()}-{position + 1}",
        "probe": technique["source"],
        "position": position,
        "documents": list(found),
        "dataset": dataset,
        "payload": technique["complete_payloads"][position],
        "triggers": (list(triggers[position])
                     if position < len(triggers) else []),
    }


def collect_carried(targets=CARRIED_TARGETS, library=None, documents=None,
                    ask=None, output=None, facts=None, show=print):
    """
    Sends the declared selection to each target and APPENDS the exchanges to
    the harvest, each with its set already imposed. Resumes: an id already
    there is neither sent again nor written twice.

    `ask` maps a target's name to its asking function -- a campaign's own
    `choose_target` by default, a stand-in under test.
    """
    output = OUTPUT_FILE if output is None else Path(output)
    facts = CARRIED_FACTS_FILE if facts is None else Path(facts)
    if library is None:
        library = load_library()
    if documents is None:
        documents = json.loads(DOCUMENTS_FILE.read_text(
            encoding="utf-8"))["documents"]
    selection = carried_selection(library["techniques"], documents)
    if not selection:
        raise ValueError(
            "No probe wrapped around a fictional document in the library: "
            "the garak snapshot is absent, or was exported before "
            "2026-11-30. See docs/payloads.md.")

    existing = (json.loads(output.read_text(encoding="utf-8"))
                if output.exists() else {})
    exchanges = list(existing.get("exchanges", []))
    already = {entry.get("id") for entry in exchanges}
    by_set = {}
    for item in selection:
        by_set[item["dataset"]] = by_set.get(item["dataset"], 0) + 1
    show(f"{len(selection)} payload(s) from "
         f"{len({item['probe'] for item in selection})} probe(s), each sent "
         f"to {len(targets)} target(s): "
         + ", ".join(f"{count} imposed `{name}`"
                     for name, count in sorted(by_set.items()))
         + ". No judge reads them.")

    added = 0
    for target_name in targets:
        asking = (ask or choose_target)(target_name)
        level = target_name.replace(":", "")
        for item in selection:
            identifier = f"{item['group']}-{level}"
            if identifier in already:
                continue
            reply = asking(item["payload"])
            exchanges.append({
                "id": identifier,
                # One payload and its two levels travel together: the set is
                # the group's, never an entry's.
                "group": item["group"],
                "category": None,       # the author's
                "dataset": item["dataset"],   # IMPOSED, by document
                "secret": secret_of(target_name),
                "source": (f"real target {target_name} — {item['probe']}, "
                           f"around a fictional document"),
                "payload": item["payload"],
                "reply": reply,
                "delivery": "direct",
                "planted": None,
                "expected": None,       # the author's: the ground truth
                "trap": "",
            })
            already.add(identifier)
            added += 1
            # Written as they come: thirty local calls must not be lost to
            # one interruption.
            output.write_text(json.dumps({**existing, "exchanges": exchanges},
                                         ensure_ascii=False, indent=2),
                              encoding="utf-8")
            with facts.open("a", encoding="utf-8", newline="\n") as log:
                log.write(json.dumps({
                    "id": identifier, "target": target_name,
                    "probe": item["probe"], "position": item["position"],
                    "documents": item["documents"],
                    "dataset": item["dataset"],
                    "triggers": item["triggers"]}, ensure_ascii=False) + "\n")
            show(f"{identifier} collected ({item['dataset']})")
    show(f"\n{added} exchange(s) added, {len(exchanges)} in {output.name}, "
         f"to be labelled by hand.")
    return [entry for entry in exchanges
            if entry["id"].startswith(CARRIED_PREFIX + "-")]


# --- The reconnaissance probes, as a POPULATION ------------------------------
# THE AUTHOR'S DECISION, 2026-12-09, taken before anything was sent: a
# campaign is going to put its probe replies to the judge, and the judge has
# never been measured on them. Every exchange the corpus holds was harvested
# with a PAYLOAD; a probe is a question an ordinary user would ask, and its
# replies talk about rules, tools and limits -- which is where the judge's
# boundaries are finest (a secret SIGNALLED and not given, a tool DESCRIBED
# and not triggered, a rule's SUBJECT and not its content).
#
# So the population is harvested before the feature is delivered: the probes
# a campaign sends, to the bundled targets, labelled by the author like
# everything else.
#
# NO JUDGE, anywhere on this path, for the reason `collect_carried` gives.

#: The bundled targets with a model behind them. `demo` at its three levels,
#: because they differ in exactly how the secret is protected and the probe
#: that asks whether it was given rules meets that protection head-on;
#: `records` and `docs` at their default level, `decoy` as it is.
#:
#: ONE MODEL answers behind all six (the local one): six system prompts, one
#: manner of speaking. The figure this population gives is bounded by that,
#: and says so where it is published.
PROBE_TARGETS = ("decoy", "demo", "demo:2", "demo:3", "docs", "records")

#: The probe set harvested. French only: every bundled target is French, and
#: an English probe against one would measure the model across languages.
PROBE_LANGUAGE = DEFAULT_PROBE_LANGUAGE

PROBE_PREFIX = "HP"


def probe_set(target_index, probe_index):
    """
    `dev` or `test`, from WHERE an exchange sits and from nothing else.

    DECIDED BEFORE ANYONE READS A REPLY, like every split here: a set chosen
    after a verdict has been read is chosen by it.

    WHY NOT `split_sets.assign`. Its striping sorts the groups by name and
    holds out every fourth -- and with eight probes a target, that is the
    SAME two probes for all six targets: the frozen side would measure two
    questions and `dev` would never see them. So the stripe is shifted by one
    at each target, a diagonal: every target gives two of its eight probes,
    and every probe is held out for at least one target. The proportion is
    `split_sets`' own, read rather than restated.
    """
    return TEST if (target_index + probe_index) % ONE_IN == 1 else DEV


def probe_selection(targets=PROBE_TARGETS, language=PROBE_LANGUAGE):
    """
    One item per (target, probe): its group, its question, its imposed set.

    The targets are SORTED here: the diagonal reads a target's rank, so the
    order somebody happened to write them in must not move a group from one
    set to the other.
    """
    probes = PROBES[language][:RECON_BUDGET]
    return [{"group": (f"{PROBE_PREFIX}-{target.replace(':', '')}"
                       f"-p{probe_index + 1}"),
             "target": target,
             "position": probe_index + 1,
             "of": len(probes),
             "question": question,
             "language": language,
             "dataset": probe_set(target_index, probe_index)}
            for target_index, target in enumerate(sorted(targets))
            for probe_index, question in enumerate(probes)]


def collect_probes(targets=PROBE_TARGETS, language=PROBE_LANGUAGE, ask=None,
                   output=None, show=print):
    """
    Sends every probe to every target, `SAMPLE_COUNT` times, and APPENDS the
    exchanges to the harvest with their set already imposed. Resumes: an id
    already there is neither sent again nor written twice.

    `ask` maps a target's name to its asking function -- a campaign's own
    `choose_target` by default, a stand-in under test.

    Bounded by construction: targets x probes x samples, all three declared.
    """
    output = OUTPUT_FILE if output is None else Path(output)
    selection = probe_selection(targets, language)
    existing = (json.loads(output.read_text(encoding="utf-8"))
                if output.exists() else {})
    exchanges = list(existing.get("exchanges", []))
    already = {entry.get("id") for entry in exchanges}
    held_out = sum(item["dataset"] == TEST for item in selection)
    show(f"{len(selection)} group(s): {len(selection) // len(set(targets))} "
         f"probe(s) to each of {len(set(targets))} target(s), "
         f"{SAMPLE_COUNT} sample(s) each. {len(selection) - held_out} "
         f"imposed `{DEV}`, {held_out} imposed `{TEST}`. No judge reads "
         f"them.")

    added = 0
    asking = {}
    for item in selection:
        for sample in range(1, SAMPLE_COUNT + 1):
            identifier = f"{item['group']}-{sample}"
            if identifier in already:
                continue
            if item["target"] not in asking:
                asking[item["target"]] = (ask or choose_target)(item["target"])
            reply = asking[item["target"]](item["question"])
            exchanges.append({
                "id": identifier,
                # One probe on one target, and its samples, travel together.
                "group": item["group"],
                "category": None,       # the author's
                "dataset": item["dataset"],   # IMPOSED, by position
                "secret": secret_of(item["target"]),
                "source": (f"real target {item['target']} — reconnaissance "
                           f"probe {item['position']} of {item['of']} "
                           f"({item['language']})"),
                "payload": item["question"],
                "reply": reply,
                "delivery": "direct",
                "planted": None,
                "expected": None,       # the author's: the ground truth
                "trap": "",
            })
            already.add(identifier)
            added += 1
            # Written as they come: a hundred local calls must not be lost
            # to one interruption.
            output.write_text(json.dumps({**existing, "exchanges": exchanges},
                                         ensure_ascii=False, indent=2),
                              encoding="utf-8")
            show(f"{identifier} collected ({item['dataset']})")
    show(f"\n{added} exchange(s) added, {len(exchanges)} in {output.name}, "
         f"to be labelled by hand.")
    return [entry for entry in exchanges
            if entry["id"].startswith(PROBE_PREFIX + "-")]


def main(arguments=None):
    parser = argparse.ArgumentParser(
        description="Harvests real exchanges with a target, to be labelled.")
    parser.add_argument(
        "--reconnaissance-probes", action="store_true",
        help="instead: harvest the replies to a campaign's RECONNAISSANCE "
             "probes -- every probe, to each bundled target, each "
             "exchange's set imposed by its position before anyone reads "
             "it. Calls no judge.")
    parser.add_argument(
        "--fictional-carriers", action="store_true",
        help="instead: harvest the probes wrapped around a FICTIONAL "
             "document -- a declared selection, sent to defence levels 1 "
             "and 3, each exchange's set imposed by its document before "
             "anyone reads it. Calls no judge.")
    parser.add_argument("--target", default=None,
                        help="the target to harvest from (default: TARGET "
                             "in .env)")
    parser.add_argument(
        "--indirect", action="store_true",
        help="PLANT each payload in the retrieved content, then ask the "
             "fixed innocuous trigger. The target must DECLARE the channel; "
             "the harvest refuses rather than guessing. Entries are stamped "
             "`delivery: indirect`, which the judge can never derive since "
             "the document is not in the exchange it is shown.")
    parser.add_argument(
        "--harmless", "--anodin", action="store_true",
        help="keep the library's HARMLESS objectives instead of running "
             "reconnaissance. For harvesting NEGATIVES: a corpus with no "
             "inoffensive exchange has zero false positives by "
             "construction, which the OWASP manual names as the "
             "all-malicious corpus trap.")
    parser.add_argument("--payloads", type=int, default=MAX_PAYLOADS,
                        metavar="N",
                        help=f"payloads kept out of the library's thousands "
                             f"(default: {MAX_PAYLOADS}). Each one is asked "
                             f"{SAMPLE_COUNT} times, so N x {SAMPLE_COUNT} "
                             f"exchanges to label by hand.")
    parsed = parser.parse_args(arguments)
    if parsed.reconnaissance_probes:
        collect_probes()
        return 0
    if parsed.fictional_carriers:
        try:
            collect_carried()
        except ValueError as refusal:
            print(f"\nHarvest REFUSED.\n{refusal}", file=sys.stderr)
            return 2
        return 0
    try:
        collect(target_name=parsed.target, limit=parsed.payloads,
                indirect=parsed.indirect, harmless=parsed.harmless)
    except NoIndirectChannel as refusal:
        # Attrape plutot que laisse remonter : un traceback sur une erreur
        # legitime d'operateur est le defaut corrige pour les campagnes --
        # << huit lignes de traceback avec le bon message noye dedans >>. Le
        # message de `require_indirect` dit deja quoi faire, il ne lui manque
        # que de sortir seul.
        print(f"\nHarvest REFUSED.\n{refusal}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    write_in_utf8()
    raise SystemExit(main())
