"""PyInstaller-friendly entry point."""
import sys

from ps2studio.cli import boot_cli
from ps2studio.ui import main

if __name__ == "__main__":
    if "--boot" in sys.argv[1:]:
        raise SystemExit(boot_cli(sys.argv[1:]))
    main()
