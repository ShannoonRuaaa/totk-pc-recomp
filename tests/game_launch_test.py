"""Windows Play policy must select the budget helper, preserve settings and fail clearly for incomplete installs."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from installer import game_launch


@unittest.skipUnless(os.name == 'nt', 'Windows launch policy')
class GameLaunchTest(unittest.TestCase):
    def test_install_is_relocatable_and_preserves_profile_and_ini(self):
        with tempfile.TemporaryDirectory(prefix='launch space ') as tmp:
            root = Path(tmp)
            (root / 'bin').mkdir()
            (root / 'bin' / game_launch.HELPER).write_bytes(b'fixture helper')
            dest = root / 'game folder'
            dest.mkdir()
            (dest / 'totk.ini').write_text('render_scale = 100\n')
            (dest / 'profile').mkdir()
            (dest / 'profile/save.dat').write_bytes(b'user data')
            game_launch.install(dest, SimpleNamespace(root=root))
            self.assertEqual((dest / 'totk.ini').read_text(), 'render_scale = 100\n')
            self.assertEqual((dest / 'profile/save.dat').read_bytes(), b'user data')
            renamed = root / 'relocated game'
            dest.rename(renamed)
            before = os.environ.copy()
            command, env = game_launch.command_and_environment(renamed)
            self.assertEqual(command, [str(renamed / game_launch.HELPER), '--resident-mib', '3328', '--', str(renamed / 'totk.exe')])
            self.assertEqual(env['TOTK_UPLOAD_BLOCK_MIB'], '4')
            self.assertEqual(env['TOTK_XLATE_PROCS'], '1')
            self.assertEqual(env['TOTK_PREWARM_XLATE'], '1')
            self.assertEqual(os.environ.copy(), before)
            script = (renamed / 'Play.cmd').read_text()
            self.assertIn('setlocal', script)
            self.assertIn('"%~dp0totk.exe" %*', script)
            self.assertNotIn(str(root), script)

    def test_old_install_uses_existing_native_game(self):
        with tempfile.TemporaryDirectory() as tmp:
            command, _ = game_launch.command_and_environment(tmp)
            self.assertEqual(command, [str(Path(tmp) / 'totk.exe')])

    def test_developer_layout_builds_helper_and_reports_compiler_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / 'game'
            dest.mkdir()
            layout = SimpleNamespace(root=root, dev=True, clang=root / 'compiler.exe')
            with patch.object(game_launch.subprocess, 'run') as run:
                run.return_value = SimpleNamespace(returncode=0, stderr='')
                game_launch.install(dest, layout)
                command = run.call_args.args[0]
                self.assertEqual(command[0], str(layout.clang))
                self.assertIn(str(root / 'installer/memory_launcher.c'), command)
                self.assertEqual(command[-1], str(dest / game_launch.HELPER))
                run.return_value = SimpleNamespace(returncode=1, stderr='compiler failed')
                with self.assertRaisesRegex(OSError, 'compiler failed'):
                    game_launch.install(dest, layout)

    def test_policy_rejects_malformed_unknown_and_missing_helper(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for policy in ('{', json.dumps({'format': 2}),
                           json.dumps({'format': 1, 'low_memory': True, 'resident_mib': 3328})):
                with self.subTest(policy=policy):
                    (dest / game_launch.POLICY).write_text(policy)
                    with self.assertRaises(OSError):
                        game_launch.command_and_environment(dest)


if __name__ == '__main__':
    unittest.main()
