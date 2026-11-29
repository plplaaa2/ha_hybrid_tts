# Repository tree

- README.md, README.ko.md, tree.md, .gitignore, hacs.json — English and Korean documentation and HACS metadata.
- AGENTS.md, changelog.jsonl, caution.jsonl — local development files ignored by Git.
- .github/workflows/validate.yml — HACS repository and Home Assistant Hassfest validation.
- custom_components/hybrid_tts/ — integration entry point, configuration flow, manifest, routed TTS entity, and Korean and English UI translations.
- custom_components/hybrid_tts/brand/ — standard and high density integration icons.
- custom_components/hybrid_tts/cache.py and services.yaml — persistent audio cache and per-configuration clear action.
- tests/ — test package scaffold; configuration-flow and TTS behavior tests remain planned.
