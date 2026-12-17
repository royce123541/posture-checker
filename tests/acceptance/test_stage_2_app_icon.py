"""Stage 2 app icon acceptance tests (spec: docs/specs/stage-2-app-icon.md, I1-I9).

Interfaces the implementer must build (imported lazily inside the tests):

posture_checker.icon
    ICON_PATH: absolute Path of src/posture_checker/assets/hunch.ico. Every user
        of the icon reads ``icon.ICON_PATH`` at call time, so tests patch it.
    ico_bytes() -> bytes: the ICO file, deterministic, pure Python.
    set_window_icon(root) -> None: calls ``root.iconbitmap(default=str(ICON_PATH))``
        if the file exists; never raises (I8).
scripts/make_icon.py: ``main() -> int`` writes ico_bytes() to icon.ICON_PATH.
ShortcutWriter.create(path, target, arguments, working_dir, minimised,
    icon=None, description=""): icon is the IconLocation file (index 0) or None.
posture_checker.install.register(registry, *, writer, startup_dir,
    start_menu_dir=None, autostart=True) and
    unregister(registry, *, startup_dir, start_menu_dir=None, remove_data=False):
    start_menu_dir defaults to the real Start menu Programs folder.
posture_checker.platform.windows.register_aumid(registry): writes DisplayName and
    IconUri under the AUMID key through the Registry interface.
settings_ui.run_window and calibrate_ui.run_window call set_window_icon(root).
"""

from __future__ import annotations

import ast
import importlib.util
import logging
import re
import struct
import sys
from importlib import import_module
from pathlib import Path

import pytest

from acceptance.conftest import AUMID_KEY

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src" / "posture_checker"
MAKE_ICON = REPO / "scripts" / "make_icon.py"
#: The sizes I1 names, in pixels.
SIZES = [16, 20, 24, 32, 40, 48, 64, 256]
#: The tray's "monitoring" green, which the icon matches (decision 1).
GREEN = (46, 160, 67)
FORBIDDEN_IMPORTS = (
    "cv2",
    "mediapipe",
    "PIL",
    "posture_checker.capture",
    "socket",
    "requests",
    "httpx",
    "aiohttp",
    "urllib",
    "http",
    "ftplib",
    "smtplib",
)
DESCRIPTION = "Hunch posture checker"


def icon():
    return import_module("posture_checker.icon")


def install():
    return import_module("posture_checker.install")


def auto():
    return import_module("posture_checker.platform.autostart")


def load_make_icon():
    spec = importlib.util.spec_from_file_location("make_icon", MAKE_ICON)
    assert spec is not None and spec.loader is not None, "scripts/make_icon.py is missing"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_ico(data: bytes) -> dict[int, tuple[int, int, bytes]]:
    """Map size -> (bits per pixel, header size, image bytes) for every entry."""
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind) == (0, 1), "not an ICO header"
    entries: dict[int, tuple[int, int, bytes]] = {}
    for i in range(count):
        width, height, _colours, _res, planes, bpp, size, offset = struct.unpack_from(
            "<BBBBHHII", data, 6 + 16 * i
        )
        assert planes == 1, "an ICO entry has one colour plane"
        assert width == height, "icons are square"
        assert offset + size <= len(data), "entry runs past the end of the file"
        side = width or 256
        image = data[offset : offset + size]
        header_size = struct.unpack_from("<I", image, 0)[0]
        entries[side] = (bpp, header_size, image)
    return entries


def pixel(image: bytes, side: int, x: int, y: int) -> tuple[int, int, int, int]:
    """RGBA of (x, y) from a 32-bit bottom-up DIB entry (y counted from the top)."""
    row = side - 1 - y
    start = 40 + (row * side + x) * 4
    b, g, r, a = image[start : start + 4]
    return r, g, b, a


# --- I1 icon file -----------------------------------------------------------


def test_icon_file_exists_in_the_package():
    """I1: ICON_PATH is src/posture_checker/assets/hunch.ico and exists."""
    path = icon().ICON_PATH
    assert path.is_absolute()
    assert path == SRC / "assets" / "hunch.ico"
    assert path.is_file()


def test_icon_has_the_eight_sizes_as_32_bit_bitmaps():
    """I1: exactly 16-256 px, 32 bpp, uncompressed BITMAPINFOHEADER entries."""
    entries = parse_ico(icon().ICON_PATH.read_bytes())
    assert sorted(entries) == SIZES
    for side, (bpp, header_size, image) in entries.items():
        assert bpp == 32, side
        assert header_size == 40, f"{side} px is not a plain bitmap entry"
        width, height = struct.unpack_from("<ii", image, 4)
        assert (width, height) == (side, 2 * side), side


@pytest.mark.parametrize("side", SIZES)
def test_each_size_is_a_green_dot_on_transparent(side):
    """I1: opaque tray green at the centre, fully transparent corners."""
    _bpp, _header, image = parse_ico(icon().ICON_PATH.read_bytes())[side]
    centre = side // 2
    assert pixel(image, side, centre, centre) == (*GREEN, 255)
    for x, y in ((0, 0), (side - 1, 0), (0, side - 1), (side - 1, side - 1)):
        assert pixel(image, side, x, y)[3] == 0, (side, x, y)


@pytest.mark.parametrize("side", SIZES)
def test_dot_edge_is_anti_aliased(side):
    """I1: every size has partly transparent edge pixels.

    The whole image is checked, not one row: at 256 px the edge crosses the
    centre row exactly on pixel boundaries, so that row alone has no partial alpha.
    """
    _bpp, _header, image = parse_ico(icon().ICON_PATH.read_bytes())[side]
    alphas = image[40 + 3 : 40 + side * side * 4 : 4]
    assert any(0 < a < 255 for a in alphas)


# --- I2 reproducible, synthetic ---------------------------------------------


def test_committed_icon_equals_the_generator_output():
    """I2: ico_bytes() is deterministic and equals the committed file."""
    first = icon().ico_bytes()
    assert first == icon().ico_bytes()
    assert first == icon().ICON_PATH.read_bytes()


def test_make_icon_script_writes_the_generator_output(monkeypatch, tmp_path):
    """I2: scripts/make_icon.py writes ico_bytes() to ICON_PATH."""
    target = tmp_path / "assets" / "hunch.ico"
    target.parent.mkdir()
    monkeypatch.setattr(icon(), "ICON_PATH", target)
    assert load_make_icon().main() == 0
    assert target.read_bytes() == icon().ico_bytes()


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
            names.extend(f"{node.module}.{alias.name}" for alias in node.names)
    return names


@pytest.mark.parametrize("path", [SRC / "icon.py", MAKE_ICON], ids=lambda p: p.name)
def test_icon_code_imports_no_camera_image_or_network_code(path):
    """I2: the icon is drawn from code alone, never from a camera or a network."""
    offenders = [
        name
        for name in _imports(path)
        for bad in FORBIDDEN_IMPORTS
        if name == bad or name.startswith(bad + ".")
    ]
    assert offenders == []


# --- I3 Startup shortcut icon -------------------------------------------------


def test_startup_shortcut_uses_the_icon(hunch_exe, registry, shortcut_writer, startup_dir):
    """I3: Hunch.lnk as before, plus icon = ICON_PATH."""
    auto().enable_autostart(registry, writer=shortcut_writer, startup_dir=startup_dir)
    (call,) = shortcut_writer.created
    assert call["path"] == startup_dir / "Hunch.lnk"
    assert Path(call["target"]) == hunch_exe
    assert call["arguments"] == ""
    assert Path(call["working_dir"]) == auto().REPO_ROOT
    assert call["minimised"] is True
    assert Path(call["icon"]) == icon().ICON_PATH


# --- I4 Start menu entry ------------------------------------------------------


def _start_menu_call(writer, start_menu_dir):
    calls = [c for c in writer.created if Path(c["path"]).parent == start_menu_dir]
    assert len(calls) == 1, calls
    return calls[0]


def test_register_writes_the_start_menu_shortcut(
    hunch_exe, registry, shortcut_writer, startup_dir, start_menu_dir
):
    """I4: Start menu Hunch.lnk -> hunch.exe, normal window, icon and description."""
    install().register(
        registry, writer=shortcut_writer, startup_dir=startup_dir, start_menu_dir=start_menu_dir
    )
    call = _start_menu_call(shortcut_writer, start_menu_dir)
    assert call["path"] == start_menu_dir / "Hunch.lnk"
    assert Path(call["target"]) == hunch_exe
    assert call["arguments"] == ""
    assert Path(call["working_dir"]) == auto().REPO_ROOT
    assert call["minimised"] is False
    assert Path(call["icon"]) == icon().ICON_PATH
    assert call["description"] == DESCRIPTION
    assert (start_menu_dir / "Hunch.lnk").exists()
    assert (startup_dir / "Hunch.lnk").exists()


def test_start_menu_shortcut_is_written_without_autostart(
    hunch_exe, registry, shortcut_writer, startup_dir, start_menu_dir
):
    """I4: --no-autostart affects only the Startup shortcut."""
    install().register(
        registry,
        writer=shortcut_writer,
        startup_dir=startup_dir,
        start_menu_dir=start_menu_dir,
        autostart=False,
    )
    _start_menu_call(shortcut_writer, start_menu_dir)
    assert [Path(c["path"]).parent for c in shortcut_writer.created] == [start_menu_dir]
    assert not (startup_dir / "Hunch.lnk").exists()


def test_register_twice_leaves_one_start_menu_shortcut(
    hunch_exe, registry, shortcut_writer, startup_dir, start_menu_dir
):
    """I4: running register again overwrites, never duplicates."""
    for _ in range(2):
        install().register(
            registry,
            writer=shortcut_writer,
            startup_dir=startup_dir,
            start_menu_dir=start_menu_dir,
        )
    assert [p.name for p in start_menu_dir.iterdir()] == ["Hunch.lnk"]


@pytest.mark.parametrize("autostart", [True, False], ids=["autostart", "no-autostart"])
def test_missing_hunch_exe_writes_neither_shortcut(
    monkeypatch, tmp_path, registry, shortcut_writer, startup_dir, start_menu_dir, autostart
):
    """I4: no hunch.exe -> the clear autostart error, and no shortcut at all."""
    scripts = tmp_path / "bare-venv" / "Scripts"
    scripts.mkdir(parents=True)
    (scripts / "python.exe").write_text("")
    monkeypatch.setattr(sys, "executable", str(scripts / "python.exe"))
    with pytest.raises(auto().AutostartError, match=r"hunch\.exe not found"):
        install().register(
            registry,
            writer=shortcut_writer,
            startup_dir=startup_dir,
            start_menu_dir=start_menu_dir,
            autostart=autostart,
        )
    assert shortcut_writer.created == []
    assert list(start_menu_dir.iterdir()) == []
    assert list(startup_dir.iterdir()) == []


# --- I5 removing the Start menu entry ------------------------------------------


def test_unregister_removes_the_start_menu_shortcut(
    hunch_exe, registry, shortcut_writer, startup_dir, start_menu_dir
):
    """I5: unregister deletes Start menu Hunch.lnk."""
    install().register(
        registry, writer=shortcut_writer, startup_dir=startup_dir, start_menu_dir=start_menu_dir
    )
    install().unregister(registry, startup_dir=startup_dir, start_menu_dir=start_menu_dir)
    assert list(start_menu_dir.iterdir()) == []
    assert list(startup_dir.iterdir()) == []


def test_unregister_on_an_empty_folder_raises_nothing(registry, startup_dir, start_menu_dir):
    """I5: safe to run without a prior install."""
    install().unregister(registry, startup_dir=startup_dir, start_menu_dir=start_menu_dir)


def test_start_menu_delete_failure_does_not_stop_uninstall(registry, startup_dir, start_menu_dir):
    """I5: if the Start menu file cannot be deleted, the AUMID key still goes."""
    (start_menu_dir / "Hunch.lnk").mkdir()  # a folder: unlink fails with an OSError
    registry.set_value(AUMID_KEY, "DisplayName", "Hunch")
    install().unregister(registry, startup_dir=startup_dir, start_menu_dir=start_menu_dir)
    assert AUMID_KEY not in registry.keys


def test_settings_autostart_off_keeps_the_start_menu_entry(
    hunch_exe, tmp_path, registry, shortcut_writer, startup_dir, start_menu_dir
):
    """I5: turning autostart off removes only the Startup shortcut."""
    settings_ui = import_module("posture_checker.settings_ui")
    install().register(
        registry, writer=shortcut_writer, startup_dir=startup_dir, start_menu_dir=start_menu_dir
    )
    controller = settings_ui.SettingsController(
        tmp_path / "config.json", registry, writer=shortcut_writer, startup_dir=startup_dir
    )
    assert controller.store({"autostart": False}) is None
    assert not (startup_dir / "Hunch.lnk").exists()
    assert (start_menu_dir / "Hunch.lnk").exists()


def test_uninstall_script_fallback_removes_the_start_menu_shortcut():
    """I5: uninstall.ps1 without a venv also removes Start Menu\\Programs\\Hunch.lnk."""
    text = (REPO / "uninstall.ps1").read_text(encoding="utf-8")
    fallback = text.split("} else {", 1)[1]
    assert re.search(r'GetFolderPath\("Programs"\)|Start Menu\\Programs', fallback)
    assert "Hunch.lnk" in fallback


# --- I6 missing icon file -----------------------------------------------------------


def test_missing_icon_still_writes_both_shortcuts(
    monkeypatch, tmp_path, caplog, hunch_exe, registry, shortcut_writer, startup_dir, start_menu_dir
):
    """I6: no icon file -> shortcuts with icon=None, a warning, no error."""
    monkeypatch.setattr(icon(), "ICON_PATH", tmp_path / "missing" / "hunch.ico")
    with caplog.at_level(logging.WARNING):
        install().register(
            registry,
            writer=shortcut_writer,
            startup_dir=startup_dir,
            start_menu_dir=start_menu_dir,
        )
    assert len(shortcut_writer.created) == 2
    assert all(c["icon"] is None for c in shortcut_writer.created)
    assert any(r.levelno >= logging.WARNING for r in caplog.records)
    assert (start_menu_dir / "Hunch.lnk").exists()
    assert (startup_dir / "Hunch.lnk").exists()


# --- I7 toast icon ---------------------------------------------------------------------


def test_register_writes_icon_uri(
    hunch_exe, registry, shortcut_writer, startup_dir, start_menu_dir
):
    """I7: after install.register the AUMID key holds DisplayName and IconUri."""
    install().register(
        registry, writer=shortcut_writer, startup_dir=startup_dir, start_menu_dir=start_menu_dir
    )
    values = registry.values(AUMID_KEY)
    assert values["DisplayName"] == "Hunch"
    assert values["IconUri"] == str(icon().ICON_PATH)


def test_runtime_registration_writes_icon_uri(registry):
    """I7: register_aumid(registry) writes the same two values."""
    windows = import_module("posture_checker.platform.windows")
    assert windows.AUMID == "PostureChecker.App"
    windows.register_aumid(registry)
    values = registry.values(AUMID_KEY)
    assert values["DisplayName"] == "Hunch"
    assert values["IconUri"] == str(icon().ICON_PATH)


def test_missing_icon_writes_no_icon_uri(monkeypatch, tmp_path, registry):
    """I7: no icon file -> no IconUri, DisplayName still written."""
    windows = import_module("posture_checker.platform.windows")
    monkeypatch.setattr(icon(), "ICON_PATH", tmp_path / "missing.ico")
    windows.register_aumid(registry)
    values = registry.values(AUMID_KEY)
    assert values["DisplayName"] == "Hunch"
    assert "IconUri" not in values


# --- I8 window icons ---------------------------------------------------------------------


class FakeRoot:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[dict[str, str]] = []
        self.error = error

    def iconbitmap(self, bitmap: str | None = None, default: str | None = None) -> None:
        if self.error is not None:
            raise self.error
        self.calls.append({"bitmap": bitmap, "default": default})


def test_set_window_icon_uses_the_icon_file():
    """I8: the Tk root gets hunch.ico as its (default) window icon."""
    root = FakeRoot()
    icon().set_window_icon(root)
    assert root.calls == [{"bitmap": None, "default": str(icon().ICON_PATH)}]


def test_set_window_icon_with_missing_file_is_a_no_op(monkeypatch, tmp_path):
    """I8: no icon file -> Tk's default icon, no error."""
    monkeypatch.setattr(icon(), "ICON_PATH", tmp_path / "missing.ico")
    root = FakeRoot()
    icon().set_window_icon(root)
    assert root.calls == []


def test_set_window_icon_swallows_tk_errors():
    """I8: a Tk error setting the icon never stops the window from opening."""
    icon().set_window_icon(FakeRoot(error=RuntimeError("TclError stand-in")))


@pytest.mark.parametrize("module", ["settings_ui.py", "calibrate_ui.py"])
def test_windows_set_the_icon(module):
    """I8: run_window in Settings and Calibrate calls set_window_icon(root)."""
    tree = ast.parse((SRC / module).read_text(encoding="utf-8"))
    (run_window,) = [
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "run_window"
    ]
    calls = [
        n
        for n in ast.walk(run_window)
        if isinstance(n, ast.Call)
        and getattr(n.func, "attr", getattr(n.func, "id", None)) == "set_window_icon"
    ]
    assert calls, f"{module} run_window does not call set_window_icon"
    assert any(isinstance(a, ast.Name) and a.id == "root" for c in calls for a in c.args)


# --- I9 unchanged ---------------------------------------------------------------------------


def test_tray_icon_is_still_drawn_at_runtime():
    """I9: the tray keeps its 64x64 status dot."""
    tray = import_module("posture_checker.tray")
    assert tray.icon_image(tray.GREEN).size == (64, 64)
