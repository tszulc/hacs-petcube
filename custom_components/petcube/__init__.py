"""Discover the cameras associated with a Petcube account."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AuthenticationError, PetcubeApi, PetcubeError
from .const import CONF_REFRESH_TOKEN, DOMAIN


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Restore a session and discover cameras on setup and reload."""
    token = entry.data.get(CONF_REFRESH_TOKEN)
    if not entry.unique_id or not token:
        # Development builds created empty entries without an account.
        raise ConfigEntryAuthFailed("Sign in to Petcube to finish setup")

    api = PetcubeApi(async_get_clientsession(hass))
    try:
        session = await api.refresh(entry.unique_id, token)
        if session.refresh_token != token:
            # Persist rotation even if the subsequent device request fails.
            hass.config_entries.async_update_entry(
                entry, data={CONF_REFRESH_TOKEN: session.refresh_token}
            )
        cameras = await api.discover(session)
    except AuthenticationError as err:
        raise ConfigEntryAuthFailed("Petcube rejected the session") from err
    except PetcubeError as err:
        raise ConfigEntryNotReady("Could not retrieve Petcube devices") from err

    registry = dr.async_get(hass)
    for camera in cameras:
        registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, camera.id)},
            manufacturer="Petcube",
            name=camera.name,
            model=camera.model,
            sw_version=camera.firmware,
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """The shared HTTP session is managed by Home Assistant."""
    return True
