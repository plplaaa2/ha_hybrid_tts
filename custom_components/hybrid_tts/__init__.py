"""Home Assistant integration entry point for Hybrid TTS."""

# Summary: Forward config entries to the TTS entity platform. Related files: config_flow.py, tts.py.

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up the Hybrid TTS entity for a config entry."""
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.TTS])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload the Hybrid TTS entity for a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, [Platform.TTS])
