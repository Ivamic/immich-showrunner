# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tables."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, LargeBinary, MetaData, String, Text, false, func, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Names for constraints, so that migrations can refer to them.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class ShowRow(Base):
    """An album that is or was a show. The row stays when the album is no longer shared: if it is
    shared again, the show comes back in the same folder and with the same settings."""

    __tablename__ = "show"

    album_id: Mapped[UUID] = mapped_column(primary_key=True)
    # Set once; renaming the album does not change it.
    folder_name: Mapped[str] = mapped_column(Text, unique=True)
    season_mode: Mapped[str] = mapped_column(String(16), default="year", server_default="year")
    # Set on the page: the title of the show instead of the name of the album, and whether the
    # show is left out of the media server.
    title: Mapped[str | None] = mapped_column(Text)
    hidden: Mapped[bool] = mapped_column(default=False, server_default=false())
    # What the album looked like when its files were last brought in line; both unchanged means
    # that a quick sync may leave the album alone.
    album_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assets_modified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PersonRow(Base):
    """A person the app wrote into metadata, by the name the media server knows: its face in
    Immich is found through it, also on a pass that did not read the album again."""

    __tablename__ = "person"

    name: Mapped[str] = mapped_column(Text, primary_key=True)
    immich_id: Mapped[UUID] = mapped_column()
    seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class UiUser(Base):
    """The Immich user that signed in to the web page: always the user of the app."""

    __tablename__ = "ui_user"

    immich_user_id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text)
    # The Immich key for what the user does on the page (names of people, invitations), encrypted.
    write_key_encrypted: Mapped[str | None] = mapped_column(Text)
    can_write: Mapped[bool] = mapped_column(default=False, server_default=false())
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UiSession(Base):
    __tablename__ = "ui_session"

    # SHA-256 of the token in the cookie: a copy of the database opens no session.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    immich_user_id: Mapped[UUID] = mapped_column(
        ForeignKey("ui_user.immich_user_id", ondelete="CASCADE")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EpisodeEditRow(Base):
    """What the user changed on the page for one video of an album."""

    __tablename__ = "episode_edit"

    album_id: Mapped[UUID] = mapped_column(ForeignKey("show.album_id"), primary_key=True)
    asset_id: Mapped[UUID] = mapped_column(primary_key=True)
    title: Mapped[str | None] = mapped_column(Text)
    plot: Mapped[str | None] = mapped_column(Text)
    sort_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden: Mapped[bool] = mapped_column(default=False, server_default=false())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PersonDescriptionRow(Base):
    """The description of a person for Jellyfin, written on the page. Immich has no such field.
    Kept by the id in Immich, so that it survives renaming the person."""

    __tablename__ = "person_description"

    immich_id: Mapped[UUID] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class FileRow(Base):
    """A file the app created in the output folder. Only what is listed here is ever removed."""

    __tablename__ = "file"

    # The target whose output folder holds the file: `jellyfin` or `kodi`.
    target: Mapped[str] = mapped_column(String(16), primary_key=True)
    # Relative to the output folder of the target, with forward slashes.
    path: Mapped[str] = mapped_column(Text, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))
    album_id: Mapped[UUID] = mapped_column(ForeignKey("show.album_id"), index=True)
    asset_id: Mapped[UUID | None] = mapped_column()
    link_target: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    # For a picture: the version of the Immich picture it holds.
    source_version: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class PendingRow(Base):
    """A show whose files changed and that the media server of a target has not yet confirmed it
    knows about. Written together with the files, removed only after the media server answered."""

    __tablename__ = "media_server_pending"

    target: Mapped[str] = mapped_column(String(16), primary_key=True)
    album_id: Mapped[UUID] = mapped_column(ForeignKey("show.album_id"), primary_key=True)


class FrameLookRow(Base):
    """What was learned about the frames of a video for artwork: their quality, faces and
    where to crop them (not the pixels). A video whose checksum changed is looked at again."""

    __tablename__ = "frame_look"

    asset_id: Mapped[UUID] = mapped_column(primary_key=True)
    checksum: Mapped[str] = mapped_column(Text)
    # The way frames are looked at; a look of another version is made again.
    version: Mapped[int] = mapped_column()
    looks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # The video could not be read: not tried again until its checksum changes.
    failed: Mapped[bool] = mapped_column(default=False, server_default=false())
    analysed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PhotoLookRow(Base):
    """What was learned about a photo for slideshows (not its pixels): see `FrameLookRow`.
    `look` is empty for a photo that could not be read."""

    __tablename__ = "photo_look"

    asset_id: Mapped[UUID] = mapped_column(primary_key=True)
    checksum: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column()
    look: Mapped[dict[str, Any]] = mapped_column(JSONB)
    failed: Mapped[bool] = mapped_column(default=False, server_default=false())
    # The CLIP embedding (float16) and the model it was made with; empty while the model is not
    # there, so that the photo is looked at again once it is.
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, default=None)
    embedding_model: Mapped[str | None] = mapped_column(Text, default=None)
    # How the photo is turned (`showrunner.slideshow.horizon.Horizon`) and the model of GeoCalib
    # it was measured with; empty while the model is not there, as for the embedding.
    horizon: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    horizon_model: Mapped[str | None] = mapped_column(Text, default=None)
    # The SigLIP 2 vector of the photo (float16; `showrunner.slideshow.quality`) and the model it
    # was made with; empty while the model is not there, as for the embedding.
    vector: Mapped[bytes | None] = mapped_column(LargeBinary, default=None)
    vector_model: Mapped[str | None] = mapped_column(Text, default=None)
    analysed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ArtworkRow(Base):
    """The artwork of a show: its style (chosen at random once and kept), the seed of "other
    frames", and what the user froze."""

    __tablename__ = "artwork"

    album_id: Mapped[UUID] = mapped_column(ForeignKey("show.album_id"), primary_key=True)
    style_id: Mapped[str] = mapped_column(String(48))
    seed: Mapped[int] = mapped_column(default=0, server_default="0")
    # The poster of the show is the cover of the album in Immich, not a drawn one.
    use_cover: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Other frames for single pictures: slot key (`season_poster:2024`) -> seed.
    slot_seeds: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict, server_default="{}")
    # The jobs of the pictures as the last pass planned them (slot key -> job): what is shown.
    drawn_jobs: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Pinned pictures, kept as they were drawn whatever happens to the album.
    pinned_jobs: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class SlideshowSettingRow(Base):
    """The settings of slideshows made on the page (D-103): one row. Without it, slideshows
    are on (D-113)."""

    __tablename__ = "slideshow_setting"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    credits: Mapped[bool] = mapped_column(default=True, server_default=true())
    # The language of the text drawn in slideshows: the months of a part, the credits.
    language: Mapped[str] = mapped_column(String(8), default="en", server_default="en")
    # Where the photos were taken, a line under the title.
    places: Mapped[bool] = mapped_column(default=True, server_default=true())
    # The hours slideshows are drawn in (`showrunner.schedule_hours`); None: at any hour.
    schedule: Mapped[list[int] | None] = mapped_column(JSONB, default=None)


class UpdateCheckRow(Base):
    """Whether a newer release is out (`showrunner.updates`): one row. Without it, the check is
    on and has not run yet."""

    __tablename__ = "update_check"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    # The latest release found, e.g. "0.6.1", and the page of its release notes.
    latest: Mapped[str | None] = mapped_column(String(64), default=None)
    url: Mapped[str | None] = mapped_column(Text, default=None)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Why the last check failed: "unreachable", "http_<status>" or "bad_answer".
    error: Mapped[str | None] = mapped_column(String(32), default=None)


class AlbumSlideshowRow(Base):
    """The slideshows of an album as the user chose them, and what the last pass planned."""

    __tablename__ = "album_slideshow"

    album_id: Mapped[UUID] = mapped_column(ForeignKey("show.album_id"), primary_key=True)
    # False: no slideshows for this album; True or None: as the settings say.
    enabled: Mapped[bool | None] = mapped_column(default=None)
    # A mood chosen on the page (D-100); None: the one its photos suggest.
    mood: Mapped[str | None] = mapped_column(String(16), default=None)
    # "Other music": another order of the pieces of the mood.
    music_seed: Mapped[int] = mapped_column(default=0, server_default="0")
    # The places under the title: True or False for this album; None: as the settings say.
    places: Mapped[bool | None] = mapped_column(default=None)
    # Photos with a tilted horizon are turned level (D-134).
    level_horizon: Mapped[bool] = mapped_column(default=True, server_default=true())
    # The order of the photos: "time" or "meaning" (D-141).
    photo_order: Mapped[str] = mapped_column(String(16), default="time", server_default="time")
    # Poor photos left out and, with more than the music holds, the best chosen; off: every
    # photo but near copies and junk is shown (an album chosen by hand, D-141).
    cull: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Changed on the page since its slideshows were last all written: they are drawn before
    # those drawn again only for new rules (D-142).
    prompt: Mapped[bool] = mapped_column(default=False, server_default=false())
    # The mood its photos suggest and the slideshows of the last pass (for the page).
    auto_mood: Mapped[str | None] = mapped_column(String(16), default=None)
    planned: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")


class MusicSettingRow(Base):
    """A piece of music switched off on the page: no slideshow takes it."""

    __tablename__ = "music_setting"

    track_id: Mapped[str] = mapped_column(Text, primary_key=True)
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())


class StyleSettingRow(Base):
    """A style switched off on the page: no album gets it any more (pinned pictures keep it)."""

    __tablename__ = "style_setting"

    style_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
