# Studio 통합 검증 기준과 실행 환경

이 문서는 최근 모델 설정·입력 준비 안내·프로필 감사 보완과 실제
PostgreSQL 감사 연결을 검증하는 기준입니다. 제품·Core Read 버전은 바꾸지
않습니다. 이미 제공된 사용자 Windows SQLite 결과와 새 CI 실행 결과를
구분해 기록합니다. [현재 기능 및 기존 근거](STUDIO_STATUS.ko.md)

## 1. 정확한 소스와 CI 연결

검토할 커밋을 고정하고 다음 두 workflow 결과를 확인합니다.

| Workflow | 확인할 범위 |
|---|---|
| Reference conformance | Python 3.11/3.12/3.13 전체 회귀, Linux 실제 Tk SQLite, Windows Studio 컨트롤러·Tk 사용 가능 여부·모의 HTTP 및 PowerShell 도구 검사 |
| Java Core and PostgreSQL integration | Java 21·PostgreSQL 16, 교차 언어 회귀, 실제 JDBC/MCP, 실제 Tk SQLite/PostgreSQL, 합성 변경·증적 |

확인할 항목은 workflow의 이름, head commit, event(push 또는 pull_request),
conclusion, 실제 해당 단계의 성공입니다. PR의 통합 커밋 검사는 브랜치의 push
검사와 구분하고, main 병합 후에는 그 main 커밋의 push 결과를 확인합니다.
이전 커밋의 성공이나 건너뛴 검사로 새 변경을 완료 처리하지 않습니다.

릴리스는 [버전 정책](VERSIONING.md)에 따라 별도로 판단합니다. 위 검사가
성공해도 자동으로 태그·프리릴리스·Windows 설치 파일을 생성하지 않습니다.

## 2. 로컬 Python 회귀

저장소 루트에서 실행합니다. JSON Schema 검증 의존성은 `.[test]`에 있습니다.

```powershell
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw 'Python regression failed.' }
```

전체 개수, 통과, 건너뜀, 실패를 구분합니다. Windows PowerShell 또는 Java wire
JAR가 없어서 건너뛴 검사는 해당 환경에서 실행되는 CI 근거로 보완합니다.
화면 없는 환경의 Tcl/컨트롤러 검사는 실제 Tk 창 실행과 다릅니다.

## 3. 실제 Tk SQLite 연결·감사 검사

Python/Tk와 데스크톱 세션이 있는 Windows에서 다음을 실행합니다.

```powershell
python -m scripts.verify_studio_connections
if ($LASTEXITCODE -ne 0) { throw 'Studio SQLite connection/audit smoke failed.' }
```

Linux CI에서는 `xvfb-run -a /usr/bin/python3 -m scripts.verify_studio_connections`
명령을 사용합니다. 스크립트가 임시 합성 SQLite 원천·프로필·감사 파일을 만들고
정리합니다. 사용자의 기존 원천·프로필을 열어 검사하지 않습니다. 실제 창은
사용하지만 비밀번호·파일 선택 응답은 자동화되어 있으므로 수동 사용성 검사를
대신하지 않습니다.

사용자가 이미 이 범위를 통과했다면 환경 변화나 관련 결함이 없는 한 같은
검사를 반복할 필요는 없습니다.

## 4. 실제 PostgreSQL 관리형 감사 연결

### 준비 환경

기존 [Java CI](../.github/workflows/java-ci.yml)는 아래 환경을 준비합니다.

- Java 21과 빌드한 `java-core/build/dbnavi-wire.jar`.
- 운영자가 제공하는 PostgreSQL JDBC 드라이버와 `PGJDBC_JAR` 경로.
- `java-core/sql/demo.sql`로 초기화한 **폐기 가능한 로컬 PostgreSQL 16 합성 DB**.
- `DBNAVI_JDBC_URL`, `DBNAVI_DB_USER`, `DBNAVI_DB_PASSWORD`, `DBNAVI_DB_SCHEMA`.
- Tk와 디스플레이. Linux에서는 Xvfb를 사용합니다.

초기화 SQL은 전용 역할·스키마와 데이터베이스 권한을 설정하므로 기존 업무 DB에
실행하지 않습니다. 준비 방법은 [Java 가이드](../java-core/README.md)를 따릅니다.
비밀번호는 로컬 실행 환경으로 제공하고 저장소·명령 예시·결과 보고서에 넣지 않습니다.

### 실행

준비된 Windows 데스크톱에서는 다음을 실행합니다.

```powershell
python -m scripts.verify_studio_connections --postgres
if ($LASTEXITCODE -ne 0) { throw 'Studio PostgreSQL connection/audit smoke failed.' }
```

기존 Java CI의 명령은 다음과 같습니다.

```bash
xvfb-run -a /usr/bin/python3 -m scripts.verify_studio_connections --postgres
```

`--postgres`는 SQLite 검사를 먼저 실행한 뒤 PostgreSQL 경로도 확인합니다.
PostgreSQL 데이터베이스는 위에서 준비한 전용 fixture를 사용하고, 프로필과 감사
파일은 임시 경로에 별도로 만듭니다. 실제 모델을 호출하지 않습니다.

### 완료 조건

| 단계 | 필요한 결과 |
|---|---|
| 감사 프로필 저장·Test·Open | 지정한 별도 감사 파일 사용, metadata probe의 이벤트·파일 불변, History/통계 활성, Explain의 독립 opt-in 유지 |
| 실제 바인딩 조회 | 기존 PostgreSQL fixture의 Grid 값과 제한, 성공 감사 이벤트 |
| 정책 거절 | 허용하지 않은 조회의 backend 거절과 `denied` 이벤트 |
| History·통계 | 성공/거절 기록, 파일 전체 scope, read/Explain 집계 분리, 조회 자체는 새 감사 이벤트를 만들지 않음 |
| 저장 내용 | 감사 레코드·파일에 SQL 원문·바인딩·결과 행·비밀번호를 추가하지 않음 |
| 연결 해제·비감사 전환 | 이전 클라이언트·이력 해제, 새 SQL·바인딩·결과 상태, History/통계 비활성, 비감사 조회 후에도 이전 감사 파일 불변 |
| 원천 확인 | 기존 orders fixture의 행과 큰 정수 값을 재조회해 보존 확인 |
| 잘못된 감사 파일 | 없거나 손상된 파일의 Test/Open 실패, workspace 없음, JDBC backend 구성 전 거절, 새 감사 파일 자동 생성·기존 파일 변경 없음 |

잘못된 감사 파일의 경우에도 GUI의 암호 입력창은 감사 파일 검사보다 먼저 열릴
수 있습니다. 완료 조건은 암호 입력창 0회가 아니라 **원천 구성·dispatch 전에
거절되고 감사 없는 세션으로 대체되지 않는 것**입니다.

이 검사는 PostgreSQL에서 감사 연결의 실제 동작을 입증합니다. 실제 Qwen 모델
정확도나 사용자 Windows PostgreSQL 화면 검증은 각 환경의 별도 근거가 필요합니다.

## 5. 실제 모델 평가와 분리

현재 `scripts/evaluate_local_model.py`의 고정 평가 fixture는 SQLite 전용입니다.
이 도구에 `--postgres`를 추가해 실행할 수는 없습니다. 실제 모델의 PostgreSQL
평가에는 별도 fixture·기대 계획/결과·JDBC 실행 연결이 먼저 필요합니다.

기존 SQLite 30개 평가와 사용자 Studio의 실제 모델 조회 근거는
[모델 평가 가이드](LOCAL_MODEL_VALIDATION.ko.md)와 [개발 현황](STUDIO_STATUS.ko.md)에
기록했습니다. 모의 HTTP·모의 모델의 소프트웨어 검사와 실제 모델의 의미·결과
정확도, 모델 호출 시간과 DB 조회 시간은 각각 구분합니다.
