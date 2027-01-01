"""TTS entity that routes buffered and streaming responses to providers."""

# Summary: Default to FLAC and share effective format options with providers and cache keys.
# Related files: config_flow.py, __init__.py, translations/en.json, translations/ko.json.

from asyncio import Lock, current_task, timeout
from contextlib import aclosing
import logging
import re
from time import monotonic
from typing import Any

from homeassistant.components import tts
from homeassistant.components.tts import TextToSpeechEntity, TTSAudioRequest, TTSAudioResponse
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .config_flow import (
    CLOUD_FIRST,
    CONF_ADAPTIVE_CACHE,
    CONF_CACHE_DAYS,
    CONF_CLOUD_ENGINE,
    CONF_CLOUD_LANGUAGE,
    CONF_CLOUD_TIMEOUT,
    CONF_DEBUG,
    CONF_LOCAL_ENGINE,
    CONF_LOCAL_LANGUAGE,
    CONF_MODE,
    CONF_TTS_TYPE,
    DEFAULT_TTS_TYPE,
    DEFAULT_CLOUD_TIMEOUT,
    LOCAL_FIRST,
    MAX_CACHE_DAYS,
    PROVIDER_FIELDS,
    TTS_TYPE_ASSIST,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the configured Hybrid TTS entity."""
    providers = entry.runtime_data.setup_providers
    provider = providers[0]
    languages = set(provider.supported_languages or [])
    options = set(provider.supported_options or [])
    if len(providers) > 1:
        other_provider = providers[1]
        common_languages = languages.intersection(other_provider.supported_languages or [])
        if common_languages:
            languages = common_languages
        options.intersection_update(other_provider.supported_options or [])
    else:
        options.clear()
    default_language = provider.default_language
    if default_language not in languages:
        default_language = min(languages)
    if configured_local := entry.data.get(CONF_LOCAL_LANGUAGE):
        default_language = configured_local
        languages = {configured_local}
        if configured_cloud := entry.data.get(CONF_CLOUD_LANGUAGE):
            languages.add(configured_cloud)

    async_add_entities(
        [
            HybridTTSEntity(
                entry,
                sorted(languages),
                sorted(options),
                default_language,
            )
        ]
    )


class HybridTTSEntity(TextToSpeechEntity):
    """Route requests according to the configured provider priority."""

    _attr_name = "Hybrid TTS"
    _attr_default_options = {"preferred_format": "flac"}

    def __init__(
        self,
        entry: ConfigEntry,
        languages: list[str],
        options: list[str],
        default_language: str,
    ) -> None:
        """Initialize the proxy entity."""
        self._entry = entry
        self._adaptive_lock = Lock()
        self._attr_name = (
            "Hybrid TTS Assist"
            if entry.data.get(CONF_TTS_TYPE, DEFAULT_TTS_TYPE) == TTS_TYPE_ASSIST
            else "Hybrid TTS"
        )
        self._attr_unique_id = entry.entry_id
        self._attr_supported_languages = languages
        self._attr_supported_options = options
        self._attr_default_language = default_language

    async def async_get_tts_audio(
        self, message: str, language: str, options: dict[str, Any]
    ) -> tuple[str, bytes]:
        """Synthesize the complete message with one provider."""
        started = monotonic()
        local = self._entry.data[CONF_LOCAL_ENGINE]
        cloud = self._entry.data[CONF_CLOUD_ENGINE]
        mode = self._entry.data.get(CONF_MODE, LOCAL_FIRST)
        primary, fallback = (cloud, local) if mode == CLOUD_FIRST else (local, cloud)
        if (self._entry.data.get(CONF_TTS_TYPE, DEFAULT_TTS_TYPE) == TTS_TYPE_ASSIST
            and self._entry.data.get(CONF_ADAPTIVE_CACHE, True)
            and self._is_single_sentence(message)):
            async with self._adaptive_lock:
                return await self._async_adaptive(message, language, options, primary, fallback, mode, started)
        try:
            audio = await self._async_try_provider(primary, message, language, options)
        except Exception as err:
            fallback_reason = type(err).__name__
        else:
            self._debug_route(mode, primary, started)
            return audio

        try:
            audio = await self._async_try_provider(fallback, message, language, options)
        except Exception as err:
            self._debug_route(mode, fallback, started, fallback_reason, type(err).__name__)
            raise
        self._debug_route(mode, fallback, started, fallback_reason)
        return audio

    # Summary: Stream each provider through HA and fall back before audio starts.
    # Related files: cache.py, config_flow.py, tests/test_provider_fallback.py.
    async def async_stream_tts_audio(self, request: TTSAudioRequest) -> TTSAudioResponse:
        """Forward provider audio as it arrives while retaining safe fallback."""
        message = "".join([part async for part in request.message_gen])
        output_format = request.options.get("preferred_format", "flac")
        local = self._entry.data[CONF_LOCAL_ENGINE]
        cloud = self._entry.data[CONF_CLOUD_ENGINE]
        mode = self._entry.data.get(CONF_MODE, LOCAL_FIRST)
        primary, fallback = (cloud, local) if mode == CLOUD_FIRST else (local, cloud)
        started = monotonic()
        cache_info = None
        if (self._entry.data.get(CONF_TTS_TYPE, DEFAULT_TTS_TYPE) == TTS_TYPE_ASSIST
            and self._entry.data.get(CONF_ADAPTIVE_CACHE, True)
            and self._is_single_sentence(message)):
            cache = self._entry.runtime_data
            days = min(MAX_CACHE_DAYS, max(1, int(self._entry.data.get(CONF_CACHE_DAYS, 14))))
            try:
                profiles = {engine: self._provider_settings(engine, request.language, request.options) for engine in (primary, fallback)}
                request_key = cache.key("request-v1", message, profiles)
                keys = {engine: cache.key("adaptive-v1", message, engine, profiles[engine]) for engine in (primary, fallback)}
                cache_info = (cache, days, request_key, keys, cache.generation)
                cached = await cache.async_adaptive_read(keys[primary], days)
                if cached:
                    self._debug_route(mode, primary, started, "cache_hit")
                    return self._stream_cached_audio(cached)
            except (OSError, TypeError, ValueError):
                cache_info = None
        try:
            stream, first = await self._async_start_provider_stream(primary, message, request.language, request.options)
        except Exception as err:
            reason = type(err).__name__
            if cache_info:
                cache, days, _, keys, _ = cache_info
                try:
                    cached = await cache.async_adaptive_read(keys[fallback], days)
                except OSError:
                    cached = None
                if cached:
                    self._debug_route(mode, fallback, started, "cache_hit")
                    return self._stream_cached_audio(cached)
            try:
                stream, first = await self._async_start_provider_stream(fallback, message, request.language, request.options)
            except Exception as fallback_err:
                self._debug_route(mode, fallback, started, reason, type(fallback_err).__name__)
                raise
            selected = fallback
            self._debug_route(mode, fallback, started, reason)
        else:
            selected = primary
            self._debug_route(mode, primary, started)

        async def forward_audio():
            collected = bytearray(first) if cache_info and len(first) <= 4194304 else None
            async with aclosing(stream):
                try:
                    yield first
                    async for chunk in stream:
                        if chunk:
                            if collected is not None:
                                if len(collected) + len(chunk) <= 4194304:
                                    collected.extend(chunk)
                                else:
                                    collected = None
                            yield chunk
                except Exception as err:
                    if self._entry.data.get(CONF_DEBUG, False):
                        _LOGGER.warning("TTS stream failed after audio started: error=%s", type(err).__name__)
                    raise
            if cache_info and collected is not None:
                cache, days, request_key, keys, generation = cache_info
                try:
                    fallback_cached = await cache.async_adaptive_read(keys[fallback], days, False) if selected == primary else None
                    await cache.async_record(request_key, keys[selected], (output_format, bytes(collected)), days, bool(fallback_cached), generation)
                except OSError:
                    _LOGGER.warning("Hybrid TTS adaptive cache write failed")

        return TTSAudioResponse(output_format, forward_audio())

    @staticmethod
    def _stream_cached_audio(audio):
        """Return an already cached response as a stream."""
        extension, contents = audio
        async def data():
            yield contents
        return TTSAudioResponse(extension, data())

    async def _async_start_provider_stream(self, engine, message, language, options):
        """Return the first nonempty audio chunk before committing to a provider."""
        language, options = self._provider_settings(engine, language, options)
        manager = self.hass.data[tts.DATA_TTS_MANAGER]
        result = manager.async_create_result_stream(engine, use_file_cache=False, language=language, options=options)
        result.async_set_message(message)
        stream = result.async_stream_result()
        is_cloud = engine == self._entry.data[CONF_CLOUD_ENGINE]
        limit = self._entry.data.get(CONF_CLOUD_TIMEOUT, DEFAULT_CLOUD_TIMEOUT) if is_cloud else None
        debug = self._entry.data.get(CONF_DEBUG, False)
        started = monotonic()
        attempt = hex(id(current_task())) if debug else None
        if debug:
            _LOGGER.warning("TTS attempt=%s engine=%s stage=start timeout=%s", attempt, engine, limit if is_cloud else "-")
        try:
            async with timeout(limit):
                async for first in stream:
                    if first:
                        break
                else:
                    raise EmptyAudioError("TTS provider returned empty audio")
        except BaseException as err:
            await stream.aclose()
            if debug:
                _LOGGER.warning("TTS attempt=%s engine=%s stage=failed elapsed=%.2fs error=%s", attempt, engine, monotonic() - started, type(err).__name__)
            raise
        if debug:
            _LOGGER.warning("TTS attempt=%s engine=%s stage=first_audio elapsed=%.2fs", attempt, engine, monotonic() - started)
        return stream, first

    @staticmethod
    def _is_single_sentence(message: str) -> bool:
        """Accept one nonempty sentence, including text without punctuation."""
        text = message.strip()
        if not text or "\n" in text:
            return False
        return not re.search(r"[.!?。！？]+\s*\S", text)

    async def _async_adaptive(self, message, language, options, primary, fallback, mode, started):
        """Prefer primary cached audio, then synthesis, then fallback cache and synthesis."""
        cache = self._entry.runtime_data
        days = min(MAX_CACHE_DAYS, max(1, int(self._entry.data.get(CONF_CACHE_DAYS, 14))))
        try:
            profiles = {engine: self._provider_settings(engine, language, options) for engine in (primary, fallback)}
            request_key = cache.key("request-v1", message, profiles)
            keys = {engine: cache.key("adaptive-v1", message, engine, profiles[engine]) for engine in (primary, fallback)}
        except (TypeError, ValueError):
            try:
                return await self._async_try_provider(primary, message, language, options)
            except Exception:
                return await self._async_try_provider(fallback, message, language, options)
        generation = cache.generation
        try:
            cached = await cache.async_adaptive_read(keys[primary], days)
        except OSError:
            cached = None
        if cached:
            self._debug_route(mode, primary, started, "cache_hit")
            return cached
        try:
            audio = await self._async_try_provider(primary, message, language, options)
        except Exception as err:
            reason = type(err).__name__
        else:
            try:
                fallback_cached = await cache.async_adaptive_read(keys[fallback], days, False)
                await cache.async_record(request_key, keys[primary], audio, days, bool(fallback_cached), generation)
            except OSError:
                _LOGGER.warning("Hybrid TTS adaptive cache write failed")
            self._debug_route(mode, primary, started)
            return audio
        try:
            cached = await cache.async_adaptive_read(keys[fallback], days)
        except OSError:
            cached = None
        if cached:
            self._debug_route(mode, fallback, started, "cache_hit")
            return cached
        audio = await self._async_try_provider(fallback, message, language, options)
        try:
            await cache.async_record(request_key, keys[fallback], audio, days, False, generation)
        except OSError:
            _LOGGER.warning("Hybrid TTS adaptive cache write failed")
        self._debug_route(mode, fallback, started, reason)
        return audio

    async def _async_try_provider(
        self, engine: str, message: str, language: str, options: dict[str, Any]
    ) -> tuple[str, bytes]:
        """Time each provider attempt and apply the configured cloud wait limit."""
        is_cloud = engine == self._entry.data[CONF_CLOUD_ENGINE]
        limit = self._entry.data.get(CONF_CLOUD_TIMEOUT, DEFAULT_CLOUD_TIMEOUT) if is_cloud else None
        debug = self._entry.data.get(CONF_DEBUG, False)
        started = monotonic()
        request = hex(id(current_task())) if debug else None
        if debug:
            _LOGGER.warning("TTS attempt=%s engine=%s stage=start timeout=%s", request, engine, limit if is_cloud else "-")
        try:
            if is_cloud:
                async with timeout(limit):
                    result = await self._async_synthesize(engine, message, language, options)
            else:
                result = await self._async_synthesize(engine, message, language, options)
        except BaseException as err:
            if debug:
                _LOGGER.warning("TTS attempt=%s engine=%s stage=failed elapsed=%.2fs error=%s", request, engine, monotonic() - started, type(err).__name__)
            raise
        if debug:
            _LOGGER.warning("TTS attempt=%s engine=%s stage=done elapsed=%.2fs", request, engine, monotonic() - started)
        return result

    def _provider_settings(
        self,
        engine: str,
        language: str,
        options: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        """Resolve the same provider settings for synthesis and cache keys."""
        # Summary: Include the effective format in both buffered/streamed requests and cache identity.
        # Related files: cache.py, tests/test_provider_fallback.py.
        options = {"preferred_format": "flac", **options}
        for engine_key, language_key, voice_key in PROVIDER_FIELDS:
            if engine == self._entry.data[engine_key]:
                if configured_language := self._entry.data.get(language_key):
                    language = configured_language
                    options = dict(options)
                    options.pop("voice", None)
                    if voice := self._entry.data.get(voice_key):
                        options["voice"] = voice
                break
        return language, options

    async def _async_synthesize(
        self,
        engine: str,
        message: str,
        language: str,
        options: dict[str, Any],
    ) -> tuple[str, bytes]:
        """Use Home Assistant's TTS media source API for the selected engine."""
        language, options = self._provider_settings(engine, language, options)
        media_source_id = tts.generate_media_source_id(
            self.hass,
            message=message,
            engine=engine,
            language=language,
            options=options,
            cache=False,
        )
        extension, audio = await tts.async_get_media_source_audio(
            self.hass, media_source_id
        )
        if not audio:
            raise EmptyAudioError("TTS provider returned empty audio")
        return extension, audio

    def _debug_route(
        self,
        mode: str,
        engine: str,
        started: float,
        fallback_reason: str | None = None,
        error_type: str | None = None,
    ) -> None:
        """Write privacy-safe route details when detailed debugging is enabled."""
        if not self._entry.data.get(CONF_DEBUG, False):
            return

        _LOGGER.warning(
            "TTS engine=%s mode=%s elapsed=%.2fs fallback=%s error=%s",
            engine,
            mode,
            monotonic() - started,
            fallback_reason or "-",
            error_type or "-",
        )


class EmptyAudioError(HomeAssistantError):
    """The provider returned no playable audio."""
