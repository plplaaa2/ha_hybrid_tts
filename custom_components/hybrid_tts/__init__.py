"""Home Assistant integration entry point for Hybrid TTS."""

# Summary: Start when either TTS provider is ready and manage the cache action.
# Related files: cache.py, config_flow.py, services.yaml, tts.py.

import probatio
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.components import tts as ha_tts
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.event import async_track_time_interval

from .cache import AudioCache
from .config_flow import CONF_CLOUD_ENGINE, CONF_LOCAL_ENGINE, DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the cache management action."""
    async def clear_cache(call: ServiceCall) -> None:
        entry = hass.config_entries.async_get_entry(call.data["config_entry_id"])
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError("Select a Hybrid TTS configuration")
        cache = getattr(entry, "runtime_data", None)
        if not isinstance(cache, AudioCache):
            cache = AudioCache(hass, entry.entry_id)
        await cache.async_clear()

    async_register_admin_service(
        hass,
        DOMAIN,
        "clear_cache",
        clear_cache,
        schema=probatio.Schema({probatio.Required("config_entry_id"): str}),
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the Hybrid TTS entity for a config entry."""
    providers = [
        ha_tts.get_engine_instance(hass, entry.data[key])
        for key in (CONF_LOCAL_ENGINE, CONF_CLOUD_ENGINE)
    ]
    providers = [provider for provider in providers if provider is not None and provider.supported_languages]
    if not providers:
        raise ConfigEntryNotReady("No configured TTS provider with supported languages is available")
    if not isinstance(getattr(entry, "runtime_data", None), AudioCache):
        entry.runtime_data = AudioCache(hass, entry.entry_id)
    entry.runtime_data.setup_providers = providers
    async def cleanup(_now):
        try:
            await entry.runtime_data.async_cleanup()
        except OSError:
            _LOGGER.warning("Hybrid TTS cache cleanup failed")

    await cleanup(None)
    entry.async_on_unload(async_track_time_interval(hass, cleanup, timedelta(hours=24)))
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.TTS])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the Hybrid TTS entity for a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, [Platform.TTS])
