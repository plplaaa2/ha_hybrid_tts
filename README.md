# Hybrid TTS for Home Assistant

English | [한국어](README.ko.md)

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/integration)
![version](https://img.shields.io/badge/version-v1.0.6-blue.svg?style=for-the-badge)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20Me-F16061?style=for-the-badge&logo=ko-fi)](https://ko-fi.com/plplaaa2)

Hybrid TTS connects your existing local and cloud text-to-speech providers and exposes separate general and Assist TTS entities. If the preferred provider fails, the other provider synthesizes the entire response.

## Installation

### HACS

[![Open this repository in the Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=plplaaa2&repository=ha_hybrid_tts&category=integration)

Add this repository to HACS as a custom integration repository, install **Hybrid TTS**, and restart Home Assistant.

### Manual installation

Copy the entire `custom_components/hybrid_tts` folder into `config/custom_components/` and restart Home Assistant.

## Setup

1. Set up a local TTS provider and a cloud TTS provider in Home Assistant.
2. Open **Settings → Devices & services → Add integration**, add **Hybrid TTS**, and choose **General TTS** or **Assist TTS**.
3. Repeat setup to add the other type. Home Assistant allows one entity of each type; an existing configuration without a saved type counts as General TTS.
4. Select the local and cloud providers and choose which provider to try first.
5. Select a language for each provider. Choose a voice if the provider lists voices for that language.
6. Open **Settings → Voice assistants** and select **Hybrid TTS Assist** as the text-to-speech engine for your assistant. Use **Hybrid TTS** for general TTS calls.

## TTS options

To change these options, open **Settings → Devices & services → the relevant Hybrid TTS entry → Reconfigure**. Reconfiguration keeps the selected entity type.

| Option | How to use it | Default |
| --- | --- | --- |
| Local TTS provider | Select a registered local speech synthesis engine. | Required |
| Cloud TTS provider | Select a registered cloud engine distinct from the local engine. | Required |
| Cloud response timeout | Set the maximum wait for cloud synthesis from 1 to 120 seconds. | 5 seconds |
| TTS priority | Choose which provider synthesizes speech first. | Local first |
| Language per provider | Select a language supported by each engine. For example, the local engine can use `ko` while the cloud engine uses `ko-KR`. | Required |
| Voice per provider | Pick a voice if the provider lists voices for the selected language. | Provider default |
| Detailed debugging | Log the selected mode, provider, elapsed time, and fallback reason. | Off |

General and Assist TTS output defaults to FLAC. The same format is requested from downstream providers and used for streamed responses and adaptive cache entries. Calls can override it with `options.preferred_format`, for example `mp3` or `wav`. Format is included in adaptive cache keys, so new default FLAC requests do not reuse older MP3 entries.

The former fixed-response cache is no longer used. Existing files can be removed with **Clear Hybrid TTS cache** (`hybrid_tts.clear_cache`) in **Developer tools → Actions**. Home Assistant manages its own TTS cache separately.

Assist TTS supports an adaptive cache with a configurable retention of 1–60 days (default 14). A single-sentence response is recorded on its first request and saved on the second request within the retention period. Reuse resets expiration to the current time plus the retention period. When the preferred cache is missing, the preferred provider is tried before the fallback cache and provider. If a fallback cache exists when the preferred provider recovers, the successful preferred audio is saved immediately. Multiple-sentence responses are not cached.

### Priority modes

In **Local first** mode, Hybrid TTS tries the local engine and falls back to the cloud engine once if local synthesis fails. In **Cloud first** mode, it tries the cloud engine and falls back to the local engine once if cloud synthesis fails, including when the internet connection is down. Each attempt uses the language and voice configured for that provider.

Hybrid TTS waits up to the configured timeout for cloud synthesis. An unavailable provider or an empty audio result counts as a failure. Hybrid TTS applies no time limit to local synthesis. Assist may play a cached audio response without calling Hybrid TTS again.

Providers that support streaming forward audio chunks as they arrive. For streaming requests the cloud timeout applies until the first audio chunk. A provider failure before audio starts triggers fallback; an error after playback starts stops the response. Providers without streaming return complete audio.

To keep voice commands such as lighting control and device status queries available during internet outages, you can pair Hybrid TTS with local speech-to-text and [Korea Smart Intent Agent](https://github.com/plplaaa2/smart_intent_agent).

### Detailed debugging

Enable **Detailed debugging**, repeat the voice command, and open **Settings → System → Logs** to see each provider attempt's start, completion, duration, timeout and error type. Attempts for the same request share an `attempt` value. Message text and audio are not logged.

## Support

Report problems in [GitHub Issues](https://github.com/plplaaa2/ha_hybrid_tts/issues) with your Home Assistant version and steps to reproduce. Remove tokens and personal information before sharing logs.

[Support the project on Ko-fi](https://ko-fi.com/plplaaa2)
