"""Beállítás a felületen."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_FUND, DOMAIN
from .coordinator import async_clear_rejection
from .funds import FUNDS, CaptchaRequired, LoginRejected, PortalError

FUND = SelectSelector(
    SelectSelectorConfig(
        options=[SelectOptionDict(value=k, label=f.name) for k, f in FUNDS.items()], mode=SelectSelectorMode.DROPDOWN
    )
)
PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password"))


class GondiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Azonosító és jelszó."""

    VERSION = 1

    async def _check(self, fund: str, username: str, password: str) -> tuple[dict[str, str], str]:
        try:
            await FUNDS[fund].client(async_create_clientsession(self.hass), username, password).fetch()
        except LoginRejected as err:
            return {"base": "invalid_auth"}, str(err)
        except CaptchaRequired:
            return {"base": "captcha"}, ""
        except PortalError as err:
            return {"base": "cannot_connect"}, str(err)
        return {}, ""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Első beállítás."""
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            user_input[CONF_USERNAME] = user_input[CONF_USERNAME].strip()
            await self.async_set_unique_id(f"{user_input[CONF_FUND]}_{user_input[CONF_USERNAME].lower()}")
            self._abort_if_unique_id_configured()
            errors, detail = await self._check(user_input[CONF_FUND], user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
            if not errors:
                return self.async_create_entry(title=FUNDS[user_input[CONF_FUND]].name, data=user_input)
        schema = vol.Schema({vol.Required(CONF_FUND, default=next(iter(FUNDS))): FUND, vol.Required(CONF_USERNAME): str, vol.Required(CONF_PASSWORD): PASSWORD})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, {CONF_USERNAME: (user_input or {}).get(CONF_USERNAME)}),
            errors=errors,
            description_placeholders={"detail": detail},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Megváltozott jelszó."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Új jelszó bekérése."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            errors, detail = await self._check(entry.data[CONF_FUND], entry.data[CONF_USERNAME], user_input[CONF_PASSWORD])
            if not errors:
                await async_clear_rejection(self.hass, entry)
                return self.async_update_reload_and_abort(entry, data_updates=user_input)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD}),
            errors=errors,
            description_placeholders={"detail": detail},
        )
