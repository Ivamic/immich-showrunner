# SPDX-License-Identifier: AGPL-3.0-or-later
"""The parts of Immich API answers that the app uses (checked against Immich 3.4 and 4.0)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from pydantic.alias_generators import to_camel

# A name or a description: Immich 3 and 4 give "" when there is none, Immich 5 will give null.
Text = Annotated[str, BeforeValidator(lambda value: "" if value is None else value)]


class ImmichModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")


class ServerVersion(ImmichModel):
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


class ApiKeyInfo(ImmichModel):
    id: UUID
    name: str
    permissions: list[str]


class ImmichUser(ImmichModel):
    id: UUID
    name: Text
    email: str
    cluster_group_id: UUID | None = None


class LoginResult(ImmichModel):
    access_token: str
    user_id: UUID
    name: Text = ""


class AlbumUserInfo(ImmichModel):
    id: UUID
    name: Text


class AlbumUser(ImmichModel):
    user: AlbumUserInfo
    role: str


class Album(ImmichModel):
    id: UUID
    album_name: str
    description: Text = ""
    album_thumbnail_asset_id: UUID | None = None
    asset_count: int = 0
    updated_at: datetime
    # Changes when a video of the album changes (its description, for example); `updated_at` does
    # not. Renaming the album changes only `updated_at`. Both are needed to notice a change.
    last_modified_asset_timestamp: datetime | None = None
    album_users: list[AlbumUser] = Field(default_factory=list)

    @property
    def owner_id(self) -> UUID | None:
        return next((u.user.id for u in self.album_users if u.role == "owner"), None)


class Person(ImmichModel):
    id: UUID
    name: Text = ""


class OtherName(ImmichModel):
    """The name another user gave a shared person."""

    shared_by_id: UUID
    name: Text = ""


class PersonUser(ImmichModel):
    id: UUID
    name: Text


class SharedPerson(ImmichModel):
    """A person as the user of the key sees it in the list of people."""

    id: UUID
    name: Text = ""
    is_hidden: bool = False
    other_people: list[OtherName] = Field(default_factory=list)
    shared_by: list[PersonUser] = Field(default_factory=list)


class GroupRequest(ImmichModel):
    """An invitation into the cluster group of another user."""

    id: UUID
    cluster_group_id: UUID
    user_id: UUID


class ExifInfo(ImmichModel):
    description: str | None = None
    # Where a photo was taken, when the camera knew it.
    latitude: float | None = None
    longitude: float | None = None
    city: str | None = None
    country: str | None = None


class Asset(ImmichModel):
    id: UUID
    type: str
    owner_id: UUID
    original_path: str
    original_file_name: str
    # The time of filming on the clock of the place of filming, written as if it were UTC.
    local_date_time: datetime
    # Milliseconds since Immich 3.
    duration: int | None = None
    is_trashed: bool = False
    is_offline: bool = False
    visibility: str = "timeline"
    updated_at: datetime
    exif_info: ExifInfo | None = None
    people: list[Person] = Field(default_factory=list)
    # A short hash of the thumbnail; it changes when Immich makes the thumbnail again.
    thumbhash: str | None = None
    # A hash of the file itself (base64 SHA-1): it changes only when the video is replaced.
    checksum: str | None = None
    # A photo turned, cropped or mirrored in Immich (3.x): the file stays as it was, the edit is
    # kept apart and `thumbhash` changes with it; the edited picture comes only with `edited`.
    is_edited: bool = False
    # Size of a photo as it is shown, that is after turning it as its EXIF says.
    width: int | None = None
    height: int | None = None
    original_mime_type: str | None = None

    @property
    def description(self) -> str:
        return (self.exif_info.description if self.exif_info else None) or ""


class SearchPage(ImmichModel):
    items: list[Asset]
    # Since Immich 3.2; `next_page` is deprecated since then.
    next_cursor: str | None = None
    next_page: str | None = None
