Status: approved

Approved by the owner on 2026-12-17 with the recommended answer to all five decisions.

# Stage 2 addition: an application icon and a Start menu entry for Hunch

## 1. Goal

Hunch should look like an installed Windows app in the portfolio demo video.
Today the only icon is the tray dot, which is drawn at runtime. The Startup
shortcut and the toasts show generic Windows icons, and Hunch does not appear
in Start search. This addition adds one icon file to the repo, made by a script
so it can be rebuilt. It also gives Hunch a Start menu entry, and uses the icon
on both shortcuts, on the toasts and on Hunch's own windows.

## 2. Decisions for the owner

1. **What the icon looks like.** Recommended: the tray's green "monitoring"
   dot, `(46, 160, 67)`, in a transparent square, with the same margin as the
   tray (4/64 of the side) and smooth edges. Hunch then looks the same in the
   tray, in Start and on the toasts. The trade-off is that a plain dot is less
   distinctive than an app logo. The alternative is the dot with a simple white
   upright-figure mark, which looks more like an app but needs a round of design
   feedback from you.
2. **How the icon file is made, given the privacy guard.**
   `tests/test_privacy.py` fails any source in `src/` or `scripts/` that calls
   `.save(` (and similar), so `scripts/make_icon.py` cannot use Pillow's
   `Image.save`. Recommended: a small pure-Python ICO encoder in
   `src/posture_checker/icon.py`. It computes the pixels from the circle's
   geometry, with no Pillow, no camera and no file input, and returns the ICO
   bytes. `scripts/make_icon.py` writes those bytes with `Path.write_bytes`. This
   does write a picture to disk, but the picture is drawn from code alone, never
   from a camera frame, which is what the privacy rule protects. To make that
   checkable, behaviour I2 adds a test that the encoder and the script import no
   camera, pose or image-encoding code. `tests/test_privacy.py` is not changed.
   The alternative is to add `make_icon.py` to an allow-list in
   `test_privacy.py`. That weakens the test, which `CLAUDE.md` forbids, so it is
   not offered.
3. **Commit the `.ico`, or build it at install time.** Recommended: commit
   `src/posture_checker/assets/hunch.ico`, about 300 KB uncompressed. A test
   checks that it matches what `icon.py` produces byte for byte, so the file
   can never drift from the code. The trade-off is one binary file in git; the
   `.gitignore` image rule lists only `png`, `jpg`, `bmp`, `mp4` and `avi`,
   which is aimed at camera output. The alternative is for `install.ps1` to
   build it: there is then no binary in git, but a fresh clone has no icon until
   install runs, and the shortcuts need a fixed path anyway.
4. **Fallback if the toast does not accept an `.ico`.** Microsoft's examples
   for the AUMID registry key use a PNG for `IconUri`, and no documentation
   found says whether an `.ico` works. Recommended: try the `.ico` first (live
   check L4). If it fails, stop and come back to you rather than adding a PNG,
   because a committed `.png` conflicts with `.gitignore` and writing one would
   need an exception to the privacy guard.
5. **Window icons for Settings and Calibrate.** Recommended: yes. Set
   `hunch.ico` as the Tk window icon, so the title bars and taskbar buttons stop
   showing Tk's feather icon in the video. It is a one-line change in each UI
   module. The alternative is to leave them as they are.

## 3. Behaviour

**I1 Icon file.** `src/posture_checker/assets/hunch.ico` exists and is a valid
ICO file with exactly these square images: 16, 20, 24, 32, 40, 48, 64 and 256
px. Each image is a 32-bit BGRA bitmap with transparency. Every image shows the
same design, chosen in decision 1: the green circle `(46, 160, 67)` on a fully
transparent background, with the circle's edge anti-aliased.
`posture_checker.icon.ICON_PATH` gives its absolute path.

**I2 Reproducible, synthetic icon.** `posture_checker.icon.ico_bytes()`
returns the icon file's bytes. It gives the same bytes on every run and does not
depend on the Pillow version. `scripts/make_icon.py` writes those bytes to
`ICON_PATH` and prints the path. The committed file equals `ico_bytes()`.
Neither `icon.py` nor `make_icon.py` imports `cv2`, `mediapipe`, `PIL`,
`posture_checker.capture` or a network module. `tests/test_privacy.py` stays
unchanged and passing.

**I3 Startup shortcut icon.** `enable_autostart` writes `Startup\Hunch.lnk`
exactly as before (target `hunch.exe`, no arguments, repo working folder,
minimised), and also sets the shortcut's icon to `ICON_PATH`, index 0.

**I4 Start menu entry.** `posture_checker.install register` also writes
`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Hunch.lnk`. It has target
`hunch.exe`, no arguments, the repo root as working folder, the normal window
style, the icon `ICON_PATH` index 0, and the description "Hunch posture
checker". It is written whether or not autostart is on (`--no-autostart`
affects only the Startup shortcut). Running register again overwrites it, so
there is only ever one. If `hunch.exe` is missing, register fails with the same
clear message as for autostart and writes neither shortcut.

**I5 Removing the Start menu entry.** `posture_checker.install unregister`
deletes the Start menu `Hunch.lnk`. It raises no error if the file is missing,
and a failure to delete it does not stop the rest of the uninstall.
`uninstall.ps1` without a venv (its fallback branch) deletes the same file.
Turning autostart off in Settings deletes only the Startup shortcut and leaves
the Start menu entry.

**I6 Missing icon file.** If `ICON_PATH` does not exist when a shortcut is
written, the shortcut is still written without an icon and a warning is
logged. A missing icon never stops Hunch from installing or starting.

**I7 Toast icon.** Both the installer's registration
(`install.register`) and the app's start-up registration (`register_aumid` in
`platform/windows.py`) write the string value `IconUri` = `ICON_PATH` under
`HKCU\Software\Classes\AppUserModelId\PostureChecker.App`, next to
`DisplayName`. Both go through the injectable `Registry` interface. Unregister
still deletes the whole key, so the icon value goes with it. If the icon file
is missing, `IconUri` is not written (as in I6). The toast identity
`PostureChecker.App` does not change.

**I8 Window icons** (if decision 5 is yes). The Settings and Calibrate windows
use `hunch.ico` as their window icon. If the file is missing, they open with
Tk's default icon and no error.

**I9 Unchanged.** The tray icon (the status-coloured dot, drawn at runtime),
the tray menu, `hunch.exe`, the toast identity, the data folder and the Startup
shortcut's name and target stay the same. `tray.py` is not edited (Stage 3, PR
#5, changes its menu).

## 4. Acceptance tests

All tests use the `FakeShortcutWriter` and `FakeRegistry` from
`tests/acceptance/conftest.py` and folders under `tmp_path`. No test runs
`powershell.exe`, writes the real registry, or touches the real Startup or
Start menu folders. The autouse fixture in `tests/conftest.py` also points the
default Start menu folder at a temporary folder.

The shortcut writer's interface gains an `icon` argument (a path or `None`),
so the test-writer extends `FakeShortcutWriter` to record it.

- **I1:** parse `ICON_PATH` with the `struct` module: the header is
  `0, 1, count=8`; the eight entries are 16, 20, 24, 32, 40, 48, 64 and 256
  px (256 stored as 0), 32 bits per pixel, and the offsets and sizes stay
  inside the file. For each image, the centre pixel is `(46, 160, 67, 255)`
  and the corner pixels have alpha 0.
- **I2:** `ico_bytes() == ICON_PATH.read_bytes()`, and two calls return equal
  bytes. Run `scripts/make_icon.py` with `ICON_PATH` patched to a `tmp_path`
  file, then check that file equals `ico_bytes()`. An AST scan of `icon.py` and
  `make_icon.py` finds none of the forbidden imports.
- **I3:** `enable_autostart` with a fake writer and the `hunch_exe` fixture
  records one shortcut at `startup/Hunch.lnk` with `icon == ICON_PATH` and the
  other fields as in the rename spec.
- **I4:** `install.register(..., start_menu_dir=tmp)` records `tmp/Hunch.lnk`
  with the I4 fields. With `autostart=False` the Start menu shortcut is still
  recorded and the Startup one is not. Calling register twice leaves one file.
  With `hunch.exe` missing, register raises and the writer recorded nothing.
- **I5:** after register, unregister removes `tmp/Hunch.lnk`. Unregister on an
  empty folder raises nothing. When deleting the Start menu file fails, the
  AUMID key is still deleted. Settings' "start at sign-in" off removes the
  Startup shortcut and leaves the Start menu one. A text check confirms that
  `uninstall.ps1`'s fallback branch removes `Start Menu\Programs\Hunch.lnk`.
- **I6:** with `ICON_PATH` patched to a missing file, both shortcuts are
  recorded with `icon=None`, a warning is logged, and no error is raised.
- **I7:** after `install.register`, `FakeRegistry` holds
  `IconUri == str(ICON_PATH)` and `DisplayName == "Hunch"` under the AUMID
  key. `register_aumid(FakeRegistry())` writes the same two values. With the
  icon missing, `IconUri` is absent.
- **I8:** the Settings and Calibrate window builders call `iconbitmap` with
  `ICON_PATH`, checked with a fake Tk root or by patching. A missing icon file
  gives no exception.
- **I9:** `tray.icon_image` still returns a 64×64 image. The existing rename,
  autostart and privacy tests pass unchanged.

## 5. Live checks

Windows caches app icons and the display data for each AUMID. If an old or
generic icon shows up, sign out and back in (or restart Explorer from Task
Manager) and look again before calling a check failed.

- **L1 Install.** In the repo folder, run `.\install.ps1`. It completes, and
  Hunch's tray dot appears.
- **L2 Start search** (1 min). Press Start and type "Hunch". Hunch is listed as
  an app with the green-dot icon. Clicking it while Hunch is already running
  does nothing visible (see Risks).
- **L3 Startup apps** (1 min). In Settings > Apps > Startup and in Task
  Manager > Startup apps, "Hunch"/"hunch" is listed. Note which icon each
  shows (see Risks).
- **L4 Toast** (2 min). Trigger an alert, or use any Hunch message toast. The
  toast and its Action Center entry show the green-dot icon and "Hunch".
- **L5 Windows.** Open Settings… from the tray. The title bar and the taskbar
  button show the green dot, not a feather.
- **L6 Uninstall.** Run `.\uninstall.ps1`. Searching "Hunch" in Start no longer
  finds it (allow about a minute for the search index), and both shortcuts are
  gone.

## 6. Out of scope

- A version resource or embedded icon inside `hunch.exe`. Task Manager's
  Processes tab and the running app's taskbar entry, if it ever shows one, keep
  the generic exe icon. Changing that needs a build step that edits the
  launcher, which is a separate stage if wanted.
- An AUMID property on the Start menu shortcut. `WScript.Shell` cannot set it,
  and the registry route in I7 is enough for toasts.
- Showing a window (for example Settings) when Hunch is launched from Start
  while it is already running.
- Changing the tray icon, an installer or MSIX package, and a desktop shortcut.

## 7. Risks and limitations

- **Toasts may not accept an `.ico` as `IconUri`.** Microsoft's examples use a
  PNG. If L4 shows the generic icon after a sign-out, decision 4 applies and
  this comes back to the owner.
- **Startup apps may ignore the shortcut's icon.** Task Manager and Settings >
  Apps > Startup may take the icon from the target, `hunch.exe`, which has
  none, instead of from `IconLocation`. If L3 still shows the generic icon, it
  can only be fixed by an icon inside the exe (out of scope above). The spec
  then records the result instead of claiming the check passed.
- **Icon caches.** Windows caches shortcut icons and the data for each AUMID,
  so a check can show an old icon until sign-out or an Explorer restart. The
  live checks allow for this.
- **The shortcuts point into the repo folder.** If the checkout is moved, the
  icon, the target and `IconUri` all go stale until `install.ps1` is run again.
  This was already true for the Startup shortcut.
- **A binary file in git** (decision 3), about 300 KB because the images are
  stored uncompressed. Storing the 256 px image as PNG inside the ICO would make
  it smaller, but that means writing PNG data, which the privacy rule makes
  awkward.
- **Writing a picture to disk.** `make_icon.py` writes a picture, and the
  pattern in `test_privacy.py` does not catch `Path.write_bytes`. I2's import
  scan is what shows the picture is drawn from code alone. A reviewer should
  confirm that no camera data can reach `icon.py`.
- **Launching from Start while Hunch runs does nothing visible**, because the
  single-instance lock makes the second copy exit at once. In a demo video this
  can look like nothing happened, so launch it from Start only when Hunch is not
  already running.
