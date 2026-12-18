# SPDX-License-Identifier: AGPL-3.0-or-later
"""The status of the sync on the page, and a pass on request."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any
from uuid import UUID

import httpx2
import pytest
from fastapi.testclient import TestClient

from showrunner import scheduler as scheduler_module
from showrunner.app import create_app
from showrunner.config import Settings
from showrunner.model.show import Skipped, SkipReason
from showrunner.scheduler import State, one_pass
from showrunner.sync.executor import Outcome, Result
from showrunner.sync.plan import Action, ActionType, Plan
from showrunner.sync.service import SyncReport
from showrunner.targets.base import FileKind
from test_auth import APP_KEY, SECRET, Immich

ALBUM = UUID(int=1)


@pytest.fixture
def client(empty_database: str) -> Iterator[TestClient]:
    immich = Immich()
    settings = Settings(
        _env_file=None,
        immich_url="http://immich.test",
        immich_api_key=APP_KEY,
        database_url=empty_database,
        secret_key=SECRET,
    )
    app = create_app(
        settings, run_scheduler=False, immich_transport=httpx2.MockTransport(immich.handler)
    )
    with TestClient(app) as test_client:
        yield test_client


def sign_in(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login", json={"email": "jellyfin@lab.test", "password": "pass-jf"}
    )
    assert response.status_code == 200


def report() -> SyncReport:
    action = Action(ActionType.CREATE, PurePosixPath("Show/tvshow.nfo"), FileKind.SHOW_NFO, ALBUM)
    result = SyncReport(
        dry_run=False, target="jellyfin", plan=Plan(actions=(action,)), albums=3, created=5
    )
    result.skipped = [("Summer", Skipped(UUID(int=2), "VID_1.mp4", SkipReason.NO_PATH_MAPPING))]
    result.foreign = [Outcome(action, Result.FOREIGN, "the file was changed by somebody else")]
    result.pictures_failed = ["Show/x-thumb.jpg: not JPEG"]
    return result


def test_status_needs_sign_in(client: TestClient) -> None:
    assert client.get("/api/status").status_code == 401
    assert client.post("/api/sync", json={}).status_code == 401


def test_status_shows_the_last_pass(client: TestClient) -> None:
    sign_in(client)
    state: State = client.app.state.status  # type: ignore[attr-defined]
    state.record([report()], ["refreshed the show"])
    data: dict[str, Any] = client.get("/api/status").json()
    assert data["ok"] is True and data["shows"] == 3 and data["created"] == 5
    assert data["skipped"] == [
        {"album": "Summer", "file": "VID_1.mp4", "reason": "no_path_mapping"}
    ]
    assert data["foreign"] == [
        {"path": "Show/tvshow.nfo", "detail": "the file was changed by somebody else"}
    ]
    assert data["pictures_failed"] == ["Show/x-thumb.jpg: not JPEG"]
    assert data["sync_interval_seconds"] == 300


def test_sync_now_and_force(client: TestClient) -> None:
    sign_in(client)
    state: State = client.app.state.status  # type: ignore[attr-defined]
    assert client.post("/api/sync", json={}).status_code == 202
    assert state.wake.is_set() and state.full_next and not state.force_next
    client.post("/api/sync", json={"force": True})
    assert state.force_next


def test_a_pass_uses_and_clears_the_request(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[dict[str, Any]] = []

    async def fake_sync(
        settings: Any, sessions: Any, **kwargs: Any
    ) -> tuple[list[SyncReport], list[str]]:
        seen.append(kwargs)
        return [report()], []

    monkeypatch.setattr(scheduler_module, "sync_once", fake_sync)
    state = State()
    state.last_full_sync_at = datetime.now(UTC)
    state.request(force=True)

    asyncio.run(one_pass(None, None, state))  # type: ignore[arg-type]
    asyncio.run(one_pass(None, None, state))  # type: ignore[arg-type]
    assert seen == [
        {"full": True, "force": True, "again": frozenset()},
        {"full": False, "force": False, "again": frozenset()},
    ]
    assert state.last_ok is True and not state.running


def test_a_failed_pass_is_shown(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(
        settings: Any, sessions: Any, **kwargs: bool
    ) -> tuple[list[SyncReport], list[str]]:
        raise OSError("disk full")

    monkeypatch.setattr(scheduler_module, "sync_once", broken)
    state = State()
    asyncio.run(one_pass(None, None, state))  # type: ignore[arg-type]
    assert state.last_ok is False and state.errors == ["disk full"]
    assert state.last_sync_at is not None


def test_a_pass_with_two_targets_is_summed() -> None:
    jellyfin, kodi = report(), report()
    kodi.target, kodi.created, kodi.media_server_pending = "kodi", 2, 4
    jellyfin.media_server_pending = 1
    kodi.errors = ["kodi: create x: denied"]
    state = State()
    state.record([jellyfin, kodi], [])
    assert (state.created, state.shows, state.jellyfin_pending) == (7, 3, 1)
    assert state.last_ok is False and state.errors == ["kodi: create x: denied"]
    # Videos skipped in Immich are the same for every target and are listed once.
    assert len(state.skipped) == 1 and len(state.pictures_failed) == 2


def test_access_log_leaves_out_reads_that_succeed() -> None:
    import logging

    from showrunner.app import QuietAccessLog

    def record(method: str, path: str, status: int) -> logging.LogRecord:
        return logging.LogRecord(
            "uvicorn.access",
            logging.INFO,
            "",
            0,
            '%s - "%s %s HTTP/%s" %d',
            ("192.0.2.5:5000", method, path, "1.1", status),
            None,
        )

    quiet = QuietAccessLog()
    assert not quiet.filter(record("GET", "/api/status", 200))
    assert not quiet.filter(record("GET", "/_app/immutable/x.js", 200))
    assert not quiet.filter(record("GET", "/albums/1", 304))
    assert quiet.filter(record("PATCH", "/api/shows/1", 200))
    assert quiet.filter(record("POST", "/api/sync", 202))
    assert quiet.filter(record("GET", "/api/status", 401))
    assert quiet.filter(record("GET", "/api/health", 500))


def test_kodi_that_is_off_is_said_once(caplog: pytest.LogCaptureFixture) -> None:
    state = State()
    off = SyncReport(dry_run=False, target="kodi", media_server_offline=True)
    with caplog.at_level("INFO", logger="showrunner.scheduler"):
        state.record([off], [])
        state.record([off], [])
        assert state.kodi_offline and state.last_ok is True
        state.record([SyncReport(dry_run=False, target="kodi")], [])
    messages = [r.getMessage() for r in caplog.records]
    assert messages == [
        "Kodi does not answer (it is off?): the changes wait for it",
        "Kodi answers again",
    ]
    assert not state.kodi_offline


def test_a_quick_pass_reads_the_albums_with_work_left(monkeypatch: pytest.MonkeyPatch) -> None:
    """0.7.0-rc.1 left them to the full pass once an hour: photos and music crawled."""
    seen: list[frozenset[UUID]] = []
    left = report()
    left.unfinished_albums = frozenset({ALBUM})
    left.photos_waiting = 12

    async def fake_sync(
        settings: Any, sessions: Any, **kwargs: Any
    ) -> tuple[list[SyncReport], list[str]]:
        seen.append(kwargs["again"])
        return [left], []

    monkeypatch.setattr(scheduler_module, "sync_once", fake_sync)
    state = State()
    state.last_full_sync_at = datetime.now(UTC)
    asyncio.run(one_pass(None, None, state))  # type: ignore[arg-type]
    asyncio.run(one_pass(None, None, state))  # type: ignore[arg-type]
    assert seen == [frozenset(), frozenset({ALBUM})]
    assert state.unfinished == {ALBUM} and state.photos_waiting == 12


def test_albums_that_only_wait_for_the_hours_of_drawing_are_left_till_then() -> None:
    state = State()
    waiting = report()
    waiting.unfinished_albums = frozenset({ALBUM})
    waiting.draws_from = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)
    state.record([waiting], [])
    assert state.again(datetime(2026, 12, 18, 12, 0, tzinfo=UTC)) == frozenset()
    assert state.again(datetime(2026, 12, 18, 23, 5, tzinfo=UTC)) == {ALBUM}
    waiting.music_waiting = 3
    state.record([waiting], [])
    assert state.again(datetime(2026, 12, 18, 12, 0, tzinfo=UTC)) == {ALBUM}, "music to look at"


def test_the_page_sees_what_the_pass_does(client: TestClient) -> None:
    from showrunner.progress import Activity, Step

    sign_in(client)
    state: State = client.app.state.status  # type: ignore[attr-defined]
    waiting = report()
    waiting.photos_waiting, waiting.slideshows_for_photos = 40, 2
    state.record([waiting], [])
    state.running = True
    state.activity = Activity(Step.PHOTOS, 3, 40, "Holidays")
    data: dict[str, Any] = client.get("/api/status").json()
    assert data["activity"] == {"step": "photos", "done": 3, "total": 40, "detail": "Holidays"}
    assert data["photos_waiting"] == 40 and data["slideshows_for_photos"] == 2
    state.running = False
    assert client.get("/api/status").json()["activity"] is None
