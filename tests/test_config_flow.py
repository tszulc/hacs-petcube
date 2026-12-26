"""Exercise the Petcube config flow in Home Assistant."""

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.petcube.const import DOMAIN

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


async def test_entry_lifecycle(hass: HomeAssistant) -> None:
    """Require confirmation and support reload and removal without credentials."""
    entries = hass.config_entries
    form = await entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert form["type"] is FlowResultType.FORM
    assert form["step_id"] == "user"
    assert not entries.async_entries(DOMAIN)

    result = await entries.flow.async_configure(form["flow_id"], {})
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.data == {}
    assert entry.state is ConfigEntryState.LOADED

    duplicate = await entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert duplicate["type"] is FlowResultType.ABORT
    assert duplicate["reason"] == "already_configured"

    assert await entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    await entries.async_remove(entry.entry_id)
    assert not entries.async_entries(DOMAIN)
