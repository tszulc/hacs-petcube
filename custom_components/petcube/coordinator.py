"""Poll each Petcube independently and serialize reads with settings changes."""

import logging
from asyncio import CancelledError, Lock
from dataclasses import dataclass, replace
from datetime import timedelta

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)

from .api import AuthenticationError, Camera, PetcubeError
from .const import DOMAIN
from .controls import PetcubeEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Snapshot:
    camera: Camera | None
    settings: dict[str, bool]


class CameraCoordinator(DataUpdateCoordinator[Snapshot]):
    """Do not infer connectivity from the cloud request succeeding."""

    def __init__(
        self, hass: HomeAssistant, entry: PetcubeEntry, camera: Camera
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"Petcube {camera.id}",
            update_interval=timedelta(minutes=2),
        )
        self.camera = camera
        self.entry = entry
        self.account = entry.runtime_data
        self.lock = Lock()
        self.data = Snapshot(None, {})

    async def _async_update_data(self) -> Snapshot:
        """Renew once per cycle, retrying only the read that expired."""
        async with self.lock:
            if self.account.unloading:
                return self.data
            account = self.account
            renewed = False

            async def read(request, argument):
                nonlocal renewed
                session = account.session
                try:
                    return await request(session, argument)
                except AuthenticationError as err:
                    if err.status != 401:
                        # Shared cameras can deny one endpoint independently.
                        return None
                    if renewed:
                        raise
                except PetcubeError:
                    return None

                renewed = True
                try:
                    session = await account.refresh(
                        self.hass, self.entry, expired=session
                    )
                except AuthenticationError as err:
                    raise ConfigEntryAuthFailed("Petcube session expired") from err
                return await read(request, argument)

            details = None
            try:
                details = await read(account.api.details, self.camera)
                if details is not None:
                    self.camera = replace(self.camera, firmware=details.firmware)
                settings = await read(account.api.settings, self.camera.id)
            except PetcubeError:
                # Renewal failed or the new token was rejected. Keep valid details.
                settings = None
            return Snapshot(details, settings or {})

    @callback
    def _publish_settings(self, settings: dict[str, bool]) -> None:
        """Keep the original poll deadline because details have not been refreshed."""
        self.data = Snapshot(self.data.camera, settings)
        self.async_update_listeners()

    async def async_set_audio(self, key: str, enabled: bool) -> None:
        """Never replay a write or publish an optimistic setting."""
        async with self.lock:
            if self.account.unloading or key not in self.data.settings:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="setting_unavailable"
                )
            try:
                await self.account.api.set_audio(
                    self.account.session, self.camera.id, key, enabled
                )
                settings = await self.account.api.settings(
                    self.account.session, self.camera.id
                )
            except CancelledError:
                # The camera may already have accepted a privacy-sensitive change.
                self._publish_settings({})
                raise
            except PetcubeError as err:
                self._publish_settings({})
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="setting_failed"
                ) from err
            self._publish_settings(settings)
            if settings.get(key) is not enabled:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="setting_failed"
                )


class CameraEntity(CoordinatorEntity[CameraCoordinator]):
    """Keep the same registry identity as discovery and treat controls."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: CameraCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.camera.id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.camera.id)}
        )
        self._attr_translation_key = key
