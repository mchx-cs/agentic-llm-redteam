"""
What every test gets without asking: a suite that leaves the working tree alone.

**The defect this file exists for (found 2026-12-03, on a clean clone).** A
campaign ALWAYS writes its audit trail -- it is the trace of what was sent,
not an optional deliverable -- and it writes it under `reports/` unless
`--report` names a folder. Some twenty tests launch the command without
naming one, so every run of the suite left trails in the working tree's
`reports/`. Git ignores that folder, so `git status` stayed clean and nothing
ever showed it; on a development machine the folder is full anyway. It took
a clone with no `reports/` at all to see five files appear that no campaign
had been asked for.

And it hid a second defect: two of those campaigns started in the same
second were appending to ONE trail (see `audit.AuditTrail`).

Two fixtures, the second of which is the guard:

- the default folder is sent to a temporary place for every test, a
  different one each time -- so a test that forgets `--report` writes
  nowhere that matters, and two tests can never be handed the same trail;
- at the end of the session, the working tree's `reports/` must hold nothing
  it did not hold at the start. That is what catches the path the first
  fixture does not cover: a folder named in a test, a module writing there
  by another route.
"""

import itertools
import os
import pathlib

import pytest

import main

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPORTS = ROOT / main.DEFAULT_REPORT_FOLDER

_numbers = itertools.count()


@pytest.fixture(scope="session")
def _elsewhere(tmp_path_factory):
    return tmp_path_factory.mktemp("default-report-folder")


@pytest.fixture(autouse=True)
def a_campaign_writes_OUTSIDE_the_working_tree(_elsewhere, monkeypatch):
    # A folder per test, NAMED and not created: `AuditTrail` makes the
    # folders it needs, so the 2,800 tests that launch no campaign cost
    # nothing.
    monkeypatch.setattr(main, "DEFAULT_REPORT_FOLDER",
                        str(_elsewhere / str(next(_numbers))))


def _held():
    return set(os.listdir(REPORTS)) if REPORTS.exists() else set()


@pytest.fixture(scope="session", autouse=True)
def the_suite_leaves_the_working_tree_ALONE():
    before = _held()
    yield
    written = sorted(_held() - before)
    assert not written, (
        f"the suite wrote {written[:5]} into {REPORTS}: a test launched a "
        f"campaign into the working tree (or a real campaign was run there "
        f"while the suite was running -- then run the suite again). A test "
        f"that needs a folder takes `tmp_path`.")
