# SPDX-License-Identifier: AGPL-3.0-or-later
"""Commands: `showrunner serve | sync | check | migrate | preview-titles`."""

import argparse
import asyncio
import logging
import os
import sys
from collections import Counter
from pathlib import Path

import uvicorn
from pydantic import ValidationError

from showrunner import __version__
from showrunner.config import Settings, get_settings
from showrunner.immich.client import ImmichError, can_download, is_supported
from showrunner.runner import (
    SetupError,
    check_api_key,
    immich_client,
    jellyfin_client,
    jellyfin_output_path,
    kodi_client,
    styles,
    sync_once,
)
from showrunner.slideshow.preview import preview_titles
from showrunner.store.db import make_engine, make_session_factory, upgrade
from showrunner.store.registry import Registry
from showrunner.sync.plan import ActionType
from showrunner.sync.service import SyncReport
from showrunner.targets.jellyfin.client import JellyfinError
from showrunner.targets.kodi.client import KodiError, folder_path

MAX_LISTED = 40


def print_reports(reports: list[SyncReport], notes: list[str]) -> None:
    first = reports[0]
    print("Dry run: nothing was written." if first.dry_run else "Sync finished.")
    print(f"  albums: {first.albums} (read: {first.albums_read})")
    for album, skipped in first.skipped:
        print(f"  skipped: {album} / {skipped.file_name} ({skipped.reason.value})")
    for report in reports:
        print(f"{report.target}:")
        print_report(report)
    for note in notes:
        print(f"  note: {note}")


def print_report(report: SyncReport) -> None:
    plan = report.plan
    counts = Counter(a.type for a in plan.actions)
    print(
        f"  planned: {counts[ActionType.CREATE]} to create, {counts[ActionType.REPLACE]} to "
        f"replace, {counts[ActionType.REMOVE]} to remove, {plan.unchanged} unchanged"
    )
    if not report.dry_run and not report.held:
        done = f"{report.created} created, {report.replaced} replaced, {report.removed} removed"
        print(f"  done: {done}")
    if report.dry_run:
        for action in plan.actions[:MAX_LISTED]:
            print(f"    {action.type.value:8} {action.path}")
        if len(plan.actions) > MAX_LISTED:
            print(f"    ... and {len(plan.actions) - MAX_LISTED} more")
    if report.held:
        print(
            f"HELD: the sync would remove {plan.links_removed} of {plan.links_before} links, "
            "which looks like a wrong API key or user. Nothing was changed. If it is right, run "
            "the sync again with --force."
        )
    if report.slideshows_drawn or report.slideshows_waiting:
        print(
            f"  slideshows: {report.slideshows_drawn} drawn, "
            f"{report.slideshows_waiting} left for the next sync"
        )
    for failed in report.slideshows_failed:
        print(f"  slideshow not drawn: {failed}")
    for failed in report.pictures_failed:
        print(f"  picture not taken: {failed}")
    for outcome in report.foreign:
        print(f"  left alone: {outcome.action.path} ({outcome.detail})")
    for error in report.errors:
        print(f"  ERROR: {error}")
    if report.media_server_offline:
        print("  the media server did not answer (it is off?): the changes wait for it")
    if report.media_server_pending:
        pending = report.media_server_pending
        print(f"  the media server still has to be told about {pending} show(s)")


async def cmd_sync(settings: Settings, args: argparse.Namespace) -> int:
    engine = make_engine(settings.database_url)
    try:
        reports, notes = await sync_once(
            settings,
            make_session_factory(engine),
            dry_run=args.dry_run,
            full=not args.quick,
            force=args.force,
        )
    finally:
        await engine.dispose()
    print_reports(reports, notes)
    return 0 if all(report.ok for report in reports) else 1


async def cmd_preview_titles(settings: Settings, out: Path, album: str | None) -> int:
    engine = make_engine(settings.database_url)
    try:
        async with immich_client(settings) as immich, make_session_factory(engine)() as session:
            written = await preview_titles(
                immich,
                Registry(session),
                styles(),
                out,
                data_dir=settings.data_dir,
                only=album,
            )
    finally:
        await engine.dispose()
    print(f"{len(written)} title(s) in {out}")
    return 0


async def cmd_check(settings: Settings) -> int:
    failed = False

    def line(ok: bool, text: str) -> None:
        nonlocal failed
        failed = failed or not ok
        print(("ok    " if ok else "FAIL  ") + text)

    try:
        async with immich_client(settings) as immich:
            version = await immich.server_version()
            line(is_supported(version), f"Immich {version} at {settings.immich_url}")
            for warning in await check_api_key(immich):
                print("note  " + warning)
            if settings.artwork:
                if can_download(await immich.api_key_info()):
                    line(True, "artwork: frames are read from the original videos")
                else:
                    print(
                        "note  artwork: the API key has no asset.download, so frames come from "
                        "the videos Immich converted for playing (smaller); add asset.download "
                        "to the key for sharper pictures"
                    )
            else:
                print("note  artwork is off (SHOWRUNNER_ARTWORK=false): posters are album covers")
            albums = await immich.albums()
            line(True, f"Immich: {len(albums)} album(s) visible to the API key")
    except (ImmichError, SetupError) as exc:
        line(False, f"Immich: {exc}")

    line(bool(settings.path_mappings), f"path mappings: {settings.path_map or '(none)'}")
    folders = {"Jellyfin": settings.jellyfin_dir, "Kodi": settings.kodi_output_dir}
    line(
        any(folders.values()),
        "an output folder is set (SHOWRUNNER_JELLYFIN_OUTPUT_DIR or SHOWRUNNER_KODI_OUTPUT_DIR)",
    )
    for name, out in folders.items():
        if out is not None:
            writable = out.is_dir() and os.access(out, os.W_OK)
            line(writable, f"{name} output folder {out} exists and is writable")

    jellyfin = jellyfin_client(settings)
    if settings.jellyfin_dir is None:
        if jellyfin is not None:
            print("note  Jellyfin is configured, but it has no output folder")
    elif jellyfin is None:
        print("note  Jellyfin is not configured (SHOWRUNNER_JELLYFIN_URL and _API_KEY)")
    else:
        try:
            async with jellyfin:
                line(True, f"Jellyfin {await jellyfin.version()} at {settings.jellyfin_url}")
                folder = jellyfin_output_path(settings)
                library = await jellyfin.library_id(folder)
                line(library is not None, f"Jellyfin has a library with the folder {folder}")
        except JellyfinError as exc:
            line(False, f"Jellyfin: {exc}")

    kodi = kodi_client(settings)
    if settings.kodi_output_dir is None:
        if kodi is not None:
            print("note  Kodi is configured, but it has no output folder")
    elif kodi is None:
        print("note  Kodi is not configured (SHOWRUNNER_KODI_URL): it is not told about changes")
    else:
        try:
            async with kodi:
                line(True, f"Kodi {await kodi.version()} at {settings.kodi_url}")
                path = settings.kodi_output_path
                if not path:
                    line(False, "SHOWRUNNER_KODI_OUTPUT_PATH: where Kodi sees the output folder")
                else:
                    reaches = await kodi.can_open(folder_path(path))
                    line(reaches, f"Kodi opens the folder {folder_path(path)}")
        except KodiError as exc:
            line(False, f"Kodi: {exc}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="showrunner", description="Showrunner for Immich")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="sync on a schedule and answer /api/health")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)

    sync = commands.add_parser("sync", help="one pass of the sync")
    sync.add_argument(
        "--dry-run", action="store_true", help="show what would change, write nothing"
    )
    sync.add_argument("--quick", action="store_true", help="leave unchanged albums alone")
    sync.add_argument("--force", action="store_true", help="carry out a mass removal")

    commands.add_parser("check", help="check the settings, Immich, Jellyfin and the folders")
    commands.add_parser("migrate", help="bring the database to the latest version")
    titles = commands.add_parser(
        "preview-titles",
        help="draw the titles of the slideshows into a folder, to look them over; nothing else "
        "is written",
    )
    titles.add_argument("--out", required=True, help="the folder for the pictures")
    titles.add_argument("--album", help="only albums whose name has this in it")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # One line per request to Immich and Jellyfin is too much for the log of a scheduler.
    for noisy in ("httpx2", "httpcore2", "alembic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    try:
        settings = get_settings()
    except ValidationError as exc:
        for error in exc.errors():
            name = "SHOWRUNNER_" + "_".join(str(part) for part in error["loc"]).upper()
            print(f"{name}: {error['msg']}", file=sys.stderr)
        return 2

    if args.command == "serve":
        uvicorn.run("showrunner.app:create_app", factory=True, host=args.host, port=args.port)
        return 0
    if args.command == "migrate":
        upgrade(settings.database_url)
        return 0
    try:
        if args.command == "check":
            return asyncio.run(cmd_check(settings))
        if args.command == "preview-titles":
            out = Path(args.out).resolve()
            out.mkdir(parents=True, exist_ok=True)
            upgrade(settings.database_url)
            return asyncio.run(cmd_preview_titles(settings, out, args.album))
        upgrade(settings.database_url)
        return asyncio.run(cmd_sync(settings, args))
    except (ImmichError, SetupError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
