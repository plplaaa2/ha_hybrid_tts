# Changelog

## 1.0.6

### Changed

- Default general and Assist TTS output to FLAC and request the same format from downstream providers.
- Keep streaming response and adaptive cache formats aligned with the requested output format.
- Include the effective output format in adaptive cache keys to separate new FLAC audio from existing MP3 cache entries.
- Preserve explicitly requested output formats and existing streaming and fallback behavior.

## 1.0.5

### Added

- Stream cloud and local TTS audio from providers that support streaming, with fallback before playback begins.
- Add per-provider timing diagnostics for synthesis and time to first audio.

## 1.0.4

### Added

- Allow configuring the cloud synthesis timeout from 1 to 120 seconds for general and Assist TTS, retaining the existing 5-second default.

## 1.0.3

### Fixed

- fix: allow Hybrid TTS setup and fallback when only one TTS provider is available

## 1.0.2

### Fixed

- Fix a TTS module name collision that could prevent Hybrid TTS entries from setting up.

## 1.0.1

### Fixed

- Retry Hybrid TTS setup when the local TTS provider or its supported languages are not ready at startup.

## 1.0.0

### Changes

- Added separate general TTS and Assist TTS configurations, with one configuration allowed for each type.
- Added an adaptive cache for single-sentence Assist responses, with a configurable retention period of up to 60 days (14 days by default).
- Removed the fixed-response cache and retained the action for clearing previously stored files.
