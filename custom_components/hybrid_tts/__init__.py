"""Home Assistant integration entry point for Hybrid TTS."""

# Summary: Set up TTS entities and register the persistent cache clearing action.
# Related files: cache.py, config_flow.py, services.yaml, tts.py.

import probatio

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.service import async_register_admin_service

from .cache import AudioCache
from .config_flow import DOMAIN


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
    if not isinstance(getattr(entry, "runtime_data", None), AudioCache):
        entry.runtime_data = AudioCache(hass, entry.entry_id)
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.TTS])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the Hybrid TTS entity for a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, [Platform.TTS])
