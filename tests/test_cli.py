"""Command-line help and shell-completion packaging checks.

These tests intentionally run Deadband with Python's site packages disabled:
``deadband -h`` and ``--version`` should work even when Qt is unavailable.
Run with ``python3 -m unittest discover -s tests -p test_cli.py -v``.
"""
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
OPTIONS = ('-h', '--help', '--doctor', '--version')


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, '-S', str(ROOT / 'deadband.py'), *args],
            cwd=ROOT, text=True, capture_output=True, timeout=10,
        )

    def test_short_and_long_help_work_without_site_packages(self):
        for option in ('-h', '--help'):
            with self.subTest(option=option):
                result = self.run_cli(option)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('usage: deadband', result.stdout)
                self.assertIn('--doctor', result.stdout)
                self.assertIn('--version', result.stdout)

    def test_version_option_exits_before_loading_qt(self):
        result = self.run_cli('--version')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('deadband ', result.stdout)
        self.assertNotIn('PySide', result.stderr)


class CompletionTests(unittest.TestCase):
    def test_each_shell_completion_offers_every_terminal_option(self):
        scripts = {
            'Bash': (ROOT / 'completions/bash/deadband', OPTIONS),
            'Zsh': (ROOT / 'completions/zsh/_deadband', OPTIONS),
            'Fish': (ROOT / 'completions/fish/deadband.fish',
                     ('-s h', '-l help', '-l doctor', '-l version')),
        }
        for shell, (path, shell_options) in scripts.items():
            with self.subTest(shell=shell):
                content = path.read_text(encoding='utf-8')
                for option in shell_options:
                    self.assertIn(option, content)

    def test_installers_include_all_shell_completion_files(self):
        # These are the installers changed by the CLI/completions change.
        installers = (ROOT / 'install.sh', ROOT / 'packaging/PKGBUILD')
        for path in installers:
            with self.subTest(installer=path.name):
                content = path.read_text(encoding='utf-8')
                self.assertIn('completions/bash', content)
                self.assertIn('completions/zsh', content)
                self.assertIn('completions/fish', content)


if __name__ == '__main__':
    unittest.main(verbosity=2)
