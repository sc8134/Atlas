"""Unit coverage for the tray menu the packaged service exposes."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from atlas_service.runtime import tray as tray_module
from atlas_service.runtime.tray import (
    ServiceTray,
    TrayActions,
    build_tray_icon_image,
    build_tray_menu,
    descriptor_info_text,
    tray_status_text,
)

SEPARATOR_TEXT = "- - - -"


def _actions(calls: list[str]) -> TrayActions:
    def record(name: str) -> Callable[[], None]:
        def invoke() -> None:
            calls.append(name)

        return invoke

    return TrayActions(
        open_window=record("window"),
        open_data_folder=record("data"),
        open_logs_folder=record("logs"),
        show_descriptor_info=record("descriptor"),
        quit_service=record("quit"),
    )


def test_tray_menu_lists_status_window_folders_descriptor_and_quit() -> None:
    calls: list[str] = []
    menu = build_tray_menu(tray_status_text(54321), _actions(calls))

    texts = [str(item.text) for item in menu.items]
    assert texts == [
        "Atlas Service, listening on port 54321",
        SEPARATOR_TEXT,
        "Open Atlas",
        "Open data folder",
        "Open logs folder",
        "Descriptor info",
        SEPARATOR_TEXT,
        "Quit Atlas Service",
    ]


def test_tray_menu_keeps_the_status_line_read_only_and_actions_enabled() -> None:
    calls: list[str] = []
    menu = build_tray_menu(tray_status_text(1), _actions(calls))

    items = list(menu.items)
    assert items[0].enabled is False
    for item in items[2:-1]:
        assert item.enabled is True


def test_tray_menu_actions_invoke_the_wired_callbacks() -> None:
    calls: list[str] = []
    menu = build_tray_menu(tray_status_text(1), _actions(calls))

    expected_labels = [
        "Open Atlas",
        "Open data folder",
        "Open logs folder",
        "Descriptor info",
        "Quit Atlas Service",
    ]
    actionable = [item for item in menu.items if str(item.text) != SEPARATOR_TEXT][1:]
    assert [str(item.text) for item in actionable] == expected_labels
    for item in actionable:
        item(None)

    assert calls == ["window", "data", "logs", "descriptor", "quit"]


def test_descriptor_copy_names_the_port_and_the_token_file(tmp_path: Path) -> None:
    descriptor_path = tmp_path / "state" / "service.json"

    status = tray_status_text(51000)
    info = descriptor_info_text(51000, descriptor_path)

    assert status == "Atlas Service, listening on port 51000"
    assert "51000" in info
    assert str(descriptor_path) in info


def test_reveal_path_creates_the_folder_and_opens_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(tray_module.os, "startfile", opened.append, raising=False)
    target = tmp_path / "state" / "logs"

    tray_module.reveal_path(target)

    assert target.is_dir()
    assert opened == [str(target)]


def test_service_tray_menu_handlers_forward_to_the_wired_callbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window_calls: list[str] = []
    quit_calls: list[str] = []
    opened: list[str] = []
    monkeypatch.setattr(tray_module.os, "startfile", opened.append, raising=False)
    service_tray = ServiceTray(
        port=51234,
        data_directory=tmp_path / "data",
        log_directory=tmp_path / "logs",
        descriptor_path=tmp_path / "service.json",
        on_open_window=lambda: window_calls.append("window"),
        on_quit=lambda: quit_calls.append("quit"),
    )

    service_tray._open_window()
    service_tray._open_data_folder()
    service_tray._quit()

    assert window_calls == ["window"]
    assert opened == [str(tmp_path / "data")]
    assert quit_calls == ["quit"]


def test_tray_icon_image_renders_at_the_expected_size() -> None:
    image = build_tray_icon_image()

    assert image.size == (tray_module.ICON_SIZE, tray_module.ICON_SIZE)
    assert image.mode == "RGBA"
