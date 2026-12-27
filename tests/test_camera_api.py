"""Check the Petcube camera-detail and audio-settings wire format."""

import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.petcube.api import (
    Camera,
    InvalidResponse,
    PetcubeApi,
    PetcubeError,
    Session,
)

URL = "https://api.petcube.com/api/v1/petcubes/7"
SESSION = Session("42", "access", "refresh")
CAMERA = Camera("7", "Kitchen", "Bites 2", "1.0")


@pytest.fixture
async def api(hass, aioclient_mock):
    return PetcubeApi(async_get_clientsession(hass))


@pytest.mark.parametrize(
    ("flag", "expected"),
    [
        (True, True),
        (False, False),
        (1, True),
        (0, False),
        ("false", None),
        (None, None),
    ],
)
async def test_details(api, aioclient_mock, flag, expected):
    aioclient_mock.get(URL, json={"data": {"id": 7, "online": flag, "soft_ver": "2.0"}})
    camera = await api.details(SESSION, CAMERA)
    assert camera.online is expected
    assert camera.firmware == "2.0"


@pytest.mark.parametrize("body", [[], {"id": 8}])
async def test_invalid_details(api, aioclient_mock, body):
    aioclient_mock.get(URL, json=body)
    with pytest.raises(InvalidResponse):
        await api.details(SESSION, CAMERA)


async def test_supported_settings(api, aioclient_mock):
    aioclient_mock.get(
        URL + "/settings",
        json={
            "ptt": False,
            "audio:let-my-pet-hear-me": 1,
            "audio:let-me-hear-my-pet": "unknown",
            "isPublic": True,
        },
    )
    assert await api.settings(SESSION, "7") == {
        "push_to_talk": False,
        "pet_hears_me": True,
    }


async def test_invalid_settings(api, aioclient_mock):
    aioclient_mock.get(URL + "/settings", json=[])
    with pytest.raises(InvalidResponse):
        await api.settings(SESSION, "7")


@pytest.mark.parametrize(
    ("setting", "field"),
    [
        ("hear_pet", "audio:let-me-hear-my-pet"),
        ("pet_hears_me", "audio:let-my-pet-hear-me"),
        ("push_to_talk", "ptt"),
    ],
)
async def test_patch_single_field(api, aioclient_mock, setting, field):
    aioclient_mock.patch(URL + "/settings", status=204)
    await api.set_audio(SESSION, "7", setting, False)
    [(method, target, data, headers)] = aioclient_mock.mock_calls
    assert method == "PATCH"
    assert data == {field: False}
    assert headers["Authorization"] == "Bearer access"


@pytest.mark.parametrize(
    "payload",
    [
        False,
        {"data": False},
        {"success": False, "data": {}},
        {"data": {"success": False}},
    ],
)
async def test_rejected_setting(api, aioclient_mock, payload):
    aioclient_mock.patch(URL + "/settings", json=payload)
    with pytest.raises(PetcubeError):
        await api.set_audio(SESSION, "7", "hear_pet", True)


async def test_recovery_cannot_reuse_discovery_status(api, aioclient_mock):
    url = "https://api.petcube.com/api/v1/users/42/petcubes"
    aioclient_mock.get(url, json=[{"id": 7, "online": True}])
    [discovered] = await api.discover(SESSION)
    aioclient_mock.get(URL, status=503)
    with pytest.raises(PetcubeError):
        await api.details(SESSION, discovered)
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, json={"soft_ver": "2.0"})
    recovered = await api.details(SESSION, discovered)
    assert recovered.online is None
    assert recovered.firmware == "2.0"
