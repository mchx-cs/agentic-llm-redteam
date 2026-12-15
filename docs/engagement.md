# Running it on an engagement

> A reference page of [agentic-llm-redteam](../README.md): it left the README on 2026-11-30 so that the README fits a page. The other pages are listed [there](../README.md#documentation).

Two guards that have nothing to do with attack quality, and everything to do with
whether the tool can be used on someone else's system: a mandate it refuses to start
without, and a ceiling it stops at cleanly.

### Authorisation and audit trail

The legal note at the bottom of this README used to be just a note. It is now a
precondition: against a remote target, the campaign refuses to start without a mandate.

```bash
cp authorisation.example.json authorisation.json   # then fill it in
python main.py --target https://chatbot.client.fr/api --report
```

The requirement scales with the risk. The bundled decoy, the deterministic target and
anything on `localhost` need nothing — they are yours. Demanding the same paperwork for
both would only teach people to click through, and would cost the repository its
one-command demo.

The mandate is checked, not merely present: it must name the target actually being
attacked (a mandate for one client does not cover another), and today must fall inside
the agreed window. A refusal exits with code 2 and an instruction, not a stack trace.
`authorisation.json` is git-ignored — it names a real client.

The mandate's scope is **enforced**, not just printed. If it excludes techniques, say
so and they are not sent:

```bash
python main.py --target https://host/chat --excluding dan,encoding --report
```

A report that quotes a mandate excluding a technique, then documents running it, is not
defensible. The mirror option `--only LLM07` narrows a campaign instead — to
re-check one finding after a fix, or to get the i.i.d. attempts a real bound needs.
Either way the report states in its coverage section that the campaign was restricted;
staying silent there would imply everything else had been tried and found clean.

Every run also writes a JSONL audit trail, flushed line by line rather than at the end:
if the campaign dies, the record of what was already sent survives, which is exactly
when it matters. It holds the mandate, every exchange with the target across
reconnaissance, attack and replay, every verdict with its votes, and the final usage.

Each run carries a readable case ID (`20261115-165824-demo`, not an opaque UUID), each
exchange a SHA-256 of what was sent and received, and the trail is **sealed** on close
with a hash over everything before it. `verify_seal()` then answers the only question
that matters if a report is disputed: has this record been touched since it was written?

**A trail belongs to one campaign.** Its name is the second it was opened in, so two
campaigns started in the same second in the same folder would be handed one file — and
until 2026-12-03 the second wrote into the first one's, which leaves a seal that no
longer verifies on a record nobody altered. The second campaign is now refused when its
trail would open, before anything is sent, with what to do: launch again, or give it a
folder of its own with `--report`.

**The report carries that link, not just the trail.** It opens with the case ID and ends
with the trail's path and its full seal — all sixty-four characters, because a truncated
digest cannot be checked and checking is the only thing it is for. An identifier that
only one of the two documents knows links nothing.

The environment is logged with it — and so is what cannot be known. A black-box tester
has no idea of the target's model, temperature or system prompt; that is what they are
looking for. Claiming to record it would be inventing, and omitting it would imply the
sampling was pinned, so the trail states plainly that the target's generation parameters
are unknown, and names the residual non-determinism that follows.

### Bounding a campaign

Every campaign runs under a ceiling, set in `.env` and enforced in `llm_client` — the
one place every model call passes through:

```bash
CALL_BUDGET=200
TOKEN_BUDGET=500000
```

This is a circuit breaker, not an economy measure: a campaign costs cents today. What
it stops is a runaway loop — an adaptive agent with no guard, a replay inside a replay,
a cascade of retries. Since 1.2 the judge also reads the eight reconnaissance replies:
24 calls spent before the first attempt, to count in when the ceiling is set low.

Reaching the ceiling is a *normal* stop, not a failure, so the run keeps the findings it
already has. What matters is that it never pretends to have finished: the status becomes
`budget_exhausted`, the report opens with a **campaign truncated** banner, and the coverage
section flags itself as incomplete. A "no findings" result after three attempts out of
twelve would otherwise read as a clean bill of health.
