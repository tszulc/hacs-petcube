"""Small asynchronous client for Petcube accounts and cameras."""

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

from aiohttp import ClientError, ClientSession, ClientTimeout

_ROOT = "https://api.petcube.com/api/v1"
_HEADERS = {
    "Accept": "application/json",
    "X-App-Platform": "android",
    "X-App-AVer": "8.10.0",
    "User-Agent": "Petcube/8.10.0 Android",
}


AUDIO_SETTINGS = {
    "hear_pet": "audio:let-me-hear-my-pet",
    "pet_hears_me": "audio:let-my-pet-hear-me",
    "push_to_talk": "ptt",
}

STRENGTHS = {"low": 33, "medium": 66, "high": 99}


class PetcubeError(Exception):
    """A network or service error. Never include credentials or response bodies."""


class AuthenticationError(PetcubeError):
    """Credentials or the current session were rejected."""


class LoginRejected(AuthenticationError):
    """Only a refusal from the password endpoint carries this status."""

    def __init__(self, status: int) -> None:
        super().__init__(status)
        self.status = status


class InvalidResponse(PetcubeError):
    """The API returned an unexpected response."""


class _NotFound(PetcubeError):
    """The account-specific listing endpoint may be unavailable."""


@dataclass(frozen=True)
class Camera:
    """Metadata available from the device list."""

    id: str
    name: str
    model: str | None
    firmware: str | None
    online: bool | None = None


@dataclass(frozen=True)
class Session:
    """An authenticated session, with secrets excluded from representations."""

    account_id: str
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)


def _identifier(value: Any) -> str:
    if type(value) not in (str, int) or not str(value).strip():
        raise InvalidResponse
    return str(value).strip()


def _boolean(value: Any) -> bool | None:
    """Accept only explicit booleans and binary integer flags."""
    if type(value) in (int, bool) and value in (0, 1):
        return bool(value)
    return None


def _text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


class PetcubeApi:
    """Use HA's shared HTTP session, without owning its lifecycle."""

    def __init__(self, http: ClientSession) -> None:
        self._http = http

    async def _request(
        self,
        path: str,
        *,
        bearer: str | None = None,
        body: dict | None = None,
        command: bool = False,
        method: str | None = None,
    ) -> Any:
        headers = _HEADERS.copy()
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"
        try:
            async with self._http.request(
                method or ("GET" if body is None else "POST"),
                f"{_ROOT}/{path}",
                headers=headers,
                json=body,
                timeout=ClientTimeout(total=15),
                allow_redirects=False,
            ) as response:
                if path == "login" and response.status in (400, 401, 403):
                    raise LoginRejected(response.status)
                if response.status in (401, 403) or (
                    response.status == 400 and path == "token/refresh"
                ):
                    raise AuthenticationError
                if response.status == 404:
                    raise _NotFound
                if not 200 <= response.status < 300:
                    raise PetcubeError
                # Commands may succeed with an empty body.
                if command and not await response.read():
                    return None
                payload = await response.json(content_type=None)
        except ClientError, TimeoutError:
            raise PetcubeError from None
        except ValueError:
            raise InvalidResponse from None
        if command and isinstance(payload, dict) and payload.get("success") is False:
            raise PetcubeError
        if isinstance(payload, dict):
            return payload.get("data", payload)
        return payload

    async def login(self, email: str, password: str) -> Session:
        """Exchange the password once. Never retain or retry it."""
        data = await self._request("login", body={"email": email, "password": password})
        if not isinstance(data, dict):
            raise InvalidResponse
        access = _text(data.get("access_token"))
        refresh = _text(data.get("refresh_token"))
        if not access or not refresh:
            raise InvalidResponse
        user = data.get("user")
        if not isinstance(user, dict) or user.get("id") is None:
            # The Android login response can contain only session tokens.
            user = await self._request("user/profile", bearer=access)
            if not isinstance(user, dict):
                raise InvalidResponse
        return Session(_identifier(user.get("id")), access, refresh)

    async def refresh(self, account_id: str, refresh_token: str) -> Session:
        """Renew without falling back to password sign-in."""
        data = await self._request(
            "token/refresh",
            bearer=refresh_token,
            body={"provider": "jwt", "audience": "app_access"},
        )
        if not isinstance(data, dict):
            raise InvalidResponse
        access = _text(data.get("access_token")) or _text(data.get("token"))
        if not access:
            raise InvalidResponse
        return Session(
            account_id, access, _text(data.get("refresh_token")) or refresh_token
        )

    async def dispense(self, session: Session, camera_id: str, strength: str) -> None:
        """Send one launch request. An ambiguous failure must never be replayed."""
        if strength not in STRENGTHS:
            raise ValueError("Unknown throwing strength")
        result = await self._request(
            f"deviceActivity/treats/launch/{quote(camera_id, safe='')}",
            bearer=session.access_token,
            body={"strength": STRENGTHS[strength]},
            command=True,
        )
        if result is False or (
            isinstance(result, dict) and result.get("success") is False
        ):
            raise PetcubeError

    async def discover(self, session: Session) -> list[Camera]:
        """Read account cameras, falling back to the general list when needed."""
        account = quote(session.account_id, safe="")
        try:
            items = await self._request(
                f"users/{account}/petcubes", bearer=session.access_token
            )
        except _NotFound:
            items = []
        if items == []:
            items = await self._request("petcubes", bearer=session.access_token)
        if not isinstance(items, list):
            raise InvalidResponse
        cameras = {}
        for item in items:
            if not isinstance(item, dict):
                raise InvalidResponse
            key = _identifier(item.get("id"))
            cameras[key] = Camera(
                key,
                _text(item.get("name")) or f"Petcube {key}",
                _text(item.get("device_type")),
                _text(item.get("soft_ver")),
                _boolean(item.get("online")),
            )
        return list(cameras.values())

    async def details(self, session: Session, camera: Camera) -> Camera:
        """Read connectivity and installed firmware without guessing online status."""
        data = await self._request(
            f"petcubes/{quote(camera.id, safe='')}", bearer=session.access_token
        )
        if not isinstance(data, dict) or str(data.get("id", camera.id)) != camera.id:
            raise InvalidResponse
        return Camera(
            camera.id,
            camera.name,
            camera.model,
            _text(data.get("soft_ver")) or camera.firmware,
            _boolean(data.get("online", camera.online)),
        )

    async def settings(self, session: Session, camera_id: str) -> dict[str, bool]:
        """Return supported audio defaults only, never sharing or account data."""
        data = await self._request(
            f"petcubes/{quote(camera_id, safe='')}/settings",
            bearer=session.access_token,
        )
        if not isinstance(data, dict):
            raise InvalidResponse
        return {
            key: flag
            for key, wire in AUDIO_SETTINGS.items()
            if (flag := _boolean(data.get(wire))) is not None
        }

    async def set_audio(
        self, session: Session, camera_id: str, key: str, enabled: bool
    ) -> None:
        """Patch only the explicitly selected field. Callers read it back."""
        result = await self._request(
            f"petcubes/{quote(camera_id, safe='')}/settings",
            method="PATCH",
            bearer=session.access_token,
            body={AUDIO_SETTINGS[key]: enabled},
            command=True,
        )
        if result is False or (
            isinstance(result, dict) and result.get("success") is False
        ):
            raise PetcubeError
