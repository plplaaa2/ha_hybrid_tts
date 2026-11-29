# Hybrid TTS for Home Assistant

기존 Home Assistant TTS 제공자를 연결해 문장 길이에 따라 음성을 라우팅하는 사용자 지정 통합입니다. 짧은 문장은 등록된 로컬 TTS로, 긴 문장은 등록된 클라우드 TTS로 전달하는 것을 목표로 합니다.

## 개발 상태

현재는 Home Assistant 통합의 기본 파일 구조만 준비되어 있습니다. 라우팅 기준, 설정 화면, 제공자 옵션 전달 및 실패 처리 동작은 설계 단계입니다.

공통 설계는 [architecture.md](../architecture.md), API 확인 사항은 [compatibility.md](../compatibility.md), 작업 규칙은 [AGENTS.md](AGENTS.md)를 참조하세요.

## 저장소 구조

- `custom_components/hybrid_tts/`에는 Home Assistant 통합 골격이 있습니다.
- `tests/`에는 통합 테스트를 추가할 예정입니다.
