# SPDX-License-Identifier: AGPL-3.0-or-later
"""The registry on a real PostgreSQL. Needs SHOWRUNNER_TEST_DATABASE_URL; skipped without it."""

import json
import math
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import PurePosixPath
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from showrunner.store.db import to_json
from showrunner.store.registry import Registry
from showrunner.targets.base import DesiredFile, FileKind

pytestmark = pytest.mark.anyio

A1 = UUID("97769e09-f6ec-4d0b-86d0-3237df31f35b")
A2 = UUID("97769e09-0000-4000-8000-000000000002")
ASSET = UUID("712f0482-ba03-4739-a060-cea85f44e17d")


@pytest.fixture
async def registry(session: AsyncSession) -> AsyncIterator[Registry]:
    yield Registry(session)


def link(path: str = "show/Season 2024/v1.mp4", target: str = "/mnt/immich/v1.mp4") -> DesiredFile:
    return DesiredFile(
        PurePosixPath(path), FileKind.LINK, A1, ASSET, link_target=PurePosixPath(target)
    )


async def test_migrations_created_the_tables(session: AsyncSession) -> None:
    version = await session.scalar(text("SELECT version_num FROM alembic_version"))
    assert version == "0022"


async def test_people(registry: Registry) -> None:
    await registry.remember_people({"◈ Anna": A1, "◈ Boris": A2})
    await registry.remember_people({"◈ Anna": ASSET})
    await registry.commit()
    assert await registry.people() == {"◈ Anna": ASSET, "◈ Boris": A2}


async def test_pending_marks(registry: Registry) -> None:
    await registry.add_show(A1, "Summer")
    await registry.add_show(A2, "Winter")
    assert await registry.pending() == set()
    await registry.mark_pending({A1, A2})
    await registry.mark_pending(set())
    assert await registry.pending() == {A1, A2}
    await registry.clear_pending({A1})
    assert await registry.pending() == {A2}


async def test_show_folder_is_set_once(registry: Registry) -> None:
    row = await registry.add_show(A1, "Summer / lake")
    assert row.folder_name == "Summer lake [imm-97769e09]"
    assert row.season_mode == "year"
    await registry.commit()
    shows = await registry.shows()
    assert shows[A1].folder_name == "Summer lake [imm-97769e09]"
    assert shows[A1].album_updated_at is None


async def test_same_name_and_id_start_get_different_folders(registry: Registry) -> None:
    first = await registry.add_show(A1, "Summer")
    second = await registry.add_show(A2, "Summer")
    assert first.folder_name == "Summer [imm-97769e09]"
    assert second.folder_name == "Summer [imm-97769e09-00004000]"


async def test_record_update_forget(registry: Registry) -> None:
    await registry.add_show(A1, "Summer")
    nfo = DesiredFile(PurePosixPath("show/tvshow.nfo"), FileKind.SHOW_NFO, A1, content=b"<tvshow/>")
    await registry.record(link())
    await registry.record(nfo)
    await registry.commit()

    entries = {str(e.path): e for e in await registry.entries()}
    assert set(entries) == {"show/Season 2024/v1.mp4", "show/tvshow.nfo"}
    recorded = entries["show/Season 2024/v1.mp4"]
    assert recorded.kind is FileKind.LINK
    assert recorded.link_target == PurePosixPath("/mnt/immich/v1.mp4")
    assert (recorded.album_id, recorded.asset_id) == (A1, ASSET)
    assert entries["show/tvshow.nfo"].content_hash == nfo.content_hash
    assert entries["show/tvshow.nfo"].link_target is None

    await registry.record(link(target="/mnt/immich/moved/v1.mp4"))
    await registry.forget(PurePosixPath("show/tvshow.nfo"))
    await registry.commit()
    entries = {str(e.path): e for e in await registry.entries()}
    assert set(entries) == {"show/Season 2024/v1.mp4"}
    assert str(entries["show/Season 2024/v1.mp4"].link_target) == "/mnt/immich/moved/v1.mp4"


async def test_stamps(registry: Registry) -> None:
    await registry.add_show(A1, "Summer")
    updated = datetime(2026, 11, 13, 11, 44, 51, tzinfo=UTC)
    modified = datetime(2026, 11, 13, 11, 44, 52, tzinfo=UTC)
    await registry.set_stamps(A1, updated, modified)
    await registry.commit()
    row = (await registry.shows())[A1]
    assert (row.album_updated_at, row.assets_modified_at) == (updated, modified)


async def test_files_and_marks_are_kept_per_target(registry: Registry) -> None:
    await registry.add_show(A1, "Summer")
    await registry.record(link(), "jellyfin")
    await registry.record(link(target="/mnt/immich/other.mp4"), "kodi")
    await registry.commit()
    jellyfin, kodi = await registry.entries("jellyfin"), await registry.entries("kodi")
    assert [str(e.link_target) for e in jellyfin] == ["/mnt/immich/v1.mp4"]
    assert [str(e.link_target) for e in kodi] == ["/mnt/immich/other.mp4"]

    await registry.forget(PurePosixPath("show/Season 2024/v1.mp4"), "kodi")
    assert len(await registry.entries("jellyfin")) == 1 and await registry.entries("kodi") == []

    await registry.mark_pending({A1}, "kodi")
    await registry.mark_pending({A1}, "kodi")  # twice is the same as once
    assert await registry.pending("kodi") == {A1} and await registry.pending("jellyfin") == set()
    await registry.clear_pending({A1}, "kodi")
    assert await registry.pending("kodi") == set()


async def test_numbers_json_cannot_hold_are_kept_as_null(registry: Registry) -> None:
    """PostgreSQL refuses NaN and infinity in JSON; one such value stopped every sync."""
    await registry.save_photo_look(
        ASSET,
        "sum",
        1,
        {"quality": {"sharpness": math.nan}, "seen": [1.0, -math.inf]},
        horizon={"v": 1, "roll": 8.09, "roll_uncertainty": math.inf},
    )
    await registry.commit()
    row = (await registry.photo_looks([ASSET]))[ASSET]
    assert row.look == {"quality": {"sharpness": None}, "seen": [1.0, None]}
    assert row.horizon == {"v": 1, "roll": 8.09, "roll_uncertainty": None}


def test_ordinary_json_is_written_as_before() -> None:
    value = {"a": [1, 2.5, "x", None, True], "b": {"c": "й"}}
    assert to_json(value) == json.dumps(value)
