"""Petcube audio defaults for live sessions."""

from functools import partial

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .controls import PetcubeEntry
from .coordinator import CameraCoordinator, CameraEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PetcubeEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add supported switches even when settings were unavailable at startup."""
    added = set()

    @callback
    def discover(camera: CameraCoordinator) -> None:
        for key in camera.data.settings:
            identity = (camera.camera.id, key)
            if identity not in added:
                added.add(identity)
                async_add_entities([AudioSetting(camera, key)])

    for camera in entry.runtime_data.cameras:
        entry.async_on_unload(camera.async_add_listener(partial(discover, camera)))
        discover(camera)


class AudioSetting(CameraEntity, SwitchEntity):
    """Write a single setting and display its confirmed value."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: CameraCoordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self.key = key

    @property
    def available(self) -> bool:
        return super().available and self.key in self.coordinator.data.settings

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.settings.get(self.key)

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_audio(self.key, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_audio(self.key, False)
