"""Optional command-line entry to the same bundled Play! adapter as the GUI."""
from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .play_engine import LaunchError, find_bundled_play, start_play


def boot_cli(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog="PS2Studio")
    parser.add_argument("--boot", required=True, metavar="ARCHIVO",
                        help="Inicia un ISO o ELF local con el motor incluido.")
    parser.add_argument("--profile", default="auto",
                        choices=("auto", "speed", "balanced", "quality", "ultra"))
    parser.add_argument("--vulkan", action="store_true")
    parser.add_argument("--mesa", action="store_true",
                        help="Utiliza el motor Mesa local si está instalado.")
    parser.add_argument("--fullscreen", action="store_true")
    options = parser.parse_args(argv)
    try:
        executable = find_bundled_play(software=options.mesa)
        if executable is None:
            raise LaunchError("No se encuentra el motor Play! local solicitado.")
        process = start_play(executable, options.boot, fullscreen=options.fullscreen,
                             profile=options.profile, vulkan=options.vulkan)
    except LaunchError as exc:
        # PyInstaller's windowed executable may not have a console.
        if sys.stderr is not None:
            print(exc, file=sys.stderr)
        return 2
    return process.wait()
