"""Exercise the public HA services without a physical camera."""

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.petcube.api import PetcubeApi
from custom_components.petcube.const import DOMAIN

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")
ROOT = "https://api.petcube.com/api/v1"
REFRESH = f"{ROOT}/token/refresh"
LAUNCH = f"{ROOT}/deviceActivity/treats/launch"
BUTTON = "button.kitchen_dispense_treat"
SELECT = "select.kitchen_throwing_strength"


@pytest.fixture
async def account(hass, aioclient_mock):
    for domain in ("button", "select"):
        assert await async_setup_component(hass, domain, {})
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="42", data={"refresh_token": "old"}
    )
    entry.add_to_hass(hass)
    aioclient_mock.post(REFRESH, json={"token": "initial", "refresh_token": "saved"})
    aioclient_mock.get(
        f"{ROOT}/users/42/petcubes",
        json={
            "data": [
                {"id": 1, "name": "Kitchen", "device_type": "Petcube Bites 3"},
                {"id": 2, "name": "Hall", "device_type": "Bites 2 Lite"},
                {"id": 3, "name": "Bites", "device_type": "Petcube Play"},
                {"id": 4, "name": "Unknown"},
            ]
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 2
    aioclient_mock.clear_requests()
    return entry


async def choose(hass, option):
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": SELECT, "option": option},
        blocking=True,
    )


async def press(hass):
    await hass.services.async_call(
        "button", "press", {"entity_id": BUTTON}, blocking=True
    )


async def test_controls_and_restoration(hass, account, aioclient_mock):
    assert set(hass.states.async_entity_ids("button")) == {
        BUTTON,
        "button.hall_dispense_treat",
    }
    assert set(hass.states.async_entity_ids("select")) == {
        SELECT,
        "select.hall_throwing_strength",
    }
    assert hass.states.get(SELECT).state == "low"
    assert hass.states.get(SELECT).attributes["options"] == ["low", "medium", "high"]
    await choose(hass, "high")
    assert hass.states.get(SELECT).state == "high"
    assert hass.states.get("select.hall_throwing_strength").state == "low"
    assert aioclient_mock.call_count == 0
    aioclient_mock.post(REFRESH, json={"token": "fresh", "refresh_token": "rotated"})
    aioclient_mock.post(f"{LAUNCH}/1", json={"success": True})
    await press(hass)
    assert aioclient_mock.call_count == 2
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == "Bearer saved"
    assert aioclient_mock.mock_calls[1][2] == {"strength": 99}
    assert aioclient_mock.mock_calls[1][3]["Authorization"] == "Bearer fresh"
    assert account.data["refresh_token"] == "rotated"
    aioclient_mock.get(
        f"{ROOT}/users/42/petcubes",
        json=[{"id": 1, "name": "Kitchen", "device_type": "Bites 2"}],
    )
    assert await hass.config_entries.async_reload(account.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SELECT).state == "high"
    assert aioclient_mock.call_count == 4
    assert await hass.config_entries.async_unload(account.entry_id)
    await hass.async_block_till_done()
    for domain in ("button", "select"):
        assert all(
            state.state == "unavailable" for state in hass.states.async_all(domain)
        )


@pytest.mark.parametrize(
    ("status", "reason"), [(401, "auth_failed"), (503, "refresh_failed")]
)
async def test_failed_renewal_blocks_launch(
    hass, account, aioclient_mock, status, reason
):
    aioclient_mock.post(REFRESH, status=status)
    with pytest.raises(HomeAssistantError) as exc:
        await press(hass)
    assert exc.value.translation_key == reason
    assert aioclient_mock.call_count == 1
    await hass.async_block_till_done()
    assert bool(hass.config_entries.flow.async_progress_by_handler(DOMAIN)) == (
        status == 401
    )


async def test_timeout_is_never_replayed(hass, account, aioclient_mock):
    aioclient_mock.post(REFRESH, json={"token": "fresh"})
    aioclient_mock.post(f"{LAUNCH}/1", exc=TimeoutError())
    with pytest.raises(HomeAssistantError) as exc:
        await press(hass)
    assert exc.value.translation_key == "launch_failed"
    assert aioclient_mock.call_count == 2
    assert aioclient_mock.mock_calls[-1][2] == {"strength": 33}


async def test_overlapping_press_is_rejected(hass, account, aioclient_mock):
    started = asyncio.Event()
    resume = asyncio.Event()
    renew = PetcubeApi.refresh

    async def waiting(*args):
        started.set()
        await resume.wait()
        return await renew(*args)

    aioclient_mock.post(REFRESH, json={"token": "fresh"})
    aioclient_mock.post(f"{LAUNCH}/1", status=204)
    with patch.object(PetcubeApi, "refresh", waiting):
        first = asyncio.create_task(press(hass))
        try:
            async with asyncio.timeout(3):
                await started.wait()
                await choose(hass, "medium")
                with pytest.raises(HomeAssistantError) as exc:
                    await press(hass)
                assert exc.value.translation_key == "busy"
        finally:
            resume.set()
            await first
    assert aioclient_mock.call_count == 2
    assert aioclient_mock.mock_calls[-1][2] == {"strength": 33}
