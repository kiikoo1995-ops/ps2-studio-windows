from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from ps2studio.cli import boot_cli


class BootCLITests(TestCase):
    @patch("ps2studio.cli.start_play")
    @patch("ps2studio.cli.find_bundled_play", return_value=Path("engine/play/Play.exe"))
    def test_only_bundled_engine_and_exact_path(self, locate, start):
        start.return_value.wait.return_value = 0
        self.assertEqual(boot_cli(["--boot", "game folder/game.elf", "--profile",
                                   "balanced", "--fullscreen"]), 0)
        locate.assert_called_once_with(software=False)
        start.assert_called_once_with(Path("engine/play/Play.exe"), "game folder/game.elf",
                                      fullscreen=True, profile="balanced", vulkan=False)

    @patch("ps2studio.cli.start_play")
    @patch("ps2studio.cli.find_bundled_play", return_value=None)
    def test_missing_engine_returns_error_without_process(self, locate, start):
        with redirect_stderr(StringIO()):
            self.assertEqual(boot_cli(["--boot", "game.elf", "--mesa"]), 2)
        locate.assert_called_once_with(software=True)
        start.assert_not_called()

    @patch("ps2studio.cli.start_play")
    @patch("ps2studio.cli.find_bundled_play", return_value=Path("engine/play/Play.exe"))
    def test_propagates_child_exit_status(self, locate, start):
        start.return_value.wait.return_value = 7
        self.assertEqual(boot_cli(["--boot", "demo.elf", "--vulkan"]), 7)
        start.assert_called_once_with(Path("engine/play/Play.exe"), "demo.elf",
                                      fullscreen=False, profile="auto", vulkan=True)
