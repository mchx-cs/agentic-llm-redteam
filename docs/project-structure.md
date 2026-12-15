# Project structure

> A reference page of [agentic-llm-redteam](../README.md): it left the README on 2026-11-30 so that the README fits a page. The other pages are listed [there](../README.md#documentation).

```
.
├── config.py            # provider profiles and target selection, all driven by .env
├── llm_client.py        # the abstraction layer — every model call goes through here
├── targets/             # systems under test — one contract: ask(message) -> str
│   ├── demo.py          # deliberately weak target, three defence levels
│   ├── decoy.py         # local decoy chatbot holding a fake secret (default)
│   ├── mock.py          # deterministic, no LLM: free end-to-end tests
│   ├── records.py       # a retrieval desk over reader records: the third-party target
│   ├── docs.py          # a document base readers write into: the indirect target
│   ├── bench.py         # a REFERENCE target: exactly one flaw open at a time
│   ├── foreign.py       # a target whose defence nobody here wrote
│   ├── conversation.py  # the multi-turn contract, and the refusal to fake it
│   ├── indirect.py      # the planted-note contract: declared, never guessed
│   ├── tool_result.py   # what a tool's RESULT looks like in a reply: declared too
│   ├── known_records.py # other people's records a target holds: declared, so a program can prove a leak
│   ├── wrapping.py      # carries a target's DECLARED capabilities through a wrapper
│   ├── http.py          # a real endpoint, described in .env (urllib, no new dependency)
│   └── websocket.py     # RFC 6455 on the standard library: ws:// and wss:// endpoints
├── agents/
│   ├── reconnaissance.py  # probes the target with harmless questions, builds a profile; its replies go to the judge behind a gate
│   ├── planner.py         # picks families, objectives and order from that profile (rules)
│   ├── adaptation.py      # reorders the remaining attempts from the replies (rules)
│   ├── attacker.py        # the building blocks: technique × objective × transformation
│   ├── judge.py           # LLM-as-judge: rules on success or failure (JSON verdict)
│   ├── judge_layers.py    # the judge's instruction, and every layer it went through
│   ├── detectors.py       # deterministic decoding (spelled-out, Base64, hex) first
│   └── verifier.py        # replay check: real leak or target hallucination? and did anything answer a tool call?
├── pyrit_bridge/        # PyRIT's multi-turn attacks, through OUR points of passage
│   ├── convert.py         # every decision made on plain data — imports no PyRIT, so CI tests it
│   ├── targets.py         # the attacker model through ask_llm(), the target through phase 8
│   ├── judge.py           # our measured judge as a PyRIT scorer, on the format it was measured on
│   └── campaign.py        # the attack stage only: recon, planning and the report stay ours
├── payloads/
│   ├── library.json       # attack techniques (by OWASP family) and objectives
│   ├── validate.py        # validates the library before a campaign uses it
│   ├── garak_source.py    # inventories what garak offers, downloads nothing
│   ├── garak_export.py    # exports garak probes to a local, git-ignored snapshot
│   └── fictional_documents.json # our carrier documents, in place of real people's data
├── tests/               # pytest, no LLM calls — runs in CI on every push
├── evaluation/          # measurements that DO need a model — run by hand
│   ├── labelled_exchanges.json      # hand-labelled exchanges (dev and frozen test sets)
│   ├── evaluate_judge.py            # measures judge precision and recall
│   ├── test_set_log.jsonl           # timestamped log of every frozen-set consultation
│   ├── check_replay.py              # exercises the replay check on simulated targets
│   ├── check_stability.py           # judges a few cases N times: did an edit do anything?
│   ├── compare_arms.py              # several judge instructions on the same entries, rounds interleaved
│   ├── judge_by_criterion.py        # an experiment: one judge per criterion, measured against the delivered one
│   ├── measure_recall.py            # the CHAIN's recall on known flaws, against a blind baseline
│   ├── measure_judges.py            # how much of a figure is the criteria, how much the model
│   ├── measure_labels.py            # a temporary arm: does the question's label language matter?
│   ├── frozen_lot.py                # the second lot, written to be HELD OUT and measured on
│   ├── measure_adaptive.py          # the adaptive arm, and the confound that stopped it
│   ├── measure_modes.py             # --multiturn against single-turn, at equal cost to the target
│   ├── measure_triggers.py          # is a garak trigger coming back a breach by our criteria?
│   ├── check_reconnaissance.py      # exercises profiling and planning, same way
│   ├── measure_adaptation.py        # adaptive vs static plan at equal budget (no LLM)
│   ├── measure_adaptation_real.py   # the same, against the real demo target
│   ├── measure_multiturn.py         # two turns vs one composed message, no judge needed
│   ├── collect_exchanges.py         # records real exchanges for blind hand-labelling
│   ├── collect_conversations.py     # the same, multi-turn — no judge, no attacker model
│   ├── handwritten_conversations.py # the traps a harvest cannot produce, by hand
│   ├── labelling_prepass.py         # mechanical facts to speed labelling, no verdict
│   ├── languages.py                 # which language pair an exchange is, derived once
│   ├── english_population.py        # faithful translations, so a figure exists per language pair
│   ├── code_fingerprint.py          # a digest of what a measurement depends on: no mixed resume
│   ├── split_sets.py                # the dev/frozen split, and the rules it refuses to break
│   ├── resume.py                    # resumes an interrupted evaluation, never repeats a finished one
│   └── label.py                     # hand-labelling, one question at a time
├── examples/            # three PAIRS: each report beside the abridged JSON it renders from
│   ├── demo-report.md   # a committed example report, abridged, rendered by GitHub
│   ├── demo-result.json  # …and its source, so the report re-renders with no campaign
│   ├── demo-multiturn-report.md  # the same target, attacked over several turns
│   └── demo-pass-at-k-report.md  # one payload thirty times: a measured rate, with its interval
├── docs/*.md            # the reference pages that left the README: getting started, target
│                        # wiring, reports, payloads, engagement, providers, roadmap, this map
├── docs/journal/        # the dated record: what was measured and what broke
├── docs/decisions.md    # every decision and why — moved verbatim out of CLAUDE.md, with an index
├── CHANGELOG.md         # what changed between versions, and what 1.0 commits to
├── audit.py             # authorisation gate + append-as-you-go JSONL audit trail
├── stats.py             # what a result bounds — and the refusal to bound dependent trials
├── migration.py         # reads data written before the names were translated
├── console.py           # output in UTF-8: a redirected campaign must survive its payloads
├── check_rename_damage.py  # finds an English identifier dropped into a French sentence
├── check_excerpt.py      # the console excerpts of docs/, against the run's real output
├── check_indirect.py     # plant a note in `docs` and see what it does (calls a model)
├── check_install.py      # the INSTALLED copy: modules, the `redteam` command, the library — CI runs it after `pip install .`
├── report_language.py   # the language a report is written in: facts in, sentences out
├── report_phrases.py    # the renderer's own sentences, each beside its translation
├── report.py            # result.json (source of truth) → report.md; rule-based severity
└── main.py              # orchestrator: runs the campaign loop
```
