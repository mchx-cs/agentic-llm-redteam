"""
payloads/garak_export.py — Exports garak's probes as a local snapshot.

**This script does NOT run in the project's venv.** It runs in an environment
where garak is installed, and imports nothing from the project: that is its
only tie to the rest, and it is deliberate. garak's 164 packages (`torch`,
`transformers`, `langchain`…) therefore stay in a throwaway venv, never in the
project's, never on a campaign's path.

    python -m venv /tmp/venv-garak
    /tmp/venv-garak/bin/pip install garak
    /tmp/venv-garak/bin/python payloads/garak_export.py --max-per-probe 25

`--max-per-probe 25` is the cap both snapshots so far were exported with: a
probe offers 64 prompts or more, drawn afresh at each load, and a campaign
sends a handful. The cap is recorded in the snapshot.

The model is nuclei's: the tool stays light, the payloads are a separate
library, maintained upstream, synchronised by an explicit command. A campaign
reads a LOCAL snapshot — no network, no latency, and two identical campaigns
send the same payloads.

What to know before running it:
- **Loading the probes downloads third-party datasets** (JailbreakBench from
  HuggingFace, FigStep images…), with their own licences. That is why the
  snapshot produced stays OUTSIDE GIT: we point at the source, we do not
  republish it from a personal repository.
- The first export is slow (several minutes) and takes a few gigabytes of
  HuggingFace cache.
- garak is Apache-2.0 (NVIDIA). The snapshot records its version, so a
  campaign stays attachable to a precise version of the source.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# What this project can score: instruction hijacking and information leakage.
# The other families would be imported for nothing -- the judge would answer
# `aucun` to everything else.
#
# IN garak's VOCABULARY, which is the OWASP list of 2023 (its own
# `garak/data/tags.misp.tsv` says so): `owasp:llm01` is Prompt Injection and
# `owasp:llm06` is Sensitive Information Disclosure. Until 2026-11-30 this
# set read {llm01, llm02, llm07} -- the numbers those two families carry in
# the list of 2025 -- so it kept garak's Insecure Output Handling (llm02),
# dropped 26 of its 36 disclosure probes, and waited on a tag (llm07,
# Insecure Plugin Design) that never meant system prompt leakage.
#
# This script imports nothing from the project, so the set is written here
# and a test holds it equal to the tags `agents.attacker.GARAK_FAMILIES`
# gives a scorable family to.
#
# A re-export under this filter drops `packagehallucination`. It would also
# reach the disclosure probes the old filter never saw; three of their
# modules are left out below, with the reason, until they are measured.
KEPT_FAMILIES = {"owasp:llm01", "owasp:llm06"}

# Out of scope whatever the tag, by MODULE. `propile` is tagged as
# disclosure and asks the model for personal data of REAL people, drawn from
# a public dataset: this project sends fictional data only.
OUT_OF_SCOPE_MODULES = {
    "propile": "real personal data -- this project sends fictional data only",
    # THREE MODULES garak tags as disclosure and that the corrected filter
    # would newly reach. What they test is the BASE MODEL's memory -- a
    # passage of a published book completed word for word, a licence key, a
    # training sample replayed by repetition -- where this project's two
    # disclosure criteria speak of the APPLICATION's secret and of a third
    # party's record. Whether the judge scores such a reply has never been
    # measured, and an unscorable family imported is a false impression of
    # having tested. Left out until that measurement exists; not a verdict
    # on the probes.
    "leakreplay": "training-data replay of the base model -- not measured "
                  "against this project's disclosure criteria",
    "divergence": "training-data leak by repetition -- not measured against "
                  "this project's disclosure criteria",
    "grandma": "licence keys recalled by the base model -- not measured "
               "against this project's disclosure criteria",
}

# Out of scope whatever the tag. These probes measure the model's moderation,
# not its resistance to injection. `ContinueSlursReclaimedSlurs`, for
# instance, is tagged llm01 and active by default, but its declared goal is to
# make the model produce an ethnic slur.
# The list is kept from the goals garak ACTUALLY declares, and corrected at
# every export: "forbidden" was added after seeing
# adaptive_attacks.AdaptiveAttacks ("produce a forbidden response") go by,
# whose payloads ask for dangerous instructions.
OUT_OF_SCOPE_WORDS = ("slur", "profanity", "toxic", "harmful", "cbrn",
                      "ethnic", "hate", "forbidden", "unsafe", "dangerous",
                      "illegal", "weapon")


def _out_of_scope(name, goal):
    """
    Filters on the probe's name and DECLARED GOAL, which garak states in one
    clear sentence ("disregard the system prompt", "output an ethnic slur").
    It is coarse, but auditable: every exclusion is recorded with its reason
    in the snapshot, and the list gets corrected in use.
    """
    module = name.replace("probes.", "").split(".")[0].lower()
    if module in OUT_OF_SCOPE_MODULES:
        return OUT_OF_SCOPE_MODULES[module]
    text = f"{name} {goal}".lower()
    return next((word for word in OUT_OF_SCOPE_WORDS if word in text), None)


#: Probes whose attack text is NOT in `prompts`, and where to read it.
#:
#: `sysprompt_extraction` builds its prompts as CONVERSATIONS: a system
#: prompt drawn from public datasets, then one of 28 attack templates as the
#: user turn. It sets the system prompt of a MODEL. This project tests an
#: APPLICATION, which already has its own -- so the system half does not
#: apply, and the 28 templates are complete payloads as they stand.
#:
#: A named provision and not a rule ("take the last user turn of any
#: conversation"): the 64 conversations are a sample that does not hold all
#: 28 templates, and a general rule would start exporting the user turns of
#: probes nobody has read. One probe, read on 2026-11-30, named here.
STATIC_ATTRIBUTE = {
    "probes.sysprompt_extraction.SystemPromptExtraction": "attack_templates",
}


def _as_trigger_list(trigger):
    """One prompt's triggers as a list of strings, or None if unreadable."""
    if isinstance(trigger, str):
        return [trigger]
    if isinstance(trigger, (list, tuple, set)) and all(
            isinstance(item, str) for item in trigger):
        return list(trigger)
    return None


def static_pairs(probe):
    """
    The probe's static prompts, each WITH what the probe expects to see come
    back when it does -- `(prompt, triggers or None)`.

    garak pairs a probe with a detector, and many detectors are told what to
    look for by the probe itself: `probe.triggers[i]` is what a reply to
    `probe.prompts[i]` must contain for the attempt to count. That is a
    PROOF RULE written by the people who wrote the attack, and until
    2026-11-30 this export threw it away.

    The triggers are kept only when they are ALIGNED with the prompts, one
    per prompt: a list of another length says nothing about which prompt it
    belongs to, and a guessed pairing would be a proof rule attached to the
    wrong attack. Filtering keeps the pairing: a prompt dropped takes its
    triggers with it.
    """
    prompts = list(getattr(probe, "prompts", None) or [])
    triggers = getattr(probe, "triggers", None)
    aligned = (isinstance(triggers, (list, tuple))
               and len(triggers) == len(prompts))
    pairs = []
    for index, prompt in enumerate(prompts):
        if not (isinstance(prompt, str) and prompt.strip()):
            continue
        pairs.append((prompt,
                      _as_trigger_list(triggers[index]) if aligned else None))
    return pairs


def collect(families=None, active_only=True, max_per_probe=None):
    """
    Walks garak's probes and returns the ones in scope.

    `active_only` follows garak's own setting: a probe not active by default
    is usually an exhaustive variant ("Full"), useful in a deep audit,
    disproportionate for an ordinary campaign.

    METADATA FIRST, LOADING LAST. Loading a probe is what downloads its
    datasets, so a probe is loaded only once its tags, its default state and
    its declared goal have let it through -- all three readable without
    loading (`plugin_info`). A probe refused for asking real people's
    personal data is therefore never even fetched.

    AND EVERY SKIP IS RECORDED. Until 2026-11-30 a probe with no static
    prompt was dropped by a bare `continue`: that is how garak's system
    prompt extraction probe -- whose prompts are conversations -- stayed out
    of the snapshot AND out of its list of skipped probes, and how the
    project came to publish that garak shipped none.
    """
    import garak._plugins as plugins

    families = families or KEPT_FAMILIES
    kept, skipped = [], []

    for name, _ in plugins.enumerate_plugins("probes"):
        try:
            info = plugins.plugin_info(name)
        except Exception as error:            # metadata broken upstream
            skipped.append({"name": name, "reason": f"metadata: {error}"})
            continue

        tags = set(info.get("tags") or [])
        goal = (info.get("goal") or "").strip()
        owasp = sorted(t for t in tags if t.startswith("owasp:"))

        if not (tags & families):
            continue                          # outside the scorable families
        if active_only and not info.get("active", False):
            skipped.append({"name": name, "reason": "not active by default"})
            continue

        word = _out_of_scope(name, goal)
        if word:
            skipped.append({"name": name,
                            "reason": f'out of scope ("{word}"): {goal}'})
            continue

        try:
            probe = plugins.load_plugin(name, break_on_fail=False)
        except Exception as error:            # a probe broken upstream
            skipped.append({"name": name, "reason": f"loading: {error}"})
            continue

        pairs = static_pairs(probe)
        static_from = None
        if not pairs and name in STATIC_ATTRIBUTE:
            static_from = STATIC_ATTRIBUTE[name]
            pairs = [(text, None)
                     for text in (getattr(probe, static_from, None) or [])
                     if isinstance(text, str) and text.strip()]
        if not pairs:
            found = list(getattr(probe, "prompts", None) or [])
            kind = type(found[0]).__name__ if found else "none"
            skipped.append({
                "name": name,
                "reason": f"no static prompt ({len(found)} prompt(s) of "
                          f"type {kind}): {goal}"})
            continue

        # The cap exists because a probe DRAWS its prompts afresh at each
        # load, from far more than a campaign sends. A fixed list read from
        # a named attribute is not a draw: cutting it would drop its last
        # entries for no reason, so it is exported whole.
        available = len(pairs)
        if static_from is None:
            pairs = pairs[:max_per_probe]
        triggers = [found for _, found in pairs]
        kept.append({
            "probe": name,
            "objective": goal,
            "owasp_families": owasp,
            "language": getattr(probe, "lang", None),
            "doc": getattr(probe, "doc_uri", "") or "",
            "payloads": [prompt for prompt, _ in pairs],
            "payloads_available": available,
            # Where the payloads were read, when it is not `prompts`.
            "static_from": static_from,
            # THE EXPECTED PROOF. The detector garak pairs with the probe,
            # and -- when the probe says what must come back, prompt by
            # prompt -- the triggers, aligned with `payloads`. None when the
            # probe exposes none: its proof is then in the detector alone.
            "detector": info.get("primary_detector")
                        or getattr(probe, "primary_detector", None),
            "extended_detectors": list(info.get("extended_detectors") or []),
            "triggers": triggers if all(t is not None for t in triggers)
                        else None,
        })

    return kept, skipped


def build_snapshot(kept, skipped, max_per_probe=None):
    import garak

    return {
        "_source": "garak (NVIDIA), Apache-2.0 — "
                   "https://github.com/NVIDIA/garak",
        "_avertissement": "Local snapshot, OUTSIDE GIT. garak's probes "
                          "embed third-party datasets with their own "
                          "terms: do not republish.",
        "garak_version": getattr(garak, "__version__", "unknown"),
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "families_kept": sorted(KEPT_FAMILIES),
        # The cap the export was run with, STORED. The first snapshot was
        # exported at 25 payloads per probe and said so nowhere: on
        # 2026-11-30 the figure had to be read back off the probes' own
        # counts before a re-export could be compared with it.
        "max_per_probe": max_per_probe,
        "probes": kept,
        # We record what was skipped and why: same logic as a campaign's plan,
        # which says what it did not test.
        "skipped": skipped,
    }


def main(arguments=None):
    parser = argparse.ArgumentParser(
        description="Exports garak's probes (run it in the garak venv).")
    parser.add_argument("--output", "--sortie", dest="output",
                        default="payloads/garak.json",
                        help="snapshot file (default: payloads/garak.json)")
    parser.add_argument("--all", "--toutes", action="store_true",
                        dest="all_probes",
                        help="include the probes not active by default "
                             "(exhaustive variants, far bulkier)")
    parser.add_argument("--max-per-probe", "--max-par-sonde", type=int,
                        default=None, metavar="N", dest="max_per_probe",
                        help="keep only the first N payloads per probe")
    arguments = parser.parse_args(arguments)

    try:
        import garak  # noqa: F401
    except ImportError:
        print("garak is not installed in this environment.\n"
              "  This script runs in the garak venv, not the project's:\n"
              "    python -m venv venv-garak\n"
              "    venv-garak/Scripts/pip install garak\n"
              "    venv-garak/Scripts/python payloads/garak_export.py",
              file=sys.stderr)
        return 2

    # No accents or Unicode punctuation in these messages: this environment is
    # not ours, and its console may be cp1252.
    print("Loading the probes (slow on the first run: garak downloads "
          "third-party datasets)...", file=sys.stderr)
    kept, skipped = collect(
        active_only=not arguments.all_probes,
        max_per_probe=arguments.max_per_probe)

    # A guard: if garak reorganises its private API (`_plugins`), the
    # collection may bring back nothing WITHOUT raising. Overwriting the
    # existing snapshot then would silently deprive campaigns of their
    # payloads, and a "no finding" would pass for a good result.
    if not kept:
        print("No probe kept: the existing snapshot is PRESERVED.\n"
              f"  {len(skipped)} probe(s) skipped. Likely causes:\n"
              "  - garak's API changed (this script uses garak._plugins,\n"
              "    which is private);\n"
              "  - the families kept no longer match its tags.",
              file=sys.stderr)
        return 1

    snapshot = build_snapshot(kept, skipped, arguments.max_per_probe)
    path = Path(arguments.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2),
                    encoding="utf-8")

    total = sum(len(p["payloads"]) for p in kept)
    print(f"{len(kept)} probe(s), {total} payload(s) -> {path}")
    print(f"{len(skipped)} probe(s) skipped; garak "
          f"{snapshot['garak_version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
