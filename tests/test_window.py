"""Unit coverage for the native window over the service origin."""

from __future__ import annotations

from atlas_service.runtime.window import ServiceWindow, handoff_url


class RecordingHost:
    """Window host double that records the URLs it was asked to show."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def show(self, url: str) -> None:
        self.urls.append(url)

    def run_loop(self) -> None:
        pass


def test_handoff_url_carries_the_port_and_the_one_time_token() -> None:
    url = handoff_url(53124, "one-time-token")

    assert url == "http://127.0.0.1:53124/ui/start?token=one-time-token"


def test_service_window_shows_the_url_from_the_factory_each_time() -> None:
    host = RecordingHost()
    factory_calls: list[str] = []

    def url_factory() -> str:
        value = handoff_url(53125, f"token-{len(factory_calls)}")
        factory_calls.append(value)
        return value

    window = ServiceWindow(host=host, url_factory=url_factory)

    window.open()
    window.open()

    assert len(factory_calls) == 2
    assert host.urls == factory_calls
