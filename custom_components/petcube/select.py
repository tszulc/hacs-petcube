"""Local throwing strength for the next treat."""

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .api import STRENGTHS
from .controls import Dispenser, PetcubeEntry, TreatEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PetcubeEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Expose a local selector for each dispenser."""
    async_add_entities(ThrowingStrength(d) for d in entry.runtime_data.dispensers)


class ThrowingStrength(TreatEntity, SelectEntity, RestoreEntity):
    """Remember the selected strength without sending a launch request."""

    _attr_options = list(STRENGTHS)

    def __init__(self, dispenser: Dispenser) -> None:
        super().__init__(dispenser, "throwing_strength")

    async def async_added_to_hass(self) -> None:
        """Restore a previously valid option, otherwise keep the low default."""
        await super().async_added_to_hass()
        previous = await self.async_get_last_state()
        if previous and previous.state in STRENGTHS:
            self.dispenser.strength = previous.state

    @property
    def current_option(self) -> str:
        """Return the next throw's strength."""
        return self.dispenser.strength

    async def async_select_option(self, option: str) -> None:
        """Change this camera's next throw only."""
        self.dispenser.strength = option
        self.async_write_ha_state()
