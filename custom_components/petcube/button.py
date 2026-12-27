"""Explicit, single-attempt treat dispensing."""

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import AuthenticationError, PetcubeError
from .const import DOMAIN
from .controls import Dispenser, PetcubeEntry, TreatEntity

# Reject overlapping presses instead of queuing another physical action.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PetcubeEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Expose one button per dispenser."""
    async_add_entities(DispenseTreat(entry, d) for d in entry.runtime_data.dispensers)


class DispenseTreat(TreatEntity, ButtonEntity):
    """Request one throw using the strength selected at press time."""

    def __init__(self, entry: PetcubeEntry, dispenser: Dispenser) -> None:
        super().__init__(dispenser, "dispense_treat")
        self._entry = entry
        self._account = entry.runtime_data

    async def async_press(self) -> None:
        """Never retry a physical action, even if the result is unknown."""
        device = self.dispenser
        account = self._account
        if account.unloading or device.busy.locked():
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="busy")
        async with device.busy:
            strength = device.strength
            try:
                session = await account.refresh(self.hass, self._entry)
            except AuthenticationError as err:
                self._entry.async_start_reauth(self.hass)
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="auth_failed"
                ) from err
            except PetcubeError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="refresh_failed"
                ) from err
            try:
                await account.api.dispense(session, device.camera_id, strength)
            except PetcubeError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="launch_failed"
                ) from err
