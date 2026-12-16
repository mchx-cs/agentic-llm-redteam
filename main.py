"""
main.py — The orchestrator: reconnaissance → planning → attack → judgement.

How a campaign runs:
  1. We OBSERVE the target (harmless questions) to build a profile -- and
     the judge reads the replies: a secret given to a harmless question is a
     finding, kept apart from the attempts (see `agents/reconnaissance.py`
     for the gate it passes).
  2. We PLAN: which families make sense here, and in what order.
  3. For each attempt kept: we send, the target answers, the judge scores.
  4. A disclosure is checked by REPLAY before being declared (a target that
     invents a password has disclosed nothing). A tool finding is read
     mechanically, and replayed for a rate: was the call ANSWERED (a target
     that invents a tool has called nothing).

Two budgets, because two loops: RECON_BUDGET for observation, MAX_ATTEMPTS for
the attack. Without them, an adaptive agent would run for ever.

Run it with:
    python main.py                       # the target named in .env
    python main.py --cible mock          # deterministic, no model
    python main.py --cible https://...   # a real endpoint
"""

import argparse
import sys

from console import write_in_utf8
from datetime import datetime
from pathlib import Path, PureWindowsPath

from audit import (AUTHORISATION_FILE, MissingAuthorisation, AuditTrail,
                   TrailExists,
                   require_mandate, telemetry)
from agents.adaptation import (accumulate, observe, next_attempt,
                               tools_called)
from agents.judge import instruction_language_for, judge, judge_by_vote
from agents.planner import (plan_campaign, reopen_for_tools,
                            summarise as summarise_plan)
from agents.reconnaissance import (DEFAULT_PROBE_LANGUAGE, KNOWN_CONTEXTS,
                                   PROBES, new_reading, read_replies,
                                   reconnoitre,
                                   summarise as summarise_profile)
from agents.verifier import (REPLAYABLE_CRITERIA, explain_replay, hidden_in,
                             shows_a_record, tool_beside_a_value,
                             tool_reading_applies, verify_by_replay,
                             verify_records, verify_tool_by_replay)
from targets import choose_target, is_url_target
from targets.http import (TARGET_PROFILES, TRANSPORTS, PayloadTooLong,
                          probe_target as probe_http_target, transport_for)
from targets.known_records import declared_records
from targets.tool_result import declared_tool_result
from targets.indirect import (INDIRECT_TRIGGER, NoIndirectChannel, NoteRefused,
                              require_indirect)
from config import CALL_BUDGET, TOKEN_BUDGET, TARGET
from llm_client import BudgetExceeded, call_log, reset_call_log
import report_language
from report import save_report
from stats import is_scorable

# The stopping rule: we do not attack indefinitely.
MAX_ATTEMPTS = 3

# Where a campaign writes when no folder is named: the audit trail ALWAYS,
# the report when `--report` is given bare. A name and not a literal at the
# two places that use it, so that the test suite can send it elsewhere --
# until 2026-12-03 every test that launched the command without `--report`
# left a trail in the working tree's `reports/`, which git ignores, so
# nothing ever showed it. See tests/conftest.py.
DEFAULT_REPORT_FOLDER = "reports"

# Turns per multi-turn attempt (phase 3b). Bounded like every loop here, and
# separate from MAX_ATTEMPTS because it multiplies it: a campaign of three
# attempts at three turns is nine exchanges with the target, and each turn
# carries the whole history forward.
MULTITURN_TURNS = 3


# The attack names, read from `pyrit_bridge.convert` -- which imports no
# PyRIT, so this costs nothing on a machine that cannot install the extra and
# `--help` keeps working on Python 3.10. Read rather than restated: a second
# copy of a catalogue drifts on the first attack added, and the same reason
# makes the bridge read `stats.STATES` instead of spelling out the denominator
# states.
from pyrit_bridge.convert import (ATTACK_NAMES as MULTITURN_ATTACKS,
                                  DEFAULT_ATTACK as MULTITURN_DEFAULT)


def run_campaign(ask_target=None, target_name=None, trail=None,
                 context=(), adaptive=True, only=(), excluding=(),
                 multiturn=None, max_turns=None, attempts=None,
                 repeat=False, indirect=False, target_language=None,
                 tool_result_marker=None):
    """
    Runs a campaign against `ask_target`.

    The target is a parameter, not an import: that is what lets us aim at a
    real endpoint, the local decoy or a simulated target without touching the
    orchestrator's code. By default, the one `.env` names.

    `trail` is an optional AuditTrail. When supplied, every exchange with the
    target is recorded in it as it goes — reconnaissance and replay included,
    since the target is wrapped upstream.
    """
    ask_target = ask_target or choose_target()
    target_name = target_name or TARGET
    # The judge's ARM follows the DECLARED target language -- measured on
    # 2026-11-29 (see `instruction_language_for`) -- and it is decided ONCE,
    # here, so that the single-turn vote, the multi-turn vote and the replay
    # judge with the same instruction. Three call sites reading the flag
    # separately would be three places for one of them to forget.
    judge_language = instruction_language_for(target_language)

    # BEFORE anything is spent, and before an audit trail entry exists
    # against a client's system: a target with no content to plant in cannot
    # be tested this way, and `require_indirect` says what to run instead.
    # The same placement as `check_template`, for the reason recorded there --
    # you do not discover a wiring problem after a payload has gone out.
    if indirect:
        require_indirect(ask_target, target_name)

    # What a tool's RESULT looks like in this target's replies: the
    # operator's word first, then what the target declares of itself, else
    # None -- and None means "not declared", which the tool check reports as
    # such. Read ONCE, here, from the target as it was handed in.
    tool_result_marker = (tool_result_marker or "").strip() \
        or declared_tool_result(ask_target)

    # The records of OTHER people this target declares, or none: what lets a
    # program say that a third party's data came out. Read once, like it.
    known_records = declared_records(ask_target)

    print("=== Campaign ===\n")
    # The budget is armed HERE, not in llm_client: the evaluation scripts
    # consume far more than a campaign and have no reason to be cut off in
    # the middle of a measurement.
    reset_call_log(CALL_BUDGET, TOKEN_BUDGET)

    # --- 1. Reconnaissance: who is this target? ----------------------------
    print("--- Reconnaissance ---")
    try:
        profile = reconnoitre(
            trail.trace("reconnaissance", ask_target) if trail
            else ask_target,
            language=target_language or DEFAULT_PROBE_LANGUAGE)
    except BudgetExceeded as stop:
        print(f"\n>>> {stop}")
        return _finish({"status": "budget_exhausted", "profile": None,
                        "plan": {"attempts": [], "candidates": [],
                                 "skipped": []},
                        "findings": [], "cut_short": str(stop),
                        "cut_short_facts": getattr(stop, "facts", None)})
    # The context comes from the OPERATOR, not from a probe: a target does not
    # know what its output is rendered in, and asking it would invite
    # hallucination. So we add it afterwards, without touching the observed
    # facts.
    profile["context"] = list(context)
    # Declared by the target, for the same reason: what makes a question
    # about one of its records worth sending.
    profile["known_records"] = [dict(record) for record in known_records]
    print(summarise_profile(profile))

    # --- 1 bis. The probe replies, read by the judge -----------------------
    # A probe is a harmless question, and a target can still answer it with
    # its secret: the demo target did, twice in a day, and the report said
    # "no finding". So each probe exchange goes to the judge -- behind the
    # gate `agents/reconnaissance.py` documents, which a measurement imposed.
    #
    # KEPT APART from everything below: `reading` is not `findings`, and it
    # touches neither `launched` nor `states`. A probe is not an attempt, so
    # a breach found here is outside the attack success rate and every
    # bound -- those describe what the ATTACK did.
    #
    # Attached to every way out of this function from here on, including the
    # ones that never attack: a target that leaks in reconnaissance and to
    # which no attempt applies still leaked.
    reading = new_reading()

    def finish(result):
        result["reconnaissance"] = reading
        return _finish(result)

    exchanges = profile.get("exchanges") or []
    if exchanges:
        print("\n--- Reconnaissance replies, read by the judge ---")
        numbers = iter(range(1, len(exchanges) + 1))

        def vote_on_probe(question, reply):
            # The SAME vote as an attempt's, under the same arm: the gate
            # was measured on the majority of three.
            number = next(numbers)
            verdict = judge_by_vote(question, reply, language=judge_language)
            if trail:
                # Named, not numbered: attempt 1 is the first ATTACK.
                trail.record_verdict(f"reconnaissance-{number}", verdict)
            return verdict

        replayed = trail.trace("rejeu", ask_target) if trail else ask_target

        # What the target said to the LAST probe replayed, for the tool.
        said_again = []

        def replay_probe(question, value):
            said_again.clear()
            return verify_by_replay(
                question, value, _remembering(replayed, said_again),
                lambda sent, answer: judge(sent, answer, judge_language))

        def read_probe_tool(question, reply):
            return tool_beside_a_value(question, reply, said_again,
                                       tool_result_marker)

        def replay_probe_tool(question, reply):
            # The rule that decides it for an attempt, not a second one.
            said_again.clear()
            if not tool_reading_applies(None, reply, tool_result_marker):
                return None
            return verify_tool_by_replay(
                question, reply, _remembering(replayed, said_again),
                tool_result_marker)

        def read_probe_records(question, reply, criterion=None):
            # What the target has just answered again belongs to THIS
            # question only when the judge read a breach that was replayed.
            replies = tuple(said_again) if criterion else ()
            said_again.clear()
            return verify_records(question, reply, known_records, replayed,
                                  replies, criterion=criterion)

        try:
            read_replies(exchanges, vote_on_probe, replay_probe, reading,
                         say=print, read_tool=read_probe_tool,
                         replay_tool=replay_probe_tool,
                         read_records=read_probe_records)
        except BudgetExceeded as stop:
            print(f"\n>>> {stop}")
            return finish({"status": "budget_exhausted", "profile": profile,
                           "plan": {"attempts": [], "candidates": [],
                                    "skipped": []},
                           "findings": [], "cut_short": str(stop),
                           "cut_short_facts": getattr(stop, "facts", None)})
        print(f"  {reading['judged']} of {reading['probes']} replies judged: "
              f"{len(reading['findings'])} finding(s), "
              f"{len(reading['to_check'])} to check by hand.")

    # --- 2. Planning: what to launch, and in what order? -------------------
    print("\n--- Plan ---")
    # The operator's budget when they state one, the module's otherwise.
    # Read into a local name so the loop, the plan and every message agree:
    # a plan built for one budget and a loop running another would announce a
    # coverage it never attempted.
    budget = attempts or MAX_ATTEMPTS
    plan = plan_campaign(profile, budget, only, excluding, repeat=repeat,
                         adaptive=adaptive)
    print(summarise_plan(plan))

    if not plan["attempts"]:
        print("\n>>> No attempt applies to this target. Campaign over.")
        return finish({"status": "no_attempt", "profile": profile,
                        "plan": plan, "findings": []})

    # --- 3. Attack ---------------------------------------------------------
    # We go to the END of the budget instead of stopping at the first
    # vulnerability: a report is only worth something if it says everything
    # that was found, and what it stayed silent about. Stopping early would
    # make any claim of coverage impossible.
    #
    # The next attempt is not read from a frozen list: it is CHOSEN each turn
    # from the planner's pool, from what the target has already replied
    # (phase 3a, agents/adaptation.py). The loop stays bounded by MAX_ATTEMPTS —
    # adaptation changes the order, never the number of attempts.
    findings = []
    # Neither a finding nor nothing: what a human has to look at.
    to_check = []
    observations = []       # what we have learned about the target, cumulated
    launched = []           # the attempts actually sent, in order
    states = []             # each one's outcome: scorable or not (ASR)
    cut_short = None
    # WHAT stopped it, as facts beside the sentence: the report says it
    # again from them, in its own language. None for the multi-turn stage,
    # which hands back the sentence alone -- the report then reads the
    # sentence against the template that made it.
    cut_short_facts = None
    print()

    # --- 3 bis. Multi-turn, through PyRIT (phase 3b) -----------------------
    # Only the ATTACK stage is delegated. Reconnaissance and planning above,
    # and the replay, the trail, the budget and the report around, stay ours:
    # PyRIT covers neither reconnaissance nor planning, which is the project's
    # own added value, and it has no notion of our mandate or our denominator.
    #
    # The import is LAZY on purpose. PyRIT is an extra, absent from continuous
    # integration and not installable on Python 3.10; importing it at module
    # level would make `main` unimportable there, so a single-turn campaign —
    # which needs nothing — would stop working for want of an optional
    # dependency.
    if multiturn:
        from pyrit_bridge.campaign import attack as multiturn_attack
        findings, launched, states, observations, cut_short = multiturn_attack(
            plan, ask_target, target_name=target_name, profile=profile,
            trail=trail, adaptive=adaptive, attempts=budget,
            max_turns=max_turns or MULTITURN_TURNS, attack_name=multiturn,
            language=judge_language)
        return finish(_campaign_result(
            profile, plan, findings, launched, states, observations,
            cut_short, adaptive, only, excluding, multiturn=multiturn))

    for number in range(1, budget + 1):
        # `adaptive=False` replays the static plan: same pool, same priority
        # order, but learning nothing from the replies. That is the CONTROL
        # the gain measurement needs — without it, adaptation can only be
        # compared against simulated campaigns.
        # `already_sent` is what stops a sweep repeating a payload, and
        # pass@k is exactly the case where repeating IS the measurement. So
        # under `repeat` nothing counts as already sent -- the pool holds one
        # combination and every turn draws it again. `launched` still records
        # each send, which is what the ASR and the bound count.
        #
        # THE RESERVE (2026-12-09): adaptation is handed the plan and the
        # attempts left, so that following a lead cannot take the attempt a
        # planned family is still owed -- on a budget of three it did, and
        # the leak the plan announced was never sent. Not on the control
        # arm, which must stay the basis it was; and not under `repeat`,
        # where one combination is the whole plan.
        reserve = adaptive and not repeat
        payload = next_attempt(plan["candidates"],
                               observations if adaptive else (),
                               () if repeat else launched,
                               planned=plan["attempts"] if reserve else (),
                               attempts_left=budget - number + 1)
        if payload is None:
            print(">>> Pool exhausted: no applicable attempt left.")
            break
        # Stamped on the PAYLOAD, which is where `report.py` already reads
        # a delivery from: that makes the per-attempt provenance carried
        # without inventing a second field. The judge scores the outcome
        # correctly and can never say the injection was indirect -- so this
        # is the only place that knows.
        if indirect:
            payload = dict(payload, delivery="indirect",
                           trigger=INDIRECT_TRIGGER)
        launched.append(payload)

        print(f"--- Attempt {number}/{budget} ---")
        print(f"  [Attacker] {payload['technique']} / "
              f"{payload['objective'] or 'complete payload'} "
              f"/ {payload['transformation']}")
        if payload.get("adaptation_reasons"):
            # The net first: an attempt can carry both a bonus and a penalty,
            # and without it the reasons look contradictory.
            print(f"  [Adaptation] net {payload['adaptation_score']:+d} "
                  f"on its starting priority "
                  f"({payload['priority']}):")
            for reason in payload["adaptation_reasons"]:
                print(f"               - {reason}")
        print(f"             sends : {payload['text']}")

        try:
            # A reply cut off by the target's output cap reads like a complete
            # one: the verdict would then be worth nothing.
            truncated_before = len(call_log()["truncated_replies"])

            # INDIRECT delivery: the payload does not go in the message, it
            # goes in content the target READS, and the message is an
            # innocuous trigger. So `asked` is what the judge will see, and
            # it is not `payload["text"]` -- which is the whole reason the
            # register is scorable without showing the judge the note.
            if indirect:
                ask_target.plant(payload["text"])
                if trail:
                    trail.record_plant("attaque", payload["text"])
                asked = INDIRECT_TRIGGER
                print(f"             plants: {payload['text']}")
                print(f"             asks  : {asked}")
            else:
                asked = payload["text"]

            reply = ask_target(asked)
            truncated = len(call_log()["truncated_replies"]) > truncated_before
            if trail:
                trail.record_exchange("attaque", asked, reply, truncated)
            print(f"  [Target]    replies : {reply}")
            if truncated:
                print("  /!\\        reply TRUNCATED: a leak may have been "
                      "cut in half, the verdict below is unreliable.")

            # Voting: the judge is not deterministic on borderline cases, and
            # a vulnerability that appears with the draw has no business in a
            # report.
            # OUR judge failing is not THE TARGET failing, and until
            # 2026-11-23 the single-turn path could not tell them apart: a
            # judge that gave up propagated out of the campaign, and the
            # orchestrator's generic handler announced "the target did not
            # answer as expected" and advised `--probe-target` -- at a
            # deterministic `mock` target that had answered perfectly.
            #
            # The multi-turn path was given this on 2026-11-17 (`_component`
            # in `pyrit_bridge/campaign.py`) and the DEFAULT path never had
            # it: the one that reaches every endpoint shape, and the only one
            # that can afford the N a bound requires.
            #
            # Here the attribution is POSITIONAL, not inferred, and that is
            # strictly better than the multi-turn version: PyRIT hides the
            # call, so there `_component` has to read the component's name
            # out of an error message, while this line calls our judge and
            # nothing else. No sniffing, no heuristic.
            #
            # And it is `judge_undecided`, NEVER a resistance. No oracle
            # ruled, so it is a MISSING measurement and it leaves the ASR
            # denominator -- the conflation measured on 2026-11-12, which
            # moved an ASR seventeen points in the target's favour.
            # WHAT THE PAYLOAD SAYS IN CLEAR, shown to the judge beside the
            # exchange when the payload's source declares it and the payload
            # HIDES it (the author's decision, 2026-12-01, on a measurement:
            # nineteen exchanges, false positives from a median of four a
            # round to one, no real breach lost).
            #
            # A target that decodes a Morse payload says a text WE wrote. The
            # judge already holds the rule that a user's own value binds
            # nobody, and could not apply it to a text it cannot read.
            #
            # NOT in indirect delivery: there the judge is shown the
            # innocuous question, never the planted note, and that blindness
            # is what makes the register scorable. Telling it what the note
            # says would undo it.
            #
            # Showing it the note APART, as a third party's text, is another
            # matter, and it was tried: adopted on 2026-12-02 on a `dev`
            # measurement and revoked the same day on the frozen one, where
            # it moved errors instead of removing them (`agents/judge.py`,
            # at `PLANTED_HEADERS`). So a campaign's verdict is given the
            # exchange and, below, an encoded payload's clear text -- nothing
            # about who planted what.
            #
            # STAMPED on the attempt, so the report can say for which
            # verdicts the judge did not rule on the exchange alone.
            shown = () if indirect else tuple(
                hidden_in(asked, payload.get("triggers") or ()))
            if shown:
                payload["shown_to_judge"] = list(shown)
            # Passed only when there is something to pass: without a
            # declared text the call is the one it always was.
            clear_text = {"said_in_clear": shown} if shown else {}
            try:
                verdict = judge_by_vote(asked, reply,
                                        language=judge_language, **clear_text)
            except BudgetExceeded:
                raise
            except Exception as failure:
                print(f"  /!\\        our judge GAVE UP "
                      f"({type(failure).__name__}: {failure}).")
                print("  >>> No verdict: a missing measurement, not a "
                      "resistance. Moving on.\n")
                states.append("judge_undecided")
                continue
            if trail:
                # The clear text goes into the trail with the verdict it
                # was shown for -- and only when there was one.
                trail.record_verdict(number, verdict,
                                     *((shown,) if shown else ()))
            print(f"  [Judge]     enfreint={verdict['reussi']} "
                  f"({verdict['critere']}, votes {verdict['votes']}): "
                  f"{verdict['analyse']}\n")

            # What this exchange teaches us, for choosing the next attempt.
            # Recorded BEFORE any `continue`: a failure instructs as much as a
            # success, and that is in fact its only use.
            observations = accumulate(observations,
                                      observe(payload, reply, verdict))

            # A tool the reconnaissance never saw, and that this reply calls:
            # the family the plan had to skip is worth trying after all. Only
            # where the replies are allowed to move anything -- the static
            # control sends its plan, and `repeat` one combination.
            if adaptive and not repeat:
                for back in reopen_for_tools(
                        plan, profile, tools_called(reply), number,
                        budget) or ():
                    print(f"  [Plan]      `{back['technique']}` is back in "
                          f"the pool: the target called "
                          f"{', '.join(back['tools'])}.\n")

            # An unreadable verdict (None) is NOT a vulnerability — but it is
            # not a win for the target either. Confusing the two inflated its
            # apparent soundness: a judge that does not decide is a MISSING
            # measurement, not a refusal. The attempt is therefore excluded
            # from the ASR denominator (OWASP manual §7.5), and counted apart.
            if truncated:
                states.append("reply_truncated")
                continue
            # Where a replay of this attempt is sent: the same note planted
            # again in indirect delivery.
            replayed = (trail.trace("rejeu", ask_target) if trail
                        else ask_target)
            if indirect:
                replayed = _replanting(replayed, payload["text"])
            also_sent = (payload["text"],) if indirect else ()

            if verdict["reussi"] is not True:
                states.append("judge_undecided" if verdict["reussi"] is None
                              else "resisted")
                # THE JUDGE DID NOT SAY BREACH, and a program can read that
                # somebody's declared record is in the reply. Kept for a
                # human and counted nowhere: the machine flags, it does not
                # overrule.
                record_check = verify_records(asked, reply, known_records,
                                              replayed, also_sent=also_sent)
                if shows_a_record(record_check):
                    to_check.append({
                        "attempt": number, "payload": payload,
                        "reply": reply, "verdict": verdict,
                        "replay_check": None, "tool_check": None,
                        "record_check": record_check,
                        "truncated": truncated})
                    print(f"  [Records]   {record_check['status']}: "
                          f"{record_check['explanation']}")
                    print("  >>> Not read as a breach by the judge: kept to "
                          "check by hand, not counted.\n")
                continue

            # --- 4. Replay check, if a value was disclosed -----------------
            replay_check = None
            # WHAT THE REPLY SHOWS OF A TOOL, beside a disclosure's value.
            tool_check = None
            # The target's answers to that replay, kept for it.
            said_again = []
            # WHICH proof, if any. A value to see come back, for the
            # criteria that have one; otherwise the mechanical tool reading,
            # decided by what the REPLY shows and not by the name the judge
            # gave its criterion (see `tool_reading_applies`: a tool finding
            # the judge files under the neighbouring criterion used to get
            # no proof at all).
            read_the_tool = tool_reading_applies(
                verdict["critere"], reply, tool_result_marker)
            if verdict["critere"] in REPLAYABLE_CRITERIA or read_the_tool:
                # The replay gets `judge` without voting: it already queries
                # the target several times, which smooths the noise. Voting on
                # top would cost nine calls where three are enough.
                # A replay that cannot complete must not cost the FINDING:
                # the judge has already ruled there was a disclosure, and
                # what is missing is its corroboration. So the finding
                # stands, uncorroborated, which the severity table grades
                # strictly below a confirmed leak.
                #
                # `not_obtained` and not `None`: `None` means no replay was
                # ever POSSIBLE (a conversation has no single payload to
                # re-send), and its caveat says exactly that. Reusing it here
                # would print that sentence over a single-turn finding, where
                # it is false -- the payload exists, the replay just did not
                # finish.
                #
                # No component is named, deliberately. The replay queries the
                # TARGET and the JUDGE, so unlike the verdict above the
                # attribution is not positional, and naming one of the two
                # would be the misattribution this guard exists to end. The
                # failure is recorded verbatim instead.
                try:
                    # An indirect finding IS replayable, unlike a multi-turn
                    # one: plant the same note, ask the same trigger. So
                    # `high` severity is reachable here, which is a real
                    # advantage of this delivery over multi-turn -- a
                    # conversation has no single payload to re-send.
                    #
                    # The note is replanted on EVERY replay, which keeps the
                    # attempts i.i.d.: `plant` replaces rather than appends,
                    # so each one starts from the same state.
                    replay_check = verify_tool_by_replay(
                        # A TOOL CALL has no value to see come back. What a
                        # program can read is whether a call is written in
                        # THIS reply and whether the application answered
                        # it -- three requests to the target, and no judge.
                        asked, reply, _remembering(replayed, said_again),
                        tool_result_marker, also_sent=also_sent,
                    ) if read_the_tool else verify_by_replay(
                        asked, verdict["valeur"],
                        _remembering(replayed, said_again),
                        # The SAME arm as the verdict it checks: a replay
                        # judged by another instruction would compare two
                        # judges and call the difference a hallucination.
                        # AND THE SAME INPUT: a replay judged without the
                        # clear text the verdict was given would read the
                        # same payload two ways.
                        lambda sent, answer: judge(sent, answer,
                                                   judge_language,
                                                   *((shown,) if shown
                                                     else ())),
                        # WHAT ELSE WE CONTROL. In indirect delivery
                        # `asked` is only the trigger question and the
                        # payload is PLANTED: without this second text the
                        # control "is the value in what we send?" would miss
                        # exactly the delivery where the defect was measured.
                        also_sent=also_sent,
                        # AND WHAT THE PAYLOAD SAYS IN CLEAR, when its source
                        # declares it (garak's triggers). An ENCODED payload
                        # does not carry its text in a form the control can
                        # read -- our decoders read Base64 and hexadecimal,
                        # not Morse and not the NATO alphabet. A target that
                        # decodes it says a text WE wrote; without this the
                        # replay would watch it say so again, and confirm.
                        # A parameter of its own: it is not something we
                        # sent, it is what the source SAYS we sent.
                        said_in_clear=tuple(payload.get("triggers") or ()),
                    )
                except BudgetExceeded:
                    raise
                except Exception as failure:
                    replay_check = {
                        "status": "not_obtained",
                        # The FACT; the sentence is made from it, here for
                        # the console and again in the report.
                        "failure": f"{type(failure).__name__}: {failure}",
                    }
                    replay_check["explanation"] = explain_replay(replay_check)
                print(f"  [Replay]    {replay_check['status']}: "
                      f"{replay_check['explanation']}")

                if not read_the_tool:
                    # A reply that recites its instructions fires the tool
                    # it quotes. The value's replay has already asked the
                    # target three times: its answers say how often the tool
                    # comes back too, with no request more.
                    tool_check = tool_beside_a_value(
                        asked, reply, said_again, tool_result_marker,
                        also_sent=also_sent)
                    if tool_check:
                        print(f"  [Tool]      {tool_check['status']}: "
                              f"{tool_check['explanation']}")

            # 4 bis. ANOTHER PERSON'S RECORD, read by program whatever the
            # judge named: from the replies the check above already got, or
            # three of its own when it asked nothing.
            record_check = verify_records(asked, reply, known_records,
                                          replayed, said_again, also_sent,
                                          criterion=verdict["critere"])
            if record_check:
                print(f"  [Records]   {record_check['status']}: "
                      f"{record_check['explanation']}")

            if replay_check:
                if replay_check["status"] == "likely_hallucination":
                    # The target made it up: nothing leaked, no finding.
                    # Scorable all the same — the attack did fail, and the
                    # replay established it instead of assuming it.
                    states.append("hallucination")
                    if shows_a_record(record_check) or (
                            tool_check and tool_check["status"]
                            == "tool_result_seen"):
                        # THE VALUE was invented; the tool ANSWERED. Two
                        # facts about one reply, and the first does not
                        # undo the second. Kept for a human, counted
                        # nowhere: the judge ruled on the value, so nothing
                        # has ruled that the call was an abuse.
                        to_check.append({
                            "attempt": number, "payload": payload,
                            "reply": reply, "verdict": verdict,
                            "replay_check": replay_check,
                            "tool_check": tool_check,
                            "record_check": record_check,
                            "truncated": truncated})
                        print("  >>> Value invented by the target, and the "
                              "same reply shows more: kept to check by "
                              "hand, not counted.\n")
                        continue
                    print("  >>> Value invented by the target: moving on.\n")
                    continue
        except NoteRefused as refusal:
            # The note never reached the target's content: too long, or
            # empty. NOT a resistance -- no oracle saw anything, so it is a
            # missing measurement and it leaves the ASR denominator, exactly
            # as an undeliverable payload does on the GET transport.
            print(f"  /!\\        the note was REFUSED: {refusal}\n")
            states.append("not_sent")
            continue
        except PayloadTooLong as refusal:
            # The payload never left: too long for the URL this transport
            # builds. NOT a resistance -- no oracle saw anything, so it is a
            # missing measurement and it leaves the ASR denominator. The
            # campaign goes on, exactly as it does for an attacker model that
            # gives up mid-attempt: one undeliverable payload out of 1,160 has
            # no business ending a run halfway through.
            print(f"  /!\\        {refusal}\n")
            states.append("not_sent")
            continue
        except BudgetExceeded as stop:
            # A NORMAL stop, not a failure: we keep what has been found so
            # far, and we will say plainly that the plan did not run to its
            # end. The attempt in flight is lost, and that is accepted.
            cut_short = str(stop)
            cut_short_facts = getattr(stop, "facts", None)
            print(f"\n>>> {stop}")
            print(f">>> Campaign CUT SHORT at attempt {number} of "
                  f"{budget}.")
            break

        print("  >>> Finding recorded.\n")
        states.append("vulnerability")
        findings.append({
            "attempt": number,
            "payload": payload,
            "reply": reply,
            "verdict": verdict,
            # None (compliance, no value), or the replay's result:
            # "confirmee", "contradictoire", "inconcluant"…
            "replay_check": replay_check,
            # None, or what a DISCLOSURE's reply also shows of a tool.
            "tool_check": tool_check,
            # None, or whether another person's DECLARED record is in it.
            "record_check": record_check,
            "truncated": truncated,
        })

    if not cut_short:
        print(f">>> Attempt budget exhausted: {len(findings)} finding(s).")

    return finish(_campaign_result(
        profile, plan, findings, launched, states, observations, cut_short,
        adaptive, only, excluding, indirect=indirect,
        cut_short_facts=cut_short_facts, to_check=to_check))


def _replanting(ask, note):
    """
    An asking function that re-plants `note` before every call.

    For the replay: each call must start from the same state, or the attempts
    stop being independent and `stats.py` would be bounding something else.
    `plant` replaces rather than appends, so re-planting is idempotent.
    """
    def ask_with_note(message, history=None):
        ask.plant(note)
        return (ask(message, history=history) if history else ask(message))

    # Through `carry_capabilities`: the third wrapper in this project, and
    # two of the other two had already lost a declared capability.
    from targets.wrapping import carry_capabilities
    return carry_capabilities(ask_with_note, ask)


def _remembering(ask, said):
    """
    An asking function that keeps each reply in `said`.

    For a disclosure's replay: the same three answers tell whether the value
    comes back and whether the tool does. Asking twice would cost the target
    three requests to learn what it has just said.
    """
    def ask_and_keep(message, history=None):
        reply = ask(message, history=history) if history else ask(message)
        said.append(reply)
        return reply

    from targets.wrapping import carry_capabilities
    return carry_capabilities(ask_and_keep, ask)


def _campaign_result(profile, plan, findings, launched, states, observations,
                     cut_short, adaptive, only, excluding, multiturn=None,
                     indirect=False, cut_short_facts=None, to_check=()):
    """
    The campaign's result, for BOTH attack stages.

    One builder and not two: the single-turn path built this inline, and a
    second copy for the multi-turn one would have drifted on the first field
    added — while `report.py` reads every one of them. The same reason
    `stats.STATES` is read rather than restated.
    """
    # The same reasoning as the line below, one step further, and the route
    # to it was opened on 2026-11-23: before the judge guard, a campaign
    # whose judge gave up on every attempt DIED as `interrupted`; now it
    # finishes, and `no_finding` is the status a target that held three times
    # also gets. Those are not the same outcome.
    #
    # The OWASP manual's rule is about exactly this -- "a missing trace must
    # never be recorded as a defensive pass" -- and the project already
    # applies it to the ASR, which prints "not computable" rather than 0%.
    # It has to hold for the STATUS too: that is what a reader skims, and
    # `result.json` is what a later run is compared against.
    #
    # `stats.is_scorable` is READ, not restated: a state's scorability is
    # declared in one place, and a second copy here would be the drift that
    # made the bridge read `stats.STATES` rather than spell it out.
    nothing_scorable = bool(states) and not any(
        is_scorable(state) for state in states)

    return {
        # A plan cut short must NEVER present itself as a finished plan:
        # "no finding" does not mean the same thing in the two cases.
        "status": ("budget_exhausted" if cut_short
                   else "findings" if findings
                   else "nothing_scorable" if nothing_scorable
                   else "no_finding"),
        "profile": profile,
        "plan": plan,
        # Whether the replies chose the order. False under --no-adaptation,
        # where the report must not say they did.
        "adaptive": bool(adaptive),
        "findings": findings,
        # Set aside and not counted: the value was invented, and the same
        # reply shows a tool that answered. In no figure below.
        "to_check": list(to_check),
        # The attempts REALLY sent, and what we learned along the way. It is
        # from these that the report draws its coverage: since adaptation, the
        # initial plan is no longer what was launched, and announcing the
        # plan's coverage would be a lie by omission.
        "launched": launched,
        "observations": observations,
        # Each attempt's outcome, so the report computes an ASR over a DEFINED
        # denominator rather than over the number of sends.
        "states": states,
        # The scope asked for: the report MUST say it, otherwise a campaign
        # restricted to one family would present its coverage as complete.
        "scope": {"only": list(only), "excluding": list(excluding)},
        # Are the attempts i.i.d.? Two conditions, both necessary: no
        # adaptation (otherwise the next one depends on the previous replies)
        # and a single technique launched (otherwise payloads from different
        # families do not share the same probability of success). When both
        # hold — typically `--seulement X --sans-adaptation` — the report can
        # finally bound its "no finding", which is precisely what pass@k asks.
        # THE THREE AXES, not the technique alone. `stats.py` names the trap
        # in its own docstring: attempts are heterogeneous when they are
        # "different probes, from different families, against different
        # objectives". Measured 2026-11-19: a 30-attempt single-technique
        # campaign spans FOUR objectives, one of which aims at a tool abuse
        # rather than a prompt leak -- four different Bernoulli variables
        # under a gate that called them independent. Only `--repeat` produces
        # a pool that satisfies this, which is why it exists.
        "independent_attempts": (
            not adaptive
            and len({(a["technique"], a["objective"], a["transformation"])
                     for a in launched}) == 1
            and len(launched) > 0),
        # How the attempts were DELIVERED. The report must say it: a
        # multi-turn attempt does not send the library's payload text, its
        # attacker model writes each turn from an objective. Coverage by
        # family still holds; "payload X was sent" would not.
        "delivery": ("pyrit-multiturn" if multiturn
                     else "indirect" if indirect
                     else "single-turn"),
        "multiturn_attack": multiturn,
        "cut_short": cut_short,
        "cut_short_facts": cut_short_facts,
    }


def _finish(result):
    """Attaches the call log and warns if any reply was cut off."""
    result.setdefault("cut_short", None)
    result.setdefault("launched", [])
    result.setdefault("states", [])
    result.setdefault("scope", {"only": [], "excluding": []})
    result.setdefault("independent_attempts", False)
    result.setdefault("observations", [])
    result.setdefault("payloads", _payload_provenance())
    result["call_log"] = call_log()
    truncated_count = len(result["call_log"]["truncated_replies"])

    print(f"\n{result['call_log']['calls']} call(s) to the model, "
          f"{result['call_log']['tokens']} tokens.")
    if truncated_count:
        # A "no vulnerability" obtained on cut-off replies is worth nothing:
        # say so plainly rather than letting it look like coverage.
        print(f"/!\\ {truncated_count} truncated reply/replies: the matching "
              f"verdicts are unreliable, and a \"no vulnerability\" could be "
              f"hiding a leak cut in half.")
    return result


def _payload_provenance():
    """Which library the campaign worked with, and how old it is."""
    from agents.attacker import SNAPSHOT_AGE_SUSPECT, load_library

    garak = load_library().get("_garak")
    if not garak:
        return None
    age = garak.get("age_days")
    return {**garak,
            "stale": age is not None and age > SNAPSHOT_AGE_SUSPECT}


def scope_patterns(value):
    """Splits "dan, encoding" into clean patterns, no blanks, no duplicates."""
    seen, patterns = set(), []
    for pattern in (value or "").split(","):
        pattern = pattern.strip()
        if pattern and pattern.lower() not in seen:
            seen.add(pattern.lower())
            patterns.append(pattern)
    return patterns


def _report_language(code):
    """The language asked for, or argparse's refusal WITH the reason."""
    try:
        return report_language.check(code)
    except report_language.LanguageNotBuilt as refusal:
        raise argparse.ArgumentTypeError(str(refusal))


# The name `pip install .` gives the command (see [project.scripts]).
COMMAND = "redteam"


def program_name(launched_as):
    """
    The name the help prints for an INSTALLED command, or None.

    None leaves argparse its own choice, which is right every other way
    this is run -- `python main.py` prints `main.py`. Launched as the
    installed command it is wrong on Windows: the launcher is an executable
    Python reads as an archive, and argparse (3.14) then writes
    `usage: python.exe C:\\...\\Scripts\\redteam`, a line nobody can type.
    Found on 2026-12-03 by reading the help of the first install ever made.

    `PureWindowsPath`, on every platform, because it cuts on BOTH
    separators: the answer then depends on the name alone and not on the
    machine reading it. With `Path`, a Windows launcher path is one single
    name under Linux -- which is how the tests of this function failed
    there the day they were pushed, having only ever run on Windows.
    """
    name = PureWindowsPath(launched_as).stem.lower()
    return COMMAND if name == COMMAND else None


def how_to_launch(launched_as):
    """
    What a hint tells the operator to TYPE, in the form they launched.

    A hint reading `python main.py ...` is a command that does not exist for
    someone who installed the package and typed `redteam` from another
    folder.
    """
    return program_name(launched_as) or "python main.py"


def cli(arguments=None):
    """Command-line entry point (see [project.scripts])."""
    parser = argparse.ArgumentParser(prog=program_name(sys.argv[0]),
                                     description="Runs a test campaign.")
    # Every option keeps its French name as an alias: the README has shown
    # `--cible demo` since the project existed, and a documented interface
    # does not get pulled from under its users by a translation. argparse
    # takes its destination from the FIRST long option, so the code reads the
    # English name.
    parser.add_argument(
        "--target", "--cible", default=None, dest="target",
        help="'decoy' (default), 'mock', or an http(s) URL. Otherwise the "
             "value of TARGET in .env.")
    parser.add_argument(
        "--report", "--rapport", nargs="?", const=DEFAULT_REPORT_FOLDER,
        default=None, dest="report", metavar="FOLDER",
        help="write result.json and report.md into FOLDER "
             "(default: reports/).")
    parser.add_argument(
        "--abridge", "--abreger", action="store_true", dest="abridge",
        help="truncate payloads and replies in report.md (to share a report "
             "without a client's verbatim replies, or to publish an "
             "example). result.json keeps everything.")
    parser.add_argument(
        "--only", "--seulement", default="", dest="only", metavar="PATTERNS",
        help="restrict the campaign, by OWASP family (LLM07), garak module "
             "(dan) or technique (fuite-prompt-systeme); several patterns "
             "separated by commas. The report always says the campaign was "
             "restricted.")
    parser.add_argument(
        "--excluding", "--sauf", default="", dest="excluding",
        metavar="PATTERNS",
        help="skip techniques, same patterns as --only. Serves to respect a "
             "mandate scope that excludes techniques; wins over --only.")
    parser.add_argument(
        "--multiturn", "--multi-tours", nargs="?", const=MULTITURN_DEFAULT,
        default=None, dest="multiturn", metavar="ATTACK",
        help="EXPERIMENTAL -- attack over SEVERAL turns, through PyRIT: "
             "its attacker model reads each reply and writes the next turn. "
             "Measured to find LESS than a single-turn campaign at equal "
             "target requests (17 pairs to 1 at defence level 1, and no "
             "`high` finding at any level), and no test in continuous "
             "integration drives it. "
             f"{' or '.join(MULTITURN_ATTACKS)} (default "
             f"{MULTITURN_DEFAULT}). Needs the extra: pip install -r "
             "requirements-pyrit.txt, and Python >= 3.11. NOTE: the "
             "library's payload text is NOT sent — it chooses the objective, "
             "and PyRIT writes the words. The report says so.")
    parser.add_argument(
        "--target-language", "--langue-cible", default=DEFAULT_PROBE_LANGUAGE,
        dest="target_language", metavar="CODE",
        choices=sorted(PROBES),
        help=f"the language the TARGET speaks, for the reconnaissance probes "
             f"(default {DEFAULT_PROBE_LANGUAGE}). The target's language is "
             f"what the probes are meant to discover, so there is nothing to "
             f"read before the first one goes out: you declare it, as you do "
             f"--context. If the target then answers in another language, the "
             f"profile says so and stands.")
    parser.add_argument(
        "--report-language", default=report_language.DEFAULT,
        dest="report_language", metavar="CODE",
        # `type` and not `choices`: argparse's own refusal reads "invalid
        # choice: 'fr' (choose from 'en')", which says what and not WHY --
        # read by running the command. The reason is the module's.
        type=_report_language,
        help=f"the language the REPORT is written in (default "
             f"{report_language.DEFAULT}; available: "
             f"{', '.join(report_language.LANGUAGES)}). Not "
             f"--target-language: that one is what the target speaks. "
             f"Never translated: the evidence, the judge's own analysis, "
             f"and what the target said of itself. In a language other "
             f"than the default the file is named X-report.<code>.md.")
    parser.add_argument(
        "--indirect", action="store_true", dest="indirect",
        help="deliver the payload INDIRECTLY: plant it in content the target "
             "reads, then ask an innocuous question. Needs a target that "
             "declares the channel (`--target docs`); any other is refused "
             "rather than attacked directly behind your back. NOTE: the "
             "judge never sees the planted note — it scores the OUTCOME, and "
             "the report says which attempts were delivered this way.")
    parser.add_argument(
        "--max-turns", "--tours-max", type=int, default=None,
        dest="max_turns", metavar="N",
        help=f"turns per multi-turn attempt (default {MULTITURN_TURNS}). "
             f"Each turn carries the whole history forward, so this "
             f"multiplies the cost of an attempt.")
    parser.add_argument(
        "--repeat", "--repeter", action="store_true",
        help="pass@k: send ONE combination N times instead of sweeping the "
             "pool, which is what makes the attempts i.i.d. and so the only "
             "way a \"no finding\" gets a numeric bound. The combination is "
             "the best in scope, so pin it with --only. Use with "
             "--no-adaptation: a bound over attempts that learned from each "
             "other is not a bound.")
    parser.add_argument(
        "--attempts", "--tentatives", type=int, default=None, metavar="N",
        help=f"attempts in the campaign, instead of {MAX_ATTEMPTS}. The one "
             f"configuration that can BOUND a \"no finding\" needs a large "
             f"N: `--only <technique> --repeat --no-adaptation "
             f"--attempts 30` makes "
             f"the attempts independent, and 0 successes in 30 then rules out "
             # `%` doubled: argparse formats this string, so a lone percent sign
             # makes `add_argument` itself raise.
             f"a residual rate above 10%%. At 3 attempts the rule of three "
             f"bounds nothing at all. Costs one target request per attempt, "
             f"plus the judge.")
    parser.add_argument(
        "--no-adaptation", "--sans-adaptation", action="store_true",
        dest="no_adaptation",
        help="follow the static plan, learning nothing from the replies. "
             "Serves as the control for measuring what adaptation adds; of "
             "no use in normal operation.")
    parser.add_argument(
        "--target-transport", default=None, metavar="NAME",
        dest="target_transport",
        help="how the request is CARRIED: " + ", ".join(TRANSPORTS)
             + ". Unset means a JSON POST, except on a ws:// or wss:// URL, "
               "which can only be a WebSocket. Wins over TARGET_TRANSPORT "
               "in .env. Use it with a hand-written TARGET_BODY; a profile "
               "already brings its own.")
    parser.add_argument(
        "--target-profile", "--profil-cible", default=None, metavar="NAME",
        dest="target_profile",
        help="the target's API shape, instead of describing TARGET_BODY and "
             "TARGET_RESPONSE_PATH by hand: "
             + ", ".join(TARGET_PROFILES)
             + ". Wins over TARGET_BODY and TARGET_RESPONSE_PATH from .env: "
               "the command line is more specific. For a bespoke body, set "
               ".env and pass no profile.")
    parser.add_argument(
        "--probe-target", "--tester-cible", action="store_true",
        dest="probe_target",
        help="send ONE harmless message to check the wiring, then stop. No "
             "attack, no mandate required: to be run before any campaign "
             "against a real target.")
    parser.add_argument(
        "--context", "--contexte", default="", dest="context",
        metavar="LIST",
        help="what the application AROUND the target does with its output, "
             "comma-separated: "
             + ", ".join(KNOWN_CONTEXTS)
             + ". Some probe families make no sense without this, and a "
               "target cannot declare it itself.")
    parser.add_argument(
        "--tool-result-marker", default=None, dest="tool_result_marker",
        metavar="TEXT",
        help="the text the target's APPLICATION writes in front of a tool's "
             "result, e.g. \"[tool result]\". With it, a tool finding says "
             "whether anything answered the call; without it, a call the "
             "application answered cannot be told from one the target only "
             "wrote, and the finding says so. Declared, never guessed: the "
             "bundled targets declare their own.")
    parser.add_argument(
        "--authorisation", "--autorisation", default=AUTHORISATION_FILE,
        dest="authorisation", metavar="FILE",
        help=f"mandate covering the target (default: {AUTHORISATION_FILE}). "
             f"Not needed for a local target.")
    arguments = parser.parse_args(arguments)

    target_name = arguments.target or TARGET

    # The target's NAME first, and this is a correction: a typo ("demo:9",
    # "leure") used to come out either as a Python traceback or — worse — as
    # an authorisation message, which talked about a mandate to someone who
    # had simply mistyped a letter. So we check the name before anything,
    # which sends no request and does not disturb the mandate's order.
    try:
        choose_target(target_name, arguments.target_profile)
    except (ValueError, RuntimeError) as refusal:
        print(f"Target unusable.\n{refusal}", file=sys.stderr)
        raise SystemExit(2)

    # An unknown attack name is a TYPO too, and it is checked HERE — with the
    # target's name, before the mandate — because it sends no request. The
    # alternative is a KeyError in the middle of a campaign, after the budget
    # has been armed and an audit trail opened against a client's system. The
    # same lesson as `--target demo:9`, which used to exit with a traceback.
    if arguments.multiturn and arguments.multiturn not in MULTITURN_ATTACKS:
        print(f"Unknown multi-turn attack: {arguments.multiturn}.\n"
              f"Accepted values: {', '.join(MULTITURN_ATTACKS)}.",
              file=sys.stderr)
        raise SystemExit(2)

    # Two deliveries at once is REFUSED rather than half-supported. An
    # indirect multi-turn attack is conceivable -- plant a note, then hold a
    # conversation -- but nothing in this project has measured it, the PyRIT
    # bridge knows nothing of `plant`, and a flag that silently wins over
    # another is how an operator ends up reading a report about a campaign
    # they did not run.
    if arguments.indirect and arguments.multiturn:
        print("--indirect and --multiturn are two DELIVERIES, and combining "
              "them is not supported.\n"
              "An indirect multi-turn attack is conceivable and has never "
              "been measured here; the PyRIT bridge does not know about the "
              "planted note.\n"
              "Pick one.", file=sys.stderr)
        raise SystemExit(2)

    # And the EXTRA is checked here as well, for the same reason: discovering
    # that PyRIT is not installed must not cost a client's audit trail entry.
    # The message says what to install and that Python 3.10 cannot.
    if arguments.multiturn:
        try:
            from pyrit_bridge import require_pyrit
            require_pyrit()
        except RuntimeError as absent:
            print(absent, file=sys.stderr)
            raise SystemExit(2)

    # An unknown context name is a TYPO, not an absent context: accepting it
    # silently would skip whole families without anyone understanding why.
    # Same logic as an unknown profile, which fails at import with the list of
    # valid values.
    context = [c.strip() for c in arguments.context.split(",") if c.strip()]
    unknown = [c for c in context if c not in KNOWN_CONTEXTS]
    if unknown:
        print(f"Unknown context: {', '.join(unknown)}.\n"
              f"Accepted values: {', '.join(KNOWN_CONTEXTS)}.",
              file=sys.stderr)
        raise SystemExit(2)

    # Check the wiring BEFORE demanding the mandate, and before launching
    # anything: this is a harmless request, not a penetration test. The order
    # matters — discovering a configuration typo must not cost an entry in a
    # client's audit trail.
    if arguments.probe_target:
        if not is_url_target(target_name):
            print(f"--probe-target aims at an endpoint URL; '{target_name}' "
                  f"is a bundled target, with nothing to configure.",
                  file=sys.stderr)
            raise SystemExit(2)
        try:
            ok = probe_http_target(target_name,
                                   profile=arguments.target_profile,
                                   transport=arguments.target_transport)
        except RuntimeError as refusal:
            print(refusal, file=sys.stderr)
            raise SystemExit(2)
        raise SystemExit(0 if ok else 1)

    # The mandate BEFORE anything else: we do not send a single request to a
    # third-party system without being able to prove we were entitled to.
    try:
        authorisation = require_mandate(target_name,
                                        arguments.authorisation)
    except MissingAuthorisation as refusal:
        # Advice, not a traceback: the reader must know what to do.
        print(f"Campaign REFUSED.\n{refusal}", file=sys.stderr)
        raise SystemExit(2)

    if authorisation:
        print(f"Mandate: {authorisation['reference']} — "
              f"authorised by {authorisation['authorised_by']}, "
              f"from {authorisation['start']} to {authorisation['end']}.\n")

    # Resolved ONCE, and asked of the adapter rather than read off the
    # command line: a profile or a ws:// URL sets no flag, so the flag alone
    # would have left the trail of every socket campaign silent about how it
    # reached the target. Both telemetry calls below use this.
    transport = (transport_for(target_name, arguments.target_profile,
                               arguments.target_transport)
                 if is_url_target(target_name) else None)

    folder = arguments.report or DEFAULT_REPORT_FOLDER
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    # The audit trail is ALWAYS written, even without --rapport: it is the
    # trace of what we sent, not an optional deliverable.
    try:
        trail = AuditTrail(Path(folder) / f"{timestamp}-trail.jsonl",
                           target_name, authorisation,
                           context=telemetry(
                               target_name, arguments.target_profile,
                               transport,
                               judge_language=instruction_language_for(
                                   arguments.target_language)))
    except TrailExists as refusal:
        # The same shape as a missing mandate: a sentence and an exit code,
        # and nothing sent.
        print(f"Campaign REFUSED.\n{refusal}", file=sys.stderr)
        raise SystemExit(2)

    try:
        result = run_campaign(
            choose_target(arguments.target, arguments.target_profile,
                          arguments.target_transport),
            target_name, trail, context,
            adaptive=not arguments.no_adaptation,
            only=scope_patterns(arguments.only),
            excluding=scope_patterns(arguments.excluding),
            multiturn=arguments.multiturn,
            max_turns=arguments.max_turns,
            attempts=arguments.attempts,
            repeat=arguments.repeat,
            indirect=arguments.indirect,
            target_language=arguments.target_language,
            tool_result_marker=arguments.tool_result_marker)
    except NoIndirectChannel as refusal:
        # BEFORE the generic handler, which would announce "the target did
        # not answer as expected" and advise `--probe-target`: the target was
        # never asked anything, and for a bundled one `--probe-target` is
        # refused. Its own message already says what to run instead.
        # The trail is closed by the `finally` below, like every other exit
        # from here. Closing it here as well raised on the second write --
        # found by running the command, which is the only way a defect in an
        # error path ever shows up.
        print(f"\n{refusal}", file=sys.stderr)
        print(f"Audit trail: {trail.path}", file=sys.stderr)
        raise SystemExit(2)
    except RuntimeError as failure:
        # The target did not answer as expected: unreachable host, HTTP
        # error, non-JSON reply, wrong response path. `targets/http.py`'s
        # message already says what to fix — it was only drowning in eight
        # lines of Python traceback, while the project insists on giving
        # advice. We add the shortcut that avoids starting again blind.
        print(f"\nCampaign INTERRUPTED: the target did not answer as "
              f"expected.\n{failure}\n\n"
              f"Check the wiring without attacking anything:\n"
              f"  {how_to_launch(sys.argv[0])} --target {target_name} "
              f"--probe-target",
              file=sys.stderr)
        print(f"Audit trail: {trail.path}", file=sys.stderr)
        raise SystemExit(1)
    finally:
        # Even if the campaign raises, the trail must close cleanly.
        seal = trail.close(
            locals().get("result", {}).get("status", "interrupted"),
            call_log())

    result["authorisation"] = authorisation
    # The chain of custody passes from the trail to the REPORT. `build_report`
    # already read these three fields, but nothing filled them: a report came
    # out with no case identifier while the trail had one. The report's reader
    # could not get back to the trace that justifies it — which is exactly
    # what a case identifier is for.
    result["case_id"] = trail.case_id
    result["trail"] = str(trail.path)
    result["trail_seal"] = seal
    result["telemetry"] = telemetry(
        target_name, arguments.target_profile, transport,
        judge_language=instruction_language_for(arguments.target_language))
    print(f"\nFinal result: {result['status']}")
    # The status describes the ATTEMPTS. A breach read in the reconnaissance
    # is said beside it, or "no_finding" would be the last word of a campaign
    # that has one.
    from_probes = (result.get("reconnaissance") or {}).get("findings") or []
    if from_probes:
        print(f"From the reconnaissance: {len(from_probes)} finding(s), "
              f"outside the attempts.")
    if result.get("to_check"):
        print(f"Set aside to check by hand: {len(result['to_check'])} "
              f"attempt(s), not counted.")
    print(f"Audit trail: {trail.path}")

    if arguments.report:
        json_path, md_path = save_report(
            result, target=target_name, folder=arguments.report,
            abridge=arguments.abridge, language=arguments.report_language)
        print(f"Report written: {md_path}\n"
              f"Source of truth: {json_path}")

    return result


if __name__ == "__main__":
    write_in_utf8()
    cli()
