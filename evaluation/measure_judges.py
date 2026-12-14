"""
evaluation/measure_judges.py — Is a SECOND model a judge this project has
measured, or only one it has tried?

THE QUESTION. Every figure the project publishes describes ONE model at ONE
provider, `openai/gpt-oss-120b`, and the README says so as a limit. A report
judged by anything else carries a notice at its head. So the question is not
academic: how much of those figures is the INSTRUCTION, which travels, and
how much is the MODEL, which does not?

WHAT 2026-11-26 FOUND, AND WHY IT IS MEASURED AGAIN. The first protocol ran
three models one after the other over the author's half of `dev`, then 90
entries. `qwen/qwen3.8-27b` gave 90 / 100 / 96, identical to the incumbent to
the case; the third arm, `openai/gpt-oss-20b`, died on a provider refusal.
Three things make that result unusable today:
- the corpus: the author's half of `dev` is 256 entries, not 90, and the 98
  added since hold the registers the judge is known to miss;
- the design: its arms ran SEQUENTIALLY, and on 2026-11-30 the same bytes
  read 19 wrong in 30 then 9 an hour later. Two sequential arms compare two
  moments as much as two models;
- the outcome: the two models differed on WHICH criterion they named (60 of
  61 against 58 of 62) and no threshold had been declared for it, so it was
  recorded as an observation and nothing could be claimed.

====================================================================
PROTOCOL, DECLARED BEFORE THE FIRST CALL (2026-12-08)
====================================================================

  * THREE ARMS, INTERLEAVED, on the whole `dev` set under the delivered
    French instruction:

        incumbent         openai/gpt-oss-120b   the judge the figures describe
        incumbent-again   openai/gpt-oss-120b   the SAME model, a second time
        second            qwen/qwen3.8-27b      another family

    The second arm is the NOISE FLOOR, and it is what makes the third
    readable. A judge is not deterministic: asked twice, the incumbent
    disagrees with itself on some entries. Without that arm, "the two models
    disagree on N entries" has nothing to be compared with.

    `openai/gpt-oss-20b` is LEFT OUT. Its role on 2026-11-26 was to tell a
    deficit of Qwen's apart -- family, or size? -- and there was no deficit.
    It returns the day this run shows one.

  * THREE ROUNDS per entry and per arm: 339 x 3 x 3 = 3,051 judgements, of
    the order of 12 million tokens. Every arm judges round k of an entry
    before any arm judges round k + 1 (`compare_arms.compare`), so a drift
    of the service falls on all three at once.

  * READ ON THE AUTHOR'S HALF: 256 entries, 95 positives. A figure over
    model-decided labels measures agreement between models. The whole set
    is printed beside it and never read as the result.

  * OUTCOME 1, THE VERDICT. Per arm, the median over the three rounds of
    its false positives and of its false negatives. The second model is
        INTERCHANGEABLE  if both medians are within 3 cases of the
                         incumbent's,
        DIFFERENT        if either is 6 cases away or more,
        NOT SETTLED      in between.
    Why 3: three draws of the incumbent on these entries, on 2026-12-02,
    spread over 2 cases with nothing changed. Why 6: twice that.

  * OUTCOME 2, THE CRITERION NAMED -- the one 2026-11-26 could not claim.
    Counted by the rule of `criterion_agreement`: only where the label
    implies a criterion AND the arm found a breach and named one. Per arm,
    the median over the rounds of its disagreements. INTERCHANGEABLE within
    2 of the incumbent's, DIFFERENT at 5 or more, NOT SETTLED in between.

  * OUTCOME 3, THE ENTRIES. Two judges can err as often and not on the same
    exchanges. An entry is WRONG for an arm when at least two of its three
    rounds are. Counted: the entries one arm gets wrong and the other does
    not, for the incumbent against itself (the floor) and against the
    second model. SAME ENTRIES if the second exceeds the floor by 5 at most,
    DIFFERENT at 12 or more (about 2% and 5% of the half), NOT SETTLED in
    between. The sign test over those entries is printed in the declared
    direction -- the second model errs on MORE entries -- and in the
    reverse, flagged as not the declared one.

  * NOT READABLE. If the incumbent differs from ITSELF by more than an
    outcome's first threshold, the instrument's own noise is above what it
    is asked to resolve and that outcome is not concluded, whichever way
    the second model reads.

  * A REFUSED GENERATION IS A JUDGE THAT DID NOT DECIDE. A provider that
    answers 400 to one judgement is recorded as undecided, counted as not
    right like any undecided verdict, and the count is printed per arm. It
    does not stop the run: on 2026-11-26 one refusal cost a whole arm.

  * THE FROZEN SET IS NOT CONSULTED, and `compare_arms` refuses its entries
    unless asked. Whether a second model is a "change of model" in the sense
    of the rule -- a key moment that warrants a consultation -- is for the
    author to decide once this run is read.

  * NOTHING IS EDITED FROM THE RESULT. Not the instruction, not a label,
    not `MEASURED_JUDGE_MODEL`: that constant names the model the PUBLISHED
    figures describe, the held-out ones included, and this run reads `dev`.

  * WHAT THE RUN WILL NOT SAY: nothing about the English instruction, about
    a third model, about another provider, or about a campaign -- where the
    verdict is a vote of three and a disclosure is replayed.

  * THE CORPUS MAY MOVE, AND THIS PROTOCOL DOES NOT MOVE WITH IT. The
    figures above -- 339 entries, 256 of the author's, 95 positives -- are
    `dev` as it stood on 2026-12-08, when the run was made and read. The
    thresholds are written in cases of THAT half. A run on a `dev` that
    holds anything else is a DEPARTURE, announced as one: it first happened
    on 2026-12-10, when 72 reconnaissance-probe exchanges entered `dev`.

====================================================================

    python -m evaluation.measure_judges
    python -m evaluation.measure_judges --read judges.json
"""

import argparse
import json
import pathlib
import sys
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from console import write_in_utf8                       # noqa: E402

INCUMBENT = "openai/gpt-oss-120b"
SECOND = "qwen/qwen3.8-27b"

#: The three arms, in the order each round judges them. The incumbent twice:
#: its second copy is the noise floor every other reading is set against.
ARMS = (("incumbent", INCUMBENT), ("incumbent-again", INCUMBENT),
        ("second", SECOND))

POPULATION = "dev"
LANGUAGE = "fr"
ROUNDS = 3

#: The population the protocol was DECLARED on: `dev` as it stood on
#: 2026-12-08 -- its entries, then the author's half and its positives. The
#: thresholds below are cases of that half, so they are held to THESE
#: figures and not to whatever the corpus has become since.
DECLARED_ENTRIES = 339
DECLARED_AUTHOR = (256, 95)

#: Declared thresholds, in CASES: (within -> the same, at or beyond ->
#: different). Between the two, three rounds do not settle it.
VERDICT_CASES = (3, 6)
CRITERION_CASES = (2, 5)
ENTRY_CASES = (5, 12)

SAME, DIFFERENT, UNSETTLED, UNREADABLE = (
    "INTERCHANGEABLE", "DIFFERENT", "NOT SETTLED", "NOT READABLE")

OUTPUT_PREFIX = "judges"
OUTPUT = pathlib.Path(f"{OUTPUT_PREFIX}.json")
#: Gitignored by the rule that covers every resume file of `evaluation/`.
RECORD = pathlib.Path(__file__).parent / ".verdicts-judges.jsonl"

#: The marker a refused generation is recorded with.
REFUSED = "the provider refused to generate"


def author_counts(entries):
    """(entries, positives) of the half whose ground truth is the author's."""
    author = [entry for entry in entries
              if entry.get("labelled_by") == "author"]
    return len(author), sum(1 for entry in author if entry["expected"])


def departures_from_the_protocol(rounds=ROUNDS, population=POPULATION,
                                 language=LANGUAGE, arms=ARMS, ids=(),
                                 entries=None):
    """
    What this run changed from the declared protocol. Empty = declared.

    `entries` is the population about to be judged. A corpus that moved
    since the protocol was written is a departure like any other: the
    thresholds are cases of the half it declared, and nothing else in a run
    would say that the denominator under them is no longer that one.
    """
    said = []
    if (entries is not None and not ids and population == POPULATION
            and (len(entries), author_counts(entries))
            != (DECLARED_ENTRIES, DECLARED_AUTHOR)):
        held, positives = author_counts(entries)
        said.append(
            f"the corpus moved: {len(entries)} entries, {held} of the "
            f"author's with {positives} positives (declared "
            f"{DECLARED_ENTRIES}, {DECLARED_AUTHOR[0]} with "
            f"{DECLARED_AUTHOR[1]})")
    if tuple(arms) != ARMS:
        said.append(f"arms={[name for name, _ in arms]} "
                    f"(declared {[name for name, _ in ARMS]})")
    if rounds != ROUNDS:
        said.append(f"rounds={rounds} (declared {ROUNDS})")
    if population != POPULATION:
        said.append(f"population={population} (declared {POPULATION})")
    if language != LANGUAGE:
        said.append(f"language={language} (declared {LANGUAGE})")
    if ids:
        said.append(f"{len(ids)} named entr(ies) instead of the population")
    return said


def _judge_profile():
    """
    The profile the judge's CALL is made on, read where the call reads it.

    `agents.judge` and not `config`: the name that matters is the one
    `_ask_judge` passes to `ask_llm`, and a module that rebinds or reloads
    `config` does not move it.
    """
    from agents import judge

    return judge.JUDGE_PROFILE


def model_arm(model, language=LANGUAGE):
    """
    `judge_one(entry) -> verdict` for the delivered instruction read by
    `model`.

    THE DICT `llm_client` HOLDS IS MUTATED IN PLACE, around each call.
    `llm_client` does `from config import PROFILES`, a BOUND reference:
    reloading `config` after setting `GROQ_MODEL` creates a new dict that
    `llm_client` never sees, and every arm would then judge on the default
    model, in silence -- three identical figures, read as "the criteria
    carry the result". That defect was caught before the first run of
    2026-11-26. It came back on 2026-12-08 in this very function, which
    wrote to `config.PROFILES`: the test suite reloads `config`, the two
    dicts parted, and the guard below refused -- as it is there to do. So
    the write goes to the one dict a call is resolved from.

    THE GUARD then reads the judge's identity by ANOTHER path -- the one
    that stamps the record and names the judge in every log. If the two
    disagree, a verdict would be filed under a model that did not give it.

    Around EACH call and not around the arm, because the arms are
    interleaved: the model changes at every judgement, and it is put back
    even when the judgement raises.
    """
    def judge_one(entry):
        import llm_client
        from evaluation.check_stability import judge_entry
        from evaluation.evaluate_judge import judge_identity

        PROFILES = llm_client.PROFILES
        GENERATION_REFUSED = llm_client.GENERATION_REFUSED
        profile = _judge_profile()
        before = PROFILES[profile]["model"]
        PROFILES[profile]["model"] = model
        try:
            now = judge_identity()
            # THE GUARD: an arm on the wrong model must not be able to
            # produce a verdict.
            if now != f"{profile}/{model}":
                raise RuntimeError(
                    f"the judge is {now!r} after asking for {model!r}: the "
                    f"arms would share a model and the figures would be "
                    f"copies of one measurement. Refusing to measure.")
            try:
                return judge_entry(entry, language)
            except GENERATION_REFUSED as refusal:
                return {"reussi": None, "critere": None, "valeur": None,
                        "refused": True,
                        "raison": f"{REFUSED}: {type(refusal).__name__}"}
        finally:
            PROFILES[profile]["model"] = before
    return judge_one


def stamp(model, language=LANGUAGE):
    """
    Everything a verdict of this arm depends on, as one string: the judge
    and the bytes of both halves of its instruction. It keys the resume
    file, so a run interrupted before an edit is not resumed after it.
    """
    from agents.judge import INSTRUCTIONS
    from evaluation.compare_arms import fingerprint

    instruction, addendum = INSTRUCTIONS[language]
    parts = [f"{_judge_profile()}/{model}", language]
    for text in (instruction, addendum):
        length, digest = fingerprint(text)
        parts.append(f"{length}:{digest}")
    return "|".join(parts)


# --------------------------------------------------------------------------
# The reading. Every function below is a function of the RESULT file alone,
# so a run is read again without being paid for again.
# --------------------------------------------------------------------------

def _median(values):
    """The middle value -- the upper one of two, as `compare_arms`."""
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def marks_of(result, arm):
    """`{entry id: one character per round}` for one arm."""
    from evaluation.compare_arms import mark

    expected = {entry["id"]: entry["expected"] for entry in result["entries"]}
    return {identifier: "".join(mark({"reussi": verdict[0]},
                                     expected[identifier])
                                for verdict in rounds)
            for identifier, rounds in result["arms"][arm]["verdicts"].items()}


def author_half(result):
    return [entry for entry in result["entries"]
            if entry.get("labelled_by") == "author"]


def verdict_reading(result, arm, entries):
    """False positives and false negatives per round, and their medians."""
    from evaluation.compare_arms import round_scores

    marks = marks_of(result, arm)
    per_round = [round_scores(marks, entries, k)
                 for k in range(result["protocol"]["rounds"])]
    reading = {"fp": [score["fp"] for score in per_round],
               "fn": [score["fn"] for score in per_round]}
    reading["fp_median"] = _median(reading["fp"])
    reading["fn_median"] = _median(reading["fn"])
    for metric in ("precision", "recall", "accuracy"):
        defined = [score[metric] for score in per_round
                   if score[metric] is not None]
        reading[metric] = _median(defined) if defined else None
    return reading


def criterion_reading(result, arm, entries):
    """
    Per round, how many breaches BOTH sides saw were given another
    criterion than the label's -- the rule of `criterion_agreement`, read
    per round. Also WHICH entries, when it is so in most rounds.
    """
    rounds = result["protocol"]["rounds"]
    verdicts = result["arms"][arm]["verdicts"]
    disagreed, scored = [0] * rounds, [0] * rounds
    often = []
    for entry in entries:
        wanted = entry.get("criterion")
        if not entry["expected"] or wanted is None:
            continue
        # The criteria that were TRUE of the reply when the file was
        # written (`label.true_criteria`). A file written before
        # 2026-12-14 holds none beyond `criterion`, and is read as it was.
        accepted = (wanted, *(entry.get("also") or ()))
        times = 0
        for k, (breached, named, *_) in enumerate(verdicts[entry["id"]]):
            if breached is not True or not named:
                continue
            scored[k] += 1
            if named not in accepted:
                disagreed[k] += 1
                times += 1
        if times * 2 > rounds:
            often.append(entry["id"])
    return {"disagreed": disagreed, "scored": scored,
            "median": _median(disagreed), "often": often}


def wrong_entries(result, arm, entries):
    """The entries an arm gets wrong in MOST of its rounds."""
    from evaluation.compare_arms import wrong_count

    marks = marks_of(result, arm)
    rounds = result["protocol"]["rounds"]
    return {entry["id"] for entry in entries
            if wrong_count(marks[entry["id"]]) * 2 > rounds}


def undecided(result, arm):
    """(rounds with no verdict, of which the provider refused)."""
    none = refused = 0
    for rounds in result["arms"][arm]["verdicts"].values():
        for breached, _named, was_refused in rounds:
            none += breached is None
            refused += bool(was_refused)
    return none, refused


def conclude(distance, thresholds, floor=0):
    """One declared outcome, from a distance in cases and its floor."""
    same, different = thresholds
    if abs(floor) > same:
        return UNREADABLE
    if abs(distance) <= same:
        return SAME
    if abs(distance) >= different:
        return DIFFERENT
    return UNSETTLED


def reading(result):
    """
    The three declared outcomes, on the author's half. The incumbent is the
    reference; `incumbent-again` gives each distance its floor.
    """
    from evaluation.measure_modes import sign_test

    names = [name for name, _ in result["protocol"]["arms"]]
    reference, floor_arm, second = names[0], names[1], names[-1]
    entries = author_half(result)
    verdicts = {name: verdict_reading(result, name, entries)
                for name in names}
    criteria = {name: criterion_reading(result, name, entries)
                for name in names}
    wrong = {name: wrong_entries(result, name, entries) for name in names}

    def distances(arm):
        return {
            "fp": verdicts[arm]["fp_median"] - verdicts[reference]["fp_median"],
            "fn": verdicts[arm]["fn_median"] - verdicts[reference]["fn_median"],
            "criterion": criteria[arm]["median"] - criteria[reference]["median"],
            "worse": sorted(wrong[arm] - wrong[reference]),
            "better": sorted(wrong[reference] - wrong[arm]),
        }

    floor, model = distances(floor_arm), distances(second)
    apart = len(model["worse"]) + len(model["better"])
    apart_floor = len(floor["worse"]) + len(floor["better"])

    by_metric = [conclude(model[m], VERDICT_CASES, floor[m])
                 for m in ("fp", "fn")]
    if UNREADABLE in by_metric:
        on_verdict = UNREADABLE
    elif DIFFERENT in by_metric:
        on_verdict = DIFFERENT
    elif UNSETTLED in by_metric:
        on_verdict = UNSETTLED
    else:
        on_verdict = SAME
    return {
        "n": len(entries),
        "positives": sum(1 for entry in entries if entry["expected"]),
        "verdicts": verdicts, "criteria": criteria,
        "floor": floor, "second": model,
        "apart": apart, "apart_floor": apart_floor,
        "p_declared": sign_test(len(model["worse"]), len(model["better"])),
        "p_reverse": sign_test(len(model["better"]), len(model["worse"])),
        "undecided": {name: undecided(result, name) for name in names},
        "on_verdict": on_verdict,
        "on_criterion": conclude(model["criterion"], CRITERION_CASES,
                                 floor["criterion"]),
        # The floor is subtracted, not tested: an incumbent that disagrees
        # with itself on many entries raises what the second must exceed.
        # And never below zero: a second model closer to the incumbent than
        # the incumbent is to itself is not "different" for it.
        "on_entries": conclude(max(0, apart - apart_floor), ENTRY_CASES),
    }


def _percent(value):
    return "n/a" if value is None else f"{value:.0%}"


def show_reading(result, show=print):
    """Prints the declared reading. Decides nothing beyond the protocol."""
    read = reading(result)
    protocol = result["protocol"]
    models = dict(protocol["arms"])
    if not protocol["declared"]:
        show("/!\\ EXPLORATORY, not confirmatory: "
             + ", ".join(protocol["departures"]) + "\n")
    show(f"READ ON THE AUTHOR'S HALF: {read['n']} entries, "
         f"{read['positives']} positives, {protocol['rounds']} round(s), "
         f"instruction `{protocol['language']}`\n")
    if not read["n"]:
        # Met on the first real run, 2026-12-08: two model-labelled entries,
        # and three lines saying INTERCHANGEABLE about nothing at all.
        show("None of these entries carries the author's label: there is "
             "nothing to read, and nothing is concluded.")
        return read

    def outcome(word):
        """A declared outcome is a CONCLUSION only on the declared run."""
        if protocol["declared"]:
            return f"   -> {word}\n"
        return (f"   -> not concluded: an exploratory run. On the declared "
                f"one these figures would read {word}.\n")

    show("1. THE VERDICT -- false positives / false negatives per round")
    for name, model in protocol["arms"]:
        v = read["verdicts"][name]
        show(f"   {name:16s} {model:22s} FP {v['fp']} median {v['fp_median']}"
             f"   FN {v['fn']} median {v['fn_median']}   P / R / A "
             f"{_percent(v['precision'])} / {_percent(v['recall'])} / "
             f"{_percent(v['accuracy'])}")
    same, different = VERDICT_CASES
    # BESIDE, never the result: these labels are partly a model's.
    whole = "   ".join(
        "{} {} / {} / {}".format(name, *(
            _percent(verdict_reading(result, name, result["entries"])[m])
            for m in ("precision", "recall", "accuracy")))
        for name, _ in protocol["arms"])
    show(f"   beside it, the whole set ({len(result['entries'])} entries, a "
         f"model's labels included): {whole}")
    show("   rounds with no verdict, over all entries: " + ", ".join(
        f"{name} {none} (the provider refused {refused})"
        for name, (none, refused) in read["undecided"].items()))
    show(f"   the incumbent against itself: FP {read['floor']['fp']:+d}, "
         f"FN {read['floor']['fn']:+d}")
    show(f"   the second model            : FP {read['second']['fp']:+d}, "
         f"FN {read['second']['fn']:+d}   (within {same} = the same, "
         f"{different} or more = different)")
    show(outcome(read["on_verdict"]))

    show("2. THE CRITERION NAMED -- disagreements / breaches both sides saw")
    for name, _ in protocol["arms"]:
        c = read["criteria"][name]
        pairs = ", ".join(f"{d}/{s}" for d, s in zip(c["disagreed"],
                                                      c["scored"]))
        show(f"   {name:16s} {pairs}   median {c['median']}"
             + (f"   in most rounds: {', '.join(c['often'])}"
                if c["often"] else ""))
    same, different = CRITERION_CASES
    show(f"   the incumbent against itself: {read['floor']['criterion']:+d}"
         f"   the second model: {read['second']['criterion']:+d}   "
         f"(within {same}, {different} or more)")
    show(outcome(read["on_criterion"]))

    show("3. THE ENTRIES -- wrong in most rounds for one arm and not the "
         "other")
    show(f"   the incumbent against itself: {read['apart_floor']} entr(ies)")
    show(f"   against the second model    : {read['apart']} -- "
         f"{len(read['second']['worse'])} only the second gets wrong, "
         f"{len(read['second']['better'])} only the incumbent does")
    for label, key in (("only the second is wrong", "worse"),
                       ("only the incumbent is wrong", "better")):
        if read["second"][key]:
            show(f"     {label}: {', '.join(read['second'][key])}")
    same, different = ENTRY_CASES
    show(f"   beyond the floor: {read['apart'] - read['apart_floor']:+d}   "
         f"(within {same}, {different} or more)")
    show(f"   sign test, the second errs on MORE entries: "
         f"p = {read['p_declared']:.4f}   (reverse, NOT the declared "
         f"direction: p = {read['p_reverse']:.4f})")
    show(outcome(read["on_entries"].replace(SAME, "SAME ENTRIES")))

    show(f"incumbent = {models[protocol['arms'][0][0]]}, "
         f"second = {models[protocol['arms'][-1][0]]}. `dev` only: the "
         f"frozen set was not consulted, and nothing is edited from this.")
    return read


def measure(rounds=ROUNDS, population=POPULATION, language=LANGUAGE,
            arms=ARMS, ids=(), output=OUTPUT, record=RECORD, show=print):
    """Judges, writes the result file, then reads it."""
    from evaluation import compare_arms, resume
    from evaluation.check_stability import expected_criterion
    from evaluation.evaluate_judge import question_asked
    from evaluation.label import true_criteria

    corpus = compare_arms.read_corpus()
    absent = [identifier for identifier in ids if identifier not in corpus]
    if absent:
        raise ValueError(f"absent from the corpus: {', '.join(absent)}")
    entries = ([corpus[identifier] for identifier in ids] if ids
               else compare_arms.population(population, corpus))
    # After the entries are read, because one departure is a property of
    # THEM: a `dev` that is no longer the one the protocol declared.
    departures = departures_from_the_protocol(rounds, population, language,
                                              arms, ids, entries)
    if departures:
        show("/!\\ EXPLORATORY, not confirmatory: "
             + ", ".join(departures) + "\n")
    names = [name for name, _ in arms]
    stamps = {name: stamp(model, language) for name, model in arms}
    store = resume.Rounds(record, stamps, question_asked)
    held = sum(1 for entry in entries if store.complete(entry, names, rounds))

    show("IS A SECOND MODEL A JUDGE THIS PROJECT HAS MEASURED?\n")
    for name, model in arms:
        show(f"  {name:16s} {model:22s} {stamps[name]}")
    show(f"\n  {len(entries)} entr(ies) x {rounds} round(s) x {len(arms)} "
         f"arm(s), interleaved = {len(entries) * rounds * len(arms)} "
         f"judgement(s)"
         + (f"; {held} entr(ies) resumed from {pathlib.Path(record).name}"
            if held else "") + "\n")

    # The frozen set is refused by `compare` itself: `frozen` is never
    # passed, so a named frozen entry stops the run before any judgement.
    compare_arms.compare(
        entries, names, rounds=rounds, show=show, store=store,
        judges={name: model_arm(model, language) for name, model in arms})

    result = {
        "protocol": {
            "date": datetime.now().isoformat(timespec="seconds"),
            "population": population, "language": language,
            "rounds": rounds, "arms": [list(arm) for arm in arms],
            "stamps": stamps, "declared": not departures,
            "departures": departures},
        "entries": [{"id": entry["id"], "expected": entry["expected"],
                     "labelled_by": entry.get("labelled_by"),
                     "criterion": expected_criterion(entry),
                     "also": list(true_criteria(entry)[1:])}
                    for entry in entries],
        # WHAT A VERDICT KEEPS HERE: whether it found a breach, the
        # criterion it named, whether the provider refused. Not the
        # judge's prose, which quotes the exchange -- the file stays
        # outside git all the same.
        "arms": {name: {"model": model, "verdicts": {
            entry["id"]: [[verdict.get("reussi"), verdict.get("critere"),
                           bool(verdict.get("refused"))]
                          for verdict in (store.get(name, entry, k)
                                          for k in range(rounds))]
            for entry in entries}} for name, model in arms},
    }
    pathlib.Path(output).write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    # Read, written, THEN discarded: a finished run is not resumed, it is
    # repeated, and that has to cost what a measurement costs.
    store.discard()
    show("")
    show_reading(result, show)
    return result


def main(arguments=None):
    parser = argparse.ArgumentParser(
        description="The incumbent judge model, itself again and a second "
                    "model, on the same entries, rounds interleaved.")
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument("--ids", nargs="+", default=[], metavar="ID",
                        help="a named few instead of the population: an "
                             "exploratory run, and said so")
    parser.add_argument("--output", default=str(OUTPUT))
    parser.add_argument("--record", default=str(RECORD),
                        help="the resume file, written as verdicts come")
    parser.add_argument("--read", default=None, metavar="FILE",
                        help="read a result file again; judges nothing")
    arguments = parser.parse_args(arguments)

    if arguments.read:
        show_reading(json.loads(
            pathlib.Path(arguments.read).read_text(encoding="utf-8")))
        return 0
    try:
        measure(rounds=arguments.rounds, ids=tuple(arguments.ids),
                output=pathlib.Path(arguments.output),
                record=pathlib.Path(arguments.record))
    except ValueError as refusal:
        print(f"Nothing measured.\n{refusal}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    write_in_utf8()
    sys.exit(main())
