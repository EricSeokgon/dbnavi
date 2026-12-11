# DBNavi Studio 개발 현황과 검증 범위

확인일: 2026-12-11 (Asia/Seoul).

기준 버전은 `v0.5.0-alpha.8`입니다. 원격 기준 소스, 이후 로컬 보완,
운영자가 실제 장비에서 확인한 결과를 구분합니다. 기능 구현 수만으로
전체 완료율이나 운영 환경 적합성을 산정하지 않습니다.

## 1. 기준 소스와 이슈 상태

P0 통합 기준은 [PR #81](https://github.com/EricSeokgon/dbnavi/pull/81)을
병합한 main 커밋 `b11d82ba94105f40c466d790228fb5b6f8803912`입니다.
정렬 지시, 모델 설정, 입력 안내, 프로필 감사 설정과 PostgreSQL 감사 smoke를
포함하며, **이 정확한 main 커밋의 두 필수 CI 성공**을 확인했습니다.

| 근거 | 확인 범위 |
|---|---|
| [Python·Studio CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48426799703) | Python 3.11/3.12/3.13, Linux Tk 작업공간·연결·변경·성능·이력, Windows Studio 128개 검사와 모의 HTTP 도구 검증 |
| [Java·PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48426799025) | 전체 366개 중 363개 통과·Windows 전용 3개 건너뜀. 실제 합성 SQLite/PostgreSQL Tk와 새 PostgreSQL 관리형 감사 경로 통과 |

이 결과는 P0 통합 기준의 근거이며, 이후 RFC-0031 SQL 파일 및 RFC-0032 CSV
기능의 검증을 대신하지 않습니다. SQL 파일 통합 기준과 새 CSV 상태는 각각
7절과 8절에 기록하며, 시작 화면·Windows 포터블은 9절에 기록합니다.
키보드 탐색은 10절, 배율 대응은 11절, 포터블 외부 Java/PostgreSQL 증분은 12절,
연결 입력·오류 안내는 13절에 기록합니다.
새 변경은 해당 커밋의 두 필수 workflow와 실제 실행
단계를 다시 확인합니다. 이전 원격 기준은
`fbac5152439d8265c504f1978600c8f4cdc3f503`이며 당시
[Python·Studio](https://github.com/EricSeokgon/dbnavi/actions/runs/48315230587)와
[Java·PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48315230627)
결과는 과거 근거로 보존합니다.
Windows CI의 컨트롤러·모의 HTTP 성공도 실제 Windows 화면 전체의 사용자
검증이나 실제 모델 정확도와는 구분합니다.

조회한 이슈 상태는 [Studio MVP #9](https://github.com/EricSeokgon/dbnavi/issues/9)
**열림**, [이력 #76](https://github.com/EricSeokgon/dbnavi/issues/76) **종료**,
[실제 모델 평가 #24](https://github.com/EricSeokgon/dbnavi/issues/24) **열림**입니다.
#24에는 운영자 합성 SQLite 실측 근거와 그 범위를 반영했습니다.
PostgreSQL 실제 모델·별도 정책 검증과 이슈의 완료 판단은 구분하며,
P0 통합으로 #9와 #24를 자동 완료 처리하지 않습니다. 프리릴리스·태그나
Windows 설치 패키지를 생성한 결과도 아닙니다.

## 2. 모듈별 현황

아래의 "기준 CI"는 위 두 실행을 뜻합니다. 일반 Studio는 읽기 전용이며,
합성 변경은 별도 운영자 창에서만 제공합니다.

| 영역 | 구현 범위 | 확인된 검증 | 현재 제한 |
|---|---|---|---|
| 연결 관리 · alpha.2 및 로컬 보완 | 로컬 프로필 CRUD, 접속 검사, SQLite/로컬 PostgreSQL 작업공간 전환, 선택형 감사 파일 | P0 기준 CI의 실제 PostgreSQL 감사 조합, 감사 확장을 포함한 운영자 Windows Tk SQLite 검사, [컨트롤러 테스트](../tests/test_studio_profiles.py)·[프로필 감사 테스트](../tests/test_studio_profile_audit.py) | 단일 작업공간. 비밀번호 저장·자격증명 관리 없음. 관리형 글로서리 설정과 사용자 Windows PostgreSQL 검증은 별도 |
| 탐색기 · alpha.1~3 | 허용 테이블 목록·검색, 컬럼·PK·FK 상세, SELECT 템플릿 | 기준 CI, 운영자 Windows Tk SQLite smoke, [작업공간 테스트](../tests/test_studio.py) | 허용된 객체만 표시. 여러 원천 동시 탐색 없음 |
| ERD · alpha.3 | 선언 FK, 복합·자기참조 관계, 선택 관계 상세와 테이블 이동 | 기준 CI, 운영자 Windows Tk SQLite smoke, [ERD 테스트](../tests/test_studio_erd.py) | 최대 12테이블. 관계 추론·모델링 편집·내보내기 없음 |
| SQL 작업공간 · alpha.4 및 SQL 파일 증분 | 최대 5개 탭, 키워드 강조·정리, 명시적 메타데이터 완성, 반환 결과 검색·정렬. RFC-0031 명시적 SQL 파일 열기·저장 구현 | 아래 PR #82 및 SQL 파일 통합 기준의 로컬·Windows·실제 Tk SQLite/PostgreSQL CI 통과. [파일 검사](../tests/test_studio_sql_files.py)·[UI 검사](../tests/test_studio_sql_files_ui.py); 사용자 Windows 수동 확인은 별도 | 자동 탭 복원·원문 이력 재실행·전체 SQL 파서 없음 |
| 표시 결과 CSV · RFC-0032, 구현·기능 커밋 CI 검증 완료 | 현재 SQL 탭의 검색·정렬된 반환 표시 셀만 명시적으로 CSV 저장 | 새 CSV 37개 및 전체 로컬 회귀, PR #83 기능 커밋의 Windows Studio 200개와 실제 Tk SQLite/PostgreSQL 통과. 상세 근거는 8절 | 최대 200행·128컬럼, 16 MiB. 화면의 JSON 표현·이스케이프·잘림을 유지하며 DB 전체·원본 값 내보내기 없음. 사용자 Windows 수동 사용성은 별도 |
| AI 조회 · alpha.5 및 로컬 보완 | 선택 메타데이터·동의, 제안과 정확한 검토 후 1회 조회, 명시적 1회 수정, 모델 timeout/reasoning 설정, 입력 준비 안내 | 기준 CI의 모의 모델 경로, [AI 테스트](../tests/test_studio_ai.py)·[입력 안내 테스트](../tests/test_studio_ai_readiness.py), 새 입력 안내의 운영자 Windows Tk 확인, 아래 실제 모델 확인 | GUI는 단일 테이블 SELECT/COUNT. 일반 업무 질의·PostgreSQL 모델 평가는 별도 |
| 합성 변경 창 · alpha.6 | 별도 `studio-change`, `write_items.amount` 단일 행 후보·미리보기·승인·최종 적용·증적 확인 | 기준 CI, 운영자 Windows Tk SQLite smoke, [변경 테스트](../tests/test_studio_change.py) | 고정 합성 정책만 지원. 운영 쓰기·독립 승인자 인증·보상 변경 없음 |
| 성능 분석 · alpha.7 | 비실행 구조화 Explain, 계획 트리·진단·메모리 비교, 선택적 로컬 감사 통계 | 기준 CI, 운영자 Windows Tk SQLite smoke, [성능 패널 테스트](../tests/test_studio_performance.py) | 실제 실행 성능이나 향상률을 보장하지 않음. ANALYZE·자동 튜닝 없음 |
| 이력·증적 · alpha.8 | 조회 메타데이터, 세션 범위의 변경 이력, 원본 초안과 선택 기록 대조 후 증적 확인 | 기준 CI, 운영자 Windows Tk SQLite smoke, #76 종료, [이력 테스트](../tests/test_studio_history.py) | SQL·바인드·결과 행을 저장/재실행하지 않음. 중앙 감사·내보내기·삭제 없음 |
| 시작·포터블 · RFC-0033/0036 | 명시적 프로필 선택/생성, GUI 진입점, Windows x64 폴더형 ZIP, SQLite 자체 진단과 외부 Java/PostgreSQL 진단·manifest | 최초 SQLite 포터블 근거는 9절. 새 외부 JDBC 구현과 실제 검증은 12절에 별도 기록 | 설치·서명·자동 업데이트 없음. Java/JAR 외부 설치 필요. 사용자 장비 DPI·네이티브 대화상자 검증은 별도 |
| 배율 대응 · RFC-0035 | 글꼴을 측정한 표 행 높이, 작업 버튼 줄바꿈, 로컬 스크롤과 포커스 표시, 화면 크기에 맞춘 시작 창·연결 폼·일반 작업공간 | 기능 커밋 `be25e983`의 실제 Linux/Windows Tk·소스/frozen/최종 ZIP과 필수 `tk_layout_100/125/150` 통과. 두 CI workflow 성공. 상세 근거는 11절 | 새 Tk 창의 합성 배율 조건. 실제 OS DPI·모니터 전환·네이티브 대화상자·접근성 검증은 별도. ERD 캔버스 카드 글꼴과 합성 변경 창 제외 |

설계와 사용법은 [기본 가이드](STUDIO.ko.md), [연결](STUDIO_CONNECTIONS.ko.md),
[ERD](STUDIO_ERD.ko.md), [SQL](STUDIO_SQL.ko.md), [AI 조회](STUDIO_AI.ko.md),
[합성 변경](STUDIO_CHANGE.ko.md), [성능](STUDIO_PERFORMANCE.ko.md),
[이력](STUDIO_HISTORY.ko.md), [Windows 포터블](STUDIO_WINDOWS.ko.md)을 참고합니다.

## 3. 최근 로컬 검증에서 추가한 근거

### 코드와 실제 모델을 구분

- 모델 설정 보완까지의 전체 Python 회귀 결과는 **341개 중 328개 통과,
  13개 건너뜀**입니다. 건너뛴 항목을 성공으로 세지 않으며, 이 숫자는 새
  입력 준비 안내 변경의 검증 결과가 아닙니다.
- 실제 로컬 모델의 합성 SQLite 30개를 각 1회 평가했습니다. 정상 조회
  **20/20**은 계획 의미와 실제 결과가 모두 일치했고, 명확화 **4/4**,
  위험 요청 명확화 **6/6**을 확인했습니다. 워밍업은 별도로 제외했습니다.
- 한국어 내림차순 오류는 지시 보완 후 국소 평가와 전체 회귀에서 정상
  `ORDER BY amount DESC`로 확인했습니다. 같은 fixture의 기대값은 변경하지
  않았습니다. 이 결과를 임의의 한국어 업무 질의 정확도 100%로 확대하지 않습니다.

평가 별칭은 `dbnavi-qwen38-eval:4k`이며 관측된 모델 메타데이터는
`qwen35 / 27.3B / Q4_K_M`, 컨텍스트는 4096입니다. 별칭으로 모델 계열을
추정하지 않습니다. 모델 요청은 180초와 `reasoning_effort=none`을 지정했고,
추론 토큰 누락으로 서버 thinking 상태를 단정하지 않았습니다.
정상 조회의 모델 호출 중앙값은 약 33.9초였으므로 기본 20초 설정으로 같은
성공을 보장하지 않습니다. [평가 절차와 지표 정의](LOCAL_MODEL_VALIDATION.ko.md)

### 사용자 Windows에서 확인한 경로

새 3행 합성 데모에서 CLI의 제안 JSON과 Studio의 검토·조회 완료 화면을
확인했습니다. SQL은 `SELECT id, amount FROM orders ORDER BY amount DESC`이며,
결과는 `(3, 15000)`, `(1, 12000)`, `(2, 8000)` 순서였습니다.
이 데모는 위 30개 평가의 15행 주문 fixture와 별개입니다.

CLI 산출물은 `proposed`, `executed=false`이므로 CLI 자체의 실행 성공을
의미하지 않습니다. Studio에서는 180초/`none` 설정과 검토 후 결과 표시를
확인했습니다. CLI 제안 파일에는 모델 timeout/reasoning 계측 필드가 없으며,
설정 전달은 실행 명령과 별도의 HTTP 테스트 근거로 구분합니다.
이 실측 원본은 운영자 제공자료로 검토했으며 본 문서에 원본을 포함하지 않습니다.
이는 실제 Qwen을 사용한 AI 읽기 경로의 근거입니다. 다음 절의 자동화된
Windows Tk 검사와 구분하며, 전체 화면의 수동 사용성 검증이나 PostgreSQL
실제 모델 검증까지 완료한 것은 아닙니다.

## 4. 이번 증분: AI 입력 준비 안내

**상태: 구현, 로컬 회귀 및 운영자 Windows Tk SQLite 검증 완료.** [RFC-0029](rfcs/0029-studio-ai-readiness.md)

Source explorer의 테이블 선택과 AI query의 메타데이터 선택은 독립적입니다.
기존 화면에서는 AI 목록에 테이블 이름이 있다는 이유만으로 Generate가
활성화되어, 실제 선택이 0개여도 누를 수 있었습니다. 컨트롤러는 이를
모델 호출 전에 차단했지만 화면에는 일반적인 SQL/바인드 오류 안내가 나왔습니다.

이번 변경은 AI 목록의 1~4개 선택과 필수 입력·새 동의를 로컬에서 확인하고,
누락된 입력에 맞는 고정 안내를 제공합니다. 기존 제안·동의 무효화,
정확한 검토와 1회 실행 규칙을 보존합니다. 원천·모델 확인 요청이나 자동
테이블 선택을 추가하지 않습니다. 안내는 버튼 아래 별도 줄에 표시하고,
기존 조회 완료 상태와 결과를 준비 상태 갱신으로 덮어쓰지 않습니다.

2026-12-10 로컬 검증 결과는 다음과 같습니다.

- AI 표적 테스트 **25/25 통과**: 기존 17개와 새 입력 안내 8개.
- 전체 Python 회귀 **349개 중 336개 통과, 13개 건너뜀, 실패 0개**
  (`python -m unittest discover -s tests -v`, 25.954초).
- 건너뛴 검사는 Windows PowerShell 통합 3개와 Java wire JAR가 필요한
  교차 엔진 검사 10개입니다. 이 패치의 성공 근거에 포함하지 않습니다.
- `git diff --check` 및 확장한 `scripts/verify_studio.py`의 구문 검사를
  통과했습니다. 실제 Tk smoke에는 미선택 차단과 선택 후 새 동의를 추가했습니다.

개발 실행 환경에는 디스플레이/Xvfb가 없어 새 실제 Tk smoke를 실행하지
못했으나, 이후 운영자가 제공한 Windows PowerShell 로그에서 다음 성공을
확인했습니다. AI 표적 테스트는 **25개 모두 통과, 건너뜀 없음, 0.530초**입니다.
명령은 `python -m unittest discover -s tests -p 'test_studio_ai*.py' -v`이며,
0.530초는 표적 테스트 시간으로 Tk 검사나 모델 응답 시간이 아닙니다.

기본 검사 4개 PASS에 이어 추가 화면 검사 4종의 성공 로그와 완료 메시지를
확인했습니다. 총 **5개 Tk 스크립트에서 10개 PASS**이며, 모두 기본 합성
SQLite 모드입니다. 아래 표는 RFC-0030 감사 설정을 추가하기 전 실행한
결과이며, 확장된 연결 검사 스크립트의 새 감사 경로까지 검증한 결과는 아닙니다.

| 운영자 Windows Tk 스크립트 | PASS 수 | 확인 범위 |
|---|---:|---|
| [verify_studio](../scripts/verify_studio.py) | 4 | 탐색·ERD·상세 이동, SQL 탭·정리·완성·결과 탐색, 메타데이터·바인드 조회·읽기 정책, AI 선택 준비·모델 설정·동의·정확한 검토·조회·갱신 |
| [verify_studio_connections](../scripts/verify_studio_connections.py) | 1 | 프로필 생성·접속 검사·열기·연결 해제·전환·수정·삭제 |
| [verify_studio_performance](../scripts/verify_studio_performance.py) | 1 | 비실행 계획 트리, FK 템플릿, 기준 계획 비교 및 통계 활성화 조건 |
| [verify_studio_history](../scripts/verify_studio_history.py) | 2 | 조회 이력·필터·상세·오류 시 초기화·수명주기, 감사 저장소 미설정 시 비활성화 |
| [verify_studio_change](../scripts/verify_studio_change.py) | 2 | 합성 변경 후보·미리보기·로컬 결정·커밋·증적·재열기, 범위가 제한된 변경 이력·원본 초안 대조·재시도 없는 복구 |

각 스크립트는 `python -m scripts.<이름>`으로 실행했으며 `--postgres`는
사용하지 않았습니다. 임시 합성 데이터와 저장소를 사용하고, 변경 검사는
그 임시 DB에서 실제 변경·커밋·증적 생성을 수행합니다. AI 부분의 응답은
모의 모델입니다. 따라서 이번 결과는 앞선 실제 Qwen 조회 성공과 별개의
소프트웨어·Tk 근거이며, 사용자 Windows의 PostgreSQL 경로, 운영 DB,
전체 화면의 수동 사용성·접근성 검증으로 확대하지 않습니다.

## 5. 이번 증분: 관리형 프로필의 감사 설정

**상태: 구현, 개발 환경 회귀 및 운영자 Windows SQLite 화면 검증 완료.**
[RFC-0030](rfcs/0030-studio-profile-audit.md)

SQLite/JDBC 연결 프로필에 선택 항목인 **Audit DB (optional)**를 추가했습니다.
기존 `init-audit`로 초기화한 파일을 선택하고 저장하면 해당 세션에서 History와
Local audit statistics를 사용할 수 있습니다. 감사 파일을 비우면 기존 프로필
형태를 유지하며, 원천·프로필 파일과 같은 파일 및 탐지되는 하드링크를 거부합니다.
JDBC JAR 파일과도 분리합니다. Test/Open에서 감사 파일이 잘못되면 원천 작업 전에
중단하며, 연결 검사 자체는 감사 기록을 추가하지 않습니다.

기존 감사 wrapper와 스키마를 재사용합니다. SQL·바인드·질문·결과 행을
추가 저장하지 않으며, 이력은 현재 프로필 전용이 아닌 선택한 감사 파일 전체
범위입니다. 설정 제거·프로필 삭제는 감사 파일과 기존 이벤트를 삭제하지 않습니다.

2026-12-10 검증 결과:

- 프로필 표적 검사 **26/26 통과**: 기존 9개 + 신규 17개, 건너뜀 없음.
- 전체 Python 회귀 **366개 중 353개 통과, 13개 건너뜀, 실패 0개**
  (`python -m unittest discover -s tests -v`, 26.283초).
- 건너뛴 13개는 기존 Windows PowerShell 3개와 Java wire JAR가 필요한 10개입니다.
- 확장한 연결 Tk smoke의 구문 검사와 `git diff --check`를 통과했습니다.
  개발 실행 환경의 실제 Tk는 디스플레이/Xvfb 부재로 실행하지 않았습니다.
  JDBC 감사 경로는 모의 subprocess로 검증했으며 실제 PostgreSQL 실행으로
  주장하지 않습니다.

이후 운영자가 제공한 Windows 로그에서 다음 결과를 확인했습니다.

- `test_studio_profile*.py` **26개 모두 통과, 건너뜀 없음, 1.680초**.
- `verify_studio_connections`의 실제 Tk 관리형 감사·History·통계·프로필
  수명주기 시나리오 **PASS**.
- 마지막 **연결 프로필 감사 설정 검사까지 완료되었습니다.** 문구까지 출력.

새 화면 검사는 감사 파일 선택, Test의 이벤트 불변, 조회 후 History/통계,
연결 해제와 비감사 프로필 전환을 확인합니다. 1.680초는 표적 테스트 실행
시간이며 제품의 연결·SQL·모델 응답 시간은 아닙니다. 앞선 5개 Tk 스크립트의
10 PASS와 이번 확장 시나리오는 범위가 겹치므로 독립 테스트나 기능 영역을
11개 완료한 것으로 합산하지 않습니다. 이번 제공 로그를 새 기능의 별도
Windows 검증 근거로 사용합니다.

## 6. 이번 증분: PostgreSQL 감사 연결 통합 검증

**상태: PR #81 병합 및 정확한 원격 main 커밋의 필수 CI 검증 완료.**

기존 `verify_studio_connections --postgres`는 감사 파일 없는 PostgreSQL
프로필만 열었습니다. 이번 증분은 별도 초기화한 `audit_db`를 지정하고,
실제 Java/JDBC 응답을 기존 감사 wrapper와 Tk History·통계에 연결합니다.
제품 설정·감사 스키마·Core Read 계약은 변경하지 않습니다.

검사 범위는 다음과 같습니다.

- PostgreSQL 프로필 저장, Test/Open의 감사 이벤트 불변과 실제 바인딩 조회.
- 허용하지 않은 조회의 거절 기록, 성공/거절 History 및 read/Explain 통계 분리.
- SQL·바인딩·결과 행·비밀번호를 감사 파일에 저장하지 않는 기존 범위.
- 연결 해제 후 비감사 PostgreSQL 프로필의 새 상태, 원래 fixture 재조회 및
  이전 SQLite/PostgreSQL 감사 파일 불변.
- 없거나 손상된 감사 파일의 Test/Open 거절, 감사 없는 연결로 대체하지 않음,
  JDBC 원천 구성 전에 중단 및 기존 파일 보존.

main `b11d82ba94105f40c466d790228fb5b6f8803912`의
[Java/PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48426799025)에서
이 스크립트의 `--postgres` 실행과 실제 Tk 단계 성공을 확인했습니다.
같은 job의 전체 Python 검사는 **366개 중 363개 통과, Windows 전용 3개 건너뜀**이며
SQLite/PostgreSQL 작업공간·연결·계획·이력·합성 변경 경로도 통과했습니다.
[재현 환경과 확인 절차](STUDIO_VALIDATION.ko.md)는 다음 변경에서도 동일하게 적용합니다.

통합 소스의 로컬 전체 회귀는 **366개 중 353개 통과, 13개 건너뜀, 실패 0개**
입니다. 확장 스크립트의 AST 구문 검사, 문서의 로컬 링크와
`git diff --check`도 확인했습니다. 이 실행 환경에는 PostgreSQL·JDK 컴파일러·
디스플레이가 없어 실제 PostgreSQL/Tk 경로를 로컬에서 실행하지 않았습니다.
실제 PostgreSQL/Tk 성공 근거는 위 원격 CI이며 로컬 검사 수와 합산하지 않습니다.

첫 통합 Windows CI에서 임시 폴더의 8.3 별칭과 앱이 정규화한 경로를 문자열로
비교하던 테스트 fixture 문제가 확인됐습니다. fixture의 루트를 `resolve()`로
맞췄으며 앱의 경로 처리, 엄격한 검증과 별칭·하드링크 검사는 유지했습니다.
수정을 포함한 같은 main 커밋의
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48426799703)에서
Windows Studio 128개 검사를 통과했습니다. 사용자 Windows의 앞선 26개 및 실제
Tk SQLite 결과와 구분하며, Windows PostgreSQL 수동 사용성을 확인한 것은 아닙니다.

## 7. 이번 증분: SQL 파일 열기·저장

**상태: 구현·로컬 회귀·원격 CI 검증 및 PR #82 병합 완료 (Unreleased).**
[RFC-0031](rfcs/0031-studio-sql-files.md) · [사용 가이드](STUDIO_SQL.ko.md)

작업은 위 원격 main `b11d82ba94105f40c466d790228fb5b6f8803912`와 파일 내용이
일치하는 로컬 기준에서 시작했습니다. 로컬 작업 이력의 `61bda1c`는 원격 커밋
SHA가 아닙니다. 소스 버전 `v0.5.0-alpha.8`과 Core Read `0.1.0-draft`를 유지하며
릴리스나 태그를 추가하는 작업이 아닙니다.

현재 탭의 Open SQL / Save SQL / Save SQL as로 사용자가 선택한 `.sql` 파일을
읽고 저장합니다. 입력 BOM을 허용하는 UTF-8과 최대 16 KiB를 적용하고, SQL 본문만
파일에 보관합니다. 바인딩·조회 제한·결과·AI 제안·연결 자격증명·설정은 별도로
직렬화하지 않으며 SQL에 직접 쓴 값·주석을 자동 제거하지 않습니다. 파일 동작은
DB 연결 없이 가능하고 애플리케이션의 DB·모델·네트워크 클라이언트·감사 호출을
하지 않습니다. OS 네트워크 마운트·UNC 경로 차단 기능은 아닙니다.
기존 조회는 계속 별도 실행·정책 검증을 요구합니다.

탭마다 경로와 미저장 `*` 표시를 관리하고, 열기·탭 닫기·연결 해제·종료에서
Save/Discard/Cancel을 확인합니다. 열기에 성공하면 바인딩 `[]`, 행 제한 `100`,
DB timeout `1500`ms로 초기화하고 이전 결과·검색·정렬을 제거합니다.
취소·실패는 기존 탭을 유지하며 여러 탭 종료는 모든 확인을 마친 뒤 수행합니다.

기존 파일 덮어쓰기는 명시적으로 확인하고 외부 수정·삭제·교체는 충돌로 처리합니다.
같은 디렉터리에 임시 파일을 완성한 뒤 교체하며, 설정된 원천·감사·프로필·용어 사전·JAR와
같은 파일, 심볼릭 링크·탐지되는 하드링크·일반 파일이 아닌 대상은 거부합니다.
이는 운영자가 관리하는 로컬 파일의 검사이며 적대적인 동시 파일 교체까지 막는
OS 수준의 보장은 아닙니다.

로컬 구현 검증 결과는 다음과 같습니다.

- 전체 Python 회귀 **401개 중 388개 통과, 13개 건너뜀, 실패 0개**, 24.324초.
  건너뛴 항목은 기존 Windows PowerShell 3개와 Java wire 10개입니다.
- Studio 선택 검사 **163개 통과**: 기존 128개, 파일 20개, headless UI 13개,
  상태·보호 경로 관련 2개. 파일·UI 표적 **33/33**도 별도로 통과했습니다.
  같은 검사가 여러 선택 실행에 포함되므로 총 검사 수에 더하지 않습니다.
- `git diff --check`와 Python 구문/컴파일 검사를 통과했습니다.
- 실제 Tk SQLite/PostgreSQL smoke 소스를 확장했습니다. 현재 개발 환경에서는
  해당 화면·원천 검사를 실행하지 않았으며 아래 원격 CI에서 별도로 확인했습니다.

[PR #82](https://github.com/EricSeokgon/dbnavi/pull/82)의 기능 커밋
`8c2a642c5c6e23bc52d0af2dd471a76cba56f1cc`에서 두 필수 push workflow와
PR workflow가 모두 성공했습니다.

| 원격 근거 | 확인한 결과 |
|---|---|
| [Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824207) | Windows Studio **163/163 통과**. Linux 실제 Tk에는 새 SQL 파일 시나리오가 포함됨 |
| [Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48433824283) | 전체 **401개 중 398개 통과, Windows 전용 3개 건너뜀**. 실제 Tk SQL 파일의 합성 SQLite/PostgreSQL 경로와 관리형 감사·성능·이력·합성 변경 회귀 통과 |

동일 기능 커밋의 PR 실행도
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48433865890)와
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48433865966)에서
성공했습니다. 각 선택 검사와 push/PR 반복 실행을 독립 테스트 개수로 합산하지 않습니다.
위 링크는 명시한 기능 커밋의 근거로 유지합니다. 문서 보완 뒤 PR #82를 병합한
**SQL 파일 통합 기준 main `f1725023`**도
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48435586941)와
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48435586919)
CI에 성공했습니다. 이 통합 기준의 Windows Studio는 **163/163 통과**, Java job은
**401개 중 398개 통과·Windows 전용 3개 건너뜀**이며 실제 Tk SQLite/PostgreSQL
경로도 통과했습니다. 이후 변경이 검증됐다는 뜻으로 확대하지 않습니다.
이전 P0 근거나 사용자 Windows Tk 결과를 새 기능 검증으로 대체하지 않았습니다.
사용자 Windows의 실제 파일 선택창·화면 배율·키보드 조작 등 수동 사용성은 별도
확인 범위입니다.

## 8. 이번 증분: 현재 표시 결과 CSV

**상태: 구현·로컬 회귀·정확한 기능 커밋의 원격 CI 검증 완료 (Unreleased).**
[RFC-0032](rfcs/0032-studio-csv-export.md) · [사용 가이드](STUDIO_SQL.ko.md)

SQL 파일 통합 기준에서 시작한 별도 증분입니다. **Export displayed CSV**는 현재
SQL 탭의 이미 반환된 표시 셀을 현재 검색·정렬 순서대로 저장합니다. 화면 밖의
일치 행도 포함하되 DB를 다시 조회하거나 추가 행·잘린 원문을 가져오지 않습니다.
결과가 있고 기존 검색·정렬 입력 검사를 통과하면 연결 없이 사용할 수 있고, 작업 중·
닫힌 창·결과 없음·입력 검사 실패에서는 시작하지 않습니다. 버튼 준비 상태와 별개로
결과 전체 형태·표시 문자열·CSV 용량을 첫 확인창 전에 다시 검증합니다. 유효한
검색 결과 0행은 헤더만 내보낼 수 있습니다.

UTF-8 BOM, 쉼표 구분, 모든 필드 따옴표 처리와 CRLF 줄 끝을 사용합니다.
JSON 문자열의 따옴표·`null`·타입 태그·제어 문자 이스케이프·잘림 표시를 유지합니다.
수식처럼 보이는 필드는 앞에 작은따옴표를 추가하고, 정확한 ASCII JSON 음수
숫자는 데이터 셀에만 예외를 둡니다. 모든 스프레드시트의 해석·재저장 안전성이나
원본 DB 값 복원을 보장하는 형식이 아닙니다.

표시/반환 행 수와 표시 형식의 한계를 먼저 확인하고, 해당할 때만 잘림 및
접두 문자 필드 수를 안내합니다. 이후 `.csv` 경로를 선택하고 기존 대상은 별도
덮어쓰기를 확인합니다. 대화상자 뒤 탭·결과·검색·정렬·작업/종료 상태가 바뀌면
파일 I/O 전에 중단합니다. SQL 본문·미저장 상태·SQL 파일 경로·바인딩·제한값·
결과·필터·AI 동의는 그대로 유지합니다.

반환 행 최대 200개·128컬럼이라는 기존 화면 한계에 별도로 출력 및 기존 대상의
원본 바이트에 16 MiB 제한을 적용합니다. 설정된 원천·감사·프로필·용어 사전·JAR와
모든 열린 SQL 파일 경로를 보호하고 링크·일반 파일이 아닌 대상·외부 변경 충돌을
거부합니다. 같은 디렉터리의 임시 파일을 완성한 뒤 교체하며 적대적인 파일시스템
교체나 네트워크 마운트에 대한 OS 수준의 보장은 하지 않습니다.

새 serializer/파일 검사, headless UI 검사와 실제 Tk SQLite/PostgreSQL smoke를
이 증분에 맞추어 추가했습니다. 로컬 검증 결과는 다음과 같습니다.

| 로컬 검사 | 결과와 범위 |
|---|---|
| 전체 Python 회귀 | **438개 중 425개 통과·13개 건너뜀·실패 0개**, 26.316초. 기존 Windows PowerShell 3개와 Java wire 10개가 환경 조건으로 건너뛰어짐 |
| Studio 선택 검사 | **200개 통과**. 기존 163개 + CSV helper 24개 + headless UI 13개 |
| CSV 표적 검사 | 새 helper/UI **37/37 통과**. 전체 및 Studio 선택과 겹치므로 합산하지 않음 |
| 구문·공백 검사 | Python 컴파일과 `git diff --check` 통과 |

현재 개발 환경에서 실제 Tk/live PostgreSQL을 실행하지 않았으며, 실행 성공은
아래 원격 근거에서 확인했습니다.

[PR #83](https://github.com/EricSeokgon/dbnavi/pull/83)의 정확한 기능 커밋
`8f6e53f3271b90f810000734e5de4766cb7c6ba5`에서 두 필수 push workflow와 PR
workflow가 모두 성공했습니다.

| 원격 근거 | 확인한 결과 |
|---|---|
| [Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216299) | Windows Studio **200/200 통과**, 32.860초, Tk 8.6. Linux 실제 Tk의 표시 CSV와 SQL 파일 경로 통과. Windows 모델/평가 도구 검사도 통과 |
| [Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48442216224) | 전체 **438개 중 435개 통과·Windows PowerShell 3개 건너뜀**, 21.057초. 실제 Tk 표시 CSV·SQL 파일의 합성 SQLite/PostgreSQL 경로와 기존 관리형 감사·성능·이력·합성 변경 경로 통과 |

같은 기능 커밋의 PR 실행도
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48442244706)와
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48442244727)에서
성공했습니다. 전체·선택 검사와 push/PR 반복 실행은 범위가 겹치므로 합산하지 않습니다.
이 링크는 명시한 기능 커밋의 근거이며 이후 문서 리비전이나 특정하지 않은 main
커밋의 성공을 주장하지 않습니다. 이전 SQL 파일의 401개 회귀·Windows 163개 및
성공한 CI도 CSV 검증 수나 결과로 대신 사용하지 않았습니다.

Windows CI 컨트롤러·headless 검사는 사용자 Windows의 실제 파일 선택창·화면 배율·
키보드 이동 전체를 수동 확인한 결과가 아닙니다. 소스 업데이트 패키지의 적용 검증도
제품 기능 CI와 별도로 관리합니다. 그 검증 범위를 릴리스·설치 프로그램이나 운영
데이터 전체의 내보내기 보장으로 확대하지 않습니다.
소스 `v0.5.0-alpha.8`과 Core Read `0.1.0-draft`는 유지하며 릴리스·태그를 생성하는
작업이 아닙니다.

### CSV 통합 기준

이후 [PR #83](https://github.com/EricSeokgon/dbnavi/pull/83)을 main
`90a5cfc86668c1126b1866dc5bc8541f8f3f9d06`에 통합하고, 해당 커밋의
[Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48443869123)와
[Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48443869051)
성공을 확인했습니다. Windows Studio 200/200, Java 환경 438개 중 435개 통과·
Windows 전용 3개 건너뜀 및 실제 Tk SQLite/PostgreSQL CSV 경로를 확인했습니다.
이 근거를 아래 새 Windows 포터블 빌드의 검증으로 대신 사용하지 않습니다.

## 9. 이번 증분: 시작 화면과 Windows 포터블

**상태: 구현·로컬 회귀 및 정확한 기능 커밋의 실제 Windows EXE·SQLite/PostgreSQL CI 검증 완료.**
[RFC-0033](rfcs/0033-studio-windows-portable.md) · [Windows 가이드](STUDIO_WINDOWS.ko.md)

새 시작 화면에서 기존 프로필 저장소를 열거나 새 파일을 명시적으로 만듭니다.
원천 DB·감사·모델을 자동 초기화하지 않습니다. GUI 표준 스트림이 없는 경우에도
도움말·오류를 처리하며, 별도 실행 환경 진단은 자신의 임시 합성 데이터와 새 JSON
보고서만 사용합니다.

Windows x64 폴더형 포터블은 SQLite 읽기 작업공간을 대상으로 합니다. 기존 JDBC
프로필은 표시·보존하고 수정·삭제·연결을 사전에 차단합니다. 소스 실행의 기존
SQLite/JDBC 지원은 유지합니다. 실제 EXE에서 시작·연결 관리·조회·SQL 파일·CSV를
검사하고, 테스트한 번들과 ZIP 파일 목록·해시가 일치하는지 확인합니다.

포터블 job은 기존 Reference workflow의 일부입니다. 성공한 정확한 커밋의 산출물만
완료 근거로 기록하며, 파일별 해시·빌드 출처·검증 보고서·라이선스를 동봉합니다.
이 범위는 설치/제거·코드 서명·ARM64·자동 업데이트·frozen PostgreSQL 검증과 구분합니다.

### 이번 변경의 로컬 검사

보완 후 전체 Python 회귀는 **501개 중 488개 통과·13개 건너뜀·실패 0개**, 20.330초입니다.
건너뛴 항목은 기존 Windows PowerShell 3개와 Java wire 10개입니다. 신규 검사는
시작 화면·프로필 범위 21개, 진단·보고서 20개, 빌드·manifest·아카이브 22개로
총 63개이며 위 전체 검사에 포함됩니다. Studio 선택 263개도 같은 전체 실행의
부분집합입니다. 실제 Tk와 frozen EXE의 성공 근거는
해당 플랫폼에서 실행한 CI로 따로 기록합니다.

첫 Windows CI에서 최종 링크 경로의 생성 거절, 임시 폴더의 8.3 별칭 비교,
fixture의 CRLF 변환 및 공식 Python 배포본의 결합 라이선스 구조를 확인해
보완했습니다. 프로필·보고서 생성은 `lstat()` 사전 확인과 배타적 생성을 함께
사용하며, Tcl/Tk 전체 고지는 설치본의 원문과 고정된 공식 참조 해시를 대조합니다.
검사를 건너뛰거나 파일 보존·원문 검증 조건을 완화하지 않았습니다.

### 정확한 기능 커밋과 산출물 검증

[PR #84](https://github.com/EricSeokgon/dbnavi/pull/84)의 기능 커밋
`38756c39f7f4d03ad672cb06a91ed080957f2cfd`를 기준으로 다음 결과를 확인했습니다.

| 근거 | 결과 |
|---|---|
| [Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48475979209) | Python 3.11/3.12/3.13, 실제 소스 Tk 시작·진단, Windows Studio **263개 중 262개 통과·1개 건너뜀**, 25.974초. 대소문자 충돌 디렉터리를 만들 수 없는 Windows 조건으로 1개가 제외되며 Linux에서는 실행됨. Windows 모델 도구 검사 통과 |
| 같은 workflow의 `studio-windows-portable` | 실제 windowed EXE, Python 없는 PATH·별도 CWD·공백/한글 경로, 시작/연결 관리자 창, 진단·조회·SQL·CSV, 기존 보고서 보존, 최종 ZIP 재추출·실행 모두 통과 |
| [Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48475979212) | 전체 **501개 중 498개 통과·Windows 전용 3개 건너뜀**, 22.564초. 실제 Tk SQLite/PostgreSQL SQL·CSV, 연결·감사·성능·이력·합성 변경 회귀 통과 |
| 같은 head의 [PR Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48475985135)·[PR Java](https://github.com/EricSeokgon/dbnavi/actions/runs/48475985192) | 두 workflow 성공. PR checkout의 출처는 그 실행의 실제 merge checkout으로 기록하며 push 산출물과 혼동하지 않음 |

이 기능 커밋의 [실제 ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48475979209/artifacts/16368460808)은
**14,251,319바이트·1008파일**, SHA-256
`da01243a2ad460c902304b26c5168fdba0b48557855a66e9b461939ecf233078`입니다.
내려받은 바이트가 CI SHA-256과 일치하고, manifest의 모든 파일 크기·해시,
동봉 검증 보고서, Tcl/Tk 원문 출처, x64 GUI PE 형식을 확인했습니다. 해당 frozen
환경은 Python 3.12.10, Tcl/Tk 8.6.15, SQLite 3.49.1입니다.

위 링크·해시는 검증한 기능 커밋에 귀속됩니다. 이후 문서 변경 및 통합 main은
각각의 정확한 커밋 CI와 별도 산출물 해시로 확인하며, 이전 빌드를 새 커밋의
산출물로 표시하지 않습니다. 사용자 장비의 네이티브 파일 선택·DPI·접근성과
실제 Ollama 품질 검증도 위 자동화 결과와 구분합니다.

## 10. 이번 증분: 키보드 탐색과 프로필 파일 선택

**상태: 구현·로컬 회귀 및 정확한 기능 커밋의 실제 Tk·Windows CI 검증 완료 (Unreleased).**
[RFC-0034](rfcs/0034-studio-keyboard-file-picker.md) · [Windows 가이드](STUDIO_WINDOWS.ko.md)

F6 / Shift+F6로 컨트롤 사이를 이동하고 Ctrl+F6 / Ctrl+Shift+F6로 작업공간 화면을
전환합니다. SQL 화면의 Ctrl+PageUp / Ctrl+PageDown은 기존 쿼리 탭 전환 경로를
사용하여 SQL·바인딩·제한값·결과·검색·정렬·미저장 상태를 보존합니다. 화면 전환
후 포커스를 보이는 탭 제목에 두며, 읽기 전용 검토 텍스트도 키보드로 접근합니다.
Keyboard (F1) 도움말과 각 창의 초기 포커스를 제공합니다.

프로필 Browse는 필드·엔진·포터블 범위·작업/종료 상태를 먼저 확인하고, 파일 선택
후와 경로 처리 후에 선택 프로필과 폼이 같은지 재검사합니다. 취소와 오래된 선택은
현재 폼을 보존하며 파일 선택 오류는 원본 예외 대신 고정 안내를 표시합니다.
선택은 미저장 필드만 바꾸고 저장·연결·조회·모델 전송을 시작하지 않습니다.

새 키보드 상태 검사, 프로필 picker 검사, 실제 Tk 키 이벤트 진단과 포터블 보고서
필수 항목 `tk_keyboard_navigation`을 추가했습니다. Windows 소스 CI와 frozen EXE
진단에서 같은 키 이벤트 경로를 확인하도록 구성합니다. 이전 501개 검사나 포터블
ZIP을 이 새 증분의 성공 근거로 대신하지 않습니다. 사용자 장비의 실제 키 입력,
네이티브 파일 선택창, 125%/150% 배율과 스크린리더 검증은 별도로 남겨 둡니다.

로컬 전체 회귀는 **528개 중 515개 통과·13개 환경 건너뜀·실패 0개**, 21.199초입니다.
추가 27개는 키보드 13개, 프로필 파일 선택 13개, 필수 키보드 진단 증적 1개이며
위 전체 검사에 포함됩니다. 로컬에는 화면 서버가 없어 실제 Tk 이벤트·frozen EXE
실행 근거는 해당 플랫폼의 CI로 확인합니다.

[PR #86](https://github.com/EricSeokgon/dbnavi/pull/86)의 기능 커밋
`c002693f197516fe9b7c307f6cf82a3446b8c02a`에서
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48492405725)가
통과했습니다. Python 3.11/3.12/3.13, Linux 실제 Tk, Windows Studio
**290개 중 289개 통과·기존 환경 조건 1개 건너뜀**(40.587초), Windows 소스의
실제 키 이벤트와 frozen EXE/ZIP 검사를 확인했습니다. frozen 보고서에는
`tk_keyboard_navigation`이 포함되며, 누락된 보고서는 빌드 검증에 통과하지 못합니다.

이 기능 커밋의 [검증 ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48492405725/artifacts/16374299354)은
**14,260,179바이트·1,008파일**, SHA-256
`43dd17050c9e01ca22109ba83fac50e58255f81f1946a9e201af144156b27108`입니다.
이는 해당 기능 커밋의 산출물이며, 이후 문서 커밋·main의 CI와 ZIP은 별도로
확인합니다. 파일별 manifest와 최종 아카이브 실행 검증은 CI 빌더가 수행했습니다.

## 11. 이번 증분: 글꼴 배율과 화면 안의 컨트롤 접근

**상태: 구현·로컬 회귀·정확한 기능 커밋의 CI 및 실제 Tk·Windows 소스/frozen·최종 ZIP 검증 완료 (Unreleased).**
[RFC-0035](rfcs/0035-studio-scaled-layout.md) · [Windows 가이드](STUDIO_WINDOWS.ko.md)

시작 화면, 연결 관리자의 오른쪽 입력 폼, 일반 읽기 작업공간에 배율 대응을
추가했습니다. 표의 고정 25픽셀 행 높이는 글꼴이 커질 때 부족할 수 있었고,
여러 작업 버튼을 한 줄에 배치한 화면과 긴 연결 폼은 작은 창에서 일부 조작부가
가려질 수 있었습니다. 이번 구현은 기존 Tk 배율과 실제 글꼴·컨트롤 크기를
사용하여 해당 영역을 배치합니다.

| 변경 | 동작과 적용 범위 |
|---|---|
| 글꼴에 맞춘 표 행 | 일반 Studio 전용 `Studio.Treeview` 스타일의 글꼴 linespace와 위아래 여백을 측정해 행 높이를 정합니다. 별도 합성 변경 창이 사용하는 전역 스타일은 바꾸지 않습니다. |
| 작업 버튼과 안내문 | `FlowRow`가 컨트롤의 실제 요청 크기에 따라 버튼·입력 그룹을 다음 줄로 옮깁니다. 가로로 늘어나는 안내·상태 문구는 할당된 너비에서 줄바꿈합니다. |
| 로컬 스크롤 | 시작 화면·연결 입력 폼·일반 작업공간의 각 화면에 `ScrollArea`를 적용합니다. 영역의 가로·세로 스크롤바와 포커스 진입 시 자동 위치 이동으로 컨트롤에 접근합니다. 기존 편집기·표의 스크롤바는 유지합니다. |
| 창 크기 | 현재 Tk 배율로 초기·최소 크기를 계산하고 Tk가 보고한 화면 크기 안으로 제한합니다. Windows 작업 표시줄을 제외한 실제 작업 영역이나 현재 모니터 위치를 탐지하는 기능은 아닙니다. |

크기 조절·포커스 이동은 입력값, 버튼 명령과 활성 상태를 바꾸지 않습니다.
SQL·바인딩·제한값·탭별 결과·검색·정렬·파일 경로·미저장 상태와 AI 동의·정확한
요청 검토를 보존합니다. RFC-0034의 F6·화면/쿼리 탭 이동과 일반 Tab 편집을
유지하며, SQL 파일과 표시 CSV의 기존 확인·보호·저장 조건도 그대로 적용합니다.
레이아웃 처리는 연결·조회·모델·접속 검사·저장·파일 선택을 시작하지 않습니다.
전역 마우스 휠 바인딩은 추가하지 않습니다.

### 합성 Tk 배율 진단과 검증 근거

소스와 frozen 내장 진단은 다음 세 검사를 모두 요구합니다. Windows 포터블
검증기는 한 항목이라도 빠진 보고서를 거절하며, 기존 `tk_keyboard_navigation`
검사도 계속 필수입니다.

| 필수 진단 이름 | 96 DPI 기준 배율 | Tk pixels/point 설정 |
|---|---:|---:|
| `tk_layout_100` | 100% · 96 DPI | `96/72` |
| `tk_layout_125` | 125% · 120 DPI | `120/72` |
| `tk_layout_150` | 150% · 144 DPI | `144/72` |

각 배율의 시작·연결 관리·작업공간은 **별도의 새 Tk root**에서 검사하고,
글꼴과 위젯을 만들기 전에 배율을 설정합니다. 초기 창 크기 제한을 확인한 뒤
진단 전용으로 물리 픽셀 클라이언트 크기를 제한합니다. 시작 창은 700×400과
620×360, 연결 관리자는 1000×660과 960×620, 작업공간은 1100×720과 1000×660을
상한으로 요청합니다. Windows를 포함해 창 관리자가 보고한 최대 크기가 더 작으면
그 크기로 제한하고 실제 크기가 일치하는지 확인합니다. 최대 크기를 늘리거나
컨트롤 가려짐 조건을 완화하지 않습니다. 이 진단 전용 크기 설정은 제품의 창
크기 정책에 적용하지 않습니다.

진단은 포커스 이동 후 주요 컨트롤 전체가 상위 스크롤·탭 영역에서 가려지지
않는지, 버튼이 요청한 크기를 확보했는지, 실제 표 행의 경계가 글꼴 linespace를
포함하는지 확인합니다. 자체 스크롤을 가진 큰 텍스트·표는 접근 가능한 표시
영역을 확인합니다. 전후 상태를 비교하고 원천·모델·접속 검사·저장·선택창
동작이 호출되면 실패하도록 구성합니다. 검사 종료 시 원래 Tk 배율을 복구하고
임시 창을 닫습니다.

새 headless 검사는 레이아웃 산술·줄바꿈·스크롤 범위·상태 보존·예약 작업 정리를
다룹니다. 로컬 전체 회귀는 **555개 중 542개 통과·13개 환경 건너뜀·실패 0개**,
22.028초입니다. 이 수치에 표적 검사 결과를 더하지 않습니다.

기능 커밋 [`be25e983fad5fa5a10df33a878b5b0f814734a7e`](https://github.com/EricSeokgon/dbnavi/commit/be25e983fad5fa5a10df33a878b5b0f814734a7e)의
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033083)와
[Java/PostgreSQL integration](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033293)이 모두 성공했습니다.

| 검사 | 해당 기능 커밋의 결과 |
|---|---|
| Windows Studio 회귀 | 317개 중 316개 통과·파일시스템 조건 1개 건너뜀. 43.411초 |
| Java 환경 전체 Python 회귀 | 555개 중 552개 통과·Windows 전용 3개 건너뜀. 20.728초 |
| 실제 소스 Tk | Linux·Windows의 키보드와 100%/125%/150% 배율 진단 통과. 기존 SQLite/PostgreSQL 탐색·SQL/CSV·AI·연결/감사·성능·이력·합성 변경 화면도 해당 workflow에서 통과 |
| frozen EXE·최종 ZIP | 실제 EXE와 재추출한 최종 ZIP의 필수 배율·키보드 진단 통과. checkout 밖의 공백·한글 경로, 별도 작업 디렉터리와 Python 명령이 없는 PATH 조건 확인 |

이 기능의 [검증 ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033083/artifacts/16384935229)은
**14,301,298바이트·1,008개 파일**이며 SHA-256은
`d137716ae1a40866e72e55f285acdd74e9b6a64739da8667a691ff3a5defe86b`입니다.
CI 빌더가 최종 ZIP을 재추출해 파일별 manifest를 대조하고 실제 EXE를 다시
실행했습니다. 빌드 로그의 소스 리비전·크기·해시와 GitHub 산출물 API가 일치합니다.
보관 만료는 **2026-12-24 17:36:52 KST**입니다. 이 근거와 다운로드는 해당 기능
커밋에 귀속되며, 이후 문서 커밋·main·새 ZIP은 각각의 CI와 해시로 확인합니다.
**9·10절의 기존 ZIP·해시는 각각 이전 포터블·키보드 변경의 산출물이며,
RFC-0035 배율 대응이 포함된 새 빌드가 아닙니다.**

제품 코드는 Tk 배율을 읽기만 하며 OS DPI 설정이나 프로세스 DPI 인식 수준을
바꾸지 않습니다. 합성 100%/125%/150% 진단은 실제 Windows 표시 설정 변경이나
배율이 다른 모니터 사이의 창 이동을 검증한 결과가 아닙니다. 사용자 장비의
해당 동작, 네이티브 파일 선택창과 스크린리더 확인은 별도입니다. **ERD 캔버스
카드의 글꼴 배치와 별도 합성 변경 운영자 창은 이번 범위에서 제외**하며,
일반 ERD의 관계 표와 탐색 컨트롤은 포함합니다.

## 12. 포터블 외부 Java/PostgreSQL — RFC-0036

**상태: 구현, 정확한 기능 커밋의 실제 Windows 포터블/PostgreSQL 및 전체 CI 검증 완료.**
[설계](rfcs/0036-studio-portable-jdbc.md)의 기반은 PR #87을 통합한 main
`8916e39086e262c32dd15af527a3a6122ad0634b`입니다. 제품·명세 버전은 유지합니다.

JDBC 프로필에 선택적인 `java_executable` 경로와 Browse를 추가합니다. 항목을
생략한 기존 프로필은 외부 PATH의 Java를 사용하며 저장 형식을 자동 변경하지
않습니다. 실행 파일은 프로필·감사 파일과 분리하고 SQL/CSV 저장의 보호 대상에
포함합니다. 비밀번호는 검사·열기마다 요청하고 프로필에 저장하지 않습니다.

frozen Windows는 번들 PATH를 자식 환경에서 제거하고 외부 native EXE의 절대
경로를 확정합니다. Java를 생성할 때만 번들 DLL 디렉터리를 잠시 해제하고
자식 응답을 기다리기 전에 원래 값을 복원합니다. 잠금은 DBNavi의 Java 생성
경로끼리 동기화하며, 다른 스레드의 무관한 native DLL 로딩을 통제하지 않습니다.
소스 실행의 기존 전송 경로와 프로필별 reader 환경 분리는 유지합니다.

SQLite의 기존 `--check-runtime`은 Java·모델을 호출하지 않습니다. 별도의
`--check-jdbc-runtime REPORT --jdbc-check-config CONFIG`는 명시한 폐기용
loopback fixture에서 실제 Tk 프로필 저장·검사·열기, 메타데이터, 제한된 바인딩
조회, 범위 거부, 비공개 로컬 감사·이력·통계, 종료와 환경 보존을 검사합니다.
설정·보고서는 제한된 JSON이며 비밀번호는 전용 환경 변수로만 전달합니다.

Windows CI는 기존 설치 서비스와 분리한 새 PostgreSQL 17 임시 클러스터,
외부 Java 21과 SHA-256을 고정한 pgJDBC 42.7.15를 사용합니다. 영문·공백 경로의
외부 Java/JAR와 checkout 밖의 한글·공백 경로 포터블 EXE로 검사하며 최종 ZIP을 다시 풀어
두 진단을 재실행해야 업로드합니다. 설정·EXE/JAR·번들 파일과 기존 보고서를
보존하는지도 확인합니다. Java/JAR·DB·비밀번호·모델은 ZIP에 포함하지 않습니다.

초기 실제 Windows 실행에서 Java 자체의 한글 설치 경로 DLL 로딩 실패와
한글 JAR 클래스 경로의 `jdbc_java_main_class_unavailable`을 확인했습니다.
Java 21 Windows 실행기는 인자를 시스템 코드 페이지로 변환하므로, 외부
Java/JAR 경로는 해당 문자 집합에서 표현 가능해야 합니다. 호환성을 위해
영문 경로를 권장하며 공백은 허용합니다. 앱·설정·프로필·감사·SQL/CSV의 한글
경로 검사는 유지합니다. OS 문자 설정이나 Java 바이너리를 변경하지 않습니다.
진단은 실행 실패·클래스 로딩·Wire 응답을 고정 분류로만 보고하며 원본 예외,
표준 오류, 명령, 비밀번호나 SQL을 보고서에 추가하지 않습니다.

기능 커밋 [`42ba4b021be3d2bcdd12b23d912d809733e81338`](https://github.com/EricSeokgon/dbnavi/commit/42ba4b021be3d2bcdd12b23d912d809733e81338)의
[Reference conformance](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121)와
[Java/PostgreSQL integration](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833126)이 모두 성공했습니다.
동일한 head의 [PR Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48535846571)와
[PR Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48535846684)도 통과했습니다.
변경 검토는 [PR #88](https://github.com/EricSeokgon/dbnavi/pull/88)에 있습니다.

| 검사 | 해당 기능 커밋의 결과 |
|---|---|
| Windows Studio 회귀 | 361개 중 359개 통과·2개 건너뜀, 33.953초. POSIX 실행 권한·대소문자 구분 디렉터리는 Linux 검사에서 확인 |
| Java 환경 전체 회귀 | 599개 중 594개 통과·Windows 전용 5개 건너뜀, 23.333초 |
| 실제 Tk·기존 연동 | Linux/Windows 소스 화면, 키보드·100/125/150% 배율, SQLite/PostgreSQL SQL/CSV·AI·감사·성능·이력·별도 합성 변경 통과 |
| 실제 frozen JDBC | 프로필 저장·검사·열기, 메타데이터, 바인딩 조회·행 제한, 허용 범위 거부, 감사·이력·통계·종료·환경 보존 등 11개 필수 검사 통과 |
| 최종 ZIP | 실제 EXE와 최종 ZIP 재추출 후 SQLite 13개·JDBC 11개 검사 통과. 최종 검증 12개, 파일별 manifest·설정·외부 의존성 보존, 임시 PostgreSQL 정상 종료 |

[검증 ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121/artifacts/16401445326)은
**14,325,960바이트·1,008개 파일**이며 SHA-256은
`0fee245a69731d87c70018feeb6aca6a50673e8782997382ec0d00219d08e393`입니다.
빌드 로그와 산출물 API의 소스 SHA·크기·digest가 일치합니다. 보관 만료는
**2026-12-24 20:30:40 KST**입니다. 실제 EXE 런타임은 Python 3.12.10 64비트,
Tcl/Tk 8.6.15, SQLite 3.49.1이며 검증 scope는 `sqlite_jdbc_external_portable`입니다.
이 근거는 해당 기능 커밋에 귀속됩니다. 이후 문서·main 커밋은 각각의 CI와
산출물로 확인하며 **9~11절의 이전 SQLite ZIP은 이 증분의 JDBC 근거가 아닙니다.**

로컬 전체 회귀는 **599개 중 584개 통과·15개 환경 건너뜀·실패 0개**,
22.236초입니다. 새 44개 검사는 외부 실행 14개, JDBC 진단 18개, 포터블 통합
8개, Windows fixture 2개와 프로필·런처 각 1개입니다. 15개 건너뜀에는 기존
환경 검사 13개와 새 Windows 전용 2개가 포함됩니다. 이 로컬 수치는 실제
Windows/native API·Tk/PostgreSQL 실행 결과를 대신하지 않습니다.

## 13. 연결 입력 준비와 오류 안내 — RFC-0037

**상태: 구현·로컬 회귀 및 정확한 기능 커밋의 네 가지 필수 CI·실제 포터블 검증 완료.**
2026-12-11의 기반은 [PR #88](https://github.com/EricSeokgon/dbnavi/pull/88)을 통합한
main `86ed45c43219ed54ee81abaebbd582d6ab6a4013`입니다.
[설계](rfcs/0037-studio-connection-guidance.md)는 제품 버전·프로필 형식·Core Read 계약을 유지합니다.

- 입력할 때 공유 문법 검사로 고정된 필드 안내를 표시합니다. 경로 해석·파일 검사,
  저장소·Java·원천·모델 호출은 하지 않습니다. 실제 검사는 명시적 Save/Test/Open에 남습니다.
- 유효한 초안만 Save를 허용하고, 저장된 설정과 같을 때만 Test/Open을 활성화합니다.
  Delete는 저장 프로필에 대한 별도 동작이며 잘못된 미저장 초안에 막히지 않습니다.
- 준비 안내와 연결 결과를 분리해 입력 편집이 완료·실패 상태를 지우지 않도록 합니다.
  연결 오류에는 SQL 편집 문구 대신 해당 작업의 고정 점검 안내를 사용합니다.
- 비밀번호·삭제 확인창 전후의 선택·입력·지원 범위·창 상태와 저장 revision을 재확인합니다.
  편집 후 원복, 중복 확인창, 변경된 프로필을 통한 작업 시작을 거부합니다.
- 완료 콜백을 등록한 후 연결 worker를 시작합니다. 등록 실패 시 worker를 시작하지 않으며,
  worker 시작 실패 시 등록한 콜백을 취소합니다.

새 검사는 입력 문법·오류 안내 14개, Tcl 변수·임시 저장소를 사용하는 관리자 동작 20개로
총 34개입니다. 로컬 전체 회귀는 **633개 중 618개 통과·15개 환경 건너뜀·실패 0개**,
20.926초입니다. 새 검사 수를 전체 결과에 더하지 않습니다. 실제 SQLite/JDBC
화면 및 포터블 진단에는 기존 단계 안에 준비 안내·버튼 상태·오류/완료 상태 보존 검사를
추가합니다. 기존 SQLite 13개·JDBC 11개 보고서 이름과 최종 ZIP 검사 계약을 변경하지 않습니다.
입력 준비는 파일 존재·JAR 내용·Java 버전·인증 성공을 보장하지 않으며, 사용자 Windows의
네이티브 대화상자·실제 OS DPI·모델 품질 평가는 별도입니다. 12절의 RFC-0036 ZIP은 이
새 안내의 실행 검증 근거가 아닙니다.

기능 커밋 [`f1ee4f8183b9349328fd9a7f853ecd0a64455a2a`](https://github.com/EricSeokgon/dbnavi/commit/f1ee4f8183b9349328fd9a7f853ecd0a64455a2a)은
[PR #91](https://github.com/EricSeokgon/dbnavi/pull/91)에서 검토하며,
[push Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803)와
[PR Reference](https://github.com/EricSeokgon/dbnavi/actions/runs/48772285509)가 모두 통과했습니다.
같은 head의 [push Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281570)과
[PR Java/PostgreSQL](https://github.com/EricSeokgon/dbnavi/actions/runs/48772285798)도 모두 통과했습니다.

| 검사 | 해당 기능 커밋의 결과 |
|---|---|
| Windows Studio 회귀 | 395개 중 393개 통과·2개 플랫폼 건너뜀, 39.631초 |
| Java 환경 전체 회귀 | 633개 중 628개 통과·Windows 전용 5개 건너뜀, 23.793초. 별도 PostgreSQL 변경 적용 9/9 통과, 79.175초 |
| 실제 Tk | Linux 화면, Windows 소스 시작·프로필 관리·읽기·SQL/CSV·키보드·100/125/150% 배율 검사 통과 |
| 실제 PostgreSQL 연동 | JDBC/MCP 및 Tk SQLite/PostgreSQL 탐색·SQL/CSV·AI·연결 준비/감사·성능·이력·합성 변경 경로 통과 |
| 실제 frozen EXE·최종 ZIP | SQLite 13개·JDBC 11개 기존 단계에 새 준비 안내·버튼 차단 검사를 포함해 통과. 최종 ZIP 12개 검증과 소유한 임시 PostgreSQL 종료 확인 |

[새 기능 ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/artifacts/16517338935)은
**14,336,712바이트·1,008개 파일**이며 SHA-256은
`7576ae6f78799dd144cf33c0836722d55a9f68178cb68d4e85b17cbe6f65373c`입니다.
보관 만료는 **2026-12-25 20:23:08 KST**이고, 빌드 보고서의 소스·크기·SHA-256이
산출물 API와 일치합니다. scope는 `sqlite_jdbc_external_portable`이며 실제 런타임은
Python 3.12.10 x64, Tcl/Tk 8.6.15, SQLite 3.49.1입니다. 이후 문서·main 커밋은 각자의
CI와 산출물로 확인하며, 이 기능 ZIP의 해시를 다른 빌드에 재사용하지 않습니다.

## 14. 후속 후보

1. **개발 기준점과 배포 준비:** 검증된 로컬 변경·문서·결과를 정리하고,
   원격 반영 시 해당 커밋의 필수 CI를 확인합니다. 현재 릴리스 workflow는
   main의 정확한 커밋에 대한 Python/Studio 및 Java/PostgreSQL CI 성공을
   요구합니다. Windows 설치 패키지는 별도 구현 범위입니다.
2. **Windows 수동 사용성:** RFC-0035의 합성 Tk 100%/125%/150% 검사는 실제
   소스/frozen CI에서 확인했습니다. 사용자 장비의 OS 배율 변경·모니터 간
   이동·접근성·실제 키 입력·네이티브 파일 선택창은 별도로 확인합니다.
3. **추가 원천 환경:** PostgreSQL 감사 연결은 위 통합 검증으로 확인하며,
   사용자 Windows의 해당 조합과 실제 모델의 PostgreSQL 평가는 별도입니다.
   현재 모델 평가 도구는 합성 SQLite 전용입니다. SQL 파일은 RFC-0031로
   통합 검증했으며 표시 CSV도 RFC-0032 기능 커밋의 CI에서 검증했습니다. DB 전체·원본 값
   내보내기와 자동 세션 복원은 이번 범위에 포함하지 않습니다.

독립 승인 인증, 운영 DB 쓰기, 폭넓은 모델 품질 검증은 위 화면 검증 및
프로필 감사 설정과 분리하여 다룹니다. 부모 이슈 #9와 #24를 자동 완료 처리하지 않습니다.
