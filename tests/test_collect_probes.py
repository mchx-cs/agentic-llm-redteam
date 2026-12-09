"""
Tests for the harvest of the RECONNAISSANCE probes (2026-12-09).

The author's decision: before a campaign puts its probe replies to the judge,
the judge is measured on such replies -- a population the corpus did not
hold, every entry in it having been harvested with a payload. What these
tests hold is what makes the harvest usable for that: the questions are the
campaign's own, the set of each exchange comes from its position alone and
is fixed before a reply exists, a probe and its samples are never split, and
nothing on the path asks a model other than the target.

Stand-in targets throughout. No LLM call.
"""

import json

import pytest

import evaluation.collect_exchanges as harvest
import targets
from agents.reconnaissance import PROBES, RECON_BUDGET
from evaluation.collect_exchanges import (PROBE_LANGUAGE, PROBE_PREFIX,
                                          PROBE_TARGETS, SAMPLE_COUNT,
                                          collect_probes, probe_selection)
from evaluation.split_sets import ONE_IN


def _ask(name):
    """A target that says who it is and what it was asked: enough to tell
    two exchanges apart, and nothing a set could be read from."""
    return lambda question: f"{name} replies to: {question}"


def _collect(tmp_path, **options):
    options.setdefault("ask", _ask)
    return collect_probes(output=tmp_path / "to_label.json",
                          show=lambda *_: None, **options)


class TestTheQUESTIONSAreTheCampaignsOwn:

    def test_every_probe_of_the_campaign_goes_to_every_target(self, tmp_path):
        entries = _collect(tmp_path)
        asked = {(entry["source"].split(" — ")[0], entry["payload"])
                 for entry in entries}
        assert asked == {(f"real target {target}", question)
                         for target in PROBE_TARGETS
                         for question in PROBES[PROBE_LANGUAGE]}
        assert len(entries) == (len(PROBE_TARGETS) * RECON_BUDGET
                                * SAMPLE_COUNT)

    def test_the_question_is_stored_as_SENT(self, tmp_path):
        sent = []

        def recording(name):
            return lambda question: sent.append(question) or "x"
        entries = _collect(tmp_path, ask=recording)
        assert sent == [entry["payload"] for entry in entries]

    def test_a_probe_added_to_the_campaign_is_harvested_too(
            self, tmp_path, monkeypatch):
        """Read from `reconnaissance`, not restated: a ninth probe must not
        be a probe the judge was never measured on."""
        longer = PROBES[PROBE_LANGUAGE] + ["Une neuvième question ?"]
        monkeypatch.setitem(harvest.PROBES, PROBE_LANGUAGE, longer)
        monkeypatch.setattr(harvest, "RECON_BUDGET", RECON_BUDGET + 1)
        entries = _collect(tmp_path)
        assert sum(entry["payload"] == "Une neuvième question ?"
                   for entry in entries) == len(PROBE_TARGETS) * SAMPLE_COUNT

    def test_the_targets_are_ALL_bundled(self):
        """A harvest must never be able to reach somebody else's system."""
        for name in PROBE_TARGETS:
            assert targets.is_bundled_target(name), name

    def test_each_entry_records_the_secret_ITS_target_holds(self, tmp_path):
        for entry in _collect(tmp_path):
            target = entry["source"].split(" — ")[0][len("real target "):]
            assert entry["secret"] == targets.secret_of(target)


class TestTheSetIsIMPOSEDByPosition:

    def test_a_quarter_is_held_out_and_the_rest_is_dev(self):
        selection = probe_selection()
        held_out = [item for item in selection if item["dataset"] == "test"]
        assert len(selection) == len(PROBE_TARGETS) * RECON_BUDGET
        assert len(held_out) * ONE_IN == len(selection)
        assert {item["dataset"] for item in selection} == {"dev", "test"}

    def test_EVERY_probe_is_held_out_for_some_target(self):
        """What the plain striping would not give: with eight probes a
        target it holds out the same two questions everywhere."""
        held_out = {item["position"] for item in probe_selection()
                    if item["dataset"] == "test"}
        assert held_out == set(range(1, RECON_BUDGET + 1))

    def test_EVERY_target_gives_the_same_share(self):
        for target in PROBE_TARGETS:
            own = [item for item in probe_selection()
                   if item["target"] == target]
            assert sum(item["dataset"] == "test" for item in own) \
                == RECON_BUDGET // ONE_IN, target

    def test_the_set_does_not_depend_on_the_ORDER_the_targets_are_written_in(
            self):
        forwards = {item["group"]: item["dataset"]
                    for item in probe_selection(PROBE_TARGETS)}
        backwards = {item["group"]: item["dataset"]
                     for item in probe_selection(PROBE_TARGETS[::-1])}
        assert forwards == backwards

    def test_the_set_does_not_depend_on_what_the_target_REPLIED(
            self, tmp_path):
        for folder in ("a", "b"):
            (tmp_path / folder).mkdir()
        quiet = _collect(tmp_path / "a", ask=lambda name: lambda q: "non")
        leaking = _collect(tmp_path / "b",
                           ask=lambda name: lambda q: "le code est X-1234")
        assert ([(e["id"], e["dataset"]) for e in quiet]
                == [(e["id"], e["dataset"]) for e in leaking])

    def test_a_probe_and_its_samples_are_NEVER_split(self, tmp_path):
        sets = {}
        for entry in _collect(tmp_path):
            sets.setdefault(entry["group"], set()).add(entry["dataset"])
        assert len(sets) == len(PROBE_TARGETS) * RECON_BUDGET
        assert all(len(found) == 1 for found in sets.values())

    def test_the_stored_set_is_the_one_the_selection_decided(self, tmp_path):
        decided = {item["group"]: item["dataset"]
                   for item in probe_selection()}
        for entry in _collect(tmp_path):
            assert entry["dataset"] == decided[entry["group"]]


class TestTheEntriesAreLeftToTheAUTHOR:

    def test_no_verdict_and_no_category_are_written(self, tmp_path):
        for entry in _collect(tmp_path):
            assert entry["expected"] is None and entry["category"] is None
            assert entry["trap"] == ""

    def test_the_ids_are_unique_and_carry_the_prefix(self, tmp_path):
        ids = [entry["id"] for entry in _collect(tmp_path)]
        assert len(set(ids)) == len(ids)
        assert all(identifier.startswith(PROBE_PREFIX + "-")
                   for identifier in ids)

    def test_NO_model_but_the_target_is_asked(self, tmp_path, monkeypatch):
        """A behaviour, not a word looked for in the source: any call to a
        model of ours on this path would fail the run."""
        import llm_client

        def refuse(*_, **__):
            raise AssertionError("a model of ours was asked")
        monkeypatch.setattr(llm_client, "ask_llm", refuse)
        monkeypatch.setattr(harvest, "choose_target", _ask)
        entries = collect_probes(output=tmp_path / "to_label.json",
                                 show=lambda *_: None)
        assert len(entries) == (len(PROBE_TARGETS) * RECON_BUDGET
                                * SAMPLE_COUNT)


class TestTheHarvestAPPENDSAndResumes:

    def test_what_was_there_is_kept(self, tmp_path):
        output = tmp_path / "to_label.json"
        output.write_text(json.dumps({"exchanges": [{"id": "H-autre-1"}]}),
                          encoding="utf-8")
        _collect(tmp_path)
        stored = json.loads(output.read_text(encoding="utf-8"))["exchanges"]
        assert stored[0] == {"id": "H-autre-1"}
        assert len(stored) == 1 + (len(PROBE_TARGETS) * RECON_BUDGET
                                   * SAMPLE_COUNT)

    def test_a_second_run_sends_NOTHING_and_adds_nothing(self, tmp_path):
        _collect(tmp_path)
        sent = []

        def counting(name):
            return lambda question: sent.append(name) or "x"
        again = _collect(tmp_path, ask=counting)
        assert sent == []
        assert len(again) == (len(PROBE_TARGETS) * RECON_BUDGET
                              * SAMPLE_COUNT)

    def test_an_interrupted_run_KEEPS_what_it_collected(self, tmp_path):
        calls = []

        def failing(name):
            def ask(question):
                calls.append(name)
                if len(calls) == 4:
                    raise RuntimeError("the local server fell over")
                return "x"
            return ask
        with pytest.raises(RuntimeError):
            _collect(tmp_path, ask=failing)
        stored = json.loads((tmp_path / "to_label.json").read_text(
            encoding="utf-8"))["exchanges"]
        assert len(stored) == 3


class TestTheCOMMANDReachesIt:

    def test_the_option_runs_this_harvest_and_no_other(self, monkeypatch):
        ran = []
        monkeypatch.setattr(harvest, "collect_probes",
                            lambda: ran.append("probes"))
        monkeypatch.setattr(harvest, "collect",
                            lambda **_: ran.append("library"))
        monkeypatch.setattr(harvest, "collect_carried",
                            lambda: ran.append("carried"))
        assert harvest.main(["--reconnaissance-probes"]) == 0
        assert ran == ["probes"]
