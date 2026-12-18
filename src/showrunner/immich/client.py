# SPDX-License-Identifier: AGPL-3.0-or-later
"""Async HTTP client for the Immich API. It only reads: the API key it is meant to be used with
has no permission to change anything."""

from collections.abc import AsyncIterator
from types import TracebackType
from typing import Any, Self
from uuid import UUID

import httpx2

from showrunner.artwork.worker import HttpSource
from showrunner.immich.models import (
    Album,
    ApiKeyInfo,
    Asset,
    GroupRequest,
    ImmichUser,
    LoginResult,
    SearchPage,
    ServerVersion,
    SharedPerson,
)
from showrunner.immich.pictures import PictureError, as_jpeg

DEFAULT_TIMEOUT_S = 30.0
SEARCH_PAGE_SIZE = 500
# Major versions of Immich the app works with: 4 is tested on every release, 3 was tested last
# with 0.7.1 and is kept working.
SUPPORTED_MAJORS = frozenset({3, 4})

# What the app reads with. `user.read` tells whose key it is.
REQUIRED_PERMISSIONS = frozenset(
    {"album.read", "asset.read", "asset.view", "person.read", "user.read"}
)
# Reading the original videos, for the frames of artwork; without it the frames come from the
# video Immich converted for playing, which may be smaller.
DOWNLOAD_PERMISSION = "asset.download"
ALL_PERMISSIONS = "all"


class ImmichError(Exception):
    """Base class for errors talking to Immich."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        # HTTP status of the answer of Immich; None when there was no answer.
        self.status = status


class ImmichUnreachableError(ImmichError):
    """The server did not answer (wrong URL, network problem, timeout)."""


class ImmichAuthError(ImmichError):
    """The API key was rejected."""


class ImmichPermissionError(ImmichError):
    """The API key lacks a permission required by the endpoint."""


class NotPictureError(ImmichError):
    """Immich gave something that can not be read as a picture."""


def api_base_url(url: str) -> str:
    url = url.rstrip("/")
    return url if url.endswith("/api") else url + "/api"


class ImmichClient:
    """Thin wrapper over the Immich REST API. Use as an async context manager."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        *,
        timeout: float = DEFAULT_TIMEOUT_S,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        """Without `api_key` only signing in works; the calls that take an Immich session token
        use it instead."""
        headers = {"Accept": "application/json"}
        if api_key:
            headers["x-api-key"] = api_key
        self._base_url = api_base_url(base_url)
        self._api_key = api_key or ""
        self._http = httpx2.AsyncClient(
            base_url=api_base_url(base_url), headers=headers, timeout=timeout, transport=transport
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx2.Response:
        try:
            response = await self._http.request(method, path, **kwargs)
        except httpx2.HTTPError as exc:
            raise ImmichUnreachableError(f"Immich did not answer: {exc!r}") from exc
        if response.status_code == 401:
            raise ImmichAuthError("Immich rejected the API key", 401)
        if response.status_code == 403:
            raise ImmichPermissionError(_message(response), 403)
        if response.status_code >= 400:
            raise ImmichError(
                f"Immich answered {response.status_code} to {method} {path}: {_message(response)}",
                response.status_code,
            )
        return response

    def video_source(self, asset_id: UUID, *, original: bool) -> tuple[str, dict[str, str]]:
        """Where a video is read from, and with which headers: the original file, or the
        video Immich converted for playing."""
        path = "original" if original else "video/playback"
        return f"{self._base_url}/assets/{asset_id}/{path}", {"x-api-key": self._api_key}

    def http_source(self, *, original: bool) -> HttpSource:
        """Where videos are read from, as plain data for the worker of artwork."""
        return HttpSource(self._base_url, self._api_key, original)

    async def server_version(self) -> ServerVersion:
        response = await self._request("GET", "/server/version")
        return ServerVersion.model_validate(response.json())

    async def current_user(self) -> ImmichUser:
        response = await self._request("GET", "/users/me")
        return ImmichUser.model_validate(response.json())

    # --- signing in: these take the token of an Immich session ---------------------------------

    async def login(self, email: str, password: str) -> LoginResult:
        response = await self._request(
            "POST", "/auth/login", json={"email": email, "password": password}
        )
        return LoginResult.model_validate(response.json())

    async def logout(self, token: str) -> None:
        await self._request("POST", "/auth/logout", headers=_bearer(token))

    async def api_keys(self, token: str) -> list[ApiKeyInfo]:
        response = await self._request("GET", "/api-keys", headers=_bearer(token))
        return [ApiKeyInfo.model_validate(item) for item in response.json()]

    async def create_api_key(self, token: str, name: str, permissions: list[str]) -> str:
        response = await self._request(
            "POST",
            "/api-keys",
            headers=_bearer(token),
            json={"name": name, "permissions": permissions},
        )
        return str(response.json()["secret"])

    async def delete_api_key(self, token: str, key_id: UUID) -> None:
        await self._request("DELETE", f"/api-keys/{key_id}", headers=_bearer(token))

    async def api_key_info(self) -> ApiKeyInfo:
        response = await self._request("GET", "/api-keys/me")
        return ApiKeyInfo.model_validate(response.json())

    async def albums(self) -> list[Album]:
        """Every album the user of the key can see: its own and the ones shared with it."""
        response = await self._request("GET", "/albums")
        return [Album.model_validate(item) for item in response.json()]

    async def preview(self, asset_id: UUID) -> bytes:
        """The preview picture of an asset: the same picture Immich shows, as JPEG even when
        Immich makes its previews in another format. A photo edited in Immich (turned, cropped)
        comes edited; Immich gives the same picture for the others."""
        response = await self._request(
            "GET",
            f"/assets/{asset_id}/thumbnail",
            params={"size": "preview", "edited": "true"},
            headers={"Accept": "image/*"},
        )
        return await _jpeg(response, f"the preview of asset {asset_id}")

    async def people(self) -> list[SharedPerson]:
        """Every person the user of the key sees: its own and the ones shared with it."""
        result: list[SharedPerson] = []
        page = 1
        while True:
            response = await self._request(
                "GET", "/people", params={"withHidden": "true", "size": 500, "page": page}
            )
            body = response.json()
            result.extend(SharedPerson.model_validate(p) for p in body.get("people", []))
            if not body.get("hasNextPage"):
                return result
            page += 1

    async def rename_person(self, person_id: UUID, name: str, user_id: UUID) -> None:
        """Name a person for the user of the key only: `userId` keeps the name of the owner.
        PATCH: Immich takes it since 3.0, and from 5 on only it."""
        await self._request(
            "PATCH", f"/people/{person_id}", json={"name": name, "userId": str(user_id)}
        )

    async def group_requests(self) -> list[GroupRequest]:
        response = await self._request("GET", "/cluster-groups/requests")
        return [GroupRequest.model_validate(r) for r in response.json()]

    async def group_users(self, group_id: UUID) -> list[ImmichUser]:
        response = await self._request("GET", f"/cluster-groups/{group_id}/users")
        return [ImmichUser.model_validate(u) for u in response.json()]

    async def accept_group_request(self, request_id: UUID) -> None:
        await self._request("POST", f"/cluster-groups/requests/{request_id}/accept")

    async def thumbnail(self, asset_id: UUID, size: str = "thumbnail") -> tuple[bytes, str]:
        """A picture of an asset for the page, in whatever format Immich makes it; of a photo
        edited in Immich, the edited one (Immich gives the same picture for the others)."""
        response = await self._request(
            "GET",
            f"/assets/{asset_id}/thumbnail",
            params={"size": size, "edited": "true"},
            headers={"Accept": "image/*"},
        )
        return response.content, response.headers.get("content-type", "image/jpeg")

    async def person_picture(self, person_id: UUID) -> bytes:
        """The face of a person, as Immich shows it in the list of people."""
        response = await self._request(
            "GET", f"/people/{person_id}/thumbnail", headers={"Accept": "image/*"}
        )
        return await _jpeg(response, f"the picture of person {person_id}")

    async def asset(self, asset_id: UUID) -> Asset:
        """One asset, a photo or a video."""
        response = await self._request("GET", f"/assets/{asset_id}")
        return Asset.model_validate(response.json())

    async def album_videos(self, album_id: UUID) -> AsyncIterator[Asset]:
        """The videos of an album, with their descriptions and the people that the user of the
        key may see. Immich does not return trashed and hidden assets here."""
        async for asset in self._album_assets(album_id, "VIDEO"):
            yield asset

    async def album_photos(self, album_id: UUID) -> AsyncIterator[Asset]:
        """The photos of an album, as `album_videos` gives its videos."""
        async for asset in self._album_assets(album_id, "IMAGE"):
            yield asset

    async def photo(self, asset_id: UUID, *, full: bool, edited: bool = False) -> tuple[bytes, str]:
        """A photo to look at or to show: in full size (needs asset.download; the original
        file itself for JPEG, a picture Immich made from it for HEIC and RAW when Immich makes
        full-size pictures, its preview otherwise), or the preview of Immich. In whatever
        format Immich gives it, with its media type. `edited`: the photo as edited in Immich
        (turned, cropped), asked for only then: for the others Immich would not give the
        original file."""
        params = {"size": "fullsize" if full else "preview"}
        if edited:
            params["edited"] = "true"
        response = await self._request(
            "GET",
            f"/assets/{asset_id}/thumbnail",
            params=params,
            headers={"Accept": "image/*"},
            # For a photo that is a picture already, Immich sends the full size on to the
            # original file.
            follow_redirects=True,
        )
        media_type = response.headers.get("content-type", "")
        if not media_type.startswith("image/"):
            raise NotPictureError(
                f"the photo {asset_id} came as {media_type or 'nothing'}", response.status_code
            )
        return response.content, media_type

    async def _album_assets(self, album_id: UUID, kind: str) -> AsyncIterator[Asset]:
        # The next page is asked for by the cursor of the last answer when there is one, or by its
        # number. Immich (3.2 to 4.0) gives a cursor only to the newer form of the query, with
        # `filter`; to this one, with the fields deprecated since 3.2, it gives page numbers.
        query: dict[str, Any] = {
            "albumIds": [str(album_id)],
            "type": kind,
            "withExif": True,
            "withPeople": True,
            "size": SEARCH_PAGE_SIZE,
        }
        while True:
            response = await self._request("POST", "/search/metadata", json=query)
            result = SearchPage.model_validate(response.json()["assets"])
            for asset in result.items:
                yield asset
            query.pop("cursor", None)
            query.pop("page", None)
            if result.next_cursor:
                query["cursor"] = result.next_cursor
            elif result.next_page:
                query["page"] = int(result.next_page)
            else:
                return


def is_supported(version: ServerVersion) -> bool:
    return version.major in SUPPORTED_MAJORS


def missing_permissions(info: ApiKeyInfo) -> frozenset[str]:
    """Permissions the key needs and does not have."""
    if ALL_PERMISSIONS in info.permissions:
        return frozenset()
    return REQUIRED_PERMISSIONS - set(info.permissions)


def excess_permissions(info: ApiKeyInfo) -> frozenset[str]:
    """Permissions the key has and the app never uses. A key with them could change the library;
    the app reports them, so that the key can be replaced by a read-only one."""
    return frozenset(info.permissions) - REQUIRED_PERMISSIONS - {DOWNLOAD_PERMISSION}


def can_download(info: ApiKeyInfo) -> bool:
    return ALL_PERMISSIONS in info.permissions or DOWNLOAD_PERMISSION in info.permissions


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _jpeg(response: httpx2.Response, what: str) -> bytes:
    try:
        return await as_jpeg(response.content, response.headers.get("content-type", ""))
    except PictureError as exc:
        raise NotPictureError(f"{what}: {exc}", response.status_code) from exc


def _message(response: httpx2.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:200]
    message = body.get("message") if isinstance(body, dict) else None
    return str(message) if message else response.text[:200]
