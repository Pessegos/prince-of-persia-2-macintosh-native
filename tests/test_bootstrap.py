from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import call, patch

import bootstrap


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name) / "Game folder & files"
        self.project.mkdir()
        self.python = bootstrap.venv_python(self.project)

    def existing_environment(self):
        self.python.parent.mkdir(parents=True)
        self.python.touch()

    def environment_made_with(self, version):
        self.existing_environment()
        (self.project / ".venv" / "pyvenv.cfg").write_text(
            f"home = elsewhere\ninclude-system-site-packages = false\nversion = {version}\n")

    def prepare_with(self, python_version, *returncodes, prefix=None):
        """prepare_environment run by `python_version`, its commands answering
        `returncodes` in turn (then 0); the commands it ran."""
        answers = [SimpleNamespace(returncode=code) for code in returncodes]
        with (
            patch.object(bootstrap.sys, "version_info", python_version),
            patch.object(bootstrap.sys, "prefix", prefix or bootstrap.sys.prefix),
            patch.object(bootstrap.subprocess, "run",
                         side_effect=lambda *a, **k: answers.pop(0) if answers
                         else SimpleNamespace(returncode=0)) as run,
            patch("builtins.print"),
        ):
            self.assertEqual(bootstrap.prepare_environment(self.project), self.python)
        return run.call_args_list

    def remade(self, calls):
        return [c for c in calls if "--clear" in c.args[0]]

    def install(self):
        return call([str(self.python), "-m", "pip", "install", "-r",
                     str(self.project / "requirements.txt")], check=True)

    def test_broken_environment_of_a_too_new_python_is_made_again_with_this_one(self):
        # Launch.cmd once made .venv with the newest Python (3.14), where
        # pygame had no ready-made package; a supported one makes it again.
        self.environment_made_with("3.14.0")
        calls = self.prepare_with((3, 13, 1), 1)
        self.assertEqual(calls[1:], [
            call([bootstrap.sys.executable, "-m", "venv", "--clear", str(self.project / ".venv")],
                 check=True),
            self.install(),
        ])

    def test_working_environment_of_a_newer_python_is_kept(self):
        self.environment_made_with("3.14.0")
        self.assertEqual(len(self.prepare_with((3, 13, 1), 0)), 1)

    def test_broken_environment_of_a_supported_python_is_repaired_in_place(self):
        self.environment_made_with("3.12.4")
        calls = self.prepare_with((3, 13, 1), 1)
        self.assertEqual(self.remade(calls), [])
        self.assertEqual(calls[-1], self.install())

    def test_too_new_python_cannot_make_its_environment_again(self):
        self.environment_made_with("3.14.0")
        calls = self.prepare_with((3, 14, 0), 1)
        self.assertEqual(self.remade(calls), [])
        self.assertEqual(calls[-1], self.install())

    def test_environment_running_the_script_is_never_cleared(self):
        self.environment_made_with("3.14.0")
        calls = self.prepare_with((3, 13, 1), 1, prefix=str(self.project / ".venv"))
        self.assertEqual(self.remade(calls), [])

    def test_environment_version_comes_from_its_configuration(self):
        self.assertIsNone(bootstrap.environment_version(self.project))
        self.environment_made_with("3.14.0")
        self.assertEqual(bootstrap.environment_version(self.project), (3, 14))
        (self.project / ".venv" / "pyvenv.cfg").write_text("version_info = 3.12.4\n")
        self.assertEqual(bootstrap.environment_version(self.project), (3, 12))
        (self.project / ".venv" / "pyvenv.cfg").write_text("version = unknown\n")
        self.assertIsNone(bootstrap.environment_version(self.project))

    def test_existing_ready_environment_does_not_create_or_install_anything(self):
        self.existing_environment()
        with patch.object(bootstrap.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
            self.assertEqual(bootstrap.prepare_environment(self.project), self.python)
        run.assert_called_once_with(
            [str(self.python), "-c", bootstrap.DEPENDENCY_CHECK],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def test_missing_environment_is_created_with_the_current_python(self):
        with (
            patch.object(bootstrap.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run,
            patch("builtins.print"),
        ):
            bootstrap.prepare_environment(self.project)
        self.assertEqual(run.call_args_list[0], call(
            [bootstrap.sys.executable, "-m", "venv", str(self.project / ".venv")], check=True,
        ))
        self.assertEqual(run.call_count, 2)

    def test_missing_dependencies_install_only_in_the_local_environment(self):
        self.existing_environment()
        with (
            patch.object(bootstrap.subprocess, "run", return_value=SimpleNamespace(returncode=1)) as run,
            patch("builtins.print"),
        ):
            bootstrap.prepare_environment(self.project)
        self.assertEqual(run.call_args_list[-1], call(
            [str(self.python), "-m", "pip", "install", "-r", str(self.project / "requirements.txt")],
            check=True,
        ))
        self.assertEqual(run.call_count, 2)

    def test_launcher_propagates_arguments_and_exit_status(self):
        with (
            patch.object(bootstrap, "prepare_environment", return_value=self.python),
            patch.object(bootstrap, "prepare_renderer", return_value=True),
            patch.object(bootstrap, "prepare_opl", return_value=True),
            patch.object(bootstrap, "prepare_mt32", return_value=False) as mt32,
            patch.object(bootstrap.subprocess, "call", return_value=7) as launch,
        ):
            self.assertEqual(bootstrap.main(["--peaceful"]), 7)
        mt32.assert_called_once_with(bootstrap.PROJECT)
        launch.assert_called_once_with(
            [str(self.python), str(bootstrap.PROJECT / "run_game.py"), "--peaceful"],
            cwd=bootstrap.PROJECT,
        )

    def test_failed_installation_does_not_launch_the_game(self):
        with (
            patch.object(bootstrap, "prepare_environment",
                         side_effect=subprocess.CalledProcessError(1, ["pip"])),
            patch.object(bootstrap.subprocess, "call") as launch,
            patch("builtins.print"),
        ):
            self.assertEqual(bootstrap.main([]), 1)
        launch.assert_not_called()

    def test_failed_installation_on_a_too_new_python_names_one_to_install(self):
        with (
            patch.object(bootstrap, "prepare_environment",
                         side_effect=subprocess.CalledProcessError(1, ["pip"])),
            patch.object(bootstrap, "environment_version", return_value=(3, 14)),
            patch.object(bootstrap.subprocess, "call") as launch,
            patch("builtins.print") as printed,
        ):
            self.assertEqual(bootstrap.main([]), 1)
        launch.assert_not_called()
        said = " ".join(str(c.args[0]) for c in printed.call_args_list if c.args)
        self.assertIn("no ready-made packages for Python 3.14", said)
        self.assertIn("Install Python 3.13", said)
        self.assertNotIn("internet", said)

    def test_launchers_look_first_for_the_pythons_bootstrap_supports(self):
        oldest, newest = bootstrap.OLDEST_PYTHON, bootstrap.NEWEST_PYTHON
        versions = [f"{newest[0]}.{minor}" for minor in range(newest[1], oldest[1] - 1, -1)]
        check = f"sys.exit(not {oldest} <= sys.version_info[:2] <= {newest})"
        windows = (bootstrap.PROJECT / "Launch.cmd").read_text()
        unix = (bootstrap.PROJECT / "Launch.sh").read_text()
        self.assertIn(f"for %%v in ({' '.join(versions)}) do", windows)
        self.assertIn(f'CANDIDATES="{" ".join("python" + v for v in versions)} python3"', unix)
        for launcher in (windows, unix):
            self.assertIn(check, launcher)

    def test_old_python_is_rejected_before_creating_an_environment(self):
        with (
            patch.object(bootstrap.sys, "version_info", (3, 9)),
            patch.object(bootstrap, "prepare_environment") as prepare,
            patch("builtins.print"),
        ):
            self.assertEqual(bootstrap.main([]), 1)
        prepare.assert_not_called()


    def test_environment_interpreter_follows_the_operating_system(self):
        for platform, parts in (("win32", (".venv", "Scripts", "python.exe")),
                                ("linux", (".venv", "bin", "python")),
                                ("darwin", (".venv", "bin", "python"))):
            with self.subTest(platform=platform), patch.object(bootstrap.sys, "platform", platform):
                self.assertEqual(bootstrap.venv_python(self.project), self.project.joinpath(*parts))


class RendererTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name)
        self.environment = patch.dict(bootstrap.os.environ, {"POP2_SMSSYNTH": ""})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def prepare(self, platform="linux", tools=True):
        with (
            patch.object(bootstrap.sys, "platform", platform),
            patch.object(bootstrap.shutil, "which",
                         side_effect=lambda name: None if name == "smssynth" or not tools
                         else f"/usr/bin/{name}"),
            patch.object(bootstrap.subprocess, "run",
                         return_value=SimpleNamespace(returncode=0)) as run,
            patch("builtins.print"),
        ):
            return bootstrap.prepare_renderer(self.project), run

    def test_windows_uses_the_vendored_renderer(self):
        ready, run = self.prepare("win32")
        self.assertTrue(ready)
        run.assert_not_called()

    def test_imported_audio_needs_no_renderer(self):
        (self.project / "assets/audio").mkdir(parents=True)
        (self.project / "assets/audio/manifest.json").touch()
        ready, run = self.prepare()
        self.assertTrue(ready)
        run.assert_not_called()

    def test_missing_renderer_is_built_from_source_when_tools_exist(self):
        ready, run = self.prepare()
        run.assert_called_once_with(["sh", str(self.project / "tools/build_smssynth.sh")],
                                    cwd=self.project)
        self.assertFalse(ready)   # the mocked build produced no executable

    def test_missing_build_tools_explain_instead_of_failing(self):
        ready, run = self.prepare(tools=False)
        self.assertFalse(ready)
        run.assert_not_called()


class Mt32Tests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name) / "Game folder & files"
        self.munt = self.project / "vendor" / "munt"
        self.munt.mkdir(parents=True)

    def test_builds_once_on_linux_and_macos_even_after_a_macintosh_import(self):
        audio = self.project / "assets" / "audio"
        audio.mkdir(parents=True)
        (audio / "manifest.json").touch()
        for platform, extension in (("linux", "so"), ("darwin", "dylib")):
            library = self.munt / f"libpop2mt32.{extension}"

            def build(command, **kwargs):
                self.assertEqual(command, [bootstrap.sys.executable, "-m", "tools.build_mt32"])
                self.assertEqual(kwargs["cwd"], self.project)
                library.touch()
                return SimpleNamespace(returncode=0)

            with (
                self.subTest(platform=platform),
                patch.object(bootstrap.sys, "platform", platform),
                patch.object(bootstrap.shutil, "which", return_value="/usr/bin/c++"),
                patch.object(bootstrap.subprocess, "run", side_effect=build) as run,
                patch("builtins.print"),
            ):
                self.assertTrue(bootstrap.prepare_mt32(self.project))
                self.assertTrue(bootstrap.prepare_mt32(self.project))
                run.assert_called_once()

    def test_windows_uses_the_bundled_dll(self):
        with (
            patch.object(bootstrap.sys, "platform", "win32"),
            patch.object(bootstrap.subprocess, "run") as run,
        ):
            self.assertTrue(bootstrap.prepare_mt32(self.project))
        run.assert_not_called()

    def test_no_default_compiler_skips_the_build_unless_cxx_is_set(self):
        with (
            patch.object(bootstrap.sys, "platform", "linux"),
            patch.dict(bootstrap.os.environ, {"CXX": ""}),
            patch.object(bootstrap.shutil, "which", return_value=None),
            patch.object(bootstrap.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run,
            patch("builtins.print"),
        ):
            self.assertFalse(bootstrap.prepare_mt32(self.project))
            run.assert_not_called()
            bootstrap.os.environ["CXX"] = "ccache clang++"
            # A zero exit status alone is not enough without the library.
            self.assertFalse(bootstrap.prepare_mt32(self.project))
            run.assert_called_once()

    def test_failed_build_is_optional_and_can_be_retried(self):
        with (
            patch.object(bootstrap.sys, "platform", "darwin"),
            patch.object(bootstrap.shutil, "which", return_value="/usr/bin/c++"),
            patch.object(bootstrap.subprocess, "run",
                         side_effect=[OSError(), SimpleNamespace(returncode=1)]) as run,
            patch("builtins.print"),
        ):
            self.assertFalse(bootstrap.prepare_mt32(self.project))
            self.assertFalse(bootstrap.prepare_mt32(self.project))
            self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
