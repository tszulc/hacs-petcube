"""Exercise Petcube's read-only protocol with synthetic HTTP responses."""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.petcube.api import (
    AuthenticationError,
    Camera,
    InvalidResponse,
    PetcubeApi,
    PetcubeError,
    Session,
)

ROOT = "https://api.petcube.com/api/v1"


@pytest.fixture
async def api(hass: HomeAssistant, aioclient_mock) -> PetcubeApi:
    return PetcubeApi(async_get_clientsession(hass))


async def test_login_and_renewal(api, aioclient_mock):
    aioclient_mock.post(
        f"{ROOT}/login",
        json={
            "data": {
                "access_token": "short",
                "refresh_token": "long",
                "user": {"id": 42},
            }
        },
    )
    session = await api.login("test@example.org", "secret")
    assert session == Session("42", "short", "long")
    assert "short" not in repr(session) and "long" not in repr(session)
    assert aioclient_mock.mock_calls[0][3]["X-App-AVer"] == "8.10.0"
    aioclient_mock.post(
        f"{ROOT}/token/refresh",
        json={"data": {"token": "new", "refresh_token": "rotated"}},
    )
    assert await api.refresh("42", "long") == Session("42", "new", "rotated")
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == "Bearer long"


@pytest.mark.parametrize("status", [404, 200])
async def test_list_fallback(api, aioclient_mock, status):
    aioclient_mock.get(f"{ROOT}/users/42/petcubes", status=status, json={"data": []})
    aioclient_mock.get(
        f"{ROOT}/petcubes",
        json=[{"id": 7}, {"id": "7", "name": "Kitchen"}, {"id": "8"}],
    )
    cameras = await api.discover(Session("42", "short", "long"))
    assert cameras == [
        Camera("7", "Kitchen", None, None),
        Camera("8", "Petcube 8", None, None),
    ]
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == "Bearer short"


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, AuthenticationError),
        (403, AuthenticationError),
        (429, PetcubeError),
        (503, PetcubeError),
        (302, PetcubeError),
        (200, InvalidResponse),
    ],
)
async def test_no_retry_or_sensitive_error(api, aioclient_mock, status, error):
    aioclient_mock.get(
        f"{ROOT}/users/42/petcubes", status=status, text="private response"
    )
    with pytest.raises(error) as raised:
        await api.discover(Session("42", "short", "long"))
    assert type(raised.value) is error
    assert "private response" not in str(raised.value)
    assert aioclient_mock.call_count == 1


@pytest.mark.parametrize(
    "tokens",
    [{"token": "legacy"}, {"access_token": "short"}, {"refresh_token": "long"}],
)
async def test_login_requires_both_tokens(api, aioclient_mock, tokens):
    aioclient_mock.post(f"{ROOT}/login", json={"data": {"user": {"id": 42}, **tokens}})
    with pytest.raises(InvalidResponse):
        await api.login("test@example.org", "secret")


@pytest.mark.parametrize(
    "payload", [None, {}, {"token": " "}, {"refresh_token": "only"}]
)
async def test_reject_unusable_refresh_response(api, aioclient_mock, payload):
    aioclient_mock.post(f"{ROOT}/token/refresh", json={"data": payload})
    with pytest.raises(InvalidResponse):
        await api.refresh("42", "saved")


async def test_refresh_can_reuse_existing_refresh_token(api, aioclient_mock):
    aioclient_mock.post(f"{ROOT}/token/refresh", json={"access_token": "new"})
    assert await api.refresh("42", "saved") == Session("42", "new", "saved")


@pytest.mark.parametrize(
    "payload",
    [
        {"unexpected": []},
        [None],
        [{"id": 1}, {"name": "Missing ID"}],
        [{"id": "  "}],
        [{"id": True}],
    ],
)
async def test_invalid_inventory_does_not_return_partial_devices(
    api, aioclient_mock, payload
):
    aioclient_mock.get(f"{ROOT}/users/42/petcubes", json={"data": payload})
    with pytest.raises(InvalidResponse):
        await api.discover(Session("42", "short", "long"))
    assert aioclient_mock.call_count == 1


async def test_login_timeout_does_not_retry_password(api, aioclient_mock):
    aioclient_mock.post(f"{ROOT}/login", exc=TimeoutError("private detail"))
    with pytest.raises(PetcubeError) as raised:
        await api.login("test@example.org", "secret")
    assert type(raised.value) is PetcubeError
    assert "private detail" not in str(raised.value)
    assert aioclient_mock.call_count == 1


@pytest.mark.parametrize("login", [[], {"access_token": "a", "refresh_token": "r"}])
async def test_invalid_login_or_profile(api, aioclient_mock, login):
    aioclient_mock.post(f"{ROOT}/login", json={"data": login})
    aioclient_mock.get(f"{ROOT}/user/profile", json={"data": []})
    with pytest.raises(InvalidResponse):
        await api.login("test@example.org", "secret")
    assert aioclient_mock.call_count == (2 if login else 1)


@pytest.mark.parametrize("strength,value", [("low", 33), ("medium", 66), ("high", 99)])
async def test_dispense(api, aioclient_mock, strength, value):
    url = f"{ROOT}/deviceActivity/treats/launch/7"
    aioclient_mock.post(url, status=204)
    await api.dispense(Session("42", "access", "refresh"), "7", strength)
    assert aioclient_mock.call_count == 1
    method, target, data, headers = aioclient_mock.mock_calls[0]
    assert method == "POST"
    assert str(target) == url
    assert data == {"strength": value}
    assert headers["Authorization"] == "Bearer access"


async def test_invalid_strength_never_posts(api, aioclient_mock):
    with pytest.raises(ValueError):
        await api.dispense(Session("42", "access", "refresh"), "7", "max")
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize(
    "response",
    [
        {"status": 400},
        {"status": 401},
        {"status": 503},
        {"exc": TimeoutError()},
        {"json": {"data": False}},
        {"json": {"data": {"success": False}}},
    ],
)
async def test_no_launch_retries(api, aioclient_mock, response):
    aioclient_mock.post(f"{ROOT}/deviceActivity/treats/launch/7", **response)
    with pytest.raises(PetcubeError) as error:
        await api.dispense(Session("42", "access", "refresh"), "7", "low")
    assert isinstance(error.value, AuthenticationError) == (
        response.get("status") == 401
    )
    assert aioclient_mock.call_count == 1


async def test_launch_failure_envelope(api, aioclient_mock):
    aioclient_mock.post(
        f"{ROOT}/deviceActivity/treats/launch/7", json={"success": False, "data": None}
    )
    with pytest.raises(PetcubeError):
        await api.dispense(Session("42", "access", "refresh"), "7", "low")
    assert aioclient_mock.call_count == 1
