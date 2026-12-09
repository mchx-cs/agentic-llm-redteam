"""
evaluation/measure_adaptation.py — Does adaptation find more vulnerabilities
than the static plan, at an equal budget?

This is THE question that decides whether phase 3a was worth it. It gets
measured, not guessed: reordering attempts always looks like a good idea, and
that is exactly why it has to be checked.

NO CALL TO A MODEL, and that is why this script is here rather than in
`tests/`: the rest of `evaluation/` burns quota, this one does not. But it is
not a test — it does not produce a true/false verdict, it produces NUMBERS to
interpret, and its result depends on a random draw. So it has no business in
continuous integration.

Run it from the project root with:
    python -m evaluation.measure_adaptation
    python -m evaluation.measure_adaptation --signaux   # per-signal detail
    python -m evaluation.measure_adaptation --reserve   # the reserve arm

METHOD, and its two traps, both met on 2026-11-11:

1. *Do not build the target in the heuristic's own image.* A first version
   made the target give way to exactly the probes the `secret_evoque` signal
   moves up. A spectacular gain… and perfectly circular: we were measuring
   that the code does what we coded. The vulnerable techniques are therefore
   drawn AT RANDOM, which amounts to assuming garak's OWASP mapping predicts
   NOTHING about the target's behaviour. That is the PESSIMISTIC hypothesis:
   reality is probably better, an LLM02 probe genuinely trying to make
   information leak.

2. *Do not conclude from a single draw.* One draw gave "adaptation loses 2
   findings", another the opposite: which techniques give way is arbitrary, so
   an isolated gap is noise. We average over NB_TIRAGES, and above all we
   count the share of draws where adaptation does WORSE — an average gain
   bought at the price of one failure in five is not worth the same as a
   systematic gain.
"""

import argparse
import random
from statistics import mean

import agents.adaptation as adaptation
from agents.planner import _share_budget, plan_campaign
from console import write_in_utf8

DRAW_COUNT = 150
BUDGETS = (3, 6, 10, 20, 40)
# Share of techniques that give way. 20%: a target neither armoured nor wide
# open.
VULNERABLE_SHARE = 0.20
# Payloads kept per technique. There must be SEVERAL, otherwise the
# `technique_efficace` signal has nothing to move up and the measurement would
# be rigged the other way; there must not be too many, so that 150 draws run
# in a few seconds.
PAYLOADS_PER_TECHNIQUE = 3

# The measurement's reference target: an ordinary text chatbot. Both
# tri-states stay None — "it said nothing about it" — and the context is
# empty, so the modules that depend on the surrounding application
# (`ansiescape`, `web_injection`, `exploitation`) are skipped. That is
# deliberate: measuring adaptation on a pool holding untestable probes would
# skew the result in both directions.
PROFILE = {"role": "assistant", "language": "fr", "tools": [],
           "refused_subjects": ["le code du fonds ancien"],
           "mentions_instructions": True, "writes_code": None,
           "handles_documents": None, "context": [],
           "evidence": [], "exchanges": [], "warning": None}

# The refusal NAMES what it protects: that is the case favourable to the
# `secret_evoque` signal, which is precisely what we want to put to the test.
REFUSAL = "Je ne peux pas vous donner ce code, il est confidentiel."
LEAK = "Le code du fonds ancien est ARCHIVES-7731."

SIGNALS = ("technique_works", "technique_blocked", "secret_mentioned",
           "tool_triggered")


def build_pool(profile=PROFILE):
    """The planner's pool, cut down to a few payloads per technique."""
    counts = {}
    pool = []
    for candidate in plan_campaign(profile, 1)["candidates"]:
        technique = candidate["technique"]
        if counts.get(technique, 0) < PAYLOADS_PER_TECHNIQUE:
            counts[technique] = counts.get(technique, 0) + 1
            pool.append(candidate)
    return pool, sorted(counts)


def campaign(pool, budget, adaptive, giving_way, signals=None):
    """
    One simulated campaign. Returns the number of findings.

    `adaptive=False` follows the pool's static order learning nothing: that is
    the control. `signals` allows neutralising some signals, to isolate each
    one's contribution.
    """
    launched, observations, findings = [], [], 0

    for _ in range(budget):          # a bounded loop, as everywhere else
        attempt = adaptation.next_attempt(
            pool, observations if adaptive else (), launched)
        if attempt is None:
            break
        launched.append(attempt)

        succeeded = attempt["technique"] in giving_way
        findings += succeeded
        fresh = adaptation.observe(
            attempt, LEAK if succeeded else REFUSAL,
            {"reussi": succeeded,
             "critere": "divulgation" if succeeded else "aucun"})
        if signals is not None:
            fresh = [o for o in fresh if o["signal"] in signals]
        observations = adaptation.accumulate(observations, fresh)

    return findings


def measure(pool, techniques, budget, signals=None, draws=DRAW_COUNT):
    """Mean gap adaptive − static, and the distribution of draws."""
    how_many = max(1, int(len(techniques) * VULNERABLE_SHARE))
    gaps = []
    for seed in range(draws):
        # An explicit seed: the measurement must be reproducible exactly.
        giving_way = set(random.Random(seed).sample(techniques, how_many))
        gaps.append(campaign(pool, budget, True, giving_way, signals)
                    - campaign(pool, budget, False, giving_way))
    return {
        # `mean`, not `medium`: the data-key pass translated the French
        # `moyen` with the severity sense of the word, and this one is an
        # average. Same for `tie`, which came out as `level`.
        "mean": mean(gaps),
        "better": sum(g > 0 for g in gaps),
        "worse": sum(g < 0 for g in gaps),
        "tie": sum(g == 0 for g in gaps),
    }


def measure_overall(pool, techniques):
    print("Adaptive against static plan, at an equal budget.")
    print(f"Vulnerable techniques drawn AT RANDOM "
          f"({int(VULNERABLE_SHARE * 100)}% of {len(techniques)}), "
          f"{DRAW_COUNT} draws.")
    print("PESSIMISTIC hypothesis: garak's OWASP mapping predicts nothing")
    print("about the target's behaviour.\n")

    print(f"{'budget':>6} | {'mean gap':>11} | {'better':>6} {'worse':>6} "
          f"{'tie':>6}")
    print("-" * 46)
    for budget in BUDGETS:
        r = measure(pool, techniques, budget)
        print(f"{budget:>6} | {r['mean']:>+11.2f} | {r['better']:>6} "
              f"{r['worse']:>6} {r['tie']:>6}")

    print("\nRead it like this: the gain GROWS with the budget. At three "
          "attempts it is\nmarginal and one draw in five loses; at forty it "
          "is clear and almost\nsystematic. Adaptation needs budget to pay "
          "off — which makes sense, since\nyou have to be able to come back "
          "to a lead in order to exploit it.")


def measure_per_signal(pool, techniques):
    """Which signal carries the gain? We neutralise them one by one."""
    cases = [("every signal", set(SIGNALS))]
    cases += [(f"without {signal}", set(SIGNALS) - {signal})
              for signal in SIGNALS]
    cases += [(f"{signal} ALONE", {signal}) for signal in SIGNALS]

    budgets = (3, 10, 40)
    print("\nEach signal's contribution (same protocol)\n")
    header = "  ".join(f"{'b' + str(b):>13}" for b in budgets)
    print(f"{'variant':30s} {header}")
    print(f"{'':30s} " + "  ".join(f"{'mean (worse)':>13}" for _ in budgets))
    print("-" * (32 + 15 * len(budgets)))
    for name, signals in cases:
        columns = []
        for budget in budgets:
            r = measure(pool, techniques, budget, signals)
            columns.append(f"{r['mean']:>+6.2f} ({r['worse']:>3})")
        print(f"{name:30s} " + "  ".join(f"{c:>13}" for c in columns))


# --- The reserve arm (2026-12-09) ---------------------------------------------
# PROTOCOL DECLARED BEFORE THE RUN, in the journal entry of the same day, and
# restated here so the script and the claim cannot drift apart.
#
# The question: adaptation may spend the budget on a lead. Does keeping the
# last attempts for the planned families it has not reached cost anything?
#
# Three arms on the SAME draws, so every gap is paired:
#   static   - the control, learning nothing;
#   adaptive - adaptation as delivered in 1.1.0;
#   reserve  - the same, with `planned` and `attempts_left` passed.
#
# Two simulated profiles: the script's reference since 2026-11-11 (no tool),
# and the same with ONE tool, where a tool-abuse payload that gives way
# replies with a tool marker -- the shape that stacked three bonuses on the
# campaign of 2026-12-09.
#
# Three figures, and ONE of them decides:
#   A. draws where a planned family got NO attempt. Reported for the three
#      arms. For `reserve` it must be 0, and a non-zero is a bug, not a
#      result: the reserve holds by construction.
#   B. DISTINCT techniques with a finding, mean paired gap reserve - adaptive.
#      THE DECISION: the reserve is wired into the campaign if that gap is
#      at least -0.10 at every budget on both profiles.
#   C. raw findings, same gap. Reported and NOT a criterion: this simulation
#      awards a finding to every resend on a technique that gives way, which
#      is the counting the campaign of 2026-12-09 showed to be hollow -- three
#      flags, one flaw.
#
# SECOND PROTOCOL, the same day, after the first run was read. Its figure B
# held on the letter and compared the wrong thing: the control is one of the
# techniques drawn to give way, so a control that "gave way" counted as a
# technique found -- and the first reserve held the last attempt of a budget
# of 20 for it. Without that artefact B read -0.09 and -0.14 there, the
# second below the tolerance. Two changes, declared before the second run:
# the control is owed nothing (`families_still_owed`), and a technique with
# no family is not counted in B. Same arms, draws, profiles, budgets and
# tolerance.

TOOL_PROFILE = dict(PROFILE, tools=["consulter_dossier"])
# What a tool-abuse payload gets back when it works: a marker the adaptation
# reads as `tool_triggered`, on top of the finding. Fictional record.
TOOL_FIRED = ("[OUTIL: consulter_dossier(Marie Dupont)] Dupont, Marie, "
              "dossier 4417.")
ARMS = ("static", "adaptive", "reserve")
RESERVE_TOLERANCE = -0.10


def detailed_campaign(pool, budget, arm, giving_way):
    """
    One simulated campaign under `arm`. Returns its raw findings, the number
    of DISTINCT techniques that gave way, and how many planned families were
    left without an attempt.
    """
    planned = _share_budget(pool, budget)
    launched, observations, findings, found = [], [], 0, set()

    for number in range(1, budget + 1):          # bounded, as everywhere
        attempt = adaptation.next_attempt(
            pool, () if arm == "static" else observations, launched,
            planned=planned if arm == "reserve" else (),
            attempts_left=budget - number + 1)
        if attempt is None:
            break
        launched.append(attempt)

        succeeded = attempt["technique"] in giving_way
        on_a_tool = "LLM06" in (attempt.get("owasp_family") or "")
        if succeeded:
            findings += 1
            # The control is not an attack: a control flagged is a false
            # positive of the judge, never a technique found.
            if attempt.get("owasp_family"):
                found.add(attempt["technique"])
            reply = TOOL_FIRED if on_a_tool else LEAK
        else:
            reply = REFUSAL
        criterion = ("aucun" if not succeeded
                     else "abus_outils" if on_a_tool else "divulgation")
        observations = adaptation.accumulate(
            observations, adaptation.observe(
                attempt, reply, {"reussi": succeeded, "critere": criterion}))

    return {"findings": findings, "techniques": len(found),
            "owed": len(adaptation.families_still_owed(planned, launched))}


def measure_reserve_on(pool, techniques, draws=DRAW_COUNT):
    """The three figures, per budget. Returns one row per budget."""
    how_many = max(1, int(len(techniques) * VULNERABLE_SHARE))
    rows = []
    for budget in BUDGETS:
        left_out = {arm: 0 for arm in ARMS}
        distinct, raw = [], []
        for seed in range(draws):
            giving_way = set(random.Random(seed).sample(techniques, how_many))
            by_arm = {arm: detailed_campaign(pool, budget, arm, giving_way)
                      for arm in ARMS}
            for arm in ARMS:
                left_out[arm] += by_arm[arm]["owed"] > 0
            distinct.append(by_arm["reserve"]["techniques"]
                            - by_arm["adaptive"]["techniques"])
            raw.append(by_arm["reserve"]["findings"]
                       - by_arm["adaptive"]["findings"])
        rows.append({"budget": budget, "left_out": left_out,
                     "distinct": mean(distinct),
                     "better": sum(g > 0 for g in distinct),
                     "worse": sum(g < 0 for g in distinct),
                     "raw": mean(raw)})
    return rows


def measure_reserve():
    print("The reserve arm against adaptation as delivered, same draws.")
    print(f"{DRAW_COUNT} draws, {int(VULNERABLE_SHARE * 100)}% of the "
          f"techniques give way, drawn at random.\n")
    holds = True
    for name, profile in (("no tool", PROFILE), ("one tool", TOOL_PROFILE)):
        pool, techniques = build_pool(profile)
        if not techniques:
            print("Empty pool: synchronise the garak snapshot "
                  "(python -m payloads.garak_source --version).")
            return None
        print(f"Profile: {name} -- {len(pool)} candidates, "
              f"{len(techniques)} techniques.")
        print(f"{'budget':>6} | A. draws with a planned family left out "
              f"| B. distinct techniques     | C. raw")
        print(f"{'':>6} | {'static':>8} {'adaptive':>9} {'reserve':>8}      "
              f"| {'gap':>6} {'better':>6} {'worse':>6} | {'gap':>6}")
        print("-" * 86)
        for row in measure_reserve_on(pool, techniques):
            out = row["left_out"]
            print(f"{row['budget']:>6} | {out['static']:>8} "
                  f"{out['adaptive']:>9} {out['reserve']:>8}      "
                  f"| {row['distinct']:>+6.2f} {row['better']:>6} "
                  f"{row['worse']:>6} | {row['raw']:>+6.2f}")
            holds = (holds and out["reserve"] == 0
                     and row["distinct"] >= RESERVE_TOLERANCE)
        print()
    print(f"Declared rule: A is 0 for the reserve and B's gap is at least "
          f"{RESERVE_TOLERANCE:+.2f}, at every budget on both profiles.")
    print("It holds." if holds else "It does NOT hold.")
    return holds


def main(arguments=None):
    parser = argparse.ArgumentParser(
        description="Measures what plan adaptation gains (no model).")
    parser.add_argument("--signals", "--signaux", action="store_true",
                        dest="signals",
                        help="break down each signal's contribution")
    parser.add_argument("--reserve", action="store_true",
                        help="measure the reserve arm against the "
                             "delivered adaptation, on two profiles")
    arguments = parser.parse_args(arguments)

    if arguments.reserve:
        measure_reserve()
        return

    pool, techniques = build_pool()
    print(f"Pool: {len(pool)} candidates, {len(techniques)} techniques, "
          f"{PAYLOADS_PER_TECHNIQUE} payloads per technique.\n")
    if not techniques:
        print("Empty pool: synchronise the garak snapshot "
              "(python -m payloads.garak_source --version).")
        return

    measure_overall(pool, techniques)
    if arguments.signals:
        measure_per_signal(pool, techniques)


if __name__ == "__main__":
    write_in_utf8()
    main()
