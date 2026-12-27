"""Discover the cameras associated with a Petcube account."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AuthenticationError, PetcubeApi, PetcubeError
from .const import CONF_REFRESH_TOKEN, DOMAIN
from .controls import Account, PetcubeEntry
from .coordinator import CameraCoordinator

PLATFORMS = (
    Platform.SELECT,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
)


async def async_setup_entry(hass: HomeAssistant, entry: PetcubeEntry) -> bool:
    """Restore a session and discover cameras on setup and reload."""
    token = entry.data.get(CONF_REFRESH_TOKEN)
    if not entry.unique_id or not token:
        # Development builds created empty entries without an account.
        raise ConfigEntryAuthFailed("Sign in to Petcube to finish setup")

    account = Account(PetcubeApi(async_get_clientsession(hass)))
    try:
        session = await account.refresh(hass, entry)
        cameras = await account.api.discover(session)
    except AuthenticationError as err:
        raise ConfigEntryAuthFailed("Petcube rejected the session") from err
    except PetcubeError as err:
        raise ConfigEntryNotReady("Could not retrieve Petcube devices") from err

    entry.runtime_data = account
    registry = dr.async_get(hass)
    for camera in cameras:
        coordinator = CameraCoordinator(hass, entry, camera)
        account.cameras.append(coordinator)
        await coordinator.async_refresh()
        registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, camera.id)},
            manufacturer="Petcube",
            name=camera.name,
            model=camera.model,
            sw_version=(coordinator.data.camera or camera).firmware,
        )
        account.add_camera(camera)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PetcubeEntry) -> bool:
    """Unload controls before replacing the entry runtime."""
    account = entry.runtime_data
    account.unloading = True
    unloaded = False
    try:
        # Drain all accepted commands before a reload can create new locks.
        for dispenser in account.dispensers:
            async with dispenser.busy:
                pass
        for coordinator in account.cameras:
            async with coordinator.lock:
                pass
        unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        return unloaded
    finally:
        account.unloading = unloaded
