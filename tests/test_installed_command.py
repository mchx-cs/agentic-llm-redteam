"""
What changed for someone who INSTALLS the tool instead of cloning it.

Two things the first `pip install .` ever executed showed on 2026-12-03, and
the author decided to fix both:

- an installed command could not be configured by a `.env` at all:
  `config.py` looked beside itself, and after an install that is
  `site-packages`;
- its help opened, on Windows, on `usage: python.exe C:\\...\\Scripts\\redteam`.

Both are checked on the installed copy by `check_install.py`, in continuous
integration. What is held HERE is the part that needs no install: the rule
that picks the file, and the name the command gives itself.

No model is called anywhere in this file.
"""

import contextlib
import io
import pathlib
import shutil
import subprocess
import sys

import pytest

import config
import main

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestWHICHEnvFileConfiguresARun:

    @staticmethod
    def _folders(tmp_path):
        beside, working = tmp_path / "beside", tmp_path / "working"
        beside.mkdir()
        working.mkdir()
        return beside, working

    def test_the_one_BESIDE_the_module_wins(self, tmp_path):
        # A checkout run from another folder keeps the configuration it has
        # always had, whatever `.env` another project left there.
        beside, working = self._folders(tmp_path)
        (beside / ".env").write_text("A=1\n", encoding="utf-8")
        (working / ".env").write_text("A=2\n", encoding="utf-8")
        assert config.find_env_file(beside, working) == beside / ".env"

    def test_with_none_beside_the_WORKING_folder_is_read(self, tmp_path):
        # The installed command: its module is in `site-packages`.
        beside, working = self._folders(tmp_path)
        (working / ".env").write_text("A=2\n", encoding="utf-8")
        assert config.find_env_file(beside, working) == working / ".env"

    def test_with_none_anywhere_there_is_NO_file(self, tmp_path):
        assert config.find_env_file(*self._folders(tmp_path)) is None

    def test_a_FOLDER_named_env_is_not_a_file(self, tmp_path):
        # `.env/` is a common name for a virtual environment: reading it
        # would be a crash at import, before any sentence could be printed.
        beside, working = self._folders(tmp_path)
        (beside / ".env").mkdir()
        (working / ".env").write_text("A=2\n", encoding="utf-8")
        assert config.find_env_file(beside, working) == working / ".env"

    def test_this_run_says_which_file_it_was_configured_from(self):
        # None in continuous integration, the checkout's own on a
        # development machine -- and never a file from somewhere else.
        assert config.ENV_FILE in (None, ROOT / ".env")

    @pytest.mark.parametrize("beside_has_one", [False, True])
    def test_the_MODULE_applies_the_rule_when_it_loads(self, beside_has_one,
                                                       tmp_path):
        """
        The junction, on BOTH sides, without installing anything: a copy of
        `config.py` alone in one folder, the interpreter started in another.
        `config` imports only the standard library, which is what makes the
        copy a faithful stand-in for the module `site-packages` holds.

        Both sides are posed because the checkout's own state differs
        between machines -- a `.env` beside the module here, none in
        continuous integration -- and a test reading that state would check
        one branch on each.
        """
        beside, working = self._folders(tmp_path)
        shutil.copy(ROOT / "config.py", beside / "config.py")
        (working / ".env").write_text("PROBE_OF_THIS_TEST=working\n",
                                      encoding="utf-8")
        if beside_has_one:
            (beside / ".env").write_text("PROBE_OF_THIS_TEST=beside\n",
                                         encoding="utf-8")
        code = (f"import sys, os; sys.path.insert(0, {str(beside)!r}); "
                f"import config; print(config.ENV_FILE); "
                f"print(os.environ.get('PROBE_OF_THIS_TEST'))")
        run = subprocess.run([sys.executable, "-I", "-c", code], cwd=working,
                             capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        assert run.returncode == 0, run.stderr
        read_from, value = run.stdout.splitlines()
        expected = "beside" if beside_has_one else "working"
        assert value == expected
        assert pathlib.Path(read_from).resolve() == (
            (beside if beside_has_one else working) / ".env").resolve()


class TestTheCommandIsNamedTheWayItIsTYPED:

    @pytest.mark.parametrize("launched_as", [
        r"C:\venv\Scripts\redteam", r"C:\venv\Scripts\redteam.exe",
        "/home/someone/.venv/bin/redteam", "redteam", "REDTEAM.EXE"])
    def test_the_installed_command_is_redteam(self, launched_as):
        assert main.program_name(launched_as) == "redteam"
        assert main.how_to_launch(launched_as) == "redteam"

    @pytest.mark.parametrize("launched_as", [
        "main.py", r"C:\project\main.py", "/usr/bin/pytest", "-c", "",
        "/opt/redteam/main.py"])
    def test_every_OTHER_launch_keeps_argparses_own_name(self, launched_as):
        # `/opt/redteam/main.py`: a FOLDER named after the command is not
        # the command.
        assert main.program_name(launched_as) is None
        assert main.how_to_launch(launched_as) == "python main.py"

    def test_the_name_is_the_one_pyproject_declares(self):
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        assert f'{main.COMMAND} = "main:cli"' in pyproject

    @pytest.mark.parametrize("launched_as, handed", [
        (r"C:\venv\Scripts\redteam", "redteam"), ("main.py", None)])
    def test_the_PARSER_is_handed_the_name(self, launched_as, handed,
                                           monkeypatch):
        """
        What this can hold, and what it cannot.

        The defect -- `usage: python.exe C:\\...\\Scripts\\redteam` -- only
        exists under the real Windows launcher, which Python reads as an
        archive. Setting `sys.argv[0]` in a test does not reproduce it:
        argparse then finds `redteam` by itself, and a first version of this
        test, which read the help, stayed GREEN with the fix removed. A
        mutation showed it.

        So the help of the real command is checked where it exists, by
        `check_install.py` on the installed copy. Here: the command hands
        its name to the parser, which is the junction.
        """
        import argparse
        handed_over = []

        def spy(*arguments, **options):
            handed_over.append(options.get("prog"))
            return argparse.ArgumentParser(*arguments, **options)

        class ArgparseAsMainSeesIt:
            """
            `main`'s view of argparse, with one name replaced. NOT a patch
            of the argparse module: the class calls itself by its module
            name (`super(ArgumentParser, self)`), so replacing that name
            there breaks every parser built afterwards -- which is what the
            first version of this spy did, in a test never run unmutated.
            """
            ArgumentParser = staticmethod(spy)

            def __getattr__(self, name):
                return getattr(argparse, name)

        monkeypatch.setattr(main, "argparse", ArgparseAsMainSeesIt())
        monkeypatch.setattr(sys, "argv", [launched_as])
        with contextlib.redirect_stdout(io.StringIO()), \
                pytest.raises(SystemExit):
            main.cli(["--help"])
        assert handed_over[0] == handed

    @pytest.mark.parametrize("launched_as, advised", [
        (r"C:\venv\Scripts\redteam.exe", "  redteam --target "),
        ("main.py", "  python main.py --target ")])
    def test_a_HINT_names_the_command_in_the_form_it_was_launched(
            self, launched_as, advised, monkeypatch, capsys):
        """
        The one sentence of the tool that tells the operator what to type
        next. `python main.py ...` does not exist for someone who installed
        the package and typed `redteam` from another folder. Reached the way
        an operator reaches it: a target that does not answer.
        """
        monkeypatch.setattr(sys, "argv", [launched_as])
        with pytest.raises(SystemExit):
            main.cli(["--target", "http://localhost:9/none",
                      "--target-profile", "simple"])
        said = capsys.readouterr().err
        assert f"{advised}http://localhost:9/none --probe-target" in said
