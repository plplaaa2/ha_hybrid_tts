"""Configuration flow for selecting existing TTS providers."""

# Summary: Select registered local/cloud engines and the debug switch.
# Related files: __init__.py, tts.py, strings.json.

from typing import Any

from homeassistant.components import tts
from homeassistant.config_entries import ConfigFlow
from homeassistant.helpers import selector
import probatio

DOMAIN = "hybrid_tts"
CONF_LOCAL_ENGINE = "local_engine"
CONF_CLOUD_ENGINE = "cloud_engine"
CONF_DEBUG = "debug"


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

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> Any:
        """Ask for both TTS engines and optional detailed diagnostics."""
        choices = _available_engines(self.hass)
        if not choices:
            return self.async_abort(reason="no_tts_engines")

        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_LOCAL_ENGINE] == user_input[CONF_CLOUD_ENGINE]:
                errors["base"] = "engines_must_differ"
            else:
                return self.async_create_entry(
                    title="Hybrid TTS",
                    data={
                        CONF_LOCAL_ENGINE: user_input[CONF_LOCAL_ENGINE],
                        CONF_CLOUD_ENGINE: user_input[CONF_CLOUD_ENGINE],
                        CONF_DEBUG: user_input[CONF_DEBUG],
                    },
                )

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
            }
        )
        return self.async_show_form(
            step_id="user", data_schema=data_schema, errors=errors
        )
