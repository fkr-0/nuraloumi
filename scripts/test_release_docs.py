"""Source-only release documentation checks; no device or installed OSK needed."""
from pathlib import Path
import re
import tomllib
import unittest

ROOT = Path(__file__).resolve().parent.parent


class ReleaseDocs(unittest.TestCase):
    def test_readme_workspace_version(self):
        version = tomllib.loads((ROOT / 'Cargo.toml').read_text())['workspace']['package']['version']
        readme = (ROOT / 'README.md').read_text()
        documented = re.findall(r'The current release line is `([^`]+)`', readme)
        self.assertEqual(documented, [version])

    def test_current_version_has_release_history(self):
        version = tomllib.loads((ROOT / 'Cargo.toml').read_text())['workspace']['package']['version']
        history = (ROOT / 'CHANGELOG.md').read_text()
        self.assertRegex(history, rf'(?m)^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$')

    def test_osk_documented_argv_matches_native_height_arguments(self):
        runner = (ROOT / 'crates/nuraloumi-shell/src/osk.rs').read_text()
        config = (ROOT / 'docs/CONFIGURATION.md').read_text()
        flags = re.findall(r'\.arg\("(-[HL])"\)\s*\.arg\(height_px\.to_string\(\)\)', runner)
        self.assertCountEqual(flags, ['-H', '-L'])
        example = re.findall(r'`wvkbd-mobintl ((?:-[HL] height_px ?)+)`', config)
        self.assertEqual(example, [' '.join(f'{flag} height_px' for flag in flags)])

    def test_config_cli_documented_validate_contract(self):
        manifest = tomllib.loads((ROOT / 'crates/nuraloumi-shell/Cargo.toml').read_text())
        paths = {binary['name']: binary['path'] for binary in manifest['bin']}
        self.assertIn('nuraloumi-config', paths)
        cli = (ROOT / 'crates/nuraloumi-shell' / paths['nuraloumi-config']).read_text()
        config = (ROOT / 'docs/CONFIGURATION.md').read_text()
        help_line = re.search(r'const HELP: &str = "(nuraloumi-config validate [^\n]+)', cli)
        self.assertIsNotNone(help_line)
        self.assertIn(f'`{help_line.group(1)}`', config)

    def test_browser_is_not_a_roadmap_non_goal(self):
        roadmap = (ROOT / 'ROADMAP.md').read_text()
        non_goals = roadmap.split('## Non-goals through 0.4', 1)[1]
        self.assertNotIn('browser engine or WebView embedding', non_goals)
        self.assertNotIn('streaming video playback (delegate to mpv)', non_goals)


if __name__ == '__main__':
    unittest.main()
