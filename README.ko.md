# DBNavi (가칭)

[English](README.md) · 한국어

**하나의 인터페이스로 모든 데이터베이스와 AI를 연결합니다.**

[![Source version](https://img.shields.io/badge/source-v0.5.0--alpha.9-blue)](VERSION) [![Core Read specification](https://img.shields.io/badge/spec-0.1.0--draft-informational)](spec/README.md)

**Source version: `v0.5.0-alpha.9`** · **Specification: `0.1.0-draft`**

**Windows 포터블** · [v0.5.0-alpha.9](https://github.com/EricSeokgon/dbnavi/releases/tag/v0.5.0-alpha.9)는
2026년 12월 18일 [배포되었습니다](https://github.com/EricSeokgon/dbnavi/actions/runs/50284406717). 릴리스 페이지에서 서명되지 않은
실험 버전의 ZIP, 체크섬, 빌드 검증 기록을 받을 수 있습니다.

**개발본에서 샘플 시작하기** · Python 3.11 이상과 Tk가 설치된 Windows에서
`Start_Studio.cmd`를 실행하고 **Create demo profiles**를 선택합니다.
[판매·재고 샘플 가이드](docs/STUDIO_DEMO.ko.md)에 프로필 전환과 예상 결과를
정리했습니다. 이 기능은 기존 alpha.9 포터블 배포 이후에 추가했습니다.

[기본 브랜치 버전](https://github.com/EricSeokgon/dbnavi/blob/main/VERSION) · [개발 브랜치 버전](https://github.com/EricSeokgon/dbnavi/blob/develop/VERSION) · [변경 이력](CHANGELOG.md) · [Releases](https://github.com/EricSeokgon/dbnavi/releases) · [Tags](https://github.com/EricSeokgon/dbnavi/tags) · [버전 정책](docs/VERSIONING.md)

AI 시대의 범용 데이터베이스 인터페이스를 지향하는 오픈소스 프로젝트 초기 버전입니다. 공식 표준은 아니며, 제한된 SQLite·Java 21/JDBC PostgreSQL 조회, Python/Tk Studio와 Windows 포터블, 선택형 로컬 모델 계획 생성과 별도의 고정 합성 변경 절차를 제공합니다.

## 소스 후보와 검증 기록

[PR #93](https://github.com/EricSeokgon/dbnavi/pull/93)에서 제품 소스 버전을
`0.5.0-alpha.9`, Python 패키지 버전을 `0.5.0a9`로 맞췄습니다. Core Read는
`0.1.0-draft`를 유지합니다. 준비 커밋
[main `c01aeea849f7`](https://github.com/EricSeokgon/dbnavi/commit/c01aeea849f759dc32224a912538ce1a119e3a87)의
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/49475214540)와
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/49475214522)
main push 검사가 모두 성공했습니다. 이는 소스 준비 단계의 근거이며, 릴리스 산출물
승격 절차를 추가하기 전의 결과입니다. 이후 `main` 커밋은 자체 전체 CI와 출처를
기록한 산출물이 필요합니다. [버전·릴리스 정책](docs/VERSIONING.md)을 참고하십시오.

### 포함된 기능의 도입 기록

**연결 안내 개선 이전의 통합 기준:** [main `86ed45c43219`](https://github.com/EricSeokgon/dbnavi/commit/86ed45c43219ed54ee81abaebbd582d6ab6a4013).
연결·AI 입력·감사 보완([#81](https://github.com/EricSeokgon/dbnavi/pull/81)),
SQL 파일([#82](https://github.com/EricSeokgon/dbnavi/pull/82)),
표시 CSV([#83](https://github.com/EricSeokgon/dbnavi/pull/83)),
시작 화면·Windows 포터블([#84](https://github.com/EricSeokgon/dbnavi/pull/84)),
키보드 탐색·프로필 파일 선택([#86](https://github.com/EricSeokgon/dbnavi/pull/86)),
배율 대응([#87](https://github.com/EricSeokgon/dbnavi/pull/87)),
포터블 외부 JDBC([#88](https://github.com/EricSeokgon/dbnavi/pull/88))를 main에 통합했습니다.
이후 연결 안내 개선([#91](https://github.com/EricSeokgon/dbnavi/pull/91))을 통합했고,
위 기능들은 현재 `0.5.0-alpha.9` 소스 후보에 포함됩니다. 기능별 검증 이력은
[변경 기록](CHANGELOG.md)에 보존하며 소스 버전과 릴리스 게시를 구분합니다.

이전 증분 [RFC-0036](docs/rfcs/0036-studio-portable-jdbc.md)과
[PR #88](https://github.com/EricSeokgon/dbnavi/pull/88)은 포터블의 외부 Java 실행
환경을 분리하고, 선택적인 Java 실행 경로와 실제 frozen PostgreSQL 진단을 추가합니다.
기능 커밋 [`42ba4b021be3`](https://github.com/EricSeokgon/dbnavi/commit/42ba4b021be3d2bcdd12b23d912d809733e81338)의
실제 Windows EXE와 최종 ZIP에서 SQLite·PostgreSQL 검증을 완료했습니다.
이전 검증 근거는 이 정확한 기능 커밋에 귀속됩니다. 자세한 범위는
[개발 현황 12절](docs/STUDIO_STATUS.ko.md)에 기록하며, 아래 다운로드는 새 RFC-0037 빌드입니다.

포함된 연결 안내 증분 [RFC-0037](docs/rfcs/0037-studio-connection-guidance.md)은 연결 폼의 입력 준비 안내와
저장 상태별 버튼 제어, 연결 작업에 맞는 고정 오류 안내, 비밀번호·삭제 확인창 이후의
설정 재확인을 추가합니다. 입력 중에는 파일·Java·DB를 확인하지 않으며, **Save profile**과
**Test connection / Open workspace**에서 기존 실제 검사를 수행합니다. 로컬 전체 검사는
633개 중 618개 통과·15개 환경 건너뜀·실패 0개(20.926초)입니다.
[PR #91](https://github.com/EricSeokgon/dbnavi/pull/91)의 기능 커밋
[`f1ee4f8183b9`](https://github.com/EricSeokgon/dbnavi/commit/f1ee4f8183b9349328fd9a7f853ecd0a64455a2a)은
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803)에서
실제 Windows 화면·포터블 EXE·최종 ZIP 검증을 통과했습니다.
[Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570)와
동일한 head의 두 PR workflow도 통과했습니다. 정확한 실행 근거는
[개발 현황 13절](docs/STUDIO_STATUS.ko.md)에 기록하며, 이후 문서·main 커밋은 별도 CI로 확인합니다.

| 영역 | 구현·검증한 범위 | 상세 안내 |
|---|---|---|
| Core Read·연동 | 기능 확인, 허용 테이블·메타데이터, 제한된 파라미터 조회. SQLite 및 Java 21/JDBC PostgreSQL, JSON CLI, 선택형 MCP SDK v2 stdio | [명세](spec/README.md) · [Java/JDBC](java-core/README.md) |
| 메타데이터·선택 확장 | 객체 ID·선언 FK, PostgreSQL 범용 결과 값, 업무 용어 사전, FK 기반 관계형 읽기, 비실행 Explain | [RFC 목록](docs/rfcs/) · [기능 발견](spec/examples/capabilities.json) |
| Studio 연결·탐색·ERD | 로컬 프로필 CRUD·접속 검사·작업공간 전환, 입력별 준비 안내·미저장 연결 차단, 허용 객체 탐색, 선언 FK 관계도, 선택형 감사 파일 | [연결](docs/STUDIO_CONNECTIONS.ko.md) · [ERD](docs/STUDIO_ERD.ko.md) |
| SQL 편집·파일 | 최대 5개 탭, 강조·정리·메타데이터 완성, 결과 검색·정렬, SQL 본문 열기·저장·다른 이름 저장, 미저장 변경 확인 | [SQL 가이드](docs/STUDIO_SQL.ko.md) |
| 키보드·파일 선택 | F6 포커스 이동, Ctrl+F6 화면 전환, SQL 안의 Ctrl+PageUp/Down 쿼리 탭 전환, F1 도움말. 프로필 Browse 상태 검사·고정 오류 안내 | [Windows 가이드](docs/STUDIO_WINDOWS.ko.md) |
| 배율·화면 접근 | 글꼴을 측정한 표 행 높이, 작업 버튼 줄바꿈, 시작·연결 폼·일반 작업공간의 로컬 스크롤과 포커스 표시 | [배율 대응 RFC](docs/rfcs/0035-studio-scaled-layout.md). 새 창의 합성 Tk 배율 검사이며 실제 OS DPI 전환은 별도 |
| 표시 결과 CSV | 현재 탭에 반환된 표시 셀을 현재 검색·정렬 순서로 저장. DB 전체나 잘린 원문을 추가 조회하지 않음 | [CSV 계약](docs/rfcs/0032-studio-csv-export.md) |
| AI 조회 | 입력 준비 안내·모델 timeout/reasoning 설정, 선택 메타데이터 전송 동의, 정확한 요청 검토 후 1회 조회·명시적 1회 수정 제안. GUI는 단일 테이블 SELECT/COUNT | [AI 가이드](docs/STUDIO_AI.ko.md) |
| 성능·이력 | 비실행 계획 트리·진단·기준 계획 비교, 별도 감사 파일 기반 조회 메타데이터·통계 | [성능](docs/STUDIO_PERFORMANCE.ko.md) · [이력](docs/STUDIO_HISTORY.ko.md) |
| 합성 변경 | 별도 운영자 창과 정책으로 후보·이전 값 검증·로컬 검토·단일 행 적용·커밋 증적·복구. 일반 Studio와 Core Read/MCP는 읽기 전용 | [합성 변경](docs/STUDIO_CHANGE.ko.md) · [복구](docs/WRITE_RECOVERY.ko.md) |
| 시작 화면·Windows 배포 | 명시적인 프로필 저장소 열기/생성, Windows x64 포터블, SQLite 자체 진단과 별도 외부 Java/PostgreSQL 진단, manifest·해시·라이선스 | [Windows 가이드](docs/STUDIO_WINDOWS.ko.md). 외부 Java/JAR 설치가 필요하며 실제 근거는 개발 현황 12절에 기록 |

구현 범위와 검증 환경은 [Studio 개발 현황](docs/STUDIO_STATUS.ko.md)에 기록합니다.
운영 DB 적합성, 전체 기능 완료율 또는 일반 업무 질의 정확도를 뜻하는 표는 아닙니다.

## 실행 방법 선택

| 사용 방법 | 지원 범위·준비물 |
|---|---|
| **Windows 포터블 Studio** | Windows x64, Python/Tk 런타임 동봉. SQLite와 외부 Java/JAR 기반 로컬 PostgreSQL 지원. 아래 검증 ZIP 안내 참고 |
| **Python 소스 Studio** | Python 3.11 이상, Tk와 화면 환경. 기존 SQLite/JDBC 지원. JDBC는 Java 21과 PostgreSQL 드라이버·wire JAR 등 별도 설정 필요 |
| **CLI·선택형 MCP** | Python 소스의 기존 읽기 계약 사용. SQLite CLI는 별도 런타임 라이브러리 없이 시작하고 MCP는 선택 의존성 설치 |

### Windows 포터블 빠른 실행

아래 다운로드는 원래 검증 근거와 함께 보존한 **이전 RFC-0037 기능 빌드**입니다.
게시된 버전의 파일은 [GitHub Releases](https://github.com/EricSeokgon/dbnavi/releases)에서
확인합니다. 이 과거 Actions 산출물은 `0.5.0-alpha.9` 릴리스 ZIP으로 승격하지 않습니다.

[이전 RFC-0037 검증 ZIP 다운로드](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/artifacts/16517338935)
— `DBNaviStudio-windows-x64.zip`, **14,336,712바이트·1,008개 파일**.
[PR #91](https://github.com/EricSeokgon/dbnavi/pull/91)의 기능 커밋
`f1ee4f8183b9349328fd9a7f853ecd0a64455a2a`로 빌드했으며 연결 입력 안내·확인창 보호와
기존 외부 JDBC·키보드·배율 대응을 포함합니다.

1. ZIP **전체**를 새 폴더에 풉니다. `DBNaviStudio.exe`와 `_internal` 폴더를 함께 유지합니다.
2. `DBNaviStudio/DBNaviStudio.exe`를 실행합니다.
3. 기존 설정이 있으면 **Open profile store**, 처음이면 **Create profile store**로 새 프로필 저장소를 선택합니다.
4. 연결 관리자에서 SQLite 또는 JDBC 프로필을 선택합니다. 새 연결은 **New**에서 실제 원천 DB와 허용 테이블을 설정합니다.
5. **Save profile → Test connection → Open workspace** 순서로 진행합니다. 이미 저장한 프로필은 검사·열기부터 진행합니다.

**프로필 저장소는 연결 설정용 파일이고, SQLite 원천 DB는 조회할 데이터 파일입니다.**
새 프로필 저장소를 만들어도 원천 DB나 테이블은 생성되지 않습니다. 선택형 Audit DB는
이미 초기화한 별도 감사 파일이 있을 때만 지정합니다.

이 ZIP은 **SQLite와 외부 Java 기반 로컬 PostgreSQL**을 지원합니다. JDBC는
외부 Java 21 이상과 wire·PostgreSQL 드라이버 JAR를 별도로 지정합니다.
`Java executable (optional)`에 `java.exe`를 선택하거나 비워 두어 외부 PATH의 Java를 사용합니다.
Windows Java의 문자 집합 제한을 피하려면 외부 Java와 JAR는 영문 경로에 두십시오. 공백은 허용합니다.
비밀번호는 검사·열기마다 요청하며 저장하지 않습니다. Ollama 서버·모델·Java/JAR는 ZIP에 포함하지 않습니다.
서명 없는 포터블 미리보기이며 설치 프로그램이나 자동 업데이트는 제공하지 않습니다.

다운로드에는 GitHub 로그인과 저장소 읽기 권한이 필요합니다. 이 CI 산출물은 **14일 보관**하며,
위 파일의 만료 시각은 **2026-12-25 20:23:08 KST**입니다. 만료된 경우
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/workflows/ci.yml)의 성공한 **main** 실행에서
산출물과 해당 소스 SHA를 확인하거나 [Windows 빌드 가이드](docs/STUDIO_WINDOWS.ko.md)를 따릅니다.
고정된 위 ZIP의 SHA-256은 다음과 같으며 다른 커밋의 빌드에 재사용하지 않습니다.

```text
7576ae6f78799dd144cf33c0836722d55a9f68178cb68d4e85b17cbe6f65373c
```

`--check-runtime REPORT.json`을 사용하는 내장 진단, GUI EXE의 종료 코드 확인,
업데이트·오류 확인 방법은 [Windows 가이드](docs/STUDIO_WINDOWS.ko.md)에 있습니다.

## Windows에서 소스 실행하기

저장소를 복제하거나 ZIP을 압축 해제한 후 PowerShell에서 프로젝트 루트로 이동합니다. Python 3.11 이상이 필요합니다. SQLite CLI에는 별도 라이브러리가 필요 없습니다.

아래 명령은 Python 소스 실행용입니다. 시작 화면은 Tk가 설치된 환경에서
다음과 같이 열 수 있습니다. 기존 저장소를 열거나 새 프로필을 만든 뒤 연결합니다.

```powershell
python -m dbnavi.studio_launcher
```

CLI와 합성 데이터의 빠른 확인은 다음과 같습니다.

```powershell
python -m dbnavi --version
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/list.json
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/describe.json
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/query.json
```

`python` 명령이 없다면 설치된 Python에 따라 `py -3`를 사용할 수 있습니다. `init-demo`는 가상의 데이터를 생성하며 기존 파일을 덮어쓰지 않습니다. 테스트 의존성 설치와 회귀 실행은 아래 검증 현황을 참고하십시오.

MCP 연동은 선택 기능으로 `python -m pip install -e ".[mcp]"` 실행 후 `examples/mcp-config.example.json`을 실제 절대 경로에 맞게 수정합니다. 공식 SDK v2 대상의 연동 코드이며 PR #11에서 공식 MCP SDK 2.3.0 stdio 연동을 검증했습니다. 다른 데스크톱 호스트 연동은 별도 검증이 필요합니다. 상세 내용은 영어 README를 참조하십시오.

### 실제 Ollama·Qwen 검증 — Issue #24

Studio 모델 설정의 기본값은 **20초·Server default**이며, 운영자 평가에 사용한
**180초·`none`**은 명시적으로 지정한 값입니다. DB timeout과 구분합니다.
AI query 탭의 목록에서 테이블을 선택하고 현재 질문·메타데이터 전송에 동의한 뒤,
제안을 생성하고 정확한 요청을 검토하여 **Run reviewed read**로 실행합니다.

[Windows 로컬 모델 검증 가이드](docs/LOCAL_MODEL_VALIDATION.ko.md)는 설치된 모델의
정확한 digest·양자화·추론 모드 지원·GPU 메모리 배치를 확인하고, 별도로 생성한 합성
SQLite 데이터에 한국어·영어 질문을 실행합니다. 모델 다운로드/업데이트는 별도 단계입니다.
정확도, 컴파일러 차단, 타임아웃, 응답 시간과 실제 토큰 사용량을 구분해 저장하며,
기존 CLI/Studio의 기본 제한과 실행 승인 흐름을 유지합니다. 고정 합성 SQLite
평가와 별도 Studio 조회에 대한 운영자 제공 근거는
[Studio 개발 현황](docs/STUDIO_STATUS.ko.md)에 정리했습니다. 도구의 CI 통과와
실제 모델 정확도는 구분하며, 더 넓은 업무 질의·PostgreSQL 실모델 결과·별도
정책 검증은 [#24](https://github.com/EricSeokgon/dbnavi/issues/24)에서 관리합니다.

## 검증 현황

소스 버전 준비 커밋 `c01aeea849f759dc32224a912538ce1a119e3a87`의 다음 두
main push workflow가 성공했습니다. 이 표는 해당 커밋의 근거이며, 이후 문서·릴리스
절차 변경에는 새 커밋의 CI가 필요합니다.

| 검사 | 확인 결과 | 근거 |
|---|---|---|
| Reference conformance | 정확한 준비 커밋의 main push 실행 성공 | [실행 49475214540](https://github.com/EricSeokgon/dbnavi/actions/runs/49475214540) |
| Java/PostgreSQL | 같은 준비 커밋의 main push 실행 성공 | [실행 49475214522](https://github.com/EricSeokgon/dbnavi/actions/runs/49475214522) |

이전 RFC-0037 기능 커밋 `f1ee4f8183b9349328fd9a7f853ecd0a64455a2a`의
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803)·
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570)
검증과 위 과거 ZIP은 그 기능 커밋에 귀속됩니다. 이전 RFC-0036의 검사 수치와
산출물을 새 커밋의 결과로 사용하지 않습니다. 기능별 세부 결과는
[개발 현황](docs/STUDIO_STATUS.ko.md)과 [변경 기록](CHANGELOG.md)에 보존합니다.

검사 집합은 서로 겹치므로 합산하지 않으며, 건너뛴 검사를 통과 수에 넣지 않습니다.
포터블 CI는 checkout 밖의 공백·한글 경로와 다른 작업 디렉터리에서 EXE와 최종 ZIP을
검사합니다. 배율 진단은 새 Tk 창마다 위젯 생성 전에 합성 배율을 설정하여 주요
컨트롤의 가려짐·표 행·상태 보존을 확인합니다. 실제 Windows 표시 설정 변경이나
혼합 DPI 모니터 이동, 실제 모델 품질과 사용자 장비의 접근성은 별도 검증 범위입니다.

직접 전체 회귀를 실행하려면 저장소 루트에서 다음을 사용합니다.

```powershell
python -m pip install -e ".[test]"
python -m unittest discover -s tests -v
```

환경별 실제 Tk·JDBC·포터블 검사 방법은 [검증 가이드](docs/STUDIO_VALIDATION.ko.md)와
[Windows 가이드](docs/STUDIO_WINDOWS.ko.md)를 참고하십시오.

## 다음 개발 범위

- Windows 사용자 장비의 실제 파일 선택창, 화면 배율/DPI, 키보드 이동과 접근성 확인·개선.
- 외부 Java/PostgreSQL 포터블의 사용자 장비 검증과 연결 오류 안내 개선.
- 버전별 프리릴리스 절차 확인 후 서명·설치/제거·업데이트 개발.
- 실제 모델 평가를 더 넓은 업무 질문·반복 실행·PostgreSQL 사례로 확장.

세부 우선순위와 남은 범위는 [로드맵](docs/ROADMAP.ko.md), 실제 모델 평가는
[#24](https://github.com/EricSeokgon/dbnavi/issues/24)에서 관리합니다.

## 기획 및 명세

- [프로젝트 헌장](docs/CHARTER.ko.md)
- [인터페이스 표준 초안](spec/README.md)
- [개발 로드맵](docs/ROADMAP.ko.md)
- [쓰기 승인 표준 초안](docs/rfcs/0002-governed-write.md)
- [테스트 보고서](docs/TEST_REPORT.md)

## 현 단계의 한계

운영자가 관리하는 합성 데이터 또는 사전 비식별화한 원천을 대상으로 합니다.
PostgreSQL 설정과 관리형 프로필은 로컬 데모 연결 정책으로 제한합니다.
AI 기능에는 별도로 실행 중인 loopback 모델이 필요하며, 질문·선택 메타데이터
전송 동의와 조회 실행 검토를 각각 요구합니다. 모델과 JDBC 드라이버는 포함하지
않습니다. 합성 변경은 별도 정책·검토·적용 절차를 거치는 제한된 기능입니다.

사용자 인증, 독립 승인자 인증, 컬럼 마스킹, 중앙 위변조 방지 감사,
일반·운영 DB 쓰기와 운영 부하 보장은 구현하지 않았습니다. 탭·세션 자동 복원과
DB 전체·원본 값 내보내기는 제공하지 않습니다. 명시적인 SQL 본문 파일은
`0.5.0-alpha.9` 소스 후보에 포함되며 바인딩·제한값·결과·연결 비밀번호를 별도로 직렬화하지 않습니다.
표시 결과 CSV와 Windows 포터블을 포함한 통합 기준의 CI 검증을 완료했습니다. 소스 Studio에는
Tk와 화면 환경이 필요하며 Windows 포터블은 런타임을 동봉합니다. 독립 설치 프로그램은 포함하지 않습니다. OS 격리와
최소 권한이 필요합니다. 검증 범위는 [현재 현황](docs/STUDIO_STATUS.ko.md),
보안 제약은 [SECURITY.md](SECURITY.md)를 참고하십시오. 프로젝트명과 배포 권리는
공개 전에 확인해야 하며 Apache-2.0은 초기 라이선스 제안입니다.

## 상세 기능과 도입 기록

아래는 기능별 명령 예시와 도입 당시의 범위·검증 기록입니다. 과거 증분의 제한이나
검사 수는 해당 시점의 값이며, 현재 지원 범위와 통합 검증은 위 내용을 기준으로 합니다.
버전 표기는 게시된 릴리스 목록과 구분합니다.

<details>
<summary>버전별 상세 기능·명령 예시 펼치기</summary>

## M1 개발 산출물

- [Java/JDBC 모듈 실행 가이드](java-core/README.md)
- [M1 개발 및 테스트 보고서](docs/M1_REPORT.ko.md)
- [GitHub 최초 등록 방법](docs/PUBLISH.ko.md)
- [GitHub 초기 이슈 후보](docs/INITIAL_ISSUES.md)

## v0.2.0-alpha.1 개발 프리뷰

- Java JSON 실행 인터페이스, 공통 CLI의 JDBC 엔진 선택, 공통 MCP 라우팅 구현
- [개발 결과 및 Windows 실행 가이드](docs/V020_REPORT.ko.md)
- [RFC-0003 JSON Wire](docs/rfcs/0003-json-wire.md)
- [Python 검증 로그](docs/python-preview-test-output.txt) / [Java 검증 로그](docs/java-preview-test-output.txt)

## v0.3 개발: 메타데이터 컨텍스트 프로파일
기존 Core Read 기능은 그대로 유지합니다. 운영자가 관리하는 고유 UUID로 선택 기능을 활성화합니다.
```powershell
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --source-key 47a0a450-5e83-4f93-961d-0754f72b7bad --request spec/extensions/metadata-context/request.example.json
```
객체 ID, 원본 타입, 타입 힌트, PK 및 허용된 SQLite 및 PostgreSQL FK 관계를 제공합니다. 데이터 값 조회나 민감정보 추론을 수행하지 않습니다. 스키마 간 FK는 이 프로파일 범위 밖이며, 별도 범용 값·업무 용어 사전 확장은 아래에서 설명합니다.
- [RFC-0004 범용 타입 및 객체 ID](docs/rfcs/0004-canonical-types.md)
- [RFC-0005 메타데이터 컨텍스트](docs/rfcs/0005-semantic-metadata.md)

### v0.3.0-alpha.2 개발 변경사항
PostgreSQL의 선언된 FK와 복합키 컬럼 순서를 제공하고, 권한이 없거나 허용 목록에 없는 대상 및 다른 스키마 관계는 숨깁니다. 빈 FK 목록은 모든 관계의 부재를 의미하지 않습니다. 신규 통합 검증은 CI에서 수행합니다.

### v0.3.0-alpha.3: 범용 값 표준(선택 기능)
PostgreSQL 운영자 설정 `DBNAVI_CANONICAL_VALUES=1`을 통해 조회 결과의 Decimal 정밀도와 scale,
날짜·시간·타임스탬프의 마이크로초 및 UTC 기준, JSON 원문과 SQL NULL/JSON null 구분을 제공합니다.
기본 모드와 기존 SQL 필터 및 정렬 제한은 유지됩니다. SQLite 타입 추론, 복합 타입과 쓰기는 미지원입니다.
[RFC-0006](docs/rfcs/0006-canonical-values.md) 및 CI 결과를 확인하십시오.

### v0.3.0-alpha.4: 업무 용어 사전과 메타데이터 검색
운영자가 관리하는 JSON 용어 사전과 source UUID로 선택 기능을 활성화합니다. 합성 데이터 예시:
```powershell
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --source-key 47a0a450-5e83-4f93-961d-0754f72b7bad --glossary examples/glossary.sqlite.example.json --request spec/extensions/business-glossary/search.example.json
```
한국어·영어 용어 및 동의어 검색, 테이블·컬럼 업무 의미 매핑, 출처와 운영자 승인 상태를 제공합니다.
기존 DB 권한을 매번 확인하며 미승인·숨김 대상은 반환하지 않습니다. 키워드 검색이며 임베딩 검색이나
업무 조건 자동 실행은 아직 지원하지 않습니다. [RFC-0007](docs/rfcs/0007-business-glossary.md).

### v0.3.0-alpha.5: 로컬 AI 조회 계획 생성
별도로 실행 중인 신뢰된 OpenAI 호환 로컬 모델이 필요합니다. 합성 데이터로만 테스트하십시오.
기본 동작은 SQL 계획 생성이며 실행하지 않습니다. 질문과 선택한 메타데이터만 모델에 전송합니다.
```powershell
python -m dbnavi ask "고객번호 1의 주문금액 목록을 조회해줘" --db demo.sqlite --allow-table orders --table orders --model YOUR_LOCAL_MODEL --allow-metadata-to-model
```
기본 주소는 http://127.0.0.1:11434/v1/chat/completions 입니다. --llm-url은 리터럴 loopback만 허용합니다.
모델 서버의 외부 전송 및 로그 정책은 운영자가 별도로 검증해야 합니다. --execute를 지정한 경우에도
터미널에서 SQL 및 파라미터를 검토하고 EXECUTE를 직접 입력해야 실행합니다. 기본 Core Read 경로는
단일 테이블 조회/COUNT(*)이며 선택형 관계형 조회와 명시적인 1회 수정 검토는 아래에서 설명합니다.
자동 실행과 결과 설명은 제공하지 않습니다. [RFC-0008](docs/rfcs/0008-query-agent.md).

[RFC-0028](docs/rfcs/0028-query-model-controls.md)에 따라 `ask`에
`--llm-timeout 180 --reasoning-effort none`처럼 검증한 모델 설정을 지정할 수 있습니다.
모델 timeout은 초 단위 정수 1~600이며 기본값은 20입니다. `--timeout-ms`는
별도의 DB 조회 제한입니다. reasoning 옵션을 생략하면 서버 기본값을 유지하고,
`none`은 해당 문자열을 전송하는 명시적 요청입니다. 선택한 서버·모델의 지원 여부를
확인해야 하며, 설정은 명시적으로 요청한 수정 제안에도 유지합니다.

### v0.3.0-alpha.6: FK 기반 조인과 집계 조회
선택 기능을 활성화하고 합성 SQLite 데이터로 실행합니다.
```powershell
$env:DBNAVI_RELATIONAL_READ = "1"
python -m dbnavi call --db demo.sqlite --allow-table orders --allow-table customers --request spec/extensions/relational-read/sqlite.example.json
```
동일 스키마의 선언된 FK로 한 번의 INNER JOIN, 그룹별 COUNT/SUM/AVG/MIN/MAX를 지원합니다. PostgreSQL은 실제 카탈로그 FK ID를 사용합니다. AI 계획은 검토 후 실행합니다. PostgreSQL을 포함한 더 넓은 실제 모델 품질은 [#24](https://github.com/EricSeokgon/dbnavi/issues/24)에서 관리하며, 확인한 로컬 SQLite 근거는 [Studio 개발 현황](docs/STUDIO_STATUS.ko.md)에서 범위를 구분합니다. [RFC-0009](docs/rfcs/0009-relational-read.md).

### v0.3.0-alpha.7: 실행 없는 쿼리 실행 계획 조회
합성 SQLite DB 기준으로 관계형 조회 프로파일을 활성화합니다.
```powershell
$env:DBNAVI_RELATIONAL_READ = "1"
python -m dbnavi call --db demo.sqlite --allow-table orders --allow-table customers --request spec/extensions/query-explain/sqlite.example.json
```
기존 FK 및 접근 권한을 재검증하며 실제 SELECT는 실행하지 않습니다. EXPLAIN ANALYZE 및 자동 튜닝은 지원하지 않습니다. [RFC-0010](docs/rfcs/0010-query-explain.md). Explain 검증과 실제 모델 품질은 구분합니다. [평가 범위](docs/STUDIO_STATUS.ko.md)를 참고하십시오.

### v0.3.0-alpha.8: 로컬 조회 이력 및 감사 로그
원천 DB와 분리된 전용 감사 DB를 생성하고 Python 호스트에서 선택적으로 활성화합니다.
```powershell
python -m dbnavi init-audit --audit-db history.sqlite
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --audit-db history.sqlite --request spec/examples/query.json
python -m dbnavi history --audit-db history.sqlite --limit 20
```
ask 및 mcp-serve에도 --audit-db를 지정할 수 있습니다. 시작/종료/실패/거부/로컬 승인과 출력 건수만 기록하며 SQL 원문, 질문, 파라미터, 조회 값은 저장하지 않습니다. 시작 기록에 실패하면 조회를 시작하지 않습니다. 완료 기록 실패 시 결과를 반환하지 않으며 실행 여부는 불확실할 수 있습니다. 로컬 파일은 변경 가능하므로 위변조 방지나 감사 규정 준수를 보장하지 않습니다. [RFC-0011](docs/rfcs/0011-local-audit.md).

### v0.3.0-alpha.9: 오류 진단, 성능 힌트, 조회 이력 통계
```powershell
python -m dbnavi diagnose QUERY_FAILED
python -m dbnavi analyze-plan --response explain-response.json
python -m dbnavi stats --audit-db history.sqlite --limit 100
```
실행 계획 응답 파일을 분석하여 Scan/Index/Sort/Join/집계 힌트를 제공하고, 최근 최대 100건의 감사 이력을 통계화합니다. 실제 실행시간이나 인덱스 DDL을 생성하지 않습니다. 기존 ask --execute에 --repair-on-failure를 추가하면 QUERY_FAILED에서 REPLAN을 직접 입력한 경우에만 한 번 새 계획을 생성하고 별도 EXECUTE 확인을 요구합니다. 권한 거부·타임아웃·감사 실패는 재생성 대상에서 제외합니다. [RFC-0012](docs/rfcs/0012-query-diagnostics.md). 더 넓은 실제 모델 수정 품질은 #24의 별도 검증 범위입니다.

### v0.4.0-alpha.1: Governed Write 변경 계획(실행 없음)
합성 데이터용 운영자 정책과 source UUID로 변경 계획만 생성합니다.
```powershell
python -m dbnavi call --db demo.sqlite --allow-table customers --source-key 47a0a450-5e83-4f93-961d-0754f72b7bad --change-policy examples/change-policy.sqlite.example.json --request spec/extensions/governed-write-plan/sqlite.example.json
```
PK 전체, 요청자가 제공한 변경 전후 값, 제한된 메타데이터/정책 지문, digest, 만료 시각을 포함합니다. 실제 행 상태는 미검증이고 계획은 저장 또는 승인되지 않습니다. 실제 변경·미리보기·승인·적용은 미지원입니다. [RFC-0013](docs/rfcs/0013-governed-write-plan.md).

### v0.4.0-alpha.3: 실제 이전 값 검증 및 승인 상태
alpha.2 미리보기와 alpha.3 로컬 승인 상태 기능을 함께 구현합니다. 전용 상태 DB에서 계획 digest를 등록하고 실제 PK/이전 값을 읽기 전용으로 검증합니다. 승인 요청 후 별도 운영자 터미널에서 검토·승인·거절할 수 있습니다. 만료/불일치 상태를 구분하며 실제 UPDATE는 비활성화됩니다. 독립 인증과 트랜잭션 재검증은 후속 개발입니다. [실행 가이드](docs/CHANGE_REVIEW.ko.md) · [RFC-0014](docs/rfcs/0014-change-preview-review.md).

### v0.4.0-alpha.4: 합성 SQLite 트랜잭션 변경 엔진
전용 합성 DB에서 승인된 단일 행 UPDATE만 지원합니다. 별도 쓰기 정책과 v2 상태 DB, 실제 이전 값 재검증, 운영자 APPLY 입력, 트랜잭션 Commit/Rollback 및 재사용 차단을 적용합니다. 일반 DB와 MCP/JSON 쓰기는 비활성화됩니다. [실행 가이드](docs/SQLITE_WRITE.ko.md) · [RFC-0015](docs/rfcs/0015-sqlite-sandbox-apply.md).

### v0.4.0-alpha.5: PostgreSQL 합성 변경 엔진
별도 조회/쓰기 계정, 전용 합성 스키마, 승인 계획 및 최종 APPLY, 테이블/행 잠금과 실제 이전/이후 값 재검증. 단일 amount UPDATE만 허용합니다. 일반 운영 DB 및 MCP/JSON 쓰기는 미지원입니다. [실행 가이드](docs/POSTGRES_WRITE.ko.md) · [RFC-0016](docs/rfcs/0016-postgres-sandbox-apply.md).

### v0.4.0-alpha.6: 변경 감사 및 커밋 복구
새 합성 DB v2에서 UPDATE와 고유 증적을 동일 트랜잭션으로 저장합니다. reconcile-change는 증적이 정확히 일치할 때만 미확정 상태를 성공으로 조정합니다. write-history는 로컬 변경 이력을 제공합니다. 증적 없음은 롤백 증거가 아닙니다. 기존 합성 DB 자동 이전, 보상 변경, 독립 인증은 미지원입니다. [실행 가이드](docs/WRITE_RECOVERY.ko.md) · [RFC-0017](docs/rfcs/0017-write-recovery.md).

### v0.4.0-alpha.7: AI 자연어 변경 제안
propose-change 명령은 양쪽 합성 정책과 명시적인 모델 전송 동의가 필요합니다. 검증된 미등록 change.plan 요청만 반환하며 행 조회·승인·실행은 하지 않습니다. 운영자가 검토한 후보를 별도 등록한 후 기존 미리보기/승인/실행 절차를 이용합니다. [실행 가이드](docs/AI_WRITE.ko.md) · [RFC-0018](docs/rfcs/0018-ai-change-agent.md). 실제 모델 평가는 #24에서 보류합니다.

### v0.5.0-alpha.1: DBNavi Studio 데스크톱 GUI
```powershell
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders
```
Tkinter 기반 실제 읽기 전용 GUI입니다. 테이블 탐색, 컬럼/FK 메타데이터, SQL 및 바인딩 파라미터 입력, 결과 Grid를 제공합니다. 기존 SQLite/JDBC 읽기 설정을 사용합니다. 이후 추가한 연결 프로필, AI 조회와 별도 합성 변경 창은 아래에서 설명하며, 비밀번호 저장과 독립 설치 프로그램은 제공하지 않습니다. [실행 가이드](docs/STUDIO.ko.md) · [RFC-0019](docs/rfcs/0019-studio-workspace.md).

### v0.5.0-alpha.2: Studio 연결 관리자
```powershell
python -m dbnavi init-studio-profiles --profile-db studio-profiles.sqlite
python -m dbnavi studio --profile-db studio-profiles.sqlite
```
SQLite/PostgreSQL 로컬 연결 등록·수정·삭제·접속 테스트와 작업공간 전환을 지원합니다. 비밀번호는 접속 시 입력하고 저장하지 않습니다. 원격/운영 연결과 OS 비밀번호 저장소는 미지원이며, 일반 Studio는 읽기 전용입니다. [실행 가이드](docs/STUDIO_CONNECTIONS.ko.md) · [RFC-0020](docs/rfcs/0020-studio-connections.md).

[RFC-0030](docs/rfcs/0030-studio-profile-audit.md)의 선택 항목 **Audit DB**에
초기화한 별도 감사 파일을 지정할 수 있습니다.
`python -m dbnavi init-audit --audit-db studio-audit.sqlite`로 새 파일을 준비하고 프로필에 저장하면 History와
로컬 감사 통계가 기존 메타데이터 전용 계약을 사용합니다. 범위는 해당 감사 파일
전체이며 현재 프로필·원천 전용으로 필터링하지 않습니다. 항목을 생략한 기존
프로필은 그대로 동작합니다. 지정한 파일을 사용할 수 없으면 연결을 중단하고,
연결 검사 자체는 감사 이벤트를 생성하지 않습니다.

#### v0.5.0-alpha.9에 포함: 시작 화면과 Windows 포터블 미리보기

[RFC-0033](docs/rfcs/0033-studio-windows-portable.md)은 명시적 시작 화면을 추가합니다.
`python -m dbnavi.studio_launcher` 또는 설치된 `dbnavi-studio` GUI 진입점에서
기존 프로필 저장소를 열거나 새 파일을 만듭니다. 기존 파일을 덮어쓰거나 추측한
경로를 초기화하지 않으며 시작 화면만 열어서는 원천에 연결하지 않습니다.

Windows x64 폴더형 미리보기는 Python/Tk/SQLite를 포함합니다. RFC-0033의 최초
연결 범위는 SQLite였고, RFC-0036은 외부 Java/JAR 기반 로컬 PostgreSQL 연결을
추가합니다. 소스 Studio와 Java 경로 항목을 생략한 기존 프로필은 호환됩니다.
별도의 폐기용 실행 환경 진단, 실제 frozen EXE CI, 파일 해시와 빌드 출처를
기록하며 모델 서버와 Java/JAR는 별도로 설정합니다.

[PR #84](https://github.com/EricSeokgon/dbnavi/pull/84)를 통합한 main `99c29f52e5b31`의
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48477312864)·
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48477312909) CI가 성공했고,
실제 EXE·최종 ZIP 재실행을 확인했습니다. 앞선 기능 커밋의 검증과 통합 기준은 [개발 현황](docs/STUDIO_STATUS.ko.md)에
분리해 기록합니다. 실행·진단·다운로드 범위는 [Windows 가이드](docs/STUDIO_WINDOWS.ko.md)를
참고하십시오. 이 초기 증분의 frozen 범위는 SQLite였으며 외부 Java/PostgreSQL은
이후 RFC-0036에서 추가했습니다. 네이티브 파일 선택창·DPI 수동 확인과 설치 프로그램·
서명은 별도 범위입니다.

### v0.5.0-alpha.3: Database Explorer 및 ERD
테이블/스키마 검색 후 1~12개 보이는 테이블의 선언 FK 관계도를 구성합니다. PK 순서, 복합 FK, 자기 참조 및 암시적 참조 컬럼을 표시하고 관계 선택 및 테이블 상세 탐색을 지원합니다. 실제 행 조회나 관계 추론, 쓰기는 하지 않습니다. [실행 가이드](docs/STUDIO_ERD.ko.md) · [RFC-0021](docs/rfcs/0021-studio-erd.md).

### v0.5.0-alpha.4: SQL Editor 및 결과 Grid
최대 5개 편집 탭, 키워드 강조/대문자화, 보이는 메타데이터의 명시적 자동완성, 입력 제한 검사 및 반환 결과 정렬/검색을 제공합니다. 기존 읽기 전용 정책을 유지합니다. 탭·세션 상태는 메모리에서 관리하며 명시적인 SQL 본문 파일과 별도 표시 CSV 증분은 아래에서 설명합니다. SQL 완전 구문 분석은 제공하지 않습니다. History는 SQL 원문을 저장하지 않으며, AI 조회는 별도 탭, 합성 변경은 별도 창을 사용합니다. [실행 가이드](docs/STUDIO_SQL.ko.md) · [RFC-0022](docs/rfcs/0022-studio-sql-editor.md).

#### v0.5.0-alpha.9에 포함: 명시적인 SQL 파일

[RFC-0031](docs/rfcs/0031-studio-sql-files.md)은 현재 탭의 **Open SQL**, **Save SQL**,
**Save SQL as**를 추가합니다. [PR #82](https://github.com/EricSeokgon/dbnavi/pull/82)의
기능 커밋 `8c2a642c5c6e23bc52d0af2dd471a76cba56f1cc`에서 구현·로컬 회귀와
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824207)·
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824283)
CI 검증을 완료했습니다. 근거와 별도 Windows 수동 확인 범위는
[Studio 개발 현황](docs/STUDIO_STATUS.ko.md)에 기록합니다. 대소문자를 구분하지
않는 `.sql` 확장자, 입력 BOM을 허용하는 UTF-8, 최대 16 KiB 파일을 사용합니다.
저장 대상은 SQL 본문뿐이며 직접 쓴 값·주석·민감 문자열을 자동 제거하지 않습니다.
파일 동작은 SQL 실행이나 DB·모델·감사 호출을
하지 않으며 작업 중이 아니면 DB 연결 없이도 사용할 수 있습니다.

탭마다 파일과 미저장 본문을 구분하고 `*`로 표시합니다. 열기·탭 닫기·창 종료·
연결 해제 시 미저장 SQL은 Save/Discard/Cancel로 확인합니다. 열기에 성공하면
바인딩·조회 제한·이전 결과를 초기화하며 실행 권한을 부여하지 않습니다.
기존 파일에 Save SQL as를 수행하면 덮어쓰기 확인이 필요하고, 외부 변경은
덮어쓰기를 차단합니다. 링크·일반 파일이 아닌 대상과 설정된 원천·감사·프로필·
용어 사전·JAR 파일은 거부합니다. 파일 형식과 안전한 저장 절차·로컬 파일 전제는
[SQL 가이드](docs/STUDIO_SQL.ko.md)를 참고하십시오. 이 기능은 `0.5.0-alpha.9` 버전
준비 전에 구현했으며 탭 자동 복원은 추가하지 않습니다. 표시 결과 CSV는 아래 RFC-0032의 별도 증분입니다.

#### v0.5.0-alpha.9에 포함: 표시 결과 CSV 내보내기 (구현·기능 커밋 CI 검증 완료)

[RFC-0032](docs/rfcs/0032-studio-csv-export.md)는 SQL workspace의
**Export displayed CSV**를 추가합니다. 현재 탭에 이미 반환된 표시 셀을 현재
검색·정렬 순서로 저장하며 스크롤 바깥의 일치 행도 포함합니다. 쿼리 재실행·추가 행
조회·잘린 원문 복구·모델·감사 호출은 하지 않습니다. 유효한 결과를 보관한 상태면
DB 연결 없이 사용할 수 있고, 작업 중·닫힌 창·잘못된 필터·결과 없음에서는
시작하지 않습니다. 버튼 준비 상태와 별개로 결과 형태·표시 문자열·CSV 용량을
첫 확인창 전에 다시 검사합니다. 검색 결과가 0행이면 헤더만 저장할 수 있습니다.

UTF-8 BOM, 쉼표 구분, 모든 필드 따옴표 처리와 CRLF 줄 끝을 사용합니다.
JSON 문자열 따옴표·`null`·타입 태그·제어 문자 이스케이프·잘림 표시를 그대로
유지합니다. 수식처럼 보이는 필드 앞에는 작은따옴표를 추가하며, 데이터 셀의
정확한 ASCII JSON 음수 숫자는 예외이고 헤더에는 예외가 없습니다. 저장 전
표시/반환 행 수와 표시 형식의 한계를 확인하고, 해당하면 잘림 및 접두 문자
안내를 추가합니다. 원본 DB 값을 복원하는 자료 교환 형식이나 모든 스프레드시트의
해석 안전성을 보장하는 기능은 아닙니다.

최대 16 MiB의 `.csv` 파일을 사용하고 기존 대상은 별도로 덮어쓰기를 확인합니다.
설정된 보호 파일과 현재 열린 SQL 파일 경로, 링크·일반 파일이 아닌 대상 및 외부
변경 충돌을 검사한 뒤 교체합니다. SQL 본문·미저장 표시·파일 경로·바인딩·제한값·
결과·필터·AI 동의를 유지합니다. 로컬 파일 전제와 새 CSV의 별도 검증 상태는
[SQL 가이드](docs/STUDIO_SQL.ko.md)와 [개발 현황](docs/STUDIO_STATUS.ko.md)을
참고하십시오. 로컬 전체 회귀는 438개 중 425개 통과·기존 환경 검사 13개 건너뜀이며,
Studio 선택 검사에 포함된 새 CSV 37개도 모두 통과했습니다.
[PR #83](https://github.com/EricSeokgon/dbnavi/pull/83)의 기능 커밋
`8f6e53f3271b90f810000734e5de4766cb7c6ba5`는
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216299)와
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216224)
CI에도 성공했습니다. Windows Studio 200/200, Java job 전체 438개 중 435개 통과·
Windows PowerShell 3개 건너뜀이며, 실제 Tk SQLite/PostgreSQL의 CSV·SQL 파일 및
기존 경로 회귀를 확인했습니다. 이 링크는 명시한 기능 커밋의 근거입니다. 사용자
Windows의 실제 파일 선택창·화면 배율 확인은 별도입니다. 이 기능은 `0.5.0-alpha.9`
소스 버전 준비 전에 구현했으며 Core Read는 `0.1.0-draft`를 유지합니다.

### v0.5.0-alpha.5: Studio AI Query Assistant
읽기 전용 연결의 AI query 탭에서 로컬 모델 및 1~4개 테이블을 선택하고 질문/메타데이터 전송에 동의한 후 제안을 검토합니다. 별도 실행 확인을 받은 단일 테이블 SELECT/COUNT만 수행하며 QUERY_FAILED의 명시적 1회 수정 제안을 지원합니다. 자동 실행, 결과 재전송, AI 설정 영구 저장은 하지 않습니다. [실행 가이드](docs/STUDIO_AI.ko.md) · [RFC-0023](docs/rfcs/0023-studio-ai-query.md). 확인한 실제 모델 읽기 근거는 [Studio 개발 현황](docs/STUDIO_STATUS.ko.md)에 정리하며, 더 넓은 평가는 #24에서 관리합니다.

**Model timeout (s)**와 **Reasoning effort**의 기본값은 20초와 **Server default**입니다.
검증에 사용한 명시적 설정은 180초와 `none`이며, **DB timeout (ms)**와 구분합니다.
모델 설정을 바꾸면 제안과 동의를 초기화하고 수정 제안에는 검토한 설정을 유지합니다.
[RFC-0028](docs/rfcs/0028-query-model-controls.md)을 참고하십시오.

[RFC-0029](docs/rfcs/0029-studio-ai-readiness.md)에 따라 Generate 주변에 입력
준비 상태를 안내합니다. AI 목록에서 테이블을 실제로 선택해야 하며 Source explorer
선택과는 별개입니다. 누락·잘못된 입력이 있으면 작업 시작 전에 안내하고 버튼을
비활성화합니다. 메타데이터 전송 동의와 정확한 실행 검토는 계속 필요합니다.

### v0.5.0-alpha.6: 합성 데이터 변경 운영자 GUI
별도 studio-change 창에서 수동/동의 기반 AI 변경 후보, 원본 계획 파일 등록, 실제 이전 값 검증, 로컬 승인/거절, 명시적인 쓰기 옵션과 최종 APPLY, 커밋 증적 확인을 제공합니다. 기존 Studio는 읽기 전용입니다. 합성 DB amount 단일 행 UPDATE에 한정합니다. [실행 가이드](docs/STUDIO_CHANGE.ko.md) · [RFC-0024](docs/rfcs/0024-studio-governed-change.md).

### v0.5.0-alpha.7: Studio Performance Analyzer
기존 구조화 Explain을 명시적으로 활성화하면 SQLite/PostgreSQL 실행 계획 트리, 선언 FK 템플릿, 진단 힌트 및 기준 계획 비교를 제공합니다. 별도 감사 DB 설정 시 조회/Explain 통계도 확인할 수 있습니다. 실제 SELECT 실행이나 자동 튜닝, 성능 우위 판정은 하지 않습니다. [실행 가이드](docs/STUDIO_PERFORMANCE.ko.md) · [RFC-0025](docs/rfcs/0025-studio-performance.md).

## Studio 이력 및 증적 확인 (v0.5.0-alpha.8)

History 탭에서 명시적으로 설정한 감사 파일의 최근 기록을 조회하고 작업·상태로 필터링합니다. 별도 합성 변경 창은 세션의 원천 바인딩·쓰기 정책에 맞는 이력을 표시합니다. 선택 기록의 증적 확인에는 정확한 원본 등록 초안이 필요하며 현재 작업 초안을 유지합니다. 저장된 이력과 실제 원천 증적은 구분해 표시합니다. [사용 가이드](docs/STUDIO_HISTORY.ko.md), [RFC-0026](docs/rfcs/0026-studio-history.md)를 참고하십시오.

</details>
