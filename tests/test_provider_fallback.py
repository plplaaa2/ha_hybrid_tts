"""Exercise setup and routing with simulated Home Assistant providers."""

# Summary: Verify setup, failure, and recovery without external TTS services.
# Related files: custom_components/hybrid_tts/__init__.py, tts.py.

import ast
import asyncio
import logging
from contextlib import aclosing
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "hybrid_tts"


def load_definitions(path, names, namespace):
    """Load the actual integration definitions with isolated HA dependencies."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    tree.body = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in names]
    code = compile(ast.fix_missing_locations(tree), str(path), "exec", flags=__import__("__future__").annotations.compiler_flag)
    exec(code, namespace)


class NotReady(Exception):
    pass


class FakeCache:
    def __init__(self, hass, entry_id):
        pass

    async def async_cleanup(self):
        pass


class FakeEntry:
    def __init__(self):
        self.data = {"local_engine": "local", "cloud_engine": "cloud", "local_language": "ko", "cloud_language": "en"}
        self.entry_id = "entry"
        self.runtime_data = None

    def async_on_unload(self, callback):
        pass


class FallbackTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.providers = {}
        self.local = SimpleNamespace(supported_languages=["ko"], supported_options=[], default_language="ko")
        self.cloud = SimpleNamespace(supported_languages=["en"], supported_options=[], default_language="en")
        self.calls = []

        async def get_audio(hass, source):
            self.calls.append(source)
            if source not in self.providers:
                raise RuntimeError("Provider unavailable")
            return "mp3", source.encode()

        tts = SimpleNamespace(DATA_TTS_MANAGER="tts_manager", get_engine_instance=lambda hass, engine: self.providers.get(engine), generate_media_source_id=lambda hass, **kwargs: kwargs["engine"], async_get_media_source_audio=get_audio)
        async def forward(entry, platforms):
            pass

        self.hass = SimpleNamespace(config_entries=SimpleNamespace(async_forward_entry_setups=forward))
        self.entry = FakeEntry()
        common = {"CONF_LOCAL_ENGINE": "local_engine", "CONF_CLOUD_ENGINE": "cloud_engine", "CONF_LOCAL_LANGUAGE": "local_language", "CONF_CLOUD_LANGUAGE": "cloud_language"}
        init = dict(common, ha_tts=tts, ConfigEntryNotReady=NotReady, AudioCache=FakeCache, Platform=SimpleNamespace(TTS="tts"), async_track_time_interval=lambda *args: lambda: None, timedelta=__import__("datetime").timedelta)
        load_definitions(ROOT / "__init__.py", {"async_setup_entry"}, init)
        self.setup = init["async_setup_entry"]
        import re
        from time import monotonic
        ns = dict(common, tts=tts, TextToSpeechEntity=object, TTSAudioResponse=lambda extension, data_gen: SimpleNamespace(extension=extension, data_gen=data_gen), EmptyAudioError=RuntimeError, aclosing=aclosing, Lock=asyncio.Lock, current_task=asyncio.current_task, timeout=asyncio.timeout, monotonic=monotonic, re=re, _LOGGER=logging.getLogger("hybrid_tts_test"), CONF_CLOUD_TIMEOUT="cloud_timeout", DEFAULT_CLOUD_TIMEOUT=5, CLOUD_FIRST="cloud_first", LOCAL_FIRST="local_first", CONF_MODE="mode", CONF_TTS_TYPE="tts_type", DEFAULT_TTS_TYPE="general", TTS_TYPE_ASSIST="assist", CONF_ADAPTIVE_CACHE="adaptive_cache", CONF_DEBUG="debug", PROVIDER_FIELDS=(("local_engine", "local_language", "local_voice"), ("cloud_engine", "cloud_language", "cloud_voice")))
        ns.update(MAX_CACHE_DAYS=60, CONF_CACHE_DAYS="cache_days")
        load_definitions(ROOT / "tts.py", {"async_setup_entry", "HybridTTSEntity"}, ns)
        self.platform_setup = ns["async_setup_entry"]

    async def make_entity(self):
        await self.setup(self.hass, self.entry)
        entities = []
        await self.platform_setup(self.hass, self.entry, entities.extend)
        entities[0].hass = self.hass
        return entities[0]

    async def test_cloud_only_then_local_recovers(self):
        self.providers["cloud"] = self.cloud
        entity = await self.make_entity()
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"cloud"))
        self.assertEqual(self.calls, ["local", "cloud"])
        self.calls.clear()
        self.providers["local"] = self.local
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"local"))
        self.assertEqual(self.calls, ["local"])

    async def test_local_only_then_cloud_recovers(self):
        self.providers["local"] = self.local
        self.entry.data["mode"] = "cloud_first"
        entity = await self.make_entity()
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"local"))
        self.providers["cloud"] = self.cloud
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"cloud"))

    async def test_both_missing_or_without_languages_retry(self):
        with self.assertRaises(NotReady):
            await self.setup(self.hass, self.entry)
        self.providers["local"] = SimpleNamespace(supported_languages=[])
        with self.assertRaises(NotReady):
            await self.setup(self.hass, self.entry)

    async def test_provider_stops_after_setup(self):
        self.providers.update(local=self.local, cloud=self.cloud)
        entity = await self.make_entity()
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"local"))
        del self.providers["local"]
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"cloud"))
        del self.providers["cloud"]
        with self.assertRaises(RuntimeError):
            await entity.async_get_tts_audio("hello", "ko", {})

    async def test_cloud_timeout_uses_configured_value_and_default(self):
        self.providers.update(local=self.local, cloud=self.cloud)
        self.entry.data["mode"] = "cloud_first"
        entity = await self.make_entity()
        async def synthesize(engine, message, language, options):
            if engine == "cloud":
                await asyncio.sleep(0.03)
            return "mp3", engine.encode()
        entity._async_synthesize = synthesize
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"cloud"))
        self.entry.data["cloud_timeout"] = 0.01
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"local"))
        self.entry.data["cloud_timeout"] = 0.1
        self.assertEqual(await entity.async_get_tts_audio("hello", "ko", {}), ("mp3", b"cloud"))

    async def test_debug_logs_each_attempt_without_message(self):
        self.providers["local"] = self.local
        self.entry.data.update(mode="cloud_first", debug=True, cloud_timeout=0.01)
        entity = await self.make_entity()
        async def synthesize(engine, message, language, options):
            if engine == "cloud":
                await asyncio.sleep(0.03)
            return "mp3", b"audio"
        entity._async_synthesize = synthesize
        with self.assertLogs("hybrid_tts_test", level="WARNING") as captured:
            self.assertEqual(await entity.async_get_tts_audio("private message", "ko", {}), ("mp3", b"audio"))
        logs = "\n".join(captured.output)
        self.assertIn("engine=cloud stage=start timeout=0.01", logs)
        self.assertIn("engine=cloud stage=failed", logs)
        self.assertIn("error=TimeoutError", logs)
        self.assertIn("engine=local stage=start", logs)
        self.assertIn("engine=local stage=done", logs)
        self.assertNotIn("private message", logs)

    async def test_stream_delivers_first_chunk_before_provider_finishes(self):
        self.providers.update(local=self.local, cloud=self.cloud)
        self.entry.data["mode"] = "cloud_first"
        entity = await self.make_entity()
        gate = asyncio.Event()
        calls = []
        class Result:
            def async_set_message(self, message):
                calls.append(message)
            async def async_stream_result(self):
                yield b"first"
                await gate.wait()
                yield b"second"
        class Manager:
            def async_create_result_stream(self, engine, **kwargs):
                calls.append((engine, kwargs["options"]["preferred_format"]))
                return Result()
        self.hass.data = {"tts_manager": Manager()}
        async def message():
            yield "A long response. Another sentence."
        response = await entity.async_stream_tts_audio(SimpleNamespace(message_gen=message(), language="ko", options={}))
        self.assertEqual(response.extension, "flac")
        self.assertEqual(await anext(response.data_gen), b"first")
        self.assertFalse(gate.is_set())
        gate.set()
        self.assertEqual(await anext(response.data_gen), b"second")
        await response.data_gen.aclose()
        self.assertEqual(calls[0], ("cloud", "flac"))
        self.entry.data["mode"] = "local_first"
        response = await entity.async_stream_tts_audio(SimpleNamespace(message_gen=message(), language="ko", options={}))
        self.assertEqual(await anext(response.data_gen), b"first")
        await response.data_gen.aclose()
        self.assertEqual(calls[-2], ("local", "flac"))

    async def test_stream_assist_cache_records_after_completion(self):
        self.providers.update(local=self.local, cloud=self.cloud)
        self.entry.data.update(tts_type="assist", adaptive_cache=True)
        entity = await self.make_entity()
        records = []
        class Cache:
            generation = 0
            @staticmethod
            def key(*parts):
                return str(parts)
            async def async_adaptive_read(self, *args):
                return None
            async def async_record(self, *args):
                records.append(args)
        class Result:
            def async_set_message(self, message):
                pass
            async def async_stream_result(self):
                yield b"one"
                yield b"two"
        class Manager:
            def async_create_result_stream(self, engine, **kwargs):
                return Result()
        self.entry.runtime_data = Cache()
        self.hass.data = {"tts_manager": Manager()}
        async def message():
            yield "A short sentence."
        response = await entity.async_stream_tts_audio(SimpleNamespace(message_gen=message(), language="ko", options={}))
        self.assertEqual(await anext(response.data_gen), b"one")
        self.assertEqual(records, [])
        self.assertEqual([chunk async for chunk in response.data_gen], [b"two"])
        self.assertEqual(records[0][2], ("flac", b"onetwo"))
        self.assertIn("'preferred_format': 'flac'", records[0][1])

    # Summary: Keep explicit formats and prevent old MP3 cache identities from matching FLAC.
    # Related files: custom_components/hybrid_tts/tts.py, cache.py.
    async def test_effective_format_is_shared_with_buffered_requests_and_cache(self):
        self.providers.update(local=self.local, cloud=self.cloud)
        entity = await self.make_entity()
        self.assertEqual(entity._attr_default_options, {"preferred_format": "flac"})
        options = {"voice": "test"}
        _, default = entity._provider_settings("local", "ko", options)
        _, explicit = entity._provider_settings("local", "ko", {"preferred_format": "mp3"})
        self.assertEqual(default["preferred_format"], "flac")
        self.assertEqual(explicit["preferred_format"], "mp3")
        self.assertNotIn("preferred_format", options)
        calls = []
        entity._async_synthesize.__globals__["tts"].generate_media_source_id = lambda hass, **kwargs: calls.append(kwargs) or kwargs["engine"]
        await entity.async_get_tts_audio("hello", "ko", {})
        self.assertEqual(calls[0]["options"]["preferred_format"], "flac")

    async def test_explicit_stream_format_matches_provider_and_response(self):
        self.providers.update(local=self.local, cloud=self.cloud)
        entity = await self.make_entity()
        calls = []
        class Result:
            def async_set_message(self, message):
                pass
            async def async_stream_result(self):
                yield b"audio"
        class Manager:
            def async_create_result_stream(self, engine, **kwargs):
                calls.append(kwargs["options"])
                return Result()
        self.hass.data = {"tts_manager": Manager()}
        async def message():
            yield "Hello."
        response = await entity.async_stream_tts_audio(SimpleNamespace(message_gen=message(), language="ko", options={"preferred_format": "wav"}))
        self.assertEqual(response.extension, "wav")
        self.assertEqual(calls[0]["preferred_format"], "wav")
        self.assertEqual([chunk async for chunk in response.data_gen], [b"audio"])

    async def test_stream_falls_back_only_before_first_audio(self):
        self.providers.update(local=self.local, cloud=self.cloud)
        self.entry.data.update(mode="cloud_first", cloud_timeout=0.01)
        entity = await self.make_entity()
        calls = []
        class Result:
            def __init__(self, engine):
                self.engine = engine
            def async_set_message(self, message):
                pass
            async def async_stream_result(self):
                if self.engine == "cloud":
                    await asyncio.sleep(0.03)
                yield self.engine.encode()
        class Manager:
            def async_create_result_stream(self, engine, **kwargs):
                calls.append(engine)
                return Result(engine)
        self.hass.data = {"tts_manager": Manager()}
        async def message():
            yield "First sentence. Second sentence."
        response = await entity.async_stream_tts_audio(SimpleNamespace(message_gen=message(), language="ko", options={}))
        self.assertEqual([chunk async for chunk in response.data_gen], [b"local"])
        self.assertEqual(calls, ["cloud", "local"])

    async def test_stream_failure_after_first_audio_does_not_fallback(self):
        self.providers.update(local=self.local, cloud=self.cloud)
        self.entry.data["mode"] = "cloud_first"
        entity = await self.make_entity()
        calls = []
        class Result:
            def async_set_message(self, message):
                pass
            async def async_stream_result(self):
                yield b"first"
                raise RuntimeError("interrupted")
        class Manager:
            def async_create_result_stream(self, engine, **kwargs):
                calls.append(engine)
                return Result()
        self.hass.data = {"tts_manager": Manager()}
        async def message():
            yield "First sentence. Second sentence."
        response = await entity.async_stream_tts_audio(SimpleNamespace(message_gen=message(), language="ko", options={}))
        self.assertEqual(await anext(response.data_gen), b"first")
        with self.assertRaises(RuntimeError):
            await anext(response.data_gen)
        self.assertEqual(calls, ["cloud"])


if __name__ == "__main__":
    unittest.main()
