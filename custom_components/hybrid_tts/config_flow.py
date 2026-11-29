"""Configuration flow for selecting existing TTS providers."""

# Summary: Select registered local/cloud engines and the debug switch.
# Related files: __init__.py, tts.py, translations/ko.json.

from typing import Any

from homeassistant.components import tts
from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers import selector
import probatio

DOMAIN = "hybrid_tts"
CONF_LOCAL_ENGINE = "local_engine"
CONF_CLOUD_ENGINE = "cloud_engine"
CONF_DEBUG = "debug"
CONF_MODE = "mode"
LOCAL_FIRST = "local_first"
CLOUD_FIRST = "cloud_first"
CONF_LOCAL_LANGUAGE = "local_language"
CONF_CLOUD_LANGUAGE = "cloud_language"
CONF_LOCAL_VOICE = "local_voice"
CONF_CLOUD_VOICE = "cloud_voice"

PROVIDER_FIELDS = (
    (CONF_LOCAL_ENGINE, CONF_LOCAL_LANGUAGE, CONF_LOCAL_VOICE),
    (CONF_CLOUD_ENGINE, CONF_CLOUD_LANGUAGE, CONF_CLOUD_VOICE),
)


def _available_engines(hass: Any) -> list[dict[str, str]]:
    """Return the registered TTS engines, excluding this integration."""
    engines: dict[str, str] = {}
    component = hass.data.get(tts.DATA_COMPONENT)
    if component is not None:
        for entity in component.entities:
            if getattr(entity.platform, "platform_name", None) == DOMAIN:
                continue
            engines[entity.entity_id] = str(entity.name or entity.entity_id)

    manager = hass.data.get(tts.DATA_TTS_MANAGER)
    if manager is not None:
        for engine_id, provider in manager.providers.items():
            if provider.has_entity or engine_id == DOMAIN:
                continue
            engines[engine_id] = str(provider.name or engine_id)

    return [
        {"value": engine_id, "label": f"{name} ({engine_id})"}
        for engine_id, name in sorted(engines.items())
    ]


class HybridTTSConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configure the local and cloud engines used by Hybrid TTS."""

    VERSION = 1

    async def async_step_reconfigure(self, user_input=None):
        """Select providers again for an existing entry."""
        return await self.async_step_user(user_input)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> Any:
        """Ask for both TTS engines and optional detailed diagnostics."""
        choices = _available_engines(self.hass)
        if not choices:
            return self.async_abort(reason="no_tts_engines")

        errors: dict[str, str] = {}
        if user_input is not None:
            local = user_input[CONF_LOCAL_ENGINE]
            cloud = user_input[CONF_CLOUD_ENGINE]
            available = {choice["value"] for choice in choices}
            local_provider = (
                tts.get_engine_instance(self.hass, local) if local in available else None
            )
            cloud_provider = (
                tts.get_engine_instance(self.hass, cloud) if cloud in available else None
            )
            if local == cloud:
                errors["base"] = "engines_must_differ"
            elif local_provider is None or cloud_provider is None:
                errors["base"] = "provider_unavailable"
            elif not local_provider.supported_languages or not cloud_provider.supported_languages:
                errors["base"] = "no_languages"
            else:
                self._settings = dict(user_input)
                return await self.async_step_languages()

        data_schema = probatio.Schema(
            {
                probatio.Required(CONF_LOCAL_ENGINE): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=choices,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                probatio.Required(CONF_CLOUD_ENGINE): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=choices,
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                probatio.Required(CONF_DEBUG, default=False): (
                    selector.BooleanSelector()
                ),
                probatio.Required(
                    CONF_MODE,
                    default=(
                        self._get_reconfigure_entry().data.get(CONF_MODE, LOCAL_FIRST)
                        if self.source == "reconfigure"
                        else LOCAL_FIRST
                    ),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[LOCAL_FIRST, CLOUD_FIRST],
                        translation_key="mode",
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=data_schema, errors=errors
        )

    async def async_step_languages(self, user_input=None):
        """Select the language separately for each registered provider."""
        fields = {}
        errors = {}
        for engine_key, language_key, _ in PROVIDER_FIELDS:
            provider = tts.get_engine_instance(self.hass, self._settings[engine_key])
            if provider is None:
                return self.async_abort(reason="provider_unavailable")
            languages = sorted(set(provider.supported_languages or []))
            if not languages:
                return self.async_abort(reason="no_languages")
            if user_input is not None and user_input.get(language_key) not in languages:
                errors[language_key] = "no_languages"
            fields[probatio.Required(language_key)] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=languages)
            )
        if user_input is not None and not errors:
            self._settings.update(user_input)
            return await self.async_step_voices()
        return self.async_show_form(
            step_id="languages", data_schema=probatio.Schema(fields), errors=errors
        )

    async def async_step_voices(self, user_input=None):
        """Select voices where the provider exposes a supported voice option."""
        fields = {}
        errors = {}
        for engine_key, language_key, voice_key in PROVIDER_FIELDS:
            provider = tts.get_engine_instance(self.hass, self._settings[engine_key])
            if provider is None:
                return self.async_abort(reason="provider_unavailable")
            if self._settings[language_key] not in (provider.supported_languages or []):
                return self.async_abort(reason="no_languages")
            voices = (
                provider.async_get_supported_voices(self._settings[language_key])
                if "voice" in (provider.supported_options or [])
                else None
            )
            if voices:
                choices = [
                    {"value": voice.voice_id, "label": voice.name} for voice in voices
                ]
                fields[probatio.Optional(voice_key)] = selector.SelectSelector(
                    selector.SelectSelectorConfig(options=choices)
                )
            if user_input is not None and voice_key in user_input and not any(
                voice.voice_id == user_input[voice_key] for voice in voices or []
            ):
                errors[voice_key] = "voice_unavailable"
        if not errors and (user_input is not None or not fields):
            self._settings.update(user_input or {})
            if self.source == "reconfigure":
                return self.async_update_reload_and_abort(
                    self._get_reconfigure_entry(), data=self._settings
                )
            return self.async_create_entry(title="Hybrid TTS", data=self._settings)
        return self.async_show_form(
            step_id="voices", data_schema=probatio.Schema(fields), errors=errors
        )
