"""Set up Petcube through the Home Assistant UI."""

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


class PetcubeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create a single development entry without collecting credentials."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm installation before creating an entry."""
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")

        if user_input is None:
            return self.async_show_form(step_id="user")

        return self.async_create_entry(title="Petcube", data={})
