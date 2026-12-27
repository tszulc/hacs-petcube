"""Installed camera firmware, without update actions."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controls import PetcubeEntry
from .coordinator import CameraEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PetcubeEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(Firmware(c, "firmware") for c in entry.runtime_data.cameras)


class Firmware(CameraEntity, SensorEntity):
    """Expose the installed software version."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.camera is not None

    @property
    def native_value(self) -> str | None:
        return self.coordinator.data.camera.firmware

    @callback
    def _handle_coordinator_update(self) -> None:
        if self.available and self.native_value:
            dr.async_get(self.hass).async_update_device(
                self.device_entry.id, sw_version=self.native_value
            )
        super()._handle_coordinator_update()
