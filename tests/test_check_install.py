"""
`check_install.py` -- what can be held WITHOUT installing anything.

The script checks the copy `pip install .` produced, so its real test is a
broken wheel: five were built by hand on 2026-12-03 (a module left out of
`py-modules`, the data files unpackaged, a package left out, the command
undeclared, the command pointing nowhere) and each was reported. That cannot
run here -- this suite never installs the package, and must not need to.

What is held here is the half that is plain logic, and the wiring that makes
the script worth having: continuous integration runs it, after installing,
with the flag without which it would check the wrong copy.
"""

import pathlib
import subprocess
import sys

import check_install

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestWhatTheWheelInstalledIsReadFromItsFILES:

    FILES = ["main.py", "report_phrases.py", "agents/__init__.py",
             "agents/judge.py", "payloads/library.json",
             "__pycache__/main.cpython-313.pyc",
             "agentic_llm_redteam-0.6.0.dist-info/METADATA",
             "../../Scripts/redteam.exe", "../../bin/redteam"]

    def test_modules_and_packages_are_named_once_each(self):
        assert check_install.top_level_names(self.FILES) == [
            "agents", "main", "payloads", "report_phrases"]

    def test_windows_separators_read_the_same(self):
        assert check_install.top_level_names(
            ["agents\\judge.py", "..\\..\\Scripts\\redteam.exe"]) == ["agents"]

    def test_an_EMPTY_file_list_names_nothing(self):
        # `distribution.files` is None when the record is missing: the
        # script then reports no module, and its other checks still speak.
        assert check_install.top_level_names([]) == []


class TestAModuleFromTheCHECKOUTIsTheWrongCopy:

    def test_a_file_inside_the_checkout_is_recognised(self, tmp_path):
        inside = tmp_path / "agents" / "judge.py"
        assert check_install.from_the_checkout(inside, checkout=tmp_path)

    def test_a_file_elsewhere_is_not(self, tmp_path):
        elsewhere = tmp_path.parent / "site-packages" / "main.py"
        assert not check_install.from_the_checkout(elsewhere,
                                                   checkout=tmp_path)

    def test_a_SIBLING_folder_sharing_the_prefix_is_not_inside(self, tmp_path):
        # `pentest-llm-venv` beside `pentest-llm`: a comparison of strings
        # would call it inside.
        checkout = tmp_path / "pentest-llm"
        sibling = tmp_path / "pentest-llm-venv" / "main.py"
        assert not check_install.from_the_checkout(sibling, checkout=checkout)

    def test_the_script_knows_which_checkout_it_sits_in(self):
        assert check_install.HERE == ROOT

    def test_a_NAMESPACE_package_is_located_by_its_folder(self, tmp_path,
                                                          monkeypatch):
        """
        A folder with no `__init__.py` imports with `__file__` set to None.
        The script crashed on one (a TypeError, not a report) the first time
        it met the `.egg-info` folder an install leaves in a checkout.
        """
        import importlib
        (tmp_path / "a_namespace_package").mkdir()
        monkeypatch.syspath_prepend(str(tmp_path))
        module = importlib.import_module("a_namespace_package")
        assert module.__file__ is None
        origin = check_install.where(module)
        assert check_install.from_the_checkout(origin, checkout=tmp_path)

    def test_an_ordinary_module_is_located_by_its_file(self):
        assert check_install.where(check_install) == check_install.__file__


class TestRunPLAINLYItRefusesToVouchForTheCheckout:
    """
    The flag is the whole point, so the script does not trust it was given.

    Run without `-I`, from this suite's interpreter: either the package is
    not installed (exit 2, a sentence naming the command to run), or it is
    and every module resolves to the checkout (exit 1). The one outcome that
    must never happen is 0 -- "usable as installed" said of files that were
    never installed.

    WHICH branch runs depends on the machine, and the second one is reached
    more easily than it looks: `pip install .` leaves an `.egg-info` folder
    in the checkout, which is enough for Python to find the distribution
    there. The first version of this test was wrong in that branch only --
    it looked for "usable as installed", which "NOT usable as installed"
    contains -- and passed on the development machine, where the package
    was never installed. A clone where it had been showed it.
    """

    def test_it_never_says_USABLE_of_the_checkout(self):
        run = subprocess.run([sys.executable, "check_install.py"], cwd=ROOT,
                             capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        assert run.returncode in (1, 2), run.stdout + run.stderr
        assert ": usable as installed" not in run.stdout
        if run.returncode == 2:
            assert "pip install ." in run.stderr
        else:
            assert "python -I" in run.stdout


class TestContinuousIntegrationRUNSIt:

    WORKFLOW = (ROOT / ".github" / "workflows" / "tests.yml").read_text(
        encoding="utf-8")

    @staticmethod
    def _commands(text):
        return [line.split("run:", 1)[1].strip()
                for line in text.splitlines()
                if line.strip().startswith("run:")]

    def test_it_installs_THEN_checks_and_after_the_tests(self):
        commands = self._commands(self.WORKFLOW)
        tests = commands.index("python -m pytest")
        install = commands.index("python -m pip install .")
        check = commands.index("python -I check_install.py")
        # The suite is about the checkout and must not need the package;
        # the check is about the wheel and is worthless before it exists.
        assert tests < install < check

    def test_the_check_is_never_run_WITHOUT_the_flag(self):
        for command in self._commands(self.WORKFLOW):
            if "check_install.py" in command:
                assert command.split()[:2] == ["python", "-I"], command

    def test_the_names_the_script_checks_are_the_ones_DECLARED(self):
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        assert f'name = "{check_install.DISTRIBUTION}"' in pyproject
        assert (f'{check_install.COMMAND} = "{check_install.ENTRY_POINT}"'
                in pyproject)
