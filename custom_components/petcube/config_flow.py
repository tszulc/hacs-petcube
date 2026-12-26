"""Sign in to Petcube and verify camera access before configuring HA."""

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    AuthenticationError,
    InvalidResponse,
    LoginRejected,
    PetcubeApi,
    PetcubeError,
)
from .const import CONF_REFRESH_TOKEN, DOMAIN

_LOGIN = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL)
        ),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


class PetcubeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configure one entry per Petcube account."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Validate the credentials and verify access to at least one camera."""
        errors = {}
        if user_input is not None:
            api = PetcubeApi(async_get_clientsession(self.hass))
            try:
                session = await api.login(
                    user_input[CONF_EMAIL].strip(), user_input[CONF_PASSWORD]
                )
                await self.async_set_unique_id(session.account_id)
                if self.source == "reauth":
                    entry = self._get_reauth_entry()
                    if entry.unique_id:
                        self._abort_if_unique_id_mismatch()
                    else:
                        self._abort_if_unique_id_configured()
                else:
                    self._abort_if_unique_id_configured()

                cameras = await api.discover(session)
            except LoginRejected as err:
                errors["base"] = {
                    400: "request_rejected",
                    401: "invalid_auth",
                    403: "access_denied",
                }[err.status]
            except AuthenticationError:
                errors["base"] = "session_rejected"
            except InvalidResponse:
                errors["base"] = "invalid_response"
            except PetcubeError:
                errors["base"] = "cannot_connect"
            else:
                if not cameras:
                    return self.async_abort(reason="no_devices")
                data = {CONF_REFRESH_TOKEN: session.refresh_token}
                if self.source == "reauth":
                    return self.async_update_reload_and_abort(
                        entry, data=data, unique_id=session.account_id
                    )
                return self.async_create_entry(title="Petcube", data=data)

        return self.async_show_form(step_id="user", data_schema=_LOGIN, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Request fresh credentials without retaining the previous password."""
        return await self.async_step_user()
