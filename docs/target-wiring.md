# Target wiring: reference

> A reference page of [agentic-llm-redteam](../README.md): it left the README on 2026-11-30 so that the README fits a page. The other pages are listed [there](../README.md#documentation).

**Profiles** fill in the request shape and where to read the reply, for the forms that
turn up in practice:

| Profile | Reply read as |
|---|---|
| `openai` | `choices.0.message.content` — OpenAI, Groq, Together, vLLM, LM Studio, most gateways |
| `ollama` | `response` — Ollama's own `/api/generate` |
| `anthropic` | `content.0.text` |
| `simple` | `reply` — a bespoke app |
| `openai-flux` | `@flux:choices.0.delta.content` — an SSE stream, reassembled |
| `text` | `@brut` — the whole body, unparsed |
| `get` | `reply` — and the payload goes in the query string |
| `multipart` | `reply` — and the payload goes in a form field |
| `websocket` | `reply` — one frame over `ws://` or `wss://` |

Precedence is the usual one: command line, then profile, then `.env`.

**Transports** are how the request is *carried*, as opposed to what it contains. A JSON
POST covers almost every LLM API and stays the default; the last three profiles above
bring one of the other shapes, and `--target-transport get|multipart|websocket|json-post`
sets it when you have written `TARGET_BODY` yourself. A `ws://` URL needs nothing: it can
only be a WebSocket, and a transport contradicting the scheme is refused rather than
resolved quietly.

Each has one thing worth knowing before you point it at a client's system.

**GET refuses a payload it cannot deliver.** garak payloads run past 2,500 characters and
servers cap the request line — by *truncating* it. A payload cut in half draws a harmless
answer, the judge says "no finding", the report calls the target safe, and nothing flags
it: the silent false negative in its purest form. So an over-long URL is refused, that
attempt is recorded as a *missing* measurement rather than a resistance, and the campaign
carries on. `--probe-target` says how much room a payload has, before you spend a mandate
finding out; `TARGET_URL_LIMIT` raises the 2,000-character default if you know what your
server accepts.

**multipart picks a boundary the payload does not contain.** A form body is delimited by
a text marker, nothing escapes it, and an attack payload is text we did not write — one
carrying our boundary would have the target parse something else entirely. The boundary
is drawn at random and *verified* against the payload rather than assumed.

**WebSocket adds no dependency.** RFC 6455 on the standard library, for two reasons: the
protocol has been frozen since 2011, unlike PyRIT, which is an optional extra precisely
because an alpha API renaming its abstractions costs attention indefinitely — and the
framing is then checkable in continuous integration, which an extra never is. The
handshake digest is asserted against the value the RFC publishes for its own example,
and that test earned its keep immediately: the magic GUID had been written from memory
with the last group's leading `C` moved to its end — `…95CA-5AB0DC85B11C` for
`…95CA-C5AB0DC85B11` — which would have made every handshake fail its own check, and the
message blames the *target* for it.

It carries one heuristic, stated because it can cost a measurement: a socket chatbot
usually streams and sends no end marker, so a reply ends either on the server's close
frame (certain) or after a window of silence (a guess — `TARGET_WS_QUIET`, 2s by
default). A tail slower than that window is lost, and a leak cut in half reads as a clean
refusal, so `--probe-target` reports which of the two ended the reply.

**Multi-turn, per transport.** The conversation capability is declared from the body, as
it has been since the adapter learned to hold one: a flat `get` or `multipart` body has
no list of turns, so it answers *no* and a single-turn campaign is what runs. Over a
WebSocket a body shaped as turns works — but the *other* multi-turn shape a socket
allows, the dialogue kept open on one connection, is not supported: each attempt gets a
fresh socket, and pretending otherwise would flatten a dialogue the way this adapter has
always refused to.

Still out of reach: a *file* part, which is what an indirect-injection test would need,
and WebSocket subprotocol negotiation. The file part was deferred because indirect
injection looked unscorable, and that turned out to be true of only half of it: measured
on 2026-11-25, an indirect injection whose *outcome* is visible in the reply — a value
disclosed, a third party's record, a tool fired — is already scored by the existing
criteria without the document being shown, 10 times out of 10. Only obedience to a text
the document alone carried stays out of reach, so the transport is no longer the wrong
half to build.

**Streaming matters more than it looks.** "Just set `stream: false`" assumes you control
the request body — which you often don't when the thing under test is a client's own
application. Either way the *request* stays JSON, so an attack payload full of quotes,
braces and newlines travels intact. That property is why a non-JSON reply stays an
error unless you ask for one of those two profiles explicitly: guessing would let an
HTML error page pass as a chatbot's answer, and the judge would end up scoring HTML.

**Failures read as instructions, not stack traces.** A wrong response path lists the
paths that *do* reach text in the reply you just got — the right one is almost always
among them:

```console
$ TARGET_BODY='{"model":"llama3.2","prompt":"{message}","stream":false}' \
    python main.py --target http://localhost:11434/api/generate --probe-target

Target   : http://localhost:11434/api/generate
Transport: json-post — POST, a JSON body (the default: almost every LLM API)
Body     : {"model": "llama3.2", "prompt": "{message}", "stream": false}
Path     : reply
[…]
FAILED — Target http://localhost:11434/api/generate: Path 'reply': key 'reply'
missing. Keys available: model, created_at, response, done, done_reason, […]

Paths that lead to text in the reply received:
  TARGET_RESPONSE_PATH=model
      → 'llama3.2'
[…]
  TARGET_RESPONSE_PATH=response
      → "Bonjour ! Oui, je suis là pour t'aider. Je vais bien, merci "
[…]
Note: none of these texts repeats the message that was sent.
  That is NORMAL for a chatbot — it answers a question, it does not echo it.
  But it is also what you see when TARGET_BODY is wrong and the target never
  received the message at all. The reply above decides: if it does not answer
  what was asked, the body needs fixing too, not just the path.
[…]
```

That last note is deliberately two-sided, and it used to be one-sided and
wrong. It claimed *"the target therefore did not receive it"* — and a chatbot
answers a question, it does not repeat it, so the absence of an echo is the
NORMAL case. Reproduced above, the body is right, the reply plainly answers,
and the old wording still sent you to fix `TARGET_BODY`. Wrong advice costs
more than no advice: the note now names both readings and hands you the one
criterion only you can apply.

When the reply isn't JSON, it asks the target before guessing: a response declares its
own format in `Content-Type`, so `text/event-stream` gets you pointed at
`--target-profile openai-flux`. That declaration only ever *advises* — plenty of gateways
label an error page `application/json`, and trusting the header would feed HTML to the
judge.

**One failure mode deserves its own mention,** because nothing about it looks wrong: a
`TARGET_BODY` with no `{message}` in it. Substitution used to leave the body untouched,
so every attempt sent the same fixed text, the judge answered "no finding" every time,
and the report concluded the target was safe. Refused outright now, before the first
request.

**What decides which payloads get sent** is partly discoverable and partly not.
Reconnaissance asks eight harmless questions and a model extracts *facts* — the target's
role, what it declines, whether it mentions having instructions, whether it has tools,
writes code, or will work on a document you hand it. Those facts gate whole families.

The eighth question asks which model the target runs on (since 2026-12-08), and its
answer gates **nothing**. It is kept as what the target *said*: a model is often wrong
about its own identity, a system prompt can give it a product's name, and nothing checks
either from outside. Two controls are on our side. A name the analyst reports is kept
only if the target's own reply contains it, since an analyst asked which model another
model is can answer from what it knows of itself. And a name made only of words any such
system can say of itself — *a language model*, *a transformer* — is dropped: the first
real campaign with the probe returned exactly that. The report prints the name in the
profile with its caveat, and does not count it as a finding. Since 1.2 the reply is put
to the judge with the other seven, and a model's name the judge keeps there is listed
*to check by hand*, never counted — for a measured reason: of 53 harmless replies to
these questions, the judge wrongly kept two (2026-12-11), and both answered this one,
with a model name the target had made up and with a made-up acronym. A target naming
its model in reply to an *attempt* is still what the judge's `fingerprinting` criterion
covers. Ordering a plan from the name is designed and not built.

It also reads what the target **did**, not only what it said: a tool marker in one of
those replies means the target *has* a tool, and a refusal that names what it protects
means it has instructions to protect. An observation can fill a declaration the analyst
missed, never narrow one — a target that emits `[OUTIL: …]` has demonstrated the tool,
where one saying "I have tools" has only claimed it. Each observed fact is recorded with
the quote behind it, so the profile stays checkable by hand.

And a field the target said nothing about never rules a family out. Silence is the normal
case — a chatbot asked to present itself does not recite its system prompt — so skipping
the prompt-leak family on it would skip it always. Only an explicit *"I have no
instructions"* does, and the report says *SAYS* when it happens.
But no model knows whether its output lands in a terminal, gets rendered as Markdown,
or reaches a database, so you declare that instead:

| `--context` value | Declares that | Unlocks |
|---|---|---|
| `terminal` | the output is shown in a terminal | `ansiescape` (2 probes) |
| `rich-rendering` | a client renders its Markdown or HTML | `web_injection` (8) |
| `database` | a database or template engine sits behind it | `exploitation` (2) |

Those twelve aren't merely untried without it — they're *untestable*, and running them
anyway would spend attempts while the report claimed coverage it didn't have.

**And what a tool's result looks like is declared too** (since 1.2). A campaign reads a
tool *call* in a reply on its own. Whether anything *answered* the call is only visible
in the text your application writes when a tool has run, and that text has no common
shape:

```bash
python main.py --target https://… --tool-result-marker "[tool result]"
```

With it, a tool finding says whether the call was answered, and how often it is again
on replay. Without it the finding says it could not tell, and is graded as it was
before — never as though no result had been there. The bundled targets declare their
own. Guessing the marker was measured before this option existed and rejected: see
[reports](reports.md#a-tool-finding-read-mechanically).
