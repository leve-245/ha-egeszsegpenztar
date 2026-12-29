"""Beállítás a felületen."""
from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_USER,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_FUND, CONF_SHOW_NAMES, CONF_TOTP, DOMAIN, SEEDS
from .coordinator import async_clear_rejection
from .funds import FUNDS, CaptchaRequired, LoginRejected, PortalError
from .funds.totp import clean_secret

FUND = SelectSelector(
    SelectSelectorConfig(
        options=[SelectOptionDict(value=k, label=f.name) for k, f in FUNDS.items()], mode=SelectSelectorMode.DROPDOWN
    )
)
PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password"))

CODE = TextSelector(TextSelectorConfig(autocomplete="one-time-code"))


def _unique_id(data: Mapping[str, Any]) -> str:
    return f"{data[CONF_FUND]}_{data[CONF_USERNAME].lower()}"


class GondiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Azonosító és jelszó."""

    VERSION = 1
    _login: dict[str, Any]

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Beállítások."""
        return GondiOptionsFlow()

    async def _check(self, data: Mapping[str, Any], code: str | None = None) -> tuple[dict[str, str], str]:
        async def typed() -> str:
            return code or ""

        fund = FUNDS[data[CONF_FUND]]
        try:
            balance = await fund.connect(async_create_clientsession(self.hass), data, typed).fetch()
        except LoginRejected as err:
            return {"base": "invalid_auth"}, str(err)
        except CaptchaRequired:
            return {"base": "captcha"}, ""
        except PortalError as err:
            return {"base": "cannot_connect"}, str(err)
        if fund.totp:  # a kód elhasználódott: az induló bejegyzés ezt az egyenleget kapja meg
            self.hass.data.setdefault(SEEDS, {})[_unique_id(data)] = balance
        return {}, ""

    async def _finish(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Új bejegyzés, vagy a meglévő frissítése."""
        if self.source == SOURCE_USER:
            return self.async_create_entry(title=FUNDS[data[CONF_FUND]].name, data=data)
        entry = self._get_reauth_entry() if self.source == SOURCE_REAUTH else self._get_reconfigure_entry()
        await async_clear_rejection(self.hass, entry)
        return self.async_update_reload_and_abort(entry, data=data)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Első beállítás."""
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            user_input[CONF_USERNAME] = user_input[CONF_USERNAME].strip()
            await self.async_set_unique_id(_unique_id(user_input))
            self._abort_if_unique_id_configured()
            if FUNDS[user_input[CONF_FUND]].totp:
                self._login = user_input
                return await self.async_step_method()
            errors, detail = await self._check(user_input)
            if not errors:
                return await self._finish(user_input)
        schema = vol.Schema({vol.Required(CONF_FUND, default=next(iter(FUNDS))): FUND, vol.Required(CONF_USERNAME): str, vol.Required(CONF_PASSWORD): PASSWORD})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, {CONF_USERNAME: (user_input or {}).get(CONF_USERNAME)}),
            errors=errors,
            description_placeholders={"detail": detail},
        )

    async def async_step_method(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ki adja a hitelesítő kódot?"""
        return self.async_show_menu(step_id="method", menu_options=["totp", "code"])

    async def async_step_totp(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """A Home Assistant számolja: a hitelesítő alkalmazás kulcsa kell."""
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            if secret := clean_secret(user_input[CONF_TOTP]):
                data = {**self._login, CONF_TOTP: secret}
                errors, detail = await self._check(data)
                if not errors:
                    return await self._finish(data)
            else:
                errors = {CONF_TOTP: "invalid_totp"}
        return self._form("totp", {vol.Required(CONF_TOTP): PASSWORD}, errors, detail)

    async def async_step_code(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Kézi mód: a kulcs nem kell, csak a most látható kód."""
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            code = "".join(user_input["code"].split())
            if re.fullmatch(r"[0-9]{6}", code):
                data = {k: v for k, v in self._login.items() if k != CONF_TOTP}
                errors, detail = await self._check(data, code)
                if not errors:
                    return await self._finish(data)
            else:
                errors = {"code": "invalid_code"}
        return self._form("code", {vol.Required("code"): CODE}, errors, detail)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Megváltozott jelszó."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Új jelszó bekérése."""
        return await self._new_password("reauth_confirm", self._get_reauth_entry(), user_input)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Jelszó vagy kódmód cseréje."""
        return await self._new_password("reconfigure", self._get_reconfigure_entry(), user_input)

    async def _new_password(
        self, step_id: str, entry: ConfigEntry, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            data = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            if FUNDS[entry.data[CONF_FUND]].totp:
                self._login = data
                return await self.async_step_method()
            errors, detail = await self._check(data)
            if not errors:
                return await self._finish(data)
        return self._form(step_id, {vol.Required(CONF_PASSWORD): PASSWORD}, errors, detail)

    def _form(self, step_id: str, fields: dict[Any, Any], errors: dict[str, str], detail: str) -> ConfigFlowResult:
        return self.async_show_form(
            step_id=step_id, data_schema=vol.Schema(fields), errors=errors, description_placeholders={"detail": detail}
        )


class GondiOptionsFlow(OptionsFlowWithReload):
    """A tételek neve csak kérésre látszik."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Egyetlen kapcsoló."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        show = self.config_entry.options.get(CONF_SHOW_NAMES, False)
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema({vol.Required(CONF_SHOW_NAMES, default=show): BooleanSelector()})
        )
