"""posture_checker.icon details beyond the acceptance tests."""

from __future__ import annotations

import logging

from posture_checker import icon, install, tray
from posture_checker.platform import autostart
from posture_checker.platform.registry import Registry


def test_icon_green_is_the_tray_green() -> None:
    """Decision 1: the app icon is the tray's monitoring dot."""
    assert tray.COLOURS[tray.GREEN] == icon.GREEN


def test_radius_matches_the_tray_margin() -> None:
    """The tray draws ellipse(4, 4, 60, 60) on 64 px: radius 28 = 7/8 of the half side."""
    assert icon.RADIUS_NUM / icon.RADIUS_DEN == (64 / 2 - 4) / (64 / 2)


def test_coverage_is_symmetric_and_full_inside() -> None:
    rows = icon._coverage_rows(32)
    full = icon.SUPERSAMPLE**2
    assert rows == rows[::-1]
    assert all(row == row[::-1] for row in rows)
    assert rows[16][16] == full
    assert rows[0][0] == 0


def test_existing_icon_warns_when_missing(monkeypatch, tmp_path, caplog) -> None:
    monkeypatch.setattr(icon, "ICON_PATH", tmp_path / "none.ico")
    with caplog.at_level(logging.WARNING, logger="posture_checker.icon"):
        assert icon.existing_icon() is None
    assert "missing" in caplog.text


def test_register_aumid_removes_a_stale_icon_uri(monkeypatch, tmp_path) -> None:
    from acceptance.conftest import FakeRegistry
    from posture_checker.platform import windows

    registry: Registry = FakeRegistry()
    windows.register_aumid(registry)
    assert "IconUri" in registry.values(windows.AUMID_KEY)
    monkeypatch.setattr(icon, "ICON_PATH", tmp_path / "moved.ico")
    windows.register_aumid(registry)
    assert "IconUri" not in registry.values(windows.AUMID_KEY)


def test_install_main_uses_the_redirected_start_menu(monkeypatch, tmp_path, hunch_exe) -> None:
    """main() writes the Start menu entry into the (test-redirected) default folder."""
    from acceptance.conftest import FakeRegistry
    from posture_checker.platform import registry

    monkeypatch.setattr(registry, "WinRegistry", FakeRegistry)
    start_menu = autostart.default_start_menu_dir()
    assert tmp_path in start_menu.parents  # the autouse fixture, never the real folder
    assert install.main(["register", "--no-autostart"]) == 0
    assert (start_menu / autostart.SHORTCUT_NAME).exists()
    assert install.main(["unregister"]) == 0
    assert not (start_menu / autostart.SHORTCUT_NAME).exists()
