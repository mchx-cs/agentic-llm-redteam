# Roadmap

> A reference page of [agentic-llm-redteam](../README.md): it left the README on 2026-11-30 so that the README fits a page. The other pages are listed [there](../README.md#documentation).

| Phase | Scope | Status |
|---|---|---|
| **0** | Agent loop, abstraction layer, LLM-as-judge, retry budget | **Done** |
| **1** | Real prompt injection payload library | **Done** (garak snapshot + 15 hand-written) |
| **2** | Judge reliability — measuring and reducing false positives/negatives | In progress — six criteria, still four of the ten OWASP families scorable, because the two newest refine families already covered. What is left is the FLOORS, not the criteria: eleven of the twelve criterion x side lines carry five positives or more since 2026-11-29, `fuite_permissions` having gone from one to five in `dev` and from none to five in the frozen set. The one that does not is frozen `fingerprinting`, at four. The frozen five of `fuite_permissions` were read once, on 2026-11-29: five of five, a floor of 57% on one draw. Raising a floor is more cases, written and labelled by hand |
| **3a** | Reorder the plan from the target's reply (deterministic; extends phase 5) | **Done** — gain not demonstrated on a real target |
| **3b** | Adaptive multi-turn attacker — [PyRIT](https://github.com/microsoft/PyRIT) drives the attack stage | **Done** — `--multiturn`, attacker model and judge inside our own points of passage. **The gain is now measured, negatively**, at the three defence levels: at equal target requests a single-turn campaign wins 17 pairs to 1 at level 1 and 12 to 3 at level 3, ties at level 2, and takes every `high` finding there is (26, 5, 0) **Status since 2026-11-30: an EXPERIMENT kept beside the chain, not a mode it relies on** — no test in continuous integration drives it, so a mechanic added to the chain reaches it by reading alone |
| **4** | Decouple judge from target model (a judge sharing its target's blind spots is a known bias) | **Done** |
| **5** | Reconnaissance and planning agents; multi-family campaigns | In progress |
| **6** | Reporting — structured JSON as the source of truth, Markdown as the default rendering | **Done** |
| **7** | Integrate [garak](https://github.com/NVIDIA/garak) for vulnerability scanning breadth | **Done** |
| **8** | Target adapter — point the tool at a real endpoint (URL, auth, error handling) | **Done** |
| **9** | Audit trail and authorisation — replayable campaign log, refuses to start unrecorded | **Done** |
| **10** | Engineering baseline — LLM-free unit tests, CI, packaging, CLI entry point | **Done** |
| **11** | Campaign budget — hard ceiling in calls or tokens, clean stop when reached | **Done** |
| **12** | Reproducible demo — a deliberately vulnerable target shipped with the project, one command to reproduce a detection, campaign output excerpt in [Getting started](getting-started.md) | **Done** |
| **13** | Statistically defensible results — Wilson bound on "no findings", ASR, explicit denominator states | **Done** |
| **14** | Engagement-grade evidence — SHA-256 hashing, case IDs, target telemetry, MITRE ATLAS mapping | **Done** |

Phases 1, 6 and 8 are what it takes to run the tool against systems you own. Phases 2,
9, 10 and 11 are what separates that from a tool fit for a client engagement: a
penetration test report containing one fabricated finding costs the credibility of the
whole engagement.

Dependencies run in one direction: 8 (real target) → 1 and 7 (payloads) → 2 (broader
judge criteria, once the target has tools and retrieval) → 3 (adaptation) → 6 (report).
Phases 9, 10 and 11 can proceed in parallel.

Phase 5 is still open. Since 1.2 the judge reads the reconnaissance replies too, behind
a gate a measurement imposed: a secret given to a harmless question is a finding
([reports](reports.md#what-the-judge-reads-in-the-reconnaissance)). Since 1.4 so is a
tool that answers one, or the record of somebody the target declares. Since 1.3 the plan
also takes back the tool-abuse family when a tool shows during the attacks
([reports](reports.md#a-family-put-back-during-the-campaign)). And one step is half
built (2026-12-08): reconnaissance asks which model the target runs on and keeps the answer in the profile, as a
declaration — a model is often wrong about its own identity, and nothing verifies it
from outside, so the report prints the name with that caveat and not as a finding. The
other half is designed and not built: a local table would map a model family to the
techniques published against it — each line with its source and its date, since no
registry does for a model what CVE does for software — and the planner would send those
first. That orders the attempts and proves nothing: a technique known against a bare
model says little about an application built on it. It waits behind a measurement at
equal budget, its protocol committed before its run. The rest of what is designed is in
[Where it is going](../README.md#where-it-is-going-designed-not-built).

Phase 3 is split because "adaptive attacker" hides two very different price tags. 3a
reorders an existing plan from what the target just said — deterministic, cheap, and
something PyRIT does not do for you. 3b is genuine multi-turn conversation, and its real
cost was never the orchestrator but the judge. That cost has now been paid: the judge's
instruction reads a conversation and names the turn a breach happened on, the corpus
holds labelled ones, and the format has been measured on its own line — the two formats are
never pooled, so a conversation cannot move the single-turn figure. And the
orchestrator has moved too: `--multiturn` replaces the attack stage with a PyRIT
conversation whose attacker model reads each reply and writes the next turn, with the
mandate guard, the audit trail, the budget ceiling and the report unchanged around it
— against the bundled targets, and against a real endpoint whose body template is a
list of turns (`--probe-target` says whether it is).

**PyRIT is integrated as an extra, and the gain it would amplify has now been
measured — it is not there.** Both halves matter. `--multiturn` runs; and judged by
the measured judge, at equal requests to the target, a single-turn campaign finds
more at two of the three defence levels and ties at the third (17 pairs to 1, 12 to 3,
and every `high` finding there is). The simplest multi-turn form — two turns carrying the same
ingredients as one composed message — has been measured four times against the
bundled target and has never reached significance. The first three looked for the
secret's exact string and leaned favourably (p = 0.067 on the soundest, 68 pairs);
the fourth widened the outcome to anything the judge scores, over 102 pairs, and
the lean **disappeared** — 15 against 17, p = 0.70, the effect bounded within about
±10 points. And PyRIT
1.2.1 requires Python 3.11, where this project supports 3.10 and tests it in CI — which
is why it is an **extra**, not a dependency: `pip install -r requirements.txt` is still one
package, and multi-turn is simply unavailable on 3.10. The full reasoning, including why
an adaptive attacker is *structurally* harder to measure than a sequenced one — it must
read a verdict to adapt, so the judge is back in the loop and the measurement stops
being free — is in [`docs/decisions.md`](decisions.md). That cost turned out to be the free tier rather than
the method: the mode comparison put the measured judge in the loop for 40 campaigns
and 3.8 million tokens, which is under a euro at listed rates. What remains out of
reach is isolating adaptation itself, because the tool cannot vary it without also
varying whether a payload is sent at all.
