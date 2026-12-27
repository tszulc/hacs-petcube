"""Camera connectivity reported by Petcube."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controls import PetcubeEntry
from .coordinator import CameraEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PetcubeEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(Connectivity(c, "online") for c in entry.runtime_data.cameras)


class Connectivity(CameraEntity, BinarySensorEntity):
    """Use unavailable for failed reads and unknown for missing status."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.camera is not None

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.camera.online
