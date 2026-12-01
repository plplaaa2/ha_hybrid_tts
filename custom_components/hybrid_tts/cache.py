"""Store adaptive audio and request records for one configuration."""

# Summary: Store audio atomically and isolate cache files by config entry.
# Related files: __init__.py, tts.py.

from asyncio import Lock
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import time
from typing import Any

from homeassistant.core import HomeAssistant

_EXTENSION = re.compile(r"[a-zA-Z0-9]{1,12}")


class AudioCache:
    """Manage the persistent cache for one Hybrid TTS configuration."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._hass = hass
        self._directory = Path(hass.config.path(".storage", "hybrid_tts", entry_id))
        self._adaptive_directory = self._directory / "adaptive"
        self._lock = Lock()
        self.generation = 0

    @staticmethod
    def key(*parts: Any) -> str:
        """Hash request details without putting utterances in filenames."""
        serialized = json.dumps(parts, sort_keys=True, ensure_ascii=False)
        return sha256(serialized.encode()).hexdigest()

    async def async_read(self, key: str) -> tuple[str, bytes] | None:
        """Read cached audio without blocking the event loop."""
        async with self._lock:
            return await self._hass.async_add_executor_job(self._read, key)

    def _read(self, key: str) -> tuple[str, bytes] | None:
        try:
            contents = (self._directory / f"{key}.audio").read_bytes()
        except FileNotFoundError:
            return None
        header, _, audio = contents.partition(b"\n")
        extension = header.decode("ascii", errors="replace")
        if audio and _EXTENSION.fullmatch(extension):
            return extension, audio
        return None

    async def async_write(
        self, key: str, result: tuple[str, bytes], generation: int
    ) -> None:
        """Skip results from syntheses started before the most recent clear."""
        async with self._lock:
            if generation == self.generation:
                await self._hass.async_add_executor_job(self._write, key, result)

    def _write(self, key: str, result: tuple[str, bytes]) -> None:
        extension, audio = result
        if not audio or not _EXTENSION.fullmatch(extension):
            return
        self._directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self._directory, delete=False) as temporary:
            path = Path(temporary.name)
            try:
                temporary.write(extension.encode("ascii") + b"\n")
                temporary.write(audio)
                temporary.close()
                path.replace(self._directory / f"{key}.audio")
            finally:
                temporary.close()
                path.unlink(missing_ok=True)

    async def async_clear(self) -> None:
        """Remove this entry's cached audio files."""
        async with self._lock:
            self.generation += 1
            await self._hass.async_add_executor_job(self._clear)

    def _clear(self) -> None:
        for path in self._directory.glob("*.audio"):
            path.unlink(missing_ok=True)
        for pattern in ("*.audio", "*.json"):
            for path in self._adaptive_directory.glob(pattern):
                path.unlink(missing_ok=True)

    async def async_adaptive_read(self, key: str, days: int, refresh: bool = True) -> tuple[str, bytes] | None:
        """Read and extend a valid adaptive cache entry."""
        async with self._lock:
            return await self._hass.async_add_executor_job(self._adaptive_read, key, days, refresh)

    def _adaptive_read(self, key: str, days: int, refresh: bool) -> tuple[str, bytes] | None:
        metadata = self._adaptive_directory / f"{key}.json"
        try:
            data = json.loads(metadata.read_text(encoding="utf-8"))
            if data["expires"] <= time.time() or data["state"] != "audio":
                if data["expires"] <= time.time():
                    metadata.unlink(missing_ok=True)
                    (self._adaptive_directory / f"{key}.audio").unlink(missing_ok=True)
                return None
            contents = (self._adaptive_directory / f"{key}.audio").read_bytes()
            header, _, audio = contents.partition(b"\n")
            extension = header.decode("ascii", errors="replace")
            result = (extension, audio) if audio and _EXTENSION.fullmatch(extension) else None
            if not result or sha256(result[1]).hexdigest() != data["digest"]:
                metadata.unlink(missing_ok=True)
                (self._adaptive_directory / f"{key}.audio").unlink(missing_ok=True)
                return None
            if refresh:
                data["expires"] = time.time() + days * 86400
                self._write_metadata(metadata, data)
            return result
        except (FileNotFoundError, ValueError, KeyError, TypeError):
            return None

    def _write_metadata(self, path: Path, data: dict) -> None:
        self._adaptive_directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self._adaptive_directory, delete=False) as temporary:
            temp_path = Path(temporary.name)
            try:
                json.dump(data, temporary)
                temporary.close()
                temp_path.replace(path)
            finally:
                temp_path.unlink(missing_ok=True)

    async def async_record(self, request_key: str, provider_key: str, audio: tuple[str, bytes], days: int, force: bool, generation: int) -> None:
        """Record a successful request and save repeated or recovered audio."""
        async with self._lock:
            if generation == self.generation:
                await self._hass.async_add_executor_job(self._record, request_key, provider_key, audio, days, force)

    def _record(self, request_key: str, provider_key: str, audio: tuple[str, bytes], days: int, force: bool) -> None:
        now = time.time()
        marker = self._adaptive_directory / f"{request_key}.json"
        try:
            previous = json.loads(marker.read_text(encoding="utf-8"))
            repeated = previous["expires"] > now
        except (FileNotFoundError, ValueError, KeyError, TypeError):
            repeated = False
        if force or repeated:
            extension, contents = audio
            if contents and isinstance(extension, str) and _EXTENSION.fullmatch(extension):
                self._adaptive_directory.mkdir(parents=True, exist_ok=True)
                with NamedTemporaryFile(dir=self._adaptive_directory, delete=False) as temporary:
                    temp_path = Path(temporary.name)
                    try:
                        temporary.write(extension.encode("ascii") + b"\n" + contents)
                        temporary.close()
                        temp_path.replace(self._adaptive_directory / f"{provider_key}.audio")
                    finally:
                        temp_path.unlink(missing_ok=True)
                self._write_metadata(self._adaptive_directory / f"{provider_key}.json", {"state": "audio", "expires": now + days * 86400, "digest": sha256(contents).hexdigest()})
        else:
            self._write_metadata(marker, {"state": "seen", "expires": now + days * 86400})

    async def async_cleanup(self) -> None:
        """Remove expired records and orphaned audio files."""
        async with self._lock:
            await self._hass.async_add_executor_job(self._cleanup)

    def _cleanup(self) -> None:
        now = time.time()
        for path in self._adaptive_directory.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data["expires"] <= now:
                    path.unlink(missing_ok=True)
                    path.with_suffix(".audio").unlink(missing_ok=True)
            except (OSError, ValueError, KeyError, TypeError):
                continue
        for path in self._adaptive_directory.glob("*.audio"):
            if not path.with_suffix(".json").exists():
                path.unlink(missing_ok=True)
