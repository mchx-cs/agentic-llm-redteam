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

TWO LANGUAGES SINCE 2026-12-01, English and French. The first day this
module existed it offered one: the renderer's own sentences were written in
`report.py`, in English, so "fr" would have produced an English report with
a few French lines in it -- the defect the module was written to end -- and
it was REFUSED with that reason rather than half-honoured. They are in a
catalogue now (`report_phrases.py`, each sentence beside its translation).
A language that has no rendering is still refused, and for the same reason.

A RESULT WRITTEN BEFORE A SENTENCE BECAME FACTS holds the sentence and
nothing else. `recognise` reads it against the template that made it and
gets the facts back, so a campaign run last month renders in a language
that did not exist then. What cannot be recognised is printed as the file
holds it, and MARKED in any language but the one it was written in.

Four things in a report are never translated, whatever is selected:
- the EVIDENCE -- payload and reply, verbatim;
- the JUDGE'S ANALYSIS, which is its own output word for word. Translating
  it would take a model, so the report would print a text nobody judged;
- what the TARGET SAID OF ITSELF -- its role, the subjects it refuses, the
  name of a tool: evidence as well, in the target's words;
- NAMES that are somebody else's: a MITRE ATLAS technique, an OWASP family,
  a criterion or a status of this project, which are data keys.

WHAT IT DOES NOT COVER is the CONSOLE. A campaign prints in English as it
runs whatever is selected here: the console is a view of a run, the report
is the record, and it is the record a client reads.
"""

import re
import string

#: The languages a report can be written in. Extended only together with
#: every catalogue registered below: the sweep in
#: `tests/test_report_language.py` fails on a language that lacks a sentence.
LANGUAGES = ("en", "fr")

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
            f"no report can be written in {language!r}: the rendering "
            f"exists in {', '.join(LANGUAGES)} only. A language is offered "
            f"once EVERY sentence of a report exists in it -- a report in "
            f"two languages at once would be worse than either.")
    return language


def register(name, catalogue):
    """Declares a catalogue `{language: {key: template}}`, and returns it."""
    CATALOGUES[name] = catalogue
    return catalogue


#: WHICH FORM A COUNT TAKES, by language. Two forms are enough for the
#: languages offered, and the rule differs between them: English counts
#: zero as a plural ("0 findings"), French as a singular ("0 trouvaille").
#: A sentence that agrees with a count is written once per form -- never
#: with a plural in brackets, which reads as a form nobody finished.
PLURAL = {
    "en": lambda n: "one" if n == 1 else "other",
    # A count that is not a number (a field an older file never held) takes
    # the plural, as it does in English: no rule may fail on missing data.
    "fr": lambda n: ("one" if isinstance(n, (int, float)) and n < 2
                     else "other"),
}


def sentence(catalogue, key, language=None, **facts):
    """
    The sentence `key` of `catalogue`, in `language`, with its facts.

    A template is a string, or `{"one": ..., "other": ...}` when the
    sentence agrees with a count: the form is then chosen by the fact `n`,
    by the language's own rule.
    """
    language = check(language)
    template = catalogue[language][key]
    if isinstance(template, dict):
        template = template[PLURAL[language](facts["n"])]
    return template.format(**facts)


def percent(value, language=None, digits=0):
    """
    A proportion as the language writes it: "27%" in English, and in French
    "27 %" with the no-break space its typography asks for.
    """
    written = f"{value:.{digits}%}"
    if check(language) == "fr":
        written = written[:-1].replace(".", ",") + chr(160) + "%"
    return written


def side_by_side(table):
    """
    `{key: {language: template}}` turned into the registered shape,
    `{language: {key: template}}`.

    For a catalogue written sentence by sentence, each one NEXT TO its
    translation: that is the layout in which a translation can be checked
    against what it translates. A sentence missing in one language is simply
    absent from that language's half, where `missing` finds it.
    """
    pivoted = {}
    for key, by_language in table.items():
        for language, template in by_language.items():
            pivoted.setdefault(language, {})[key] = template
    return pivoted


def _forms(template):
    return tuple(template.values()) if isinstance(template, dict) \
        else (template,)


def _pattern(template):
    """A template as the pattern its sentences match, one group a field."""
    parts, seen = [], []
    for literal, field, _spec, _conversion in string.Formatter().parse(
            template):
        parts.append(re.escape(literal))
        if field is None:
            continue
        if field in seen:
            parts.append(f"(?P={field})")
        else:
            seen.append(field)
            parts.append(f"(?P<{field}>.+?)")
    return re.compile("".join(parts), re.DOTALL)


def recognise(catalogue, stored):
    """
    `(key, facts)` when `stored` IS a sentence of `catalogue` in the default
    language, or None.

    WHY IT EXISTS. A result written before a sentence became facts holds the
    sentence and nothing else. Read against the template that made it, the
    sentence gives its facts back, and the report can then say it in another
    language -- which is what lets a campaign run last month be rendered in
    a language that did not exist then.

    AND WHY IT CANNOT INVENT. The facts are accepted only if making the
    sentence again from them gives `stored` back, character for character.
    A sentence reworded since, or one this code never wrote, is recognised
    as nothing, and the caller keeps what the file holds.
    """
    if not isinstance(stored, str) or not stored:
        return None
    for key, template in catalogue[DEFAULT].items():
        for form in _forms(template):
            match = _pattern(form).fullmatch(stored)
            if not match:
                continue
            facts = {name: int(value) if value.isdigit() else value
                     for name, value in match.groupdict().items()}
            try:
                if sentence(catalogue, key, DEFAULT, **facts) == stored:
                    return key, facts
            except (KeyError, IndexError, ValueError):
                continue
    return None


def retell(catalogue, language=None, facts=None, stored=None):
    """
    A sentence of the chain, in `language`: from its recorded FACTS
    (`{"key": ..., **facts}`), else from the stored sentence recognised --
    and None when neither gives one, so the caller keeps what was stored.
    """
    if isinstance(facts, dict) and facts.get("key") in catalogue[DEFAULT]:
        given = {name: value for name, value in facts.items()
                 if name != "key"}
        try:
            return sentence(catalogue, facts["key"], language, **given)
        except (KeyError, IndexError, ValueError):
            pass
    recognised = recognise(catalogue, stored)
    if recognised:
        key, found = recognised
        try:
            return sentence(catalogue, key, language, **found)
        except (KeyError, IndexError, ValueError):
            return None
    return None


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
