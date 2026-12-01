# Changelog

## 1.0.0

### Upgrade notice

After updating, an existing Hybrid TTS integration may appear unavailable. If this happens, reload it under **Settings → Devices & services → Hybrid TTS**. The existing configuration continues as general TTS. Add Assist TTS separately and select it in your Assist pipeline.

### Changes

- Added separate general TTS and Assist TTS configurations, with one configuration allowed for each type.
- Added an adaptive cache for single-sentence Assist responses, with a configurable retention period of up to 60 days (14 days by default).
- Removed the fixed-response cache and retained the action for clearing previously stored files.
