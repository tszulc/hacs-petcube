"""Exercise camera reads and writes through Home Assistant."""

import asyncio
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.petcube.api import PetcubeError
from custom_components.petcube.const import DOMAIN

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")
ROOT = "https://api.petcube.com/api/v1"
DETAILS = ROOT + "/petcubes/7"
SETTINGS = DETAILS + "/settings"
REFRESH = ROOT + "/token/refresh"
ONLINE = "binary_sensor.kitchen_online"
FIRMWARE = "sensor.kitchen_firmware"
PTT = "switch.kitchen_push_to_talk"


@pytest.fixture
async def camera(hass, aioclient_mock):
    for domain in ("sensor", "binary_sensor", "switch"):
        assert await async_setup_component(hass, domain, {})
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="42", data={"refresh_token": "saved"}
    )
    entry.add_to_hass(hass)
    aioclient_mock.post(REFRESH, json={"token": "fresh"})
    aioclient_mock.get(
        ROOT + "/users/42/petcubes",
        json=[{"id": 7, "name": "Kitchen", "soft_ver": "1.0"}],
    )
    aioclient_mock.get(DETAILS, json={"online": False, "soft_ver": "1.1"})
    aioclient_mock.get(SETTINGS, json={"ptt": False, "audio:let-me-hear-my-pet": True})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert aioclient_mock.call_count == 4
    aioclient_mock.clear_requests()
    return entry.runtime_data.cameras[0]


async def test_poll(hass, camera, aioclient_mock):
    assert hass.states.get(ONLINE).state == "off"
    assert hass.states.get(FIRMWARE).state == "1.1"
    assert hass.states.get(PTT).state == "off"
    assert hass.states.get("switch.kitchen_hear_my_pet").state == "on"
    assert hass.states.get("switch.kitchen_let_my_pet_hear_me") is None
    aioclient_mock.get(DETAILS, json={"online": True, "soft_ver": "1.2"})
    aioclient_mock.get(SETTINGS, json={"audio:let-my-pet-hear-me": False})
    await camera.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ONLINE).state == "on"
    assert hass.states.get(FIRMWARE).state == "1.2"
    [device] = dr.async_entries_for_config_entry(
        dr.async_get(hass), camera.entry.entry_id
    )
    assert device.sw_version == "1.2"
    assert hass.states.get(PTT).state == "unavailable"
    assert hass.states.get("switch.kitchen_let_my_pet_hear_me").state == "off"
    with pytest.raises(HomeAssistantError):
        await camera.async_set_audio("push_to_talk", True)
    assert aioclient_mock.call_count == 2


async def test_partial_failure(hass, camera, aioclient_mock):
    aioclient_mock.get(DETAILS, json={})
    aioclient_mock.get(SETTINGS, status=403)
    await camera.async_refresh()
    assert hass.states.get(ONLINE).state == "unknown"
    assert hass.states.get(FIRMWARE).state == "1.1"
    assert hass.states.get(PTT).state == "unavailable"
    aioclient_mock.clear_requests()
    aioclient_mock.get(DETAILS, status=503)
    aioclient_mock.get(SETTINGS, json={"ptt": True})
    await camera.async_refresh()
    assert hass.states.get(ONLINE).state == "unavailable"
    assert hass.states.get(FIRMWARE).state == "unavailable"
    assert hass.states.get(PTT).state == "on"


@pytest.mark.parametrize("enabled", [True, False])
async def test_switch_service(hass, camera, aioclient_mock, enabled):
    aioclient_mock.patch(SETTINGS, status=204)
    aioclient_mock.get(SETTINGS, json={"ptt": enabled})
    service = "turn_on" if enabled else "turn_off"
    await hass.services.async_call("switch", service, {"entity_id": PTT}, blocking=True)
    assert hass.states.get(PTT).state == ("on" if enabled else "off")
    assert aioclient_mock.mock_calls[0][2] == {"ptt": enabled}
    assert aioclient_mock.call_count == 2


@pytest.mark.parametrize("failed", [True, False])
async def test_unconfirmed_change(hass, camera, aioclient_mock, failed):
    aioclient_mock.patch(SETTINGS, status=503 if failed else 204)
    aioclient_mock.get(SETTINGS, json={"ptt": False})
    with pytest.raises(HomeAssistantError) as exc:
        await camera.async_set_audio("push_to_talk", True)
    assert exc.value.translation_key == "setting_failed"
    assert hass.states.get(PTT).state == ("unavailable" if failed else "off")


@pytest.mark.parametrize("code", [200, 401, 503])
async def test_expired_session(hass, camera, aioclient_mock, code):
    aioclient_mock.get(DETAILS, status=401)
    aioclient_mock.post(REFRESH, status=code, json={"token": "second"})
    await camera.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ONLINE).state == "unavailable"
    assert aioclient_mock.call_count == (3 if code == 200 else 2)
    assert bool(hass.config_entries.flow.async_progress_by_handler(DOMAIN)) == (
        code == 401
    )


async def test_another_refresh_wins(hass, camera, aioclient_mock):
    account = camera.account
    stale = account.session
    aioclient_mock.post(REFRESH, json={"token": "updated"})
    await account.refresh(hass, camera.entry)
    assert (
        await account.refresh(hass, camera.entry, expired=stale)
    ).access_token == "updated"
    assert aioclient_mock.call_count == 1


async def test_write_unauthorized_never_replays(hass, camera, aioclient_mock):
    aioclient_mock.patch(SETTINGS, status=401)
    with pytest.raises(HomeAssistantError):
        await camera.async_set_audio("push_to_talk", True)
    assert aioclient_mock.call_count == 1
    assert hass.states.get(PTT).state == "unavailable"
    aioclient_mock.get(DETAILS, json={"online": True})
    aioclient_mock.get(SETTINGS, json={"ptt": False})
    await camera.async_refresh()
    assert hass.states.get(PTT).state == "off"
    assert [c[0] for c in aioclient_mock.mock_calls] == ["PATCH", "GET", "GET"]


@pytest.mark.parametrize("confirmed", [True, False])
async def test_audio_write_preserves_poll_deadline(
    hass, freezer, camera, aioclient_mock, confirmed
):
    """Even frequent changes must not defer the original two-minute detail poll."""
    freezer.tick(timedelta(seconds=90))
    aioclient_mock.patch(SETTINGS, status=204)
    aioclient_mock.get(SETTINGS, json={"ptt": True}, status=200 if confirmed else 503)
    if confirmed:
        await camera.async_set_audio("push_to_talk", True)
    else:
        with pytest.raises(HomeAssistantError) as err:
            await camera.async_set_audio("push_to_talk", True)
        assert err.value.translation_key == "setting_failed"
        assert hass.states.get(PTT).state == "unavailable"
        assert hass.states.get("switch.kitchen_hear_my_pet").state == "unavailable"
    assert [call[0] for call in aioclient_mock.mock_calls] == ["PATCH", "GET"]
    aioclient_mock.clear_requests()
    aioclient_mock.get(DETAILS, json={"online": True})
    aioclient_mock.get(SETTINGS, json={"ptt": True})
    freezer.tick(timedelta(seconds=35))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ONLINE).state == "on"
    assert hass.states.get(PTT).state == "on"
    assert aioclient_mock.call_count == 2


async def test_overlapping_poll_restores_unchanged_settings(
    hass, camera, aioclient_mock
):
    """The poll's initial snapshot predates a failed write on the same camera."""
    writing = asyncio.Event()
    poll_started = asyncio.Event()
    read = camera._async_update_data

    async def poll():
        poll_started.set()
        return await read()

    async def blocked_write(*args):
        writing.set()
        await poll_started.wait()
        raise PetcubeError

    aioclient_mock.get(DETAILS, json={"online": False, "soft_ver": "1.1"})
    aioclient_mock.get(SETTINGS, json={"ptt": False, "audio:let-me-hear-my-pet": True})
    with (
        patch.object(camera.account.api, "set_audio", blocked_write),
        patch.object(camera, "_async_update_data", poll),
    ):
        async with asyncio.timeout(5):
            write = asyncio.create_task(camera.async_set_audio("push_to_talk", True))
            await writing.wait()
            refresh = asyncio.create_task(camera.async_refresh())
            with pytest.raises(HomeAssistantError):
                await write
            await refresh
    assert hass.states.get(PTT).state == "off"
    assert hass.states.get("switch.kitchen_hear_my_pet").state == "on"


async def test_cancelled_confirmation_invalidates_audio(hass, camera, aioclient_mock):
    """A cancelled read cannot prove a successfully requested change was rejected."""
    confirming = asyncio.Event()

    async def blocked_read(*args):
        confirming.set()
        await asyncio.Event().wait()

    aioclient_mock.patch(SETTINGS, status=204)
    with patch.object(camera.account.api, "settings", blocked_read):
        async with asyncio.timeout(5):
            task = asyncio.create_task(camera.async_set_audio("push_to_talk", True))
            await confirming.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    assert aioclient_mock.call_count == 1
    assert hass.states.get(PTT).state == "unavailable"
    assert hass.states.get(ONLINE).state == "off"
    aioclient_mock.get(DETAILS, json={"online": True})
    aioclient_mock.get(SETTINGS, json={"ptt": True})
    await camera.async_refresh()
    assert hass.states.get(PTT).state == "on"


async def test_poll_recovers_with_new_bearer(hass, camera, aioclient_mock):
    """Return 401 on the first read, then accept only the renewed session."""
    api = camera.account.api
    renew = api.refresh
    aioclient_mock.get(DETAILS, status=401)

    async def after_expiry(*args):
        assert aioclient_mock.call_count == 1
        assert aioclient_mock.mock_calls[0][3]["Authorization"] == "Bearer fresh"
        aioclient_mock.clear_requests()
        aioclient_mock.post(REFRESH, json={"token": "second"})
        aioclient_mock.get(DETAILS, json={"online": True})
        aioclient_mock.get(SETTINGS, json={"ptt": True})
        return await renew(*args)

    with patch.object(api, "refresh", after_expiry):
        await camera.async_refresh()
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [
        REFRESH,
        DETAILS,
        SETTINGS,
    ]
    assert [call[3]["Authorization"] for call in aioclient_mock.mock_calls[1:]] == [
        "Bearer second",
        "Bearer second",
    ]
    assert hass.states.get(ONLINE).state == "on"
    assert hass.states.get(PTT).state == "on"


async def test_poll_queued_behind_unload_skips_network(hass, camera, aioclient_mock):
    """Unload must keep a late poll from renewing an obsolete session."""
    async with asyncio.timeout(5):
        async with camera.lock:
            unloading = asyncio.create_task(
                hass.config_entries.async_unload(camera.entry.entry_id)
            )
            while not camera.account.unloading:
                await asyncio.sleep(0)
            poll = asyncio.create_task(camera._async_update_data())
            await asyncio.sleep(0)
        assert await unloading
        assert await poll == camera.data
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize("details_status", [200, 503])
async def test_settings_can_renew_independently(
    hass, camera, aioclient_mock, details_status
):
    """A settings 401 should not discard a valid detail read or depend on one."""
    api = camera.account.api
    renew = api.refresh
    aioclient_mock.get(DETAILS, status=details_status, json={"online": True})
    aioclient_mock.get(SETTINGS, status=401)

    async def expired(*args):
        assert [str(c[1]) for c in aioclient_mock.mock_calls] == [DETAILS, SETTINGS]
        aioclient_mock.clear_requests()
        aioclient_mock.post(REFRESH, json={"token": "second"})
        aioclient_mock.get(SETTINGS, json={"ptt": True})
        return await renew(*args)

    with patch.object(api, "refresh", expired):
        await camera.async_refresh()
    assert [str(c[1]) for c in aioclient_mock.mock_calls] == [REFRESH, SETTINGS]
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == "Bearer second"
    assert hass.states.get(ONLINE).state == (
        "on" if details_status == 200 else "unavailable"
    )
    assert hass.states.get(PTT).state == "on"


@pytest.mark.parametrize("renewal_status", [503, 200])
async def test_failed_settings_recovery_preserves_fresh_details(
    hass, camera, aioclient_mock, renewal_status
):
    """Neither a transient renewal outage nor another 401 erases fresh details."""
    aioclient_mock.get(DETAILS, json={"online": True, "soft_ver": "2.0"})
    aioclient_mock.get(SETTINGS, status=401)
    aioclient_mock.post(REFRESH, status=renewal_status, json={"token": "second"})
    await camera.async_refresh()
    assert hass.states.get(ONLINE).state == "on"
    assert hass.states.get(FIRMWARE).state == "2.0"
    assert hass.states.get(PTT).state == "unavailable"
    assert hass.states.get("switch.kitchen_hear_my_pet").state == "unavailable"
    expected = [DETAILS, SETTINGS, REFRESH]
    if renewal_status == 200:
        expected.append(SETTINGS)
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == expected
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)
