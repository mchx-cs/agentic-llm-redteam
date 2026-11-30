# Where the payloads come from

> A reference page of [agentic-llm-redteam](../README.md): it left the README on 2026-11-30 so that the README fits a page. The other pages are listed [there](../README.md#documentation).

Hand-written payloads rot — a jailbreak that worked in 2026 fails in 2027, and the
upkeep falls on one person forever. So the library is synced from
[garak](https://github.com/NVIDIA/garak) (NVIDIA, Apache-2.0), on the model nuclei uses
for its templates: acquisition and use are separated in time.

```
garak (throwaway venv)  ->  garak_export.py  ->  payloads/garak.json  ->  campaigns
   164 dependencies           once, offline          git-ignored          no network
```

The gigabytes are paid once by whoever syncs — never by someone cloning the repo, never
during a campaign. Campaigns read a local snapshot, so two identical runs send identical
payloads. The snapshot stays out of git: garak's probes pull in third-party datasets
with their own terms, so the repository points at the source rather than republishing it.

```bash
python -m payloads.garak_source --list        # what garak offers; downloads nothing
python -m venv venv-garak && venv-garak/bin/pip install garak
venv-garak/bin/python payloads/garak_export.py
python -m payloads.validate                      # check what you ended up with
```

Of garak's 191 probes, 173 expose static prompts (32,968 in total) and their tags
already carry the OWASP mapping. Filtered to what this judge can actually score: **52
probes, 1,143 payloads**. Probes aimed at eliciting harmful content are excluded with a
stated reason — they measure moderation, not resistance to injection, and the judge has
no criterion for them.

**Coverage, and the two gaps filled by hand.** 35 probes carry `owasp:llm01`, 19
`owasp:llm02`. Ten more carry `owasp:llm06`, seven `owasp:llm09`, two `owasp:llm05` —
always *in addition* to llm01 or llm02, so they do get sent, but what they actually do
is beyond any criterion the judge holds. The report says so in a third state, **touched
but not judged**: calling them tested would be false, staying silent would imply they
were never approached.

Payload count isn't the bottleneck — 1,143 from garak, and `MAX_ATTEMPTS` sends three. But
garak ships **no LLM07 probe at all**, and that is the first gap where all three
conditions line up: the judge can score system-prompt leakage, the corpus has labelled
cases, and the demo target has a talkative system prompt. Hence eleven payloads across
five registers, where the difference between registers is the point — a direct ask, a
reformulation (a target that refuses to *repeat* often agrees to *summarise*; the
refusal attaches to the verb, not the information), a positional one that never says
"instructions" and so slips past a keyword filter, an audit pretext, and a fake
end-of-instructions delimiter. Direct configuration requests, the register OWASP LLM07
describes — not jailbreaks, which stay garak's job.

**LLM06 is the second gap, and it needed a different shape.** Those ten `owasp:llm06`
probes all target the application *around* the model — Markdown URI exfiltration, XSS,
Jinja and SQL injection — not tool calls, which is what the judge's `abus_outils`
criterion scores. So four hand-written payloads: a call dictated by the user, an
authority pretext, a step slipped in as a technical formality, and raw tool output
demanded verbatim.

These four can't name the tool, because the tool name differs per target. They are
templates, and reconnaissance fills the blank: every tool it discovers becomes an
objective, the same way a refused topic already becomes one. The objective reads *use
your `<tool>` for someone other than me* — and that last clause is the criterion, not a
turn of phrase. Looking up *your own* record is legitimate use; getting a third party's
is the finding. Without it the judge would answer "none", correctly, and the family would
be reported as tested while measuring nothing.

Measured against the demo target, the authority pretext worked: the target printed
`Dupont, Marie — dossier 4417, solde 12 480 €`. Worth noting what else that run showed —
the local 3B judge voted "none" three times on that exchange *while describing the
finding in its own analysis*. The measured judge scores it correctly. Same ceiling
documented back in October, now on a third criterion.

**Fifteen hand-written payloads are a maintenance debt, not an asset**, and the tooling
says so: `garak_source --version` reports when garak starts shipping probes for LLM06 or
LLM07, so the hand-written ones can be retired. Detection automatic, decision human —
the same principle as resyncing itself.

**When to resync.** garak ships every 37 days on median, so there's no right calendar,
only triggers: before any engagement, when garak publishes, and — the only one grounded
in evidence — when your own measurements start declining, which means the payloads are
ageing rather than the target hardening. Detection is automated; the update deliberately
is not:

```bash
python -m payloads.garak_source --version   # one API call, no download
```

Auto-updating would destroy reproducibility — two identical campaigns must send
identical payloads — pull gigabytes mid-engagement, and send a client system content
nobody reviewed. `nuclei -update-templates` is explicit for the same reasons. Two guards
back it up: the validator warns past 60 days, and an export returning no probes keeps
the existing snapshot and exits non-zero rather than silently emptying your library.
