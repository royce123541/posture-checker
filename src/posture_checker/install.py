"""The Python half of install.ps1 / uninstall.ps1.

Run as ``python -m posture_checker.install register [--no-autostart]`` or
``python -m posture_checker.install unregister [--remove-data]``. All changes
are per user (HKCU, the Startup and Start menu folders and the data folder);
nothing needs admin rights.
"""

from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from posture_checker import paths
from posture_checker.platform import autostart as shortcuts
from posture_checker.platform.autostart import (
    ShortcutWriter,
    create_start_menu_shortcut,
    describe_failure,
    disable_autostart,
    enable_autostart,
    remove_start_menu_shortcut,
    require_launcher,
)
from posture_checker.platform.registry import Registry
from posture_checker.platform.windows import AUMID_KEY, register_aumid

log = logging.getLogger(__name__)

__all__ = ["AUMID_KEY", "main", "register", "unregister"]


def register(
    registry: Registry,
    *,
    writer: ShortcutWriter,
    startup_dir: Path,
    start_menu_dir: Path | None = None,
    autostart: bool = True,
) -> None:
    """Register the toast identity, add the Start menu entry and, unless turned
    off, start at sign-in.

    ``start_menu_dir`` defaults to the real Start menu Programs folder. Raises
    ``AutostartError`` before writing any shortcut if hunch.exe is missing (I4).
    """
    if start_menu_dir is None:
        start_menu_dir = shortcuts.default_start_menu_dir()
    require_launcher()
    register_aumid(registry)
    create_start_menu_shortcut(writer=writer, start_menu_dir=start_menu_dir)
    if autostart:
        enable_autostart(registry, writer=writer, startup_dir=startup_dir)
    else:
        disable_autostart(registry, startup_dir=startup_dir)


def unregister(
    registry: Registry,
    *,
    startup_dir: Path,
    start_menu_dir: Path | None = None,
    remove_data: bool = False,
) -> None:
    """Undo ``register``. Never raises, so uninstall can always be re-run."""
    if start_menu_dir is None:
        start_menu_dir = shortcuts.default_start_menu_dir()
    try:
        disable_autostart(registry, startup_dir=startup_dir)
    except OSError:
        log.exception("could not remove the Startup shortcut or the old Run value")
    try:
        remove_start_menu_shortcut(start_menu_dir)
    except OSError:
        log.exception("could not remove the Start menu shortcut")
    try:
        registry.delete_key(AUMID_KEY)
    except FileNotFoundError:
        pass  # never registered, or already removed
    except OSError:
        log.exception("could not remove the AUMID key")
    if remove_data:
        try:
            shutil.rmtree(paths.app_dir())
        except OSError:
            log.exception("could not delete the data folder")


def main(argv: Sequence[str] | None = None) -> int:
    from posture_checker.platform.autostart import WScriptShortcutWriter, default_startup_dir
    from posture_checker.platform.registry import WinRegistry

    parser = argparse.ArgumentParser(prog="python -m posture_checker.install")
    sub = parser.add_subparsers(dest="command", required=True)
    reg = sub.add_parser("register")
    reg.add_argument("--no-autostart", action="store_true")
    unreg = sub.add_parser("unregister")
    unreg.add_argument("--remove-data", action="store_true")
    args = parser.parse_args(argv)

    registry = WinRegistry()
    startup_dir = default_startup_dir()
    if args.command == "register":
        try:
            register(
                registry,
                writer=WScriptShortcutWriter(),
                startup_dir=startup_dir,
                autostart=not args.no_autostart,
            )
        except (OSError, subprocess.SubprocessError) as error:
            print(
                f"Could not create the shortcuts ({describe_failure(error)})",
                file=sys.stderr,
            )
            return 1
        print(
            "Registered toast identity, Start menu entry"
            + ("" if args.no_autostart else " and autostart")
        )
    else:
        unregister(registry, startup_dir=startup_dir, remove_data=args.remove_data)
        print(
            "Removed autostart, Start menu entry and toast identity"
            + (" and data" if args.remove_data else "")
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
