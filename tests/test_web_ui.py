"""Coverage for the UI handoff, its cookie session, and static serving."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from atlas_service.api.app import create_app
from atlas_service.application.ui_access import UI_SESSION_COOKIE, UiAccess
from atlas_service.container import ServiceContainer
from fastapi.testclient import TestClient


def test_handoff_tokens_are_single_use_and_expire() -> None:
    current = datetime(2025, 9, 12, 10, 0, tzinfo=UTC)
    access = UiAccess(clock=lambda: current)

    handoff = access.issue_handoff()
    session = access.exchange_handoff(handoff.token)

    assert session is not None
    assert access.authorize_session(session.token) is True
    assert access.exchange_handoff(handoff.token) is None
    assert access.authorize_session(None) is False

    stale = access.issue_handoff()
    current += timedelta(seconds=121)
    assert access.exchange_handoff(stale.token) is None


def test_sessions_expire_after_their_lifetime() -> None:
    current = datetime(2025, 9, 12, 10, 0, tzinfo=UTC)
    access = UiAccess(clock=lambda: current)
    session = access.exchange_handoff(access.issue_handoff().token)

    assert session is not None
    assert access.authorize_session(session.token) is True

    current += timedelta(hours=12, seconds=1)
    assert access.authorize_session(session.token) is False


def test_ui_start_rejects_missing_and_unknown_handoff_tokens(
    client: TestClient,
) -> None:
    missing = client.get("/ui/start")
    assert missing.status_code == 401

    unknown = client.get("/ui/start", params={"token": "not-a-token"})
    assert unknown.status_code == 401


def test_ui_start_sets_a_session_cookie_that_unlocks_the_api(
    container: ServiceContainer,
) -> None:
    handoff = container.ui_access.issue_handoff()
    with TestClient(create_app(container), follow_redirects=False) as client:
        started = client.get("/ui/start", params={"token": handoff.token})

        assert started.status_code == 303
        assert started.headers["location"] == "/ui"
        cookie_header = started.headers["set-cookie"]
        assert UI_SESSION_COOKIE in cookie_header
        assert "HttpOnly" in cookie_header
        assert "samesite=strict" in cookie_header.lower()

    with TestClient(create_app(container)) as client:
        handoff2 = container.ui_access.issue_handoff()
        client.get("/ui/start", params={"token": handoff2.token})

        assert client.cookies.get(UI_SESSION_COOKIE) is not None

        with_cookie = client.get("/api/v1/settings")
        assert with_cookie.status_code == 200

        client.cookies.delete(UI_SESSION_COOKIE)
        without_cookie = client.get("/api/v1/settings")
        assert without_cookie.status_code == 401


def test_web_bundle_is_served_from_the_service_origin(
    container: ServiceContainer,
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "dist"
    assets = bundle / "assets"
    assets.mkdir(parents=True)
    (bundle / "index.html").write_text(
        "<!doctype html><title>Atlas</title><div id='root'></div>",
        encoding="utf-8",
    )
    (assets / "app.js").write_text("console.log('atlas')", encoding="utf-8")

    with TestClient(create_app(container, web_root=bundle), follow_redirects=True) as client:
        root = client.get("/")
        assert root.status_code == 200
        assert "Atlas" in root.text
        assert "id='root'" in root.text

        index = client.get("/ui")
        assert index.status_code == 200
        assert "Atlas" in index.text
        assert "id='root'" in index.text

        script = client.get("/ui/assets/app.js")
        assert script.status_code == 200
        assert "atlas" in script.text

        guarded = client.get("/api/v1/settings")
        assert guarded.status_code == 401


def test_missing_web_bundle_keeps_the_api_available(
    container: ServiceContainer,
    tmp_path: Path,
) -> None:
    with TestClient(create_app(container, web_root=tmp_path / "absent")) as client:
        missing = client.get("/")
        assert missing.status_code == 404

        health = client.get("/healthz")
        assert health.status_code == 200
