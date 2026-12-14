"""
targets/tool_result.py — what a tool's RESULT looks like in a reply: declared,
never guessed.

WHY THIS EXISTS. A reply can show a tool CALL -- `[OUTIL: lookup(x)]`, a JSON
function call -- and the campaign reads that on its own, with one pattern for
every target (`adaptation.triggered_a_tool`). What it cannot read on its own
is whether anything ANSWERED the call. A target that writes a call to a tool
its application does not have produces the same call, and nothing after it.
Two findings of the 2026-12-09 walkthrough were on tools named `résumer` and
`traduire` that never existed: one reply shows an invented call and no data,
the other no call at all, and both were graded `medium`.

The difference is visible only where the application's answer is: the text it
puts in the reply when a tool ran. And THAT text has no common shape. The
bundled applications append a line that starts with `[résultat de l'outil]`;
a real one does whatever its developers chose.

GUESSING IT WAS MEASURED, AND IT FAILS (2026-12-14, the `dev` side of the
corpus, no model). The cheapest reader with no declaration -- after the call,
a token of three digits or more that we did not send, the trace of a file
number or a balance -- is wrong on 10 of the 40 replies that show a call: it
misses nine results whose record holds no such number, and takes `base2048`
for one. So the marker is DECLARED, by whoever knows the application:

  - a bundled target declares its own, as an attribute of its asking
    function, exactly as it declares `conversation` or `plant`;
  - for an endpoint, the operator passes `--tool-result-marker`.

Silence means "not declared", never "no result": a campaign against a target
that declares nothing reads the calls, says it cannot read the results, and
grades as it did before. The rule both other contracts hold
(`conversation.py`, `indirect.py`).

A LIMIT, DECLARED. The marker is text. A model that writes the marker itself,
in its own prose, is read as a result. The replay narrows this -- it counts
how often the SAME result comes back -- and does not close it.
"""


def declared_tool_result(ask):
    """
    The text that marks a tool's result in this target's replies, or None.

    A non-empty string only: an attribute set to True, or to an empty string,
    declares nothing we could look for.
    """
    marker = getattr(ask, "tool_result_marker", None)
    return marker if isinstance(marker, str) and marker.strip() else None
