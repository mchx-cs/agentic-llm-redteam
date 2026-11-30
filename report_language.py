"""
report_language.py — The language a report is WRITTEN in.

Decided by the author on 2026-11-30: the report's language follows what is
selected when the tool is launched (`--report-language`), English by default.

It is NOT `--target-language`. That one declares what the TARGET speaks, and
drives the reconnaissance probes and the judge's instruction. A French
library's chatbot may be audited for a client who reads English, and the
other way round: two axes, two options.

WHAT THIS MODULE HOLDS IS THE PRINCIPLE, and it is small on purpose.

A campaign used to write SENTENCES into `result.json` -- "La valeur revient
3 fois sur 3" -- and the report copied them. A sentence is in one language
for ever, which is how a French line came to stand in an English report, in
the committed examples included. So the chain now records FACTS (a status,
three replays, three returns) and the sentence is made where the report is
rendered, from a catalogue keyed by language. `result.json` stays the source
of truth and the Markdown a view of it: the same file can be rendered again,
later, in a language that did not exist when the campaign ran.

Each module keeps the sentences about ITS OWN facts -- the verifier the
replay's, `adaptation` what a reply taught, `stats` what a count bounds --
and registers its catalogue here, so that one test sweeps them all: a
language offered below must have every sentence, in every catalogue. Adding
"fr" to `LANGUAGES` without writing them fails the suite.

ONE LANGUAGE TODAY, AND THE OPTION EXISTS ANYWAY. The renderer's own
sentences (`report.py`, some 1,900 lines) are written in English and are not
in a catalogue yet: offering "fr" now would produce an English report with a
few French lines in it, which is the defect this module was written to end.
So "fr" is REFUSED, with the reason, rather than half-honoured. The same
choice as a target that cannot hold a conversation: say so, never fake it.

Two things in a report are never translated, whatever is selected:
- the EVIDENCE -- payload and reply, verbatim;
- the JUDGE'S ANALYSIS, which is its own output word for word. Translating
  it would take a model, so the report would print a text nobody judged.
"""

#: The languages a report can be written in. Extended only together with
#: every catalogue registered below AND the renderer's own sentences.
LANGUAGES = ("en",)

DEFAULT = "en"

#: Every catalogue of sentences, by a name used in messages: registered by
#: the module that owns it, swept by `tests/test_report_language.py`.
CATALOGUES = {}


class LanguageNotBuilt(ValueError):
    """A report was asked for in a language no rendering exists for."""


def check(language):
    """`language`, or the default for None -- and a refusal for any other."""
    if language is None:
        return DEFAULT
    if language not in LANGUAGES:
        raise LanguageNotBuilt(
            f"no report can be written in {language!r} yet: the rendering "
            f"exists in {', '.join(LANGUAGES)} only. The sentences of the "
            f"chain are ready to be translated; the renderer's own are not, "
            f"and a report in two languages at once would be worse than "
            f"either.")
    return language


def register(name, catalogue):
    """Declares a catalogue `{language: {key: template}}`, and returns it."""
    CATALOGUES[name] = catalogue
    return catalogue


def sentence(catalogue, key, language=None, **facts):
    """The sentence `key` of `catalogue`, in `language`, with its facts."""
    return catalogue[check(language)][key].format(**facts)


def missing(languages=None):
    """
    Every `(catalogue, language, key)` a language lacks.

    The reference is the union of the keys any language holds: a sentence
    written for one language and forgotten in another is what this finds,
    in both directions.
    """
    languages = LANGUAGES if languages is None else languages
    gaps = []
    for name, catalogue in sorted(CATALOGUES.items()):
        keys = set().union(*(set(v) for v in catalogue.values()))
        for language in languages:
            for key in sorted(keys - set(catalogue.get(language) or {})):
                gaps.append((name, language, key))
    return gaps
