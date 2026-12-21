"""System tray menu owned by the Atlas service."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

from atlas_service.logging_setup import get_logger

ICON_SIZE = 64
ICON_BACKGROUND = (30, 41, 59, 255)
ICON_FOREGROUND = (226, 232, 240, 255)

logger = get_logger("tray")


@dataclass(frozen=True, slots=True)
class TrayActions:
    """Operations the tray menu offers, injected so tests can record them."""

    open_window: Callable[[], None]
    open_data_folder: Callable[[], None]
    open_logs_folder: Callable[[], None]
    show_descriptor_info: Callable[[], None]
    quit_service: Callable[[], None]


def tray_status_text(port: int) -> str:
    """Tray copy naming the port the local API listens on."""
    return f"Atlas Service, listening on port {port}"


def descriptor_info_text(port: int, descriptor_path: Path) -> str:
    """Copy for the descriptor notification, port plus token file location."""
    return (
        f"Listening port: {port}\n"
        f"Descriptor and bearer token file: {descriptor_path}"
    )


def reveal_path(path: Path) -> None:
    """Open a directory in the platform file manager after ensuring it exists."""
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(path))
        return
    opener = "open" if sys.platform == "darwin" else "xdg-open"
    subprocess.run([opener, str(path)], check=False)


def build_tray_menu(status_text: str, actions: TrayActions) -> pystray.Menu:
    """Assemble the tray menu as data, so tests can build it without an icon."""
    return pystray.Menu(
        pystray.MenuItem(status_text, None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Open Atlas", actions.open_window),
        pystray.MenuItem("Open data folder", actions.open_data_folder),
        pystray.MenuItem("Open logs folder", actions.open_logs_folder),
        pystray.MenuItem("Descriptor info", actions.show_descriptor_info),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit Atlas Service", actions.quit_service),
    )


class ServiceTray:
    """Tray icon plus the menu that complements the desktop window."""

    def __init__(
        self,
        port: int,
        data_directory: Path,
        log_directory: Path,
        descriptor_path: Path,
        on_open_window: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._port = port
        self._data_directory = data_directory
        self._log_directory = log_directory
        self._descriptor_path = descriptor_path
        self._on_open_window = on_open_window
        self._on_quit = on_quit
        self._icon: pystray.Icon | None = None

    def start(self) -> None:
        """Show the tray icon and its menu."""
        status_text = tray_status_text(self._port)
        self._icon = pystray.Icon(
            name="atlas-service",
            icon=build_tray_icon_image(),
            title=status_text,
            menu=build_tray_menu(status_text, self._actions()),
        )
        self._icon.run_detached()
        logger.info("atlas tray menu is active on port %s", self._port)

    def stop(self) -> None:
        """Remove the tray icon during shutdown."""
        if self._icon is not None:
            self._icon.stop()
            self._icon = None

    def _actions(self) -> TrayActions:
        return TrayActions(
            open_window=self._open_window,
            open_data_folder=self._open_data_folder,
            open_logs_folder=self._open_logs_folder,
            show_descriptor_info=self._show_descriptor_info,
            quit_service=self._quit,
        )

    def _open_window(self) -> None:
        self._on_open_window()

    def _open_data_folder(self) -> None:
        reveal_path(self._data_directory)

    def _open_logs_folder(self) -> None:
        reveal_path(self._log_directory)

    def _show_descriptor_info(self) -> None:
        """Notify the port and the descriptor file location through pystray."""
        if self._icon is None:
            return
        try:
            self._icon.notify(
                descriptor_info_text(self._port, self._descriptor_path),
                title="Atlas Service descriptor",
            )
        except Exception as error:
            logger.warning("descriptor notification failed: %s", error)

    def _quit(self) -> None:
        self.stop()
        self._on_quit()


def _ico_path() -> Path:
    """Locate atlas.ico relative to the frozen bundle or the source tree."""
    # Frozen PyInstaller bundle: the ico is in the same dir as the exe.
    frozen_base = getattr(__import__("sys"), "_MEIPASS", None)
    if frozen_base is not None:
        candidate = Path(frozen_base) / "atlas.ico"
        if candidate.is_file():
            return candidate
    # Source checkout: installer/atlas.ico one level up from apps/.
    here = Path(__file__).resolve()
    for _ in range(6):
        candidate = here / "installer" / "atlas.ico"
        if candidate.is_file():
            return candidate
        here = here.parent
    return Path()


def build_tray_icon_image() -> Image.Image:
    """Return the Atlas tray icon.

    Loads installer/atlas.ico when present; falls back to the programmatically
    drawn arrow glyph so the tray always shows something even during development
    before the ICO has been generated.
    """
    ico = _ico_path()
    if ico.is_file():
        try:
            loaded = Image.open(ico)
            # Pick the 32x32 frame if the ICO carries multiple sizes.
            try:
                _ = loaded.size
                img = loaded.convert("RGBA").resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
                return img
            except Exception:
                pass
        except Exception:
            pass
    # Fallback: draw the arrow glyph.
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
