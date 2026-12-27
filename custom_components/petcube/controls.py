"""Per-account session management and per-camera treat settings."""

from __future__ import annotations

from asyncio import Lock
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .api import Camera, PetcubeApi, Session
from .const import CONF_REFRESH_TOKEN, DOMAIN

if TYPE_CHECKING:
    from .coordinator import CameraCoordinator

_BITES_MODELS = {"bites", "bites 2", "bites 2 lite", "bites 3"}


@dataclass
class Dispenser:
    """Local controls. Only an explicit press contacts the dispenser."""

    camera_id: str
    strength: str = "low"
    busy: Lock = field(default_factory=Lock)


@dataclass
class Account:
    """Share token rotation across all cameras on an account."""

    api: PetcubeApi
    session: Session = field(init=False, repr=False)
    cameras: list[CameraCoordinator] = field(default_factory=list)
    dispensers: list[Dispenser] = field(default_factory=list)
    unloading: bool = False
    _renewal: Lock = field(default_factory=Lock)

    async def refresh(
        self, hass: HomeAssistant, entry: ConfigEntry, *, expired: Session | None = None
    ) -> Session:
        """Refresh before a physical command so it never needs to be replayed."""
        async with self._renewal:
            if expired is not None and expired is not self.session:
                return self.session
            token = entry.data[CONF_REFRESH_TOKEN]
            session = await self.api.refresh(entry.unique_id, token)
            if session.refresh_token != token:
                hass.config_entries.async_update_entry(
                    entry,
                    data={**entry.data, CONF_REFRESH_TOKEN: session.refresh_token},
                )
            self.session = session
            return session

    def add_camera(self, camera: Camera) -> None:
        """Use device type, never a user-editable name, to identify Bites models."""
        model = " ".join((camera.model or "").casefold().split())
        if model.removeprefix("petcube ") in _BITES_MODELS:
            self.dispensers.append(Dispenser(camera.id))


type PetcubeEntry = ConfigEntry[Account]


class TreatEntity(Entity):
    """Bind controls to an existing camera in the device registry."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, dispenser: Dispenser, key: str) -> None:
        self.dispenser = dispenser
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, dispenser.camera_id)})
        self._attr_unique_id = f"{dispenser.camera_id}_{key}"
        self._attr_translation_key = key
