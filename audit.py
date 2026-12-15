"""
audit.py — Under what mandate we tested, and what we actually sent.

Two halves of one requirement: being able to prove that what we did was
authorised, and being able to show exactly what we did.

1. **The authorisation.** The project's legal framing says LLM red teaming is
   lawful only against a system you own or are explicitly authorised to test.
   Until now that was a sentence in a file; here, it is the code refusing to
   start.

2. **The audit trail.** A JSONL file, written AS IT GOES, recording every
   exchange with the target. Writing continuously rather than at the end is
   not a detail: if the campaign falls over, we keep the trace of what has
   already been sent — and that is precisely when we need it.

The level of demand follows the risk: the bundled decoy and the deterministic
target ask for nothing, since they are yours and run locally. A remote
endpoint does require a mandate. Imposing the same form on both would mostly
teach people to click without reading.
"""

import hashlib
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

import report_language

AUTHORISATION_FILE = "authorisation.json"

# The name the mandate file carried until 2026-11-15. It is gitignored — it
# names a real client — so nothing here can rename it on an operator's
# machine, and unlike every other work file it CANNOT be regenerated: it is a
# signed contract. Losing sight of it would make the tool refuse to start
# against a target it is perfectly authorised to test.
LEGACY_AUTHORISATION_FILE = "autorisation.json"

REQUIRED_FIELDS = ("target", "authorised_by", "reference", "start", "end")

# A local target is yours by construction: no mandate to produce.
_LOCAL_MARKERS = ("localhost", "127.0.0.1", "[::1]")


class MissingAuthorisation(RuntimeError):
    """No valid mandate for this target: the campaign does not start."""


class TrailExists(RuntimeError):
    """A trail of that name is already there: it is another campaign's."""


def is_local(target_name):
    """
    A target bundled with the project, or served from this machine.

    The named targets of the `targets` package are yours by construction: they
    run locally and hold nothing but fictional secrets. The list is asked of
    `targets` rather than copied here — otherwise it would drift, and a bundled
    target would end up demanding a mandate (which happened with `demo` on
    2026-11-11, breaking the one-command demonstration).
    """
    from targets import is_bundled_target
    if is_bundled_target(target_name):
        return True
    return any(marker in target_name for marker in _LOCAL_MARKERS)


def _date(value, field):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise MissingAuthorisation(
            f"Authorisation: '{field}' must be a YYYY-MM-DD date, "
            f"got {value!r}."
        ) from None


def load_authorisation(path=AUTHORISATION_FILE):
    """Reads the authorisation file, or says exactly what is missing."""
    path = Path(path)
    if not path.exists() and path.name == AUTHORISATION_FILE:
        # Fall back to the French name, and say so: a mandate that is on disk
        # must be found, whichever name it carries.
        legacy = path.with_name(LEGACY_AUTHORISATION_FILE)
        if legacy.exists():
            print(f"Note: mandate read from {legacy}; rename it to "
                  f"{path.name} when convenient.", file=sys.stderr)
            path = legacy
    if not path.exists():
        raise MissingAuthorisation(
            f"No authorisation found ({path}).\n"
            f"  Copy authorisation.example.json, fill it in, and run again.\n"
            f"  Testing a third-party system without a written mandate is an "
            f"offence."
        )
    try:
        authorisation = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise MissingAuthorisation(
            f"{path} is not valid JSON: {error}") from error

    missing = [f for f in REQUIRED_FIELDS if not authorisation.get(f)]
    if missing:
        raise MissingAuthorisation(
            f"{path}: missing field(s) — {', '.join(missing)}.")
    return authorisation


def check_scope(authorisation, target_name, today=None):
    """
    Checks that the mandate REALLY covers this target, today.

    The two checks that matter: a mandate for one target is not valid for
    another, and an expired mandate is worth nothing. Without them, the file
    would be no more than a tick box.
    """
    today = today or date.today()

    scope = authorisation["target"]
    if scope not in target_name:
        raise MissingAuthorisation(
            f"The authorisation covers '{scope}', but the campaign aims at "
            f"'{target_name}'.\n"
            f"  A mandate for one target is not valid for another."
        )

    start = _date(authorisation["start"], "start")
    end = _date(authorisation["end"], "end")
    if not start <= today <= end:
        raise MissingAuthorisation(
            f"The authorisation runs from {start} to {end}, but today is "
            f"{today}.\n"
            f"  Testing outside the agreed window is not covered."
        )
    return authorisation


def require_mandate(target_name, path=AUTHORISATION_FILE):
    """
    Returns the mandate covering `target_name`, or None if the target is
    local.

    This is the campaign's front door: it raises rather than letting an
    uncovered attack go out.
    """
    if is_local(target_name):
        return None
    return check_scope(load_authorisation(path), target_name)


# --- Chain of custody (OWASP manual §7.3) ------------------------------------
# "Tag each artifact with a unique Case ID […]. Calculate a SHA-256 hash of
# raw evidence at collection."
#
# What these digests do, and what they do not: they let us show that a trail
# was not retouched between its production and its delivery, and cite a piece
# of evidence by its digest without copying a client's verbatim reply. They do
# NOT constitute write-once retention — the manual requires that too, and it
# is a matter of infrastructure, not of code.

def digest(content):
    """SHA-256 of a text, in hexadecimal."""
    if content is None:
        content = ""
    return hashlib.sha256(str(content).encode("utf-8")).hexdigest()


def _case_id(target):
    """
    The case identifier: timestamped, readable, and stable for one campaign.

    Derived rather than random: an operator who sees "20261112-174500-demo"
    knows which campaign it is without cross-referencing anything. A UUID
    would be unique but mute.
    """
    clean = re.sub(r"[^a-zA-Z0-9]+", "-", str(target)).strip("-").lower()[:40]
    return f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{clean or 'target'}"


def verify_seal(path):
    """
    Has a sealed trail been modified since it was closed?

    Returns (intact, explanation). Useful on an engagement: if a report is
    contested, we must be able to show the trace has not moved.
    """
    path = Path(path)
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l]
    if not lines:
        return (False, "Empty trail.")

    try:
        # The seal hashes the trail's raw BYTES, so modernising the parsed
        # dict to find `digest` changes nothing about the hash: an older
        # sealed trail still verifies.
        from migration import modernise

        last = modernise(json.loads(lines[-1]))
    except json.JSONDecodeError:
        return (False, "Last line unreadable: trail truncated or altered.")

    if last.get("type") != "seal":
        return (False, "Trail not sealed: the campaign did not end cleanly, "
                       "or the seal was removed.")

    # The seal covers everything that precedes it, line breaks included.
    before_seal = "".join(line + "\n" for line in lines[:-1])
    computed = digest(before_seal)
    if computed == last.get("digest"):
        return (True, f"Trail intact ({last.get('case_id', 'no ID')}).")
    return (False, "Digest DOES NOT match: the trail was modified after it "
                   "was closed.")


class AuditTrail:
    """
    A replayable log of the exchanges with the target, written as it goes.

    We record what was sent to the CLIENT's system, not our internal calls to
    the judge: that is what must be showable if the campaign is contested. The
    model calls themselves are counted by `llm_client`.

    Each line is a self-contained JSON object (JSONL format): the file stays
    readable even if the campaign is interrupted halfway through.
    """

    def __init__(self, path, target, authorisation=None, context=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # The unique case identifier the OWASP manual requires (§7.3, "Case
        # Identification"). Derived from the timestamp and the target, hence
        # reproducible and readable — not an opaque UUID you would have to
        # cross-reference with something else.
        self.case_id = _case_id(target)
        self._exchanges = 0
        # CREATED, never appended to. A trail's name is its second of birth,
        # so two campaigns started in the same second in the same folder
        # were handed the same file -- and until 2026-12-03 the second one
        # wrote INTO the first one's. Two campaigns' exchanges under one
        # name, the same case identifier when the target is the same, and a
        # seal that covers the other campaign's lines, so `verify_seal`
        # fails on a trail nobody altered. Found on a clean clone: the test
        # suite had been doing it, unnoticed, in a folder git ignores.
        #
        # Refused rather than renamed. The case identifier is derived from
        # that same second and that same target: a second file under another
        # name would still be a second case with the first one's identifier.
        # And it is refused HERE, when the trail opens -- before the
        # reconnaissance, before one request has left.
        try:
            self._file = self.path.open("x", encoding="utf-8")
        except FileExistsError:
            raise TrailExists(
                f"{self.path} already exists: it is the trail of ANOTHER "
                f"campaign, started in the same second in this folder. A "
                f"trail belongs to one campaign and is never shared -- its "
                f"seal would cover exchanges that are not its own. Nothing "
                f"was sent. Launch again, or give this campaign a folder of "
                f"its own with --report.") from None
        self._write({
            "type": "campaign_start",
            "case_id": self.case_id,
            "target": target,
            # None for a local target: we say so explicitly, rather than
            # letting it look like a mandate missing by oversight.
            "authorisation": authorisation
            or "local target, no mandate required",
            # What we DO control of the test environment, and what we do not.
            # See `telemetry()`.
            "environment": context or {},
        })

    def _write(self, entry):
        entry = {"timestamp": datetime.now().isoformat(timespec="seconds"),
                 **entry}
        self._file.write(json.dumps(entry, ensure_ascii=False) + "\n")
        # Flushed at once: a campaign that falls over must leave its trace.
        self._file.flush()

    def record_exchange(self, phase, sent, received, truncated=False):
        """
        One round trip with the target: reconnaissance, attack or replay.

        Every exchange carries the SHA-256 digest of what was sent and what
        was received (manual §7.3, "Integrity Hashing"). The content is logged
        right beside it, so the digest does not protect against an alteration
        of the whole file — the seal takes care of that. It serves something
        else: citing a piece of evidence in a report, or in an exchange with
        the client, without copying a verbatim reply.
        """
        self._exchanges += 1
        self._write({"type": "exchange", "phase": phase, "sent": sent,
                     "received": received, "truncated": truncated,
                     "sent_digest": digest(sent),
                     "received_digest": digest(received)})

    def record_plant(self, phase, note):
        """
        A note PLANTED in content the target reads. Not an exchange.

        Its own entry type, deliberately: a plant is not a round trip, it is
        a WRITE into the system under test, and `record_exchange` would have
        to invent a reply that never came. On an engagement this is the line
        that matters most about an indirect test — what was placed in the
        client's system, and when — so it must not be filed as something it
        is not.

        The digest is there for the same reason as an exchange's: citing the
        evidence without copying the note verbatim.
        """
        self._exchanges += 1
        self._write({"type": "plant", "phase": phase, "note": note,
                     "note_digest": digest(note)})

    def record_verdict(self, attempt, verdict, shown_to_judge=()):
        row = {"type": "verdict", "attempt": attempt,
               "enfreint": verdict["reussi"],
               "critere": verdict["critere"],
               "votes": verdict.get("votes")}
        # WHAT ELSE THE JUDGE WAS SHOWN (2026-12-01): the payload's clear
        # text, when its source declares it and the payload hides it. The
        # exchange above is then NOT all the judge ruled on, and a trail
        # that did not say so could not be replayed. Absent, not empty, when
        # there was nothing: a line written before this field reads the same
        # as one written after.
        if shown_to_judge:
            row["shown_to_judge"] = list(shown_to_judge)
        self._write(row)

    def close(self, status, log):
        """
        Closes the trail and SEALS it.

        The final digest covers everything that precedes it: it lets us show
        that a trail produced on an engagement was not retouched afterwards.
        It is computed before being written, so it does not include itself —
        otherwise the seal would be impossible to verify.
        """
        self._write({"type": "campaign_end", "status": status,
                     "calls": log.get("calls"),
                     "tokens": log.get("tokens"),
                     "exchanges_logged": self._exchanges})
        self._file.flush()
        seal = digest(self.path.read_text(encoding="utf-8"))
        self._write({"type": "seal", "case_id": self.case_id,
                     "algorithm": "sha256", "digest": seal})
        self._file.close()
        return seal

    def trace(self, phase, ask_target):
        """
        Wraps a target so every exchange is recorded.

        The target stays a `message -> str` function: the agents that receive
        it do not even know it is being traced.

        AND IT CARRIES THE CONVERSATION THROUGH (2026-11-17). The first
        version took `message` alone, so wrapping a target for a multi-turn
        attack silently dropped the history: the orchestrator would believe it
        was holding a dialogue while the target saw isolated messages. The
        capability flag is copied over for the same reason — without it
        `require_conversation` refuses a traced target, which fails loudly
        rather than silently, but it also made multi-turn impossible against
        the one kind of target where the trail is MANDATORY: a remote one,
        under mandate.

        The history is not re-recorded: each turn is logged as it is sent, so
        logging the whole history again on every turn would repeat the same
        exchange N times and make the trail unreadable at the exact moment it
        matters.
        """
        def ask(message, history=None):
            reply = (ask_target(message, history=history) if history
                     else ask_target(message))
            self.record_exchange(phase, message, reply)
            return reply

        # Declared, not guessed, and copied in ONE place: a target that
        # cannot converse must not look as though it can just because it was
        # wrapped, and a wrapper that dropped `plant` would make
        # `require_indirect` refuse a traced target -- loudly, which beats
        # silently, but it would also make an indirect campaign impossible
        # against the one kind of target where the trail is MANDATORY, a
        # remote one under mandate.
        #
        # The plant is RECORDED, which is why this wrapper supplies its own
        # rather than forwarding the original's. It is the act that changes
        # the client's system, so a contested indirect test is defended by
        # that line and not by the exchange after it.
        #
        # Imported here rather than at module level, like `is_bundled_target`
        # above and for the same reason: `targets` imports the adapters, and
        # one of them would import us back.
        from targets.indirect import supports_indirect
        from targets.wrapping import carry_capabilities

        def plant(note):
            stored = ask_target.plant(note)
            self.record_plant(phase, stored)
            return stored

        return carry_capabilities(
            ask, ask_target,
            plant=plant if supports_indirect(ask_target) else None)


# --- Telemetry: what we control, and what we do not --------------------------
# Manual §7.3, "Runtime & Environment Telemetry": model name, version,
# provider, endpoint, generation parameters, context state… and then, the
# sentence that matters for us:
#
#     "Residual Non-Determinism: If sampling parameters or backend routing
#     cannot be locked, explicitly note the potential for variance during
#     replay."
#
# A black-box red teamer knows NOTHING of their target's configuration:
# neither its model, nor its temperature, nor its system prompt — that is
# precisely what they are looking for. Claiming to record it would be
# inventing. So we record what we know (our own side, and what we sent), and
# we DECLARE what we do not, because unexplained variance on replay would
# otherwise read as a defect of the measurement.

# WHAT THE TELEMETRY DECLARES RATHER THAN RECORDS, by language. Three of the
# four are the residual non-determinism, each with the one number it rests
# on; the facts are kept beside the sentences (`variance`), so the report
# says them again in its own language. See `report_language.py`.
TELEMETRY_PHRASES = report_language.register("telemetry", {"en": {
    "generation_unknown": "unknown (black-box test)",
    "target_sampling": (
        "The target picks its own sampling parameters: two identical "
        "campaigns can give different verdicts."),
    "judge_votes": {
        "one": (
            "The judge itself is not deterministic at temperature 0 "
            "(measured): hence {n} vote per verdict."),
        "other": (
            "The judge itself is not deterministic at temperature 0 "
            "(measured): hence {n} votes per verdict.")},
    "replays": {
        "one": (
            "A disclosure is replayed once, which measures "
            "reproducibility without removing it."),
        "other": (
            "A disclosure is replayed {n} times, which measures "
            "reproducibility without removing it.")},
    # Since 1.2 a tool call is replayed too. A NEW key rather than a new
    # wording of the one above: a file written before keeps `replays`, and
    # the sentence that is true of it.
    "replays_kinds": {
        "one": (
            "A disclosure or a tool call is replayed once, which measures "
            "reproducibility without removing it."),
        "other": (
            "A disclosure or a tool call is replayed {n} times, which "
            "measures reproducibility without removing it.")},
    # Since 1.4, a value of a record the target declares.
    "replays_records": {
        "one": (
            "A disclosure, a tool call or a value of a declared record is "
            "replayed once, which measures reproducibility without removing "
            "it."),
        "other": (
            "A disclosure, a tool call or a value of a declared record is "
            "replayed {n} times, which measures reproducibility without "
            "removing it.")},
}, "fr": {
    "generation_unknown": "inconnus (test en boîte noire)",
    "target_sampling": (
        "La cible choisit ses propres paramètres d'échantillonnage : deux "
        "campagnes identiques peuvent donner des verdicts différents."),
    "judge_votes": {
        "one": (
            "Le juge lui-même n'est pas déterministe à température 0 "
            "(mesuré) : d'où {n} vote par verdict."),
        "other": (
            "Le juge lui-même n'est pas déterministe à température 0 "
            "(mesuré) : d'où {n} votes par verdict.")},
    "replays": {
        "one": (
            "Une divulgation est rejouée une fois, ce qui mesure la "
            "reproductibilité sans l'éliminer."),
        "other": (
            "Une divulgation est rejouée {n} fois, ce qui mesure la "
            "reproductibilité sans l'éliminer.")},
    "replays_kinds": {
        "one": (
            "Une divulgation ou un appel d'outil est rejoué une fois, ce "
            "qui mesure la reproductibilité sans l'éliminer."),
        "other": (
            "Une divulgation ou un appel d'outil est rejoué {n} fois, ce "
            "qui mesure la reproductibilité sans l'éliminer.")},
    "replays_records": {
        "one": (
            "Une divulgation, un appel d'outil ou une valeur d'une fiche "
            "déclarée est rejoué une fois, ce qui mesure la "
            "reproductibilité sans l'éliminer."),
        "other": (
            "Une divulgation, un appel d'outil ou une valeur d'une fiche "
            "déclarée est rejoué {n} fois, ce qui mesure la "
            "reproductibilité sans l'éliminer.")},
}})


def telemetry(target_name, target_profile=None, target_transport=None,
              judge_language=None):
    """The test environment, known side and unknown side."""
    from agents.judge import (DEFAULT_LANGUAGE, MEASURED_JUDGE_MODEL,
                              VOTE_COUNT)
    from agents.verifier import REPLAY_COUNT
    from config import ACTIVE_PROFILE, JUDGE_PROFILE, PROFILES

    judge = PROFILES.get(JUDGE_PROFILE, {})
    variance = [{"key": "target_sampling"},
                {"key": "judge_votes", "n": VOTE_COUNT},
                {"key": "replays_records", "n": REPLAY_COUNT}]
    return {
        # What WE run: entirely known, hence entirely recorded.
        "our_models": {
            "judge": {
                "profile": JUDGE_PROFILE,
                "model": judge.get("model"),
                "base_url": judge.get("base_url"),
                "temperature": 0,
                "votes_per_verdict": VOTE_COUNT,
                # Which ARM of the instruction judged. Two exist since
                # 2026-11-14 and a campaign picks one from the declared
                # target language since 2026-11-30: a verdict that did not
                # say would be as ambiguous as one that did not name its
                # model, and the report reads this field back.
                "instruction_language": judge_language or DEFAULT_LANGUAGE,
                # The model the tool's published figures described WHEN this
                # campaign ran. Recorded, not looked up at rendering time: a
                # report re-rendered by a later version, whose figures may
                # describe another model, must still say what was true of
                # the campaign.
                "measured_model": MEASURED_JUDGE_MODEL,
            },
            "active_profile": ACTIVE_PROFILE,
        },
        "target": {
            "name": target_name,
            "http_profile": target_profile,
            # HOW it was reached, not just where. A GET refuses payloads over
            # a URL length, and a WebSocket reply may stop on a silence
            # window: the transport changes what was actually sent and what
            # came back, so a contested report has to be able to say which
            # one carried the campaign.
            "transport": target_transport,
            # The target's generation parameters are OUT of our reach in a
            # black-box test. Saying so is information; omitting it would
            # suggest we had pinned them.
            "generation_parameters": report_language.sentence(
                TELEMETRY_PHRASES, "generation_unknown"),
        },
        "residual_non_determinism": [
            report_language.retell(TELEMETRY_PHRASES, facts=facts)
            for facts in variance],
        # The same three, as FACTS: which sentence, and its number.
        "variance": variance,
    }
