"""Account setup, credential handling and device registration in HA."""

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.petcube.const import DOMAIN

pytestmark = pytest.mark.usefixtures("enable_custom_integrations", "stub_camera_reads")
ROOT = "https://api.petcube.com/api/v1"
CREDENTIALS = {"email": "demo@example.org", "password": "fake-password"}
CAMERAS = [
    {"id": 1, "name": "Kitchen", "device_type": "Bites 2 Lite", "soft_ver": "1.2"},
    {"id": 2, "name": "Hall"},
]


def mock_account(http, cameras=CAMERAS):
    http.post(
        f"{ROOT}/login",
        json={
            "data": {
                "user": {"id": 42},
                "access_token": "temporary",
                "refresh_token": "renew",
            }
        },
    )
    http.get(f"{ROOT}/users/42/petcubes", json={"data": cameras})
    http.post(
        f"{ROOT}/token/refresh",
        json={"data": {"token": "fresh", "refresh_token": "rotated"}},
    )


async def sign_in(hass):
    flow = hass.config_entries.flow
    form = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "user"
    result = await flow.async_configure(form["flow_id"], CREDENTIALS)
    await hass.async_block_till_done()
    return result


async def test_setup_reload_and_duplicate(hass, aioclient_mock, caplog):
    mock_account(aioclient_mock)
    result = await sign_in(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.unique_id == "42"
    assert entry.data == {"refresh_token": "rotated"}
    assert entry.state is ConfigEntryState.LOADED
    registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(registry, entry.entry_id)
    assert {device.name for device in devices} == {"Kitchen", "Hall"}
    kitchen = next(device for device in devices if (DOMAIN, "1") in device.identifiers)
    assert kitchen.model == "Bites 2 Lite"
    assert kitchen.sw_version == "1.2"
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert len(dr.async_entries_for_config_entry(registry, entry.entry_id)) == 2
    assert aioclient_mock.mock_calls[-2][3]["Authorization"] == "Bearer rotated"
    assert (
        sum(str(call[1]).endswith("/login") for call in aioclient_mock.mock_calls) == 1
    )
    duplicate = await sign_in(hass)
    assert duplicate["reason"] == "already_configured"
    assert "fake-password" not in caplog.text
    await hass.config_entries.async_remove(entry.entry_id)
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    ("status", "error"),
    [(401, "invalid_auth"), (503, "cannot_connect"), (200, "invalid_response")],
)
async def test_login_errors(hass, aioclient_mock, status, error):
    aioclient_mock.post(f"{ROOT}/login", status=status, json={})
    result = await sign_in(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_no_cameras(hass, aioclient_mock):
    mock_account(aioclient_mock, [])
    aioclient_mock.get(f"{ROOT}/petcubes", json=[])
    result = await sign_in(hass)
    assert result["reason"] == "no_devices"
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_legacy_reauth_rejects_already_configured_account(hass, aioclient_mock):
    mock_account(aioclient_mock)
    existing = MockConfigEntry(
        domain=DOMAIN, unique_id="42", data={"refresh_token": "saved"}
    )
    existing.add_to_hass(hass)
    legacy = MockConfigEntry(domain=DOMAIN, unique_id=None, data={})
    legacy.add_to_hass(hass)

    form = await legacy.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert legacy.unique_id is None
    assert not legacy.data
    assert existing.data == {"refresh_token": "saved"}


@pytest.mark.parametrize("original", [None, "42", "99"])
async def test_reauthentication(hass, aioclient_mock, original):
    mock_account(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, unique_id=original, data={})
    entry.add_to_hass(hass)
    form = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], CREDENTIALS
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    if original == "99":
        assert result["reason"] == "unique_id_mismatch"
        assert entry.unique_id == "99"
        assert not entry.data
    else:
        assert result["reason"] == "reauth_successful"
        assert entry.unique_id == "42"
        assert entry.state is ConfigEntryState.LOADED
        assert entry.data == {"refresh_token": "rotated"}


@pytest.mark.parametrize(
    ("status", "state"),
    [(401, ConfigEntryState.SETUP_ERROR), (503, ConfigEntryState.SETUP_RETRY)],
)
async def test_restore_failure(hass, aioclient_mock, status, state):
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="42", data={"refresh_token": "saved"}
    )
    entry.add_to_hass(hass)
    aioclient_mock.post(f"{ROOT}/token/refresh", status=status)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is state
    assert aioclient_mock.call_count == 1
    assert bool(hass.config_entries.flow.async_progress_by_handler(DOMAIN)) == (
        status == 401
    )


async def test_rotation_survives_discovery_outage(hass, aioclient_mock):
    """Do not retry a revoked refresh token after a partial setup failure."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="42", data={"refresh_token": "old"}
    )
    entry.add_to_hass(hass)
    aioclient_mock.post(
        f"{ROOT}/token/refresh", json={"token": "fresh", "refresh_token": "rotated"}
    )
    aioclient_mock.get(f"{ROOT}/users/42/petcubes", status=503)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert entry.data == {"refresh_token": "rotated"}
    assert not dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)


async def test_empty_development_entry_requests_login(hass, aioclient_mock):
    entry = MockConfigEntry(domain=DOMAIN, unique_id=None, data={})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize(
    ("status", "expected"), [(400, "request_rejected"), (403, "access_denied")]
)
async def test_rejected_login_is_not_a_password_diagnosis(
    hass, aioclient_mock, status, expected
):
    aioclient_mock.post(f"{ROOT}/login", status=status)
    result = await sign_in(hass)
    assert result["errors"] == {"base": expected}
    assert aioclient_mock.call_count == 1


async def test_listing_auth_error_is_not_a_login_failure(hass, aioclient_mock):
    aioclient_mock.post(
        f"{ROOT}/login",
        json={"user": {"id": 42}, "access_token": "access", "refresh_token": "refresh"},
    )
    aioclient_mock.get(f"{ROOT}/users/42/petcubes", status=401)
    result = await sign_in(hass)
    assert result["errors"] == {"base": "session_rejected"}
    assert aioclient_mock.call_count == 2
    assert not hass.config_entries.async_entries(DOMAIN)


async def test_profile_lookup_after_token_only_login(hass, aioclient_mock):
    aioclient_mock.post(
        f"{ROOT}/login",
        json={"data": {"access_token": "access", "refresh_token": "refresh"}},
    )
    aioclient_mock.get(f"{ROOT}/user/profile", json={"data": {"id": 42}})
    aioclient_mock.get(f"{ROOT}/users/42/petcubes", json=CAMERAS)
    aioclient_mock.post(f"{ROOT}/token/refresh", json={"token": "fresh"})
    result = await sign_in(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert aioclient_mock.mock_calls[1][3]["Authorization"] == "Bearer access"
    assert result["result"].unique_id == "42"
    assert result["result"].state is ConfigEntryState.LOADED


async def test_retry_after_profile_access_denied(hass, aioclient_mock):
    """A rejected profile request must not leave an entry or block a retry."""
    aioclient_mock.post(
        f"{ROOT}/login",
        json={"data": {"access_token": "first", "refresh_token": "unused"}},
    )
    aioclient_mock.get(f"{ROOT}/user/profile", status=403)
    rejected = await sign_in(hass)
    assert rejected["type"] is FlowResultType.FORM
    assert rejected["errors"] == {"base": "session_rejected"}
    assert not hass.config_entries.async_entries(DOMAIN)
    assert aioclient_mock.call_count == 2

    aioclient_mock.clear_requests()
    mock_account(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        rejected["flow_id"], CREDENTIALS
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].state is ConfigEntryState.LOADED
    assert result["result"].data == {"refresh_token": "rotated"}
