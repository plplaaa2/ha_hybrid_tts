"""TTS entity that routes complete responses to configured providers."""

# Summary: Route one sentence locally and multiple sentences to cloud, with local fallback.
# Related files: config_flow.py, __init__.py, strings.json.

import logging
from typing import Any

from homeassistant.components import tts
from homeassistant.components.conversation import trace as conversation_trace
from homeassistant.components.tts import TextToSpeechEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .config_flow import CONF_CLOUD_ENGINE, CONF_DEBUG, CONF_LOCAL_ENGINE

_LOGGER = logging.getLogger(__name__)
DOMAIN = "hybrid_tts"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the configured Hybrid TTS entity."""
    local_engine = entry.data[CONF_LOCAL_ENGINE]
    cloud_engine = entry.data[CONF_CLOUD_ENGINE]
    local_provider = tts.get_engine_instance(hass, local_engine)
    cloud_provider = tts.get_engine_instance(hass, cloud_engine)
    if local_provider is None or cloud_provider is None:
        raise ConfigEntryNotReady("A configured TTS provider is no longer available")

    languages = sorted(
        set(local_provider.supported_languages or [])
        | set(cloud_provider.supported_languages or [])
    )
    options = sorted(
        set(local_provider.supported_options or [])
        | set(cloud_provider.supported_options or [])
    )
    default_language = local_provider.default_language or next(iter(languages), None)
    if not languages or default_language is None:
        raise ConfigEntryNotReady("Configured TTS providers do not expose languages")

    async_add_entities(
        [
            HybridTTSEntity(
                entry,
                languages,
                options,
                default_language,
            )
        ]
    )


class HybridTTSEntity(TextToSpeechEntity):
    """Route short responses locally and longer responses to cloud TTS."""

    _attr_name = "Hybrid TTS"

    def __init__(
        self,
        entry: ConfigEntry,
        languages: list[str],
        options: list[str],
        default_language: str,
    ) -> None:
        """Initialize the proxy entity."""
        self._entry = entry
        self._attr_unique_id = entry.entry_id
        self._attr_supported_languages = languages
        self._attr_supported_options = options
        self._attr_default_language = default_language

    async def async_get_tts_audio(
        self, message: str, language: str, options: dict[str, Any]
    ) -> tuple[str, bytes]:
        """Synthesize the complete message with one provider."""
        sentence_count = sum(1 for part in message.split(".") if part.strip())
        use_cloud = sentence_count >= 2
        primary_engine = self._entry.data[
            CONF_CLOUD_ENGINE if use_cloud else CONF_LOCAL_ENGINE
        ]
        fallback_engine = self._entry.data[CONF_LOCAL_ENGINE]

        if not use_cloud:
            self._debug_route(sentence_count, "local", primary_engine)
            return await self._async_synthesize(
                primary_engine, message, language, options
            )

        self._debug_route(sentence_count, "cloud", primary_engine)
        try:
            return await self._async_synthesize(
                primary_engine, message, language, options
            )
        except Exception as err:
            self._debug_route(
                sentence_count,
                "local_fallback",
                fallback_engine,
                error_type=type(err).__name__,
            )
            return await self._async_synthesize(
                fallback_engine, message, language, options
            )

    async def _async_synthesize(
        self,
        engine: str,
        message: str,
        language: str,
        options: dict[str, Any],
    ) -> tuple[str, bytes]:
        """Use Home Assistant's TTS media source API for the selected engine."""
        media_source_id = tts.generate_media_source_id(
            self.hass,
            message=message,
            engine=engine,
            language=language,
            options=options,
            cache=False,
        )
        return await tts.async_get_media_source_audio(self.hass, media_source_id)

    def _debug_route(
        self,
        sentence_count: int,
        route: str,
        engine: str,
        *,
        error_type: str | None = None,
    ) -> None:
        """Write privacy-safe route details when detailed debugging is enabled."""
        if not self._entry.data.get(CONF_DEBUG, False):
            return

        detail: dict[str, str | int] = {
            "source": DOMAIN,
            "sentence_count": sentence_count,
            "route": route,
            "engine": engine,
        }
        if error_type is not None:
            detail["cloud_error_type"] = error_type

        conversation_trace.async_conversation_trace_append(
            conversation_trace.ConversationTraceEventType.AGENT_DETAIL,
            detail,
        )
        _LOGGER.debug(
            "TTS route=%s engine=%s sentence_count=%d%s",
            route,
            engine,
            sentence_count,
            f" error_type={error_type}" if error_type else "",
        )
