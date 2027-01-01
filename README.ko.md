# Hybrid TTS for Home Assistant

[English](README.md) | 한국어

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/integration)
![version](https://img.shields.io/badge/version-v1.0.6-blue.svg?style=for-the-badge)
[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20Me-F16061?style=for-the-badge&logo=ko-fi)](https://ko-fi.com/plplaaa2)

Home Assistant에 등록된 로컬과 클라우드 TTS를 연결하고 일반 TTS와 Assist TTS 엔티티를 각각 제공합니다. 우선 제공자가 실패하면 다른 제공자가 응답 전체를 합성합니다.

## 설치

### HACS

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=plplaaa2&repository=ha_hybrid_tts&category=integration)

HACS에서 이 저장소를 사용자 지정 통합 저장소로 추가하고 **Hybrid TTS**를 설치한 뒤 Home Assistant를 재시작합니다.

### 수동 설치

`custom_components/hybrid_tts` 폴더 전체를 Home Assistant의 `config/custom_components/`에 복사하고 재시작합니다.

## 설정

1. Home Assistant에 로컬 TTS와 클라우드 TTS를 각각 등록합니다.
2. **설정 → 기기 및 서비스 → 통합 추가**에서 **Hybrid TTS**를 검색하여 추가한 뒤 **일반 TTS** 또는 **Assist TTS**를 선택합니다.
3. 두 종류를 모두 사용하려면 나머지 종류도 추가합니다. 종류별로 하나씩만 설정할 수 있으며, 종류 정보가 없는 기존 설정은 일반 TTS로 취급합니다.
4. 로컬과 클라우드 제공자, 우선 모드를 선택합니다.
5. 각 제공자의 언어를 선택합니다. 목소리 목록이 있으면 원하는 목소리를 선택합니다.
6. **설정 → 음성 도우미**에서 사용할 어시스턴트의 음성 합성 엔진으로 **Hybrid TTS Assist**를 선택합니다. 일반 TTS 호출에는 **Hybrid TTS**를 사용합니다.

## TTS 옵션

**설정 → 기기 및 서비스 → 해당 Hybrid TTS 설정 → 재구성**에서 변경합니다. 재구성할 때 엔티티 종류는 바뀌지 않습니다.

| 항목 | 사용법 | 기본값 |
| --- | --- | --- |
| 로컬 TTS 제공자 | 등록된 로컬 음성 합성 엔진을 선택합니다. | 선택 필요 |
| 클라우드 TTS 제공자 | 로컬과 다른 등록된 클라우드 엔진을 선택합니다. | 선택 필요 |
| TTS 우선 모드 | 어떤 제공자로 먼저 합성할지 선택합니다. | 로컬 우선 |
| 제공자별 언어 | 각 엔진에서 지원하는 언어를 따로 선택합니다. 예를 들어 로컬은 `ko`, 클라우드는 `ko-KR`로 설정할 수 있습니다. | 선택 필요 |
| 제공자별 목소리 | 선택한 언어의 목소리 목록이 제공되면 골라 쓸 수 있습니다. | 엔진 기본 목소리 |
| 상세 디버그 | 시스템 로그에 모드, 제공자, 소요 시간과 폴백 사유를 표시합니다. | 끔 |
| 클라우드 응답 제한 시간 | 클라우드 합성의 최대 대기 시간을 1~120초로 설정합니다. | 5초 |

일반 TTS와 Assist TTS의 기본 출력 형식은 FLAC입니다. 하위 제공자에도 같은 형식을 요청하며 스트리밍 응답과 적응형 캐시에도 반영합니다. 호출 시 `options.preferred_format`으로 `mp3`나 `wav` 등 다른 형식을 지정할 수 있습니다. 적응형 캐시 키에 형식을 포함하므로 기본 FLAC 요청에서 기존 MP3 캐시를 재사용하지 않습니다.

기존 고정 응답 캐시는 더 이상 사용하지 않습니다. 저장된 파일은 **개발자 도구 → 액션**에서 **Hybrid TTS 캐시 지우기**(`hybrid_tts.clear_cache`)로 삭제할 수 있습니다. Home Assistant의 TTS 캐시는 별도로 관리됩니다.

Assist TTS에서는 적응형 캐시를 사용할 수 있습니다. 기본 보유 기간은 14일이며 재구성 화면에서 1~60일로 설정합니다. 한 문장 응답은 첫 요청에서 기록하고 보유 기간 내 두 번째 요청에서 저장합니다. 재사용하면 그 시점부터 보유 기간이 다시 시작됩니다. 우선 제공자 캐시가 없으면 우선 제공자를 시도한 뒤 실패 시 대체 제공자의 캐시와 합성을 차례로 사용합니다. 대체 캐시가 있고 우선 제공자가 복구되면 성공한 음성을 바로 저장합니다. 여러 문장 응답은 캐시하지 않습니다.

### 우선 모드 사용

**로컬 우선**에서는 로컬로 먼저 합성하고 실패하면 클라우드로 한 번 재시도합니다. **클라우드 우선**에서는 클라우드로 먼저 합성하고 인터넷 단절이나 합성 실패 시 로컬로 한 번 재시도합니다. 재시도에는 해당 제공자에 설정한 언어와 목소리를 사용합니다.

클라우드 합성은 설정한 제한 시간까지 기다립니다. 제공자 미등록과 빈 오디오도 실패로 처리합니다. Hybrid TTS는 로컬 합성에 별도 시간 제한을 두지 않습니다. Assist가 같은 응답의 캐시된 음성을 재생할 때는 Hybrid TTS가 다시 호출되지 않을 수 있습니다.

스트리밍을 지원하는 제공자는 음성 조각을 받는 대로 전달합니다. 스트리밍에서 클라우드 제한 시간은 첫 음성을 기다리는 데 적용됩니다. 첫 음성 전달 전에 실패하면 다른 제공자로 전환하며, 재생이 시작된 뒤 오류가 발생하면 중단합니다. 스트리밍을 지원하지 않는 제공자는 완성된 음성을 반환합니다.

인터넷이 끊겼을 때도 조명 제어나 기기 상태 조회 같은 로컬 명령을 음성으로 쓰려면 로컬 STT와 [Korea Smart Intent Agent](https://github.com/plplaaa2/smart_intent_agent)를 함께 설정할 수 있습니다.

### 상세 디버그 사용

**상세 디버그**를 켜고 음성 명령을 다시 실행한 뒤 **설정 → 시스템 → 로그**에서 Hybrid TTS의 기록을 확인합니다. 시스템 로그에는 각 제공자의 시작과 완료, 소요 시간, 제한 시간과 실패 유형이 표시됩니다. 같은 요청의 제공자 시도는 `attempt` 값으로 구분할 수 있습니다. 발화 원문과 음성은 기록하지 않습니다.

## 지원

문제는 [GitHub Issues](https://github.com/plplaaa2/ha_hybrid_tts/issues)에 Home Assistant 버전과 재현 방법을 포함해 알려주세요. 공유하는 로그에서 토큰과 개인 정보는 제거해 주세요.

[Ko-fi에서 프로젝트 후원하기](https://ko-fi.com/plplaaa2)
