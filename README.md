# Hybrid TTS for Home Assistant

Home Assistant에 이미 등록된 TTS 제공자를 연결해 응답 전체를 로컬 또는 클라우드로 라우팅하는 사용자 지정 통합입니다.

## 초기 버전 동작

- 마침표(`.`)로 나눈 문장이 하나면 로컬 TTS로 전달합니다. 마침표가 없는 비어 있지 않은 문장도 한 문장으로 셉니다.
- 두 문장 이상이면 응답 전체를 클라우드 TTS로 전달합니다. 응답을 문장별로 나누어 서로 다른 제공자로 합성하지 않습니다.
- 클라우드 합성에 실패하면 같은 전체 응답, 언어, 옵션을 로컬 TTS로 전달합니다.
- 설정 흐름에서 서로 다른 로컬 및 클라우드 TTS 제공자를 선택합니다. 해당 제공자들은 먼저 Home Assistant에 설정되어 있어야 합니다.
- 상세 디버그를 켜면 선택 경로, 문장 수, 폴백 여부와 실패 예외 유형을 기록합니다. 발화 문구는 기록하지 않습니다.

Home Assistant의 기본 Assist 파이프라인 디버그 TTS 이벤트는 선택된 최상위 엔진(`tts.hybrid_tts`)과 입력·출력만 기록합니다. 내부 제공자와 폴백 결과를 해당 TTS YAML 블록에 추가하는 공개 API는 확인되지 않았습니다. 따라서 상세 경로는 활성화된 Conversation trace에 Smart Intent Agent와 같은 `agent_detail` 이벤트로 추가하고, 시스템 DEBUG 로그에도 남깁니다. Assist 파이프라인 YAML 블록에 내부 경로를 직접 표시하려면 Home Assistant Core의 확장이 필요합니다.

## 설치 및 설정

1. 이 저장소를 HACS의 사용자 지정 저장소로 추가하고 `Hybrid TTS` 통합을 설치합니다.
2. Home Assistant에서 먼저 로컬 TTS와 클라우드 TTS를 각각 설정합니다.
3. `설정 > 기기 및 서비스 > 통합 추가`에서 `Hybrid TTS`를 추가합니다.
4. 로컬 TTS 제공자, 클라우드 TTS 제공자, 필요 시 상세 디버그를 선택합니다.

## 개발 참고

Home Assistant TTS entity와 미디어 소스 API를 이용합니다. 라우팅 API 기준은 Home Assistant Core 2026.11.0 공식 소스에서 확인했습니다.

공통 설계는 [architecture.md](../architecture.md), API 확인 사항은 [compatibility.md](../compatibility.md), 작업 규칙은 [AGENTS.md](AGENTS.md)를 참조하세요.

- `custom_components/hybrid_tts/`에는 설정 흐름, 통합 진입점, TTS 엔티티가 있습니다.
- `tests/`에는 향후 설정 흐름 및 라우팅 동작 검증을 추가합니다.
