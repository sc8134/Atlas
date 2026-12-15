"""System tray presence owned by the Atlas background service."""

from __future__ import annotations

from collections.abc import Callable

import pystray
from PIL import Image, ImageDraw

ICON_SIZE = 64
ICON_BACKGROUND = (30, 41, 59, 255)
ICON_FOREGROUND = (226, 232, 240, 255)


class ServiceTray:
    """Keeps an always available tray entry while the service runs."""

    def __init__(self, tooltip: str, on_quit: Callable[[], None]) -> None:
        self._tooltip = tooltip
        self._on_quit = on_quit
        self._icon: pystray.Icon | None = None

    def start(self) -> None:
        """Show the tray icon and its menu."""
        menu = pystray.Menu(
            pystray.MenuItem(self._tooltip, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit Atlas Service", self._handle_quit),
        )
        self._icon = pystray.Icon(
            name="atlas-service",
            icon=build_tray_icon_image(),
            title=self._tooltip,
            menu=menu,
        )
        self._icon.run_detached()

    def stop(self) -> None:
        """Remove the tray icon during shutdown."""
        if self._icon is not None:
            self._icon.stop()
            self._icon = None

    def _handle_quit(self) -> None:
        if self._icon is not None:
            self._icon.stop()
            self._icon = None
        self._on_quit()


def build_tray_icon_image() -> Image.Image:
    """Render the tray glyph, an up arrow inside a rounded plate."""
    image = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (4, 4, ICON_SIZE - 4, ICON_SIZE - 4),
        radius=12,
        fill=ICON_BACKGROUND,
    )
    draw.polygon(
        [
            (ICON_SIZE // 2, 12),
            (ICON_SIZE - 16, 34),
            (ICON_SIZE // 2 + 6, 34),
            (ICON_SIZE // 2 + 6, 52),
            (ICON_SIZE // 2 - 6, 52),
            (ICON_SIZE // 2 - 6, 34),
            (16, 34),
        ],
        fill=ICON_FOREGROUND,
    )
    return image
