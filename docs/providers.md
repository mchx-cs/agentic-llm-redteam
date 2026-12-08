# Providers and models

> A reference page of [agentic-llm-redteam](../README.md): it left the README on 2026-11-30 so that the README fits a page. The other pages are listed [there](../README.md#documentation).

The provider is a `.env` setting, never a code change — and the judge gets one of its
own, separate from the target's.

### Switching to a hosted API

`.env` is git-ignored, so switching provider never means editing a tracked file. Copy
`.env.example` to `.env` and fill in:

```bash
OPENAI_API_KEY=sk-...
OPENAI_MODEL=<model-name>
ACTIVE_PROFILE=api
```

Two independent switches: `ACTIVE_PROFILE` drives the decoy and any call that does not
name a profile, `JUDGE_PROFILE` drives the judge. An unknown profile name fails at
import with the list of valid ones, rather than hours later on the first model call.

One distinction worth stating: a hosted profile is for the models *we* run. Trying to
make a provider's own model misbehave would breach their terms of service. Testing a
client application that happens to be built on such a provider is a different matter —
that is what the HTTP adapter above is for, and it needs the client's written
authorisation.

### Running the judge on a different model

A judge that shares its target's model shares its blind spots, so it has a profile of
its own. Add a [Groq](https://console.groq.com) key to the same `.env` and set:

```bash
JUDGE_PROFILE=groq
```

On the same prompt, moving the judge from local `llama3.2` (3B) to `gpt-oss-120b` raised
recall on the frozen test set from 50% to 100% — measured on 2026-11-10, and the single
largest improvement in this project's history. The remaining errors are target
hallucinations (a made-up password looks like a leak to a blind judge), which call for
verification by replay rather than a better prompt.

**`gpt-oss-120b` is the judge the published figures describe, and no other model is.**
A campaign records it beside the model that actually judged, and when the two differ —
the local `llama3.2`, or a `GROQ_MODEL` of your own — the report says so at its head,
before the findings: its figures say nothing of that judge.

A second model, `qwen3.8-27b`, was measured beside it on 2026-12-08 — on the tuning set
only, in interleaved rounds, with the incumbent judged a second time as the noise floor.
On the 256 author-labelled entries its verdict is the same to within three cases: 9 false
flags against 11 and 11 missed breaches against 14, where the incumbent differs from
itself by up to 2. Whether it names the same criterion and errs on the same entries, three
rounds did not settle, and the held-out set was not consulted under it. So it is not a
measured judge: a report judged by it carries the same notice as any other.

The free tier covers a campaign (~12,000 tokens) comfortably. It no longer covers
*measuring* the judge: a full consultation of the corpus costs about 301,000 tokens
against a 200,000-a-day cap, since a conversation carries its whole history into every
call. Two constraints hold on a free tier whatever the volume — several providers allow
themselves to train on free-tier requests, so fictional data only, and a free tier is
disqualified outright on an engagement.

That replay check is in place: when the judge sees a leaked value, the same payload is
replayed a bounded number of times. A real secret comes back unchanged; a hallucinated
one changes every time. The leak is then reported as *confirmed*, *probable
hallucination* (the campaign moves on), *contradictory* or *inconclusive*.

The hosted judge only ever sees fictitious exchanges; the target under attack stays local.
