"""Finished setup launches only an existing game and keeps errors actionable."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from installer import driver_help, game_launch, gui


class LaunchTest(unittest.TestCase):
    def app(self, dest):
        return SimpleNamespace(model=SimpleNamespace(dest=str(dest)), vars={}, play_button=Mock(), root=Mock(),
                               cat=lambda key, **kwargs: key)

    def test_existing_game_uses_install_folder_and_closes_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = driver_help.game_path(tmp)
            exe.touch()
            app = self.app(tmp)
            with patch.object(gui.subprocess, 'Popen') as spawn:
                gui.App.start_game(app)
                self.assertEqual(spawn.call_args.args[0], [str(exe)])
                self.assertEqual(spawn.call_args.kwargs['cwd'], tmp)
            app.root.destroy.assert_called_once()

    def test_missing_game_keeps_window_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = self.app(tmp)
            with patch.object(gui.subprocess, 'Popen') as spawn:
                gui.App.start_game(app)
                spawn.assert_not_called()
            app.root.destroy.assert_not_called()

    def test_launch_error_is_shown_and_window_stays_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            driver_help.game_path(tmp).touch()
            app = self.app(tmp)
            with patch.object(gui.subprocess, 'Popen', side_effect=OSError('cannot launch')), \
                 patch.object(gui.messagebox, 'showerror') as error:
                gui.App.start_game(app)
                error.assert_called_once()
            app.root.destroy.assert_not_called()

    def test_driver_links_only_for_graphics_errors(self):
        self.assertTrue(driver_help.needed(('check.vulkan_missing', {}, None)))
        self.assertTrue(driver_help.needed(('check.gpu_extensions', {}, None)))
        self.assertFalse(driver_help.needed(('check.disk_space', {}, None)))
        self.assertFalse(driver_help.needed(None))


    @unittest.skipUnless(os.name == 'nt', 'Windows memory-budget launcher')
    def test_finished_budgeted_install_uses_helper_and_preset(self):
        with tempfile.TemporaryDirectory(prefix='budgeted game ') as tmp:
            dest = Path(tmp)
            driver_help.game_path(dest).touch()
            (dest / game_launch.HELPER).touch()
            (dest / game_launch.POLICY).write_text('{"format":1,"low_memory":true,"resident_mib":3328}')
            app = self.app(dest)
            with patch.object(gui.subprocess, 'Popen') as spawn:
                gui.App.start_game(app)
                self.assertEqual(spawn.call_args.args[0][0], str(dest / game_launch.HELPER))
                self.assertEqual(spawn.call_args.args[0][1:4], ['--resident-mib', '3328', '--'])
                self.assertEqual(spawn.call_args.kwargs['env']['TOTK_UPLOAD_BLOCK_MIB'], '4')
            app.root.destroy.assert_called_once()

    @unittest.skipUnless(os.name == 'nt', 'Windows memory-budget launcher')
    def test_missing_budget_helper_keeps_setup_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            driver_help.game_path(dest).touch()
            (dest / game_launch.POLICY).write_text('{"format":1,"low_memory":true,"resident_mib":3328}')
            app = self.app(dest)
            with patch.object(gui.subprocess, 'Popen') as spawn, patch.object(gui.messagebox, 'showerror') as error:
                gui.App.start_game(app)
                spawn.assert_not_called()
                error.assert_called_once()
            app.root.destroy.assert_not_called()


if __name__ == '__main__':
    unittest.main()
