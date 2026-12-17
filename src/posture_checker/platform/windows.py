"""Windows integration: native toast notifications with action buttons."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable

from posture_checker import icon
from posture_checker.inference import FORWARD_HEAD, SLOUCH, TOO_CLOSE
from posture_checker.platform.registry import Registry

log = logging.getLogger(__name__)

APP_DISPLAY_NAME = "Hunch"
#: Application User Model ID: how Windows attributes our toasts to an app.
AUMID = "PostureChecker.App"
#: Per-user AUMID registration: DisplayName and IconUri (spec Stage 2 app icon, I7).
AUMID_KEY = rf"Software\Classes\AppUserModelId\{AUMID}"

MESSAGES = {
    SLOUCH: ("You're slouching", "Sit back and lift your chest."),
    FORWARD_HEAD: ("Your head is drifting forward", "Bring your ears back over your shoulders."),
    TOO_CLOSE: ("You're too close to the screen", "Move back to arm's length."),
}

#: Windows NotificationSetting values (other than 0, "enabled") and what to tell the user.
BLOCKED_REASONS = {
    1: "notifications from Hunch are turned off in Settings > System > Notifications",
    2: "notifications are turned off for your Windows account (Settings > System > Notifications)",
    3: "notifications are disabled by a group policy on this PC",
    4: "Windows rejected the app's notification registration",
}

_ARG_WRONG = "wrong"
_ARG_PAUSE = "pause"
_ARG_OPEN = "open"


def register_aumid(registry: Registry) -> None:
    """Register the app's toast identity for the current user (no admin needed).

    Windows only shows toasts with working buttons for a registered AUMID.
    ``IconUri`` gives the toasts the app icon (spec I7); without the icon file it
    is left out (and a stale one removed), so Windows uses its default icon.
    """
    registry.set_value(AUMID_KEY, "DisplayName", APP_DISPLAY_NAME)
    path = icon.existing_icon()
    if path is not None:
        registry.set_value(AUMID_KEY, "IconUri", str(path))
        return
    try:
        registry.delete_value(AUMID_KEY, "IconUri")
    except FileNotFoundError:
        pass  # never written
    except OSError as error:
        log.warning("could not remove the stale toast icon value: %r", error)


class ToastNotifier:
    """Shows a posture alert with "Wrong alert" and "Pause 30 min" buttons.

    Button callbacks only work while this process is alive, which is fine for a
    background app; the tray menu offers the same actions as a fallback.
    """

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise RuntimeError("ToastNotifier needs Windows")
        from windows_toasts import InteractableWindowsToaster

        from posture_checker.platform.registry import WinRegistry

        register_aumid(WinRegistry())
        self._toaster = InteractableWindowsToaster(APP_DISPLAY_NAME, notifierAUMID=AUMID)

    def blocked_reason(self) -> str | None:
        """Why Windows would silently drop our toasts, or None if it will show them.

        Windows gives no error when notifications are off; the toast just never
        appears. Asking up front lets the app say so instead.
        """
        try:
            setting = int(self._toaster.toastNotifier.setting)
        except OSError:
            return None  # cannot tell; assume toasts work
        return BLOCKED_REASONS.get(setting)

    def alert(
        self,
        alert_id: int,
        label: str,
        on_wrong: Callable[[], None],
        on_pause: Callable[[], None],
    ) -> None:
        from windows_toasts import Toast, ToastActivatedEventArgs, ToastButton

        title, advice = MESSAGES.get(label, ("Check your posture", "Sit upright."))

        def activated(event: ToastActivatedEventArgs) -> None:
            if event.arguments == _ARG_WRONG:
                on_wrong()
            elif event.arguments == _ARG_PAUSE:
                on_pause()

        toast = Toast(
            text_fields=[title, advice],
            # One group: a new alert replaces the old one instead of stacking up.
            group="posture-alert",
            on_activated=activated,
            actions=(
                ToastButton("Wrong alert", arguments=_ARG_WRONG),
                ToastButton("Pause 30 min", arguments=_ARG_PAUSE),
            ),
        )
        self._toaster.show_toast(toast)

    def message(self, text: str, on_action: Callable[[], None] | None = None) -> None:
        """A plain toast; with ``on_action``, clicking it (or "Open") calls it."""
        from windows_toasts import Toast, ToastActivatedEventArgs, ToastButton

        def activated(_event: ToastActivatedEventArgs) -> None:
            if on_action is not None:
                on_action()

        toast = Toast(
            text_fields=[APP_DISPLAY_NAME, text],
            group="posture-message",
            on_activated=activated if on_action is not None else None,
            actions=(ToastButton("Open", arguments=_ARG_OPEN),) if on_action is not None else (),
        )
        self._toaster.show_toast(toast)


class ConsoleNotifier:
    """Fallback that prints alerts; used with ``run --no-toast`` and off Windows."""

    def alert(
        self,
        alert_id: int,
        label: str,
        on_wrong: Callable[[], None],
        on_pause: Callable[[], None],
    ) -> None:
        title, advice = MESSAGES.get(label, ("Check your posture", "Sit upright."))
        print(f"\n*** ALERT #{alert_id}: {title}. {advice}")

    def message(self, text: str, on_action: Callable[[], None] | None = None) -> None:
        print(f"\n*** {text}")
