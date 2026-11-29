"""Store reusable audio for fixed Hybrid TTS responses."""

# Summary: Store audio atomically and isolate cache files by config entry.
# Related files: __init__.py, tts.py.

from asyncio import Lock
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import Any

from homeassistant.core import HomeAssistant

_EXTENSION = re.compile(r"[a-zA-Z0-9]{1,12}")


class AudioCache:
    """Manage the persistent cache for one Hybrid TTS configuration."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._hass = hass
        self._directory = Path(hass.config.path(".storage", "hybrid_tts", entry_id))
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
