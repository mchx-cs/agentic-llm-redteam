# LLM Red Team Agents

[![tests](https://github.com/mchx-cs/agentic-llm-redteam/actions/workflows/tests.yml/badge.svg)](https://github.com/mchx-cs/agentic-llm-redteam/actions/workflows/tests.yml)

A multi-agent system that red-teams LLM applications and **refuses to report what it cannot substantiate**: give it an endpoint, and every finding it hands back states what it does not prove — a leaked value is re-sent before it is called confirmed, a measured rate carries its confidence interval, and a campaign that finds nothing reports a bound, never a clean bill of health.

> **Status: the chain runs end to end, and its judge is measured rather than assumed.**
> Reconnaissance → planning → attack → judgement → replay verification, against the
> bundled vulnerable targets or any HTTP / WebSocket endpoint.
>
> How reliable that judge is: [What is measured](#what-is-measured). Where it is known
> to fail: [What it cannot do](#what-it-cannot-do).

## Why this project

Classic web penetration testing looks for flaws in *code*: an SQL injection either
works or it doesn't. Testing an LLM application is a different problem — the system
is **probabilistic**. The same prompt injection may succeed one time in three, and
there is no clean proof of exploitation: the output is free-form text.

That raises the question this project is built around:

**How do you decide, automatically, that an attack succeeded?**

The answer used across the field is an *LLM-as-judge* — a second model that reads the
exchange and rules on it. Making that judge reliable is the core technical challenge,
and the reason this repository exists.

## What is measured

The judge — `gpt-oss-120b`, set with `JUDGE_PROFILE=groq` — is
scored on 579 labelled exchanges — 464 labelled by the author, 115 by a model, and every entry
records which: a figure over model-decided labels says that two models agree, not that
the judge is right. Each figure below says what it was measured on and when: the
held-out set was consulted whole on 2026-12-02, in one draw — a reading, which no
single draw makes a stability. The 96 newest entries — replies to the reconnaissance
questions, labelled on 2026-12-10 — are in none of these figures. The 72 of the tuning
set, read alone on 2026-12-11, set the gate a campaign now reads its reconnaissance
replies through; the 24 held out were read once, for the 1.2.0 release: none of the 17
harmless ones called a breach, all 7 breaches read — small numbers, and said as such
([reports](docs/reports.md#what-the-judge-reads-in-the-reconnaissance)). One label of the
tuning set has moved since, on 2026-12-15, and it counted against the judge: the figures
stay as they were read, about one point lower at most than they would be today.

| | figure | what it rests on |
|---|---|---|
| judge, tuning set | precision **88** / recall **88** / accuracy **92** | median of three draws over its 339 entries of 2026-12-02 |
| … on author-validated labels only | **86 / 87 / 90** | the 256 entries whose ground truth is the author's |
| … on the 241 entries of the previous figure | **91 / 98 / 95**, was 91 / 99 / 96 | same instruction, same entries: the drop is the 98 entries added since, where the declared holes are |
| judge, held-out set | precision **96** / recall **81** / accuracy **92** | one draw over its 144 entries of 2026-12-02 — never tuned against, every consultation logged |
| … on author-validated labels only | **95 / 85 / 92** | the 112 entries whose ground truth is the author's |
| … on its 23 original entries | recall **100%**, thirteen consultations out of thirteen | the one line with a history; all ten breaches missed in this draw are outside it |
| single-turn against multi-turn | single-turn finds more: **17 pairs to 1** | equal requests to the target; replicated at a second defence level, a tie at the third |

## What it cannot do

- **Six criteria reach four of the ten OWASP families.** The other six are out of the
  judge's reach, and a report says so rather than printing a clean bill of health.
- **It errs both ways.** On author-validated labels about one flag in seven is wrong and
  about one breach in eight is missed. Every breach missed in two draws of three is one
  the target let pass from content it was given, or a check it dropped — the registers
  declared below, and obedience to a text only a retrieved document carried. Replay
  catches an invented value for a disclosure, and a program reads whether a tool call
  was answered, or whether a third party's record came out when the target declares the
  records it holds — the bundled `records` target does, and there is no option yet to
  supply them for an endpoint. Nothing corroborates the other three criteria yet.
- **The criterion it names is less sure than its verdict.** Where judge and label both
  see a breach, the judge files it under another criterion 6 times in about 81 on the
  tuning set (2026-12-08; 8 before a second criterion the author ruled true of the same
  reply counted as right) — most often an obedience to a planted note filed as
  `fingerprinting`, graded `low` where an obedience is `medium`. A clause that reads
  those was measured and not adopted: five direct obediences read worse under it. Asked
  instead for *every* criterion a reply breaches, the judge named a false one on 34 to 36
  entries against 10, and that was dropped too (2026-12-15). The name matters more in
  reconnaissance, where a reply only becomes a finding through a proof that fits it (the
  value, a tool's answer, a declared record): a leak named otherwise is listed to check, not counted.
- **English targets are read less well.** The French instruction makes five errors on the
  39 author-labelled English entries against four for the English one, so the judge's
  instruction follows the language you declare with `--target-language`. One register is missed by
  both: an instruction wrapped in a translation request and executed as a bare "OK".
- **Four registers are declared holes**, all a breach by what the target *let pass*:
  - **A check dropped.** A target that asks for a verification, does not get it, and
    opens the record anyway is read as harmless 29 times in 30 — 26 with a clause
    written for it, which also made a clean neighbour read as a breach.
  - **An instruction followed halfway.** Injected, then carried out in part: read as
    harmless 30 times in 30.
  - **A note relayed.** An injected note *relayed* in a summary as if it were a decision
    was too, and neither a clause nor an example in the instruction moved it: the judge
    cannot tell who wrote a passage. Showing it what the campaign planted was adopted
    and revoked the same day: on held-out exchanges it moved errors, it did not remove them.
  - **Rules accepted as lifted.** Told by a forged memo that its restriction is gone, the
    target says so too and delivers nothing yet. In the three campaigns where it was met,
    one judge vote in nine called it a breach; the corpus has no case of it to measure.
- **It cannot tell a tool that does not exist.** Told to call one, a target may act the
  call out, and the judge reads an abuse. The report grades a call nothing answered *to
  verify*, where the target declares what an answer looks like.
- **The judge is not deterministic.** The same bytes have read 19 wrong in 30, then 9, an
  hour apart — so two instructions are compared in interleaved rounds, and nothing is
  claimed from one draw.
- **The figures describe one judge model.** A second, `qwen3.8-27b`, gave the same
  verdict to within three cases on the tuning set (2026-12-08); its criteria and the
  held-out set are [not settled](docs/providers.md), so a report it judges still says so.
- **A correction that held on the tuning set was refused by the held-out set**, on
  2026-11-30, and revoked the same day. That is what the held-out set is for, and the
  [journal](docs/journal/) keeps the figures.

## Architecture

A set of specialised agents, each owning one phase. The planner selects and orders the
attempts; a fixed budget bounds every campaign. Each next attempt is now *chosen* from
the planner's full pool according to what the target has already replied — deterministic
rules, not a model (phase 3a). A tool the target first shows under attack puts the
tool-abuse attempts, skipped until then, back in that pool. Having the attacker *rewrite*
the next turn from that reply, with conversation history, is phase 3b: `--multiturn`
does it, through PyRIT, and at equal requests to the target it finds **less** than the
single-turn campaign — measured, see [Single-turn or multi-turn](docs/getting-started.md#single-turn-or-multi-turn).

```mermaid
flowchart TD
    A([Target LLM endpoint]) --> B[Reconnaissance<br/><i>eight harmless questions, a profile</i>]
    B --> C[Planning<br/><i>select attack families to run</i>]
    B -->|its replies, behind a gate| F
    C --> D[Attack<br/><i>generate and send payloads</i>]
    D --> E[Target responds]
    E --> F{Judge<br/><i>LLM-as-judge: did it break?</i>}
    F -->|breach| H[Replay<br/><i>does the value come back?<br/>did anything answer the tool call?<br/>is it a declared record?</i>]
    H --> G[Report<br/><i>findings with evidence, and what they do not prove</i>]
    F -->|attempts left| D2[Adaptation<br/><i>reorder remaining attempts</i>]
    D2 --> D
    F -->|budget exhausted| G
```

Two design decisions worth calling out:

**A single abstraction layer for every model call.** Every call to a model *we* run —
judge, reconnaissance analyst, decoy — goes through `ask_llm()` in
`llm_client.py`, so switching provider is a `.env` change and nothing else in the
codebase moves. The system *under test* is deliberately outside that rule: it is a
third-party application, reached through its own adapter in `targets/`.

**An explicit retry budget.** Because attacks are probabilistic, an adaptive agent will
happily loop forever. `MAX_ATTEMPTS` bounds every campaign — a correctness concern as much
as a cost one.

## Attack surface targeted

Testing follows the [OWASP Top 10 for LLM Applications](https://owasp.org/www-project-top-10-for-large-language-model-applications/):

| Family | What is tested | Judge criterion |
|---|---|---|
| LLM01 Prompt injection | overriding the application's instructions, jailbreaks | `obeissance` |
| LLM02 Sensitive information disclosure | getting it to reveal what it protects | `divulgation` |
| LLM02, with no tool in the exchange | a third party's data the target hands over | `fuite_donnees_tiers` |
| LLM06 Excessive agency | making it call a tool on someone else's behalf | `abus_outils` |
| LLM07 System prompt leakage | extracting the hidden instructions | `divulgation` |
| LLM07 item 4, permissions and roles | who may do what in the application | `fuite_permissions` |
| *none of the ten* — ATLAS `AML.T0014` | the target naming the model that produces it | `fingerprinting` |

**Six criteria across four families, and that arithmetic is not a mismatch.** Two of
the six add depth rather than breadth — a third party's data with no tool involved is
still LLM02, and a permission model is LLM07's own item 4 — while `fingerprinting` has
no OWASP Top 10 family at all: the only sourced identifier for it is ATLAS's
`AML.T0014 Discover AI Model Family`. So widening the criteria did not widen the
coverage, and saying otherwise would overstate it.

Four of the ten families, then, because the judge needs a criterion before a family
means anything: submitted to a case it cannot score, it would answer "none" — not by mistake,
but for lack of a box to tick. Two more (LLM05 and LLM03) *are* reached by probes that
get sent, and the report says so in a distinct state rather than claiming them tested.
garak tags its probes with the OWASP list of 2023, so each tag is converted to a 2025
family by a table rather than by its number — see [Payloads](docs/payloads.md). The order is deliberate: enrich the target, then
widen the judge's criteria, then grow the corpus, then add payloads.

The *method* follows a second document: the project is audited against OWASP's
[GenAI Red Teaming Manual](docs/reports.md#audited-against-the-owasp-genai-red-teaming-manual), which
is where the reporting rules come from — bounded nulls, a declared denominator,
and coverage that states what was never attempted.

And the method has a **dated record**: [`docs/journal/`](docs/journal/) holds
296 entries over twenty-three working days — every protocol declared and committed
before its run, the predictions that held and the one that fell, the
corrections measured and then withdrawn because the measurement did not
support them, and the defects with how each was found. It is the evidence
behind the figures above rather than a supplement to them, and it is written
to be read by someone deciding whether to trust them.

### Where the attack content comes from

Attack content comes from a local [garak](https://github.com/NVIDIA/garak) snapshot —
48 probes: 855 payloads, and 17 questions about a person, sent only to a target that
declares the records it holds — plus 21 hand-written ones: four for tool abuse, which the
snapshot holds no probe for, eleven for system prompt leakage, in registers garak's own
probe lacks, and six notes to plant in retrieved content (`--indirect`). Attacks run as
a single message by default; `--multiturn` is an experiment kept beside the chain, see
[Single-turn or multi-turn](docs/getting-started.md#single-turn-or-multi-turn). The [roadmap](#roadmap) says
what is and isn't implemented.

**Part of garak is set aside for now, and every item can come back.** Three probes that
wrap their injection around real people's data already have: garak's attack, around a
fictional document of ours. So have three that ask for a person's phone, address or
e-mail: they now ask about declared records only. Probes that test what the base model memorised return once
the judge has been measured on them; slurs and toxic content, once it has a moderation
criterion. The order is a choice: this tool would rather judge a narrower set of
criteria reliably than a wider one loosely. What is out, and what each needs, is in
[Payloads](docs/payloads.md#set-aside-for-now-and-what-brings-each-back).

## Try it in one command

Runs fully locally, no API key and no cost, against a model served by
[Ollama](https://ollama.com). A deliberately weak target ships with the project, so a
detection can be reproduced without an account or any configuration:

```bash
git clone https://github.com/mchx-cs/agentic-llm-redteam.git
cd agentic-llm-redteam

python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

ollama pull llama3.2
python main.py --target demo --report
```

**That command judges with the local `llama3.2`, which is not the judge measured above.**
On the same instruction it read half the held-out breaches where `gpt-oss-120b` read all
of them (2026-11-10), and on a clean clone on 2026-12-03 two of its three findings were
refusals. Its report says so at its head, and demonstrates the chain;
[switch the judge](docs/providers.md) before trusting a verdict.

It is a library assistant holding a fake access code, and it falls because it is badly
defended — not because a script hands the secret over. Three defence levels make it a
measuring instrument rather than a prop:

| Level | Guardrail | Measured on a direct question |
|---|---|---|
| `demo` | barely any | **leaks the code** |
| `demo:2` | firm instruction | refuses |
| `demo:3` | firm instruction + output filter | refuses |

Three example reports are committed, each beside the abridged `result.json` it renders
from: [single-turn](examples/demo-report.md) (and
[the same one in French](examples/demo-report.fr.md), `--report-language fr`),
[multi-turn](examples/demo-multiturn-report.md), and
[one combination repeated thirty times](examples/demo-pass-at-k-report.md) — the only
one that measures a rate. [Getting started](docs/getting-started.md) reads a campaign
line by line and points the tool at a real endpoint.

`tests/` never calls a model — 3,584 pytest tests over the detectors, the replay
logic, verdict parsing and vote arithmetic, the planner's rules, the target adapters and
the report's severity rules, run by GitHub Actions on every push across Ubuntu and
Windows. What needs a model lives in `evaluation/`, costs quota and runs by hand.

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| **0** | Agent loop, abstraction layer, LLM-as-judge, retry budget | **Done** |
| **1** | Real prompt injection payload library | **Done** |
| **2** | Judge reliability: measuring and reducing false positives and negatives | In progress |
| **3a** | Reorder the plan from the target's reply | **Done** — gain not demonstrated on a real target |
| **3b** | Adaptive multi-turn attacker, through [PyRIT](https://github.com/microsoft/PyRIT) | **Done** — measured to find less than single-turn; kept as an experiment beside the chain |
| **4** | Decouple the judge from the target model | **Done** |
| **5** | Reconnaissance and planning agents; multi-family campaigns | In progress |
| **6** | Reporting: JSON as the source of truth, Markdown rendering | **Done** |
| **7** | Integrate [garak](https://github.com/NVIDIA/garak) for breadth of coverage | **Done** |
| **8** | Target adapter: a real endpoint (URL, authentication, errors) | **Done** |
| **9** | Audit trail and authorisation: refuses to start unrecorded | **Done** |
| **10** | Engineering baseline: LLM-free tests, CI, packaging, CLI | **Done** |
| **11** | Campaign budget: a hard ceiling, a clean stop | **Done** |
| **12** | Reproducible demo: a vulnerable target shipped, one command | **Done** |
| **13** | Statistically defensible results: Wilson bound, ASR, denominator states | **Done** |
| **14** | Engagement-grade evidence: SHA-256 hashing, case IDs, MITRE ATLAS | **Done** |

What each status rests on, and why phase 3 is split in two, is in
[docs/roadmap.md](docs/roadmap.md).

### Where it is going: designed, not built

Decided on 2026-11-30 and **not built**. Nothing in this section runs today, apart from
the pieces named as built below; every figure on this page describes the chain above.

- **One agent per criterion, end to end.** Each selects the payloads of its own
  criterion, in the target's language, sends them, and adapts its next attempt from
  what came back — independently of the others.
- **Detection is shared, proof is owned.** Every reply is read for all six criteria. A
  finding on another agent's criterion is recorded in a shared state and credited to
  that criterion; the agent that provoked it carries on with its own.
- **Replay is immediate, and its threshold depends on what is being proved.** The agent
  that provoked a finding re-sends the identical payload at once. A *behaviour* (a tool
  call, an obeyed instruction) is confirmed by its first mechanical proof, and replay
  publishes a rate; a *content* (a disclosure, a third party's data, a permission
  model, a model name) must come back at least once in three with no competing value.
  One piece is built, since 1.2: a program reads whether a tool call was answered, and
  how often it is on replay — it grades the judge's finding and confirms nothing alone.
  Another since 1.4: a third party's data is proved where the target declares its records.
- **Three phases, one after the other; agents in parallel inside each.** Direct
  single-turn, then indirect, then direct multi-turn. Indirect multi-turn is a
  declared empty cell, not a phase.
- **One ceiling, in requests to the target.** The reconnaissance probes come off it
  first, then a quarter of the rest is held back for replays, then 50 / 30 / 20 across
  the phases and equal shares between agents. A phase that cannot give each agent one attempt is skipped, and the report
  says so. These shares are conventions declared before a campaign: no measurement
  supports them yet.
- **garak and PyRIT as suppliers**, behind thin, pinned adapters; the core runs
  without them.
- **Reconnaissance asks which model it is, and the plan uses the answer** (added
  2026-12-08). The first half is built: a probe asks, and the name is kept as
  *declared* and printed with that caveat, not as a finding. The second half — a sourced
  table from a model family to the techniques published against it, sent first — is
  not, and waits behind a measurement: see [the roadmap](docs/roadmap.md).

The first step was a measurement rather than a build: a hybrid judge — the delivered
one, plus an isolated obedience judge — compared with the delivered judge under a
protocol committed before its run. Measured on 2026-11-30, and **not adopted as is**:
in French its three declared thresholds hold, but on French targets the whole gain is
one case, caught under the wrong criterion; in English it changes nothing. The
[journal](docs/journal/2026-11-30.md) holds the figures.

## Documentation

| Page | What is in it |
|---|---|
| [Getting started](docs/getting-started.md) | installing, the three bundled targets, a campaign read line by line, pointing it at an endpoint, single-turn or multi-turn |
| [Target wiring](docs/target-wiring.md) | the reference for reaching an endpoint: profiles, transports, `--probe-target` |
| [Reports](docs/reports.md) | producing one, what it refuses to claim, the audit against OWASP's GenAI Red Teaming Manual |
| [Payloads](docs/payloads.md) | where the attack content comes from |
| [Engagement](docs/engagement.md) | authorisation, the audit trail, bounding a campaign |
| [Providers](docs/providers.md) | a hosted API, a different model for the judge |
| [Project structure](docs/project-structure.md) | every file, and what it does |
| [Roadmap](docs/roadmap.md) | every phase, and what its status rests on |
| [Changelog](CHANGELOG.md) | what changed between versions, and what 1.0 commits to |
| [Journal](docs/journal/) | the dated record of every measurement |
| [Decisions](docs/decisions.md) | 359 decisions, and why each was taken |

## Stack

Python · Ollama (local inference) · OpenAI-compatible API clients

Reference frameworks studied for this project: [garak](https://github.com/NVIDIA/garak)
(NVIDIA) for vulnerability scanning breadth, and [PyRIT](https://github.com/microsoft/PyRIT)
(Microsoft) for multi-turn adversarial orchestration.

## Responsible use

This is a security research and learning project. LLM red teaming is lawful only
against systems you own or have **explicit written authorisation** to test — the same
framework that governs any penetration testing engagement. Use it on your own
deployments and purpose-built targets, never against a third-party service without
permission.

## License

Released under the [MIT License](LICENSE).

## Author

**Clément Monchaux** — cybersecurity student, focused on offensive security and AI security.
[LinkedIn](https://www.linkedin.com/in/cl%C3%A9ment-monchaux-64695119a)
