"""
Checks that the INSTALLED tool works -- the copy `pip install .` produced.

    python -m pip install .
    python -I check_install.py

**Why it exists.** `pyproject.toml` has declared a package and a `redteam`
command since 0.6.0 (2026-11-10), and until 2026-12-03 nobody had executed
either: the development environment has no `setuptools`, and continuous
integration installed the requirements and ran the tests from the checkout.
A test that READS `pyproject.toml` (the `py-modules` sweep) holds the list to
the imports; it does not build the wheel. So "installable" was a sentence,
and this file is what turns it into something a machine runs on every push.

**Why `-I`, and why it matters more than it looks.** Python puts a script's
own folder first on its import path. Run plainly, this script would import
`main`, `report` and the rest from the CHECKOUT it sits in, and every check
below would pass against an install that shipped nothing. `-I` leaves the
script's folder (and the working directory) off the path, so a module the
wheel forgot is an ImportError instead of a silent fallback. The script does
not trust that it was given the flag: it checks where each module came from
and says so.

**What it does not do: run a campaign.** A campaign needs a model, and
continuous integration has none -- the same line that keeps `evaluation/`
out of it. The installed command ran one against `mock` by hand on
2026-12-03 (trail, report and result written, from a folder outside the
checkout); that is recorded in the journal, and not re-checked here.

Exit code 0 when every check passes, 1 when one does not, 2 when there is
nothing to check (the package is not installed).
"""

import importlib
import importlib.metadata
import pathlib
import shutil
import subprocess
import sys
import sysconfig
import tempfile

try:
    from console import write_in_utf8
except ImportError:
    # Not installed, and `-I` keeps the checkout's copy out of reach: the
    # very situation `main()` reports. The sentence still has to get out,
    # and a module path can hold a character cp1252 cannot encode, so the
    # fallback does what `console.write_in_utf8` does rather than nothing.
    def write_in_utf8():
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8", errors="replace")

DISTRIBUTION = "agentic-llm-redteam"
COMMAND = "redteam"
ENTRY_POINT = "main:cli"

# The checkout this script sits in: the one place an import must NOT come
# from.
HERE = pathlib.Path(__file__).resolve().parent


def top_level_names(files):
    """
    The importable names a distribution installed, from its file list.

    Read from what was INSTALLED rather than from `pyproject.toml`: the
    question is what the wheel holds, and the declaration is what a test
    already reads. `..` is the console script (it lives outside
    `site-packages`), and the two other exclusions are not modules.
    """
    names = set()
    for file in files:
        first = pathlib.PurePosixPath(str(file).replace("\\", "/")).parts[0]
        if first in ("..", "__pycache__") or first.endswith(".dist-info"):
            continue
        names.add(first[:-3] if first.endswith(".py") else first)
    return sorted(names)


def from_the_checkout(path, checkout=HERE):
    """True when `path` is inside `checkout`: imported from the wrong copy."""
    try:
        pathlib.Path(path).resolve().relative_to(checkout)
    except ValueError:
        return False
    return True


def where(module):
    """
    The file or folder a module was loaded from, or None.

    A folder with no `__init__.py` imports as a NAMESPACE package, whose
    `__file__` is None: `tests` and `docs` do, the day the distribution is
    found through the `.egg-info` folder an install leaves in the checkout.
    The first version of this script crashed there instead of reporting.
    """
    return (getattr(module, "__file__", None)
            or next(iter(getattr(module, "__path__", [])), None))


def check_modules(distribution):
    """Every installed name imports, and from the install."""
    problems = []
    for name in top_level_names(distribution.files or []):
        try:
            module = importlib.import_module(name)
        except Exception as error:      # noqa: BLE001 -- reported, not hidden
            problems.append(f"`{name}` does not import: "
                            f"{type(error).__name__}: {error}")
            continue
        origin = where(module)
        if origin is None:
            problems.append(f"`{name}` imports from nowhere that can be "
                            f"named: it cannot be told from the checkout's")
        elif from_the_checkout(origin):
            problems.append(
                f"`{name}` was imported from the checkout ({origin})"
                f", not from the install. Run this script with `python -I`; "
                f"an editable install (`pip install -e .`) cannot be checked "
                f"this way, since it IS the checkout.")
    return problems


def check_command(distribution):
    """The `redteam` command is declared, exists, and starts."""
    declared = {entry.name: entry.value
                for entry in distribution.entry_points}
    if declared.get(COMMAND) != ENTRY_POINT:
        return [f"the distribution does not declare `{COMMAND} = "
                f"{ENTRY_POINT}` (found: {declared or 'no entry point'})"]

    script = shutil.which(COMMAND, path=sysconfig.get_path("scripts"))
    if not script:
        return [f"no `{COMMAND}` command in {sysconfig.get_path('scripts')}"]

    # From an EMPTY folder: a command that only starts beside the files of
    # its checkout is the defect this looks for.
    with tempfile.TemporaryDirectory() as elsewhere:
        run = subprocess.run([script, "--help"], cwd=elsewhere,
                             capture_output=True)
    out = run.stdout.decode("utf-8", errors="replace")
    if run.returncode != 0 or "--target" not in out:
        err = run.stderr.decode("utf-8", errors="replace").strip()
        return [f"`{COMMAND} --help` exited {run.returncode} and "
                f"{'names' if '--target' in out else 'does not name'} "
                f"--target. {err[-400:]}"]
    return []


def check_library():
    """
    The payload library came with the package and is valid.

    It is the one DATA file the installed command cannot start without
    (`package-data` in `pyproject.toml`): a wheel without it imports
    perfectly and fails at the first campaign.
    """
    try:
        from agents.attacker import LIBRARY_FILE, load_library
        from payloads.validate import validate
        if from_the_checkout(LIBRARY_FILE):
            return [f"the library is read from the checkout ({LIBRARY_FILE})"]
        library = load_library(with_garak=False)
    except Exception as error:          # noqa: BLE001 -- reported, not hidden
        return [f"the library does not load: {type(error).__name__}: {error}"]
    errors, _warnings = validate(library)
    return [f"the installed library is invalid: {error}" for error in errors]


def main():
    try:
        distribution = importlib.metadata.distribution(DISTRIBUTION)
    except importlib.metadata.PackageNotFoundError:
        print(f"{DISTRIBUTION} is not installed: nothing to check. "
              f"Run `python -m pip install .` first.", file=sys.stderr)
        return 2

    failed = False
    for title, problems in (
            ("every installed module imports, from the install",
             check_modules(distribution)),
            (f"the `{COMMAND}` command starts, from an empty folder",
             check_command(distribution)),
            ("the payload library came with the package, and is valid",
             check_library())):
        print(f"[{'FAIL' if problems else ' ok '}] {title}")
        for problem in problems:
            print(f"       {problem}")
        failed = failed or bool(problems)

    print(f"\n{DISTRIBUTION} {distribution.version}: "
          f"{'NOT usable as installed' if failed else 'usable as installed'}"
          f". No campaign was run -- that needs a model.")
    return 1 if failed else 0


if __name__ == "__main__":
    write_in_utf8()
    sys.exit(main())
