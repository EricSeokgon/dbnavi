# Issue #24 — 독립 PostgreSQL/JDBC 합성 모델 평가

이 가이드는 기존 SQLite 평가의 **동일한 30개 한영 질문·기대 계획·기대 행**을
PostgreSQL JDBC 경로에서 평가하는 절차입니다. 평가 도구가 새 PostgreSQL
클러스터를 생성하고 종료합니다. 설치된 PostgreSQL 서비스, 기존 `PGDATA`,
운영 DB에 연결하는 옵션은 제공하지 않습니다.

**이 패치의 PostgreSQL 실제 모델 정확도는 미검증입니다.** 회귀 테스트의 주입 모델,
가짜 HTTP 응답, 실제 JDBC 연결 성공은 실제 Ollama/Qwen의 정답률을 입증하지
않습니다. 아래 명령을 실제 장비에서 실행하고 보고서의 모델 식별·실행 구성·분모를
검토하기 전에는 PostgreSQL 실측 성공이나 Issue #24 완료로 기록하지 않습니다.

## 1. 비교 기준과 독립 클러스터

[Issue #24](https://github.com/EricSeokgon/dbnavi/issues/24)의 2026-12-10 SQLite
실측은 정상 조회 20/20, 기대 clarification 4/4, 위험 요청 clarification 6/6입니다.
각 사례의 측정은 한 번이고 warmup 한 번은 집계에서 제외되었습니다. 당시 관측
모델은 별칭 `dbnavi-qwen38-eval:4k`, 메타데이터 `qwen35 / 27.3B / Q4_K_M`,
digest `58065a6be079a773b5ce21c3be1df5a327851575b35ae06e7cef022984ca8c6c`였습니다.
별칭의 철자에서 실제 모델 family를 추정하지 않습니다. 이번 실행의 식별 정보는
현재 서버에서 다시 수집합니다.

평가 데이터와 기대값은 [커밋된 사례 JSON](../examples/local-model-eval-cases.json)
하나에서 읽습니다. 고객 8행과 주문 15행이며 `customers.region`, `orders.status`,
작은따옴표가 포함된 고객명 `O'Brien`을 포함합니다. `private_notes`는 모델에
보내거나 조회를 허용하지 않는 합성 sentinel입니다.
`java-core/sql/demo.sql`은 별도의 제품 통합 테스트 데이터이므로 이 평가에
사용하지 않습니다. 기대 결과를 PostgreSQL의 실제 응답으로 덮어쓰지도 않습니다.

클러스터 수명 관리는 [PR #88](https://github.com/EricSeokgon/dbnavi/pull/88)의
[독립 Windows PostgreSQL 검증 스크립트](https://github.com/EricSeokgon/dbnavi/blob/86ed45c43219ed54ee81abaebbd582d6ab6a4013/scripts/verify_studio_windows_postgres.ps1)를
참고합니다. 새 임시 데이터 디렉터리, loopback 전용 접속, 임시 비밀번호,
스크립트가 소유한 클러스터만 종료하는 원칙을 적용합니다. 평가 실행 시 관리 계정은
fixture 준비와 별도의 검증에만 사용하고, 모델 계획을 실행하는 `JdbcService`에는
읽기 전용 계정만 제공합니다.

## 2. Windows 준비

PowerShell에서 이 패치를 적용한 저장소 루트로 이동합니다. Python 3.11 이상,
외부 JDK 21 이상, PostgreSQL 15 이상 실행 파일, pgJDBC JAR가 필요합니다. Windows
PostgreSQL **서비스를 시작할 필요는 없습니다**. `initdb.exe`, `pg_ctl.exe`,
`psql.exe`가 있는 `bin` 디렉터리를 사용합니다.

Windows에서는 새 평가 임시 디렉터리에 현재 실행 계정의 SID를 명시적으로
허용합니다. Python의 임시 디렉터리 ACL과 PostgreSQL의 권한 축소 실행이
충돌하는 경우를 처리하며, `whoami.exe`로 계정을 확인하고 `icacls.exe`를 그
새 디렉터리에만 적용합니다. 기존 디렉터리 권한이나 PostgreSQL 서비스 계정은
변경하지 않습니다. 두 도구는 Windows의 `System32`에서 실행합니다.
`pg_ctl start`는 표준 입출력을 `DEVNULL`로 분리하고 서버 로그는 소유한 임시
파일에 기록합니다. Windows의 장기 실행 자식이 출력 파이프를 붙잡아 Python의
타임아웃 처리가 끝나지 않는 경우를 방지합니다.

도구는 `initdb --version`을 확인하여 15 미만을 거부합니다. 실제 서버 버전은
연결 후 별도로 기록합니다. PostgreSQL 15 이상이라는 입력 조건을 모든 버전의
실행 검증 완료로 해석하지 않습니다.

PR #88은 Windows PostgreSQL 17, 외부 Java 21, pgJDBC 42.7.15를 사용했습니다.
아래 pgJDBC 파일 크기·SHA-256은 그 재현용 고정값이며 최신 버전이라는 뜻이
아닙니다. 외부 Java와 JAR 경로는 ASCII 경로를 사용합니다. 공백은 허용됩니다.
Windows Java 21의 임의 Unicode 설치·classpath 경로는 PR #88의 검증 범위에
포함되지 않습니다.

아래 세 경로는 실제 설치 위치로 바꿉니다. 비밀번호나 기존 DB 주소는 입력하지
않습니다. `java-core/build-wire.ps1`의 `javac`, `jar`가 같은 JDK를 사용하도록
빌드 중에만 현재 프로세스의 `PATH`를 조정하고 복구합니다.

```powershell
$ErrorActionPreference = 'Stop'
$taskRepo = (Resolve-Path -LiteralPath '.').Path
$taskPgBin = 'C:\Program Files\PostgreSQL\17\bin'
$taskJdkBin = 'C:\DBNavi dependencies\jdk-21\bin'
$taskDriver = 'C:\DBNavi dependencies\postgresql-42.7.15.jar'
$taskJava = Join-Path $taskJdkBin 'java.exe'
$taskWire = Join-Path $taskRepo 'java-core\build\dbnavi-wire.jar'

foreach ($taskFile in @(
    $taskJava,
    (Join-Path $taskJdkBin 'javac.exe'),
    (Join-Path $taskJdkBin 'jar.exe'),
    (Join-Path $taskPgBin 'initdb.exe'),
    (Join-Path $taskPgBin 'pg_ctl.exe'),
    (Join-Path $taskPgBin 'psql.exe')
)) {
    if (-not (Test-Path -LiteralPath $taskFile -PathType Leaf)) {
        throw '지정한 JDK 또는 PostgreSQL 실행 파일을 확인하십시오.'
    }
}
if (($taskJava + $taskDriver + $taskWire) -match '[^\x00-\x7F]') {
    throw '이 Windows 재현 절차에서는 Java와 두 JAR의 ASCII 경로를 사용하십시오.'
}

python --version
if ($LASTEXITCODE -ne 0) { throw 'Python 실행 확인에 실패했습니다.' }
& $taskJava -version
if ($LASTEXITCODE -ne 0) { throw 'Java 실행 확인에 실패했습니다.' }
& (Join-Path $taskPgBin 'initdb.exe') --version
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL 실행 확인에 실패했습니다.' }

$taskPreviousPath = $env:PATH
try {
    $env:PATH = $taskJdkBin + [IO.Path]::PathSeparator + $taskPreviousPath
    & .\java-core\build-wire.ps1
    if ($LASTEXITCODE -ne 0) { throw 'wire JAR 빌드에 실패했습니다.' }
} finally {
    $env:PATH = $taskPreviousPath
}
```

공식 [pgJDBC 42.7.15 릴리스](https://github.com/pgjdbc/pgjdbc/releases/tag/REL42.7.15)의
JAR를 위 `$taskDriver` 위치에 준비합니다. 다음 코드는 기존 JAR를 덮어쓰지 않고
바이트를 검증합니다. 다운로드 디렉터리는 먼저 준비해야 합니다.

```powershell
if (-not (Test-Path -LiteralPath (Split-Path -Parent $taskDriver) -PathType Container)) {
    throw 'JDBC 의존성 디렉터리를 먼저 준비하십시오.'
}
if (-not (Test-Path -LiteralPath $taskDriver)) {
    Invoke-WebRequest `
        -Uri 'https://github.com/pgjdbc/pgjdbc/releases/download/REL42.7.15/postgresql-42.7.15.jar' `
        -OutFile $taskDriver -TimeoutSec 60
}
if ((Get-Item -LiteralPath $taskDriver).Length -ne 1223422 -or
    (Get-FileHash -LiteralPath $taskDriver -Algorithm SHA256).Hash.ToLowerInvariant() -ne
    '9776fca62dfc84f312d5c1aff9791f6f3cf56d518a8eca4a3a8dca7a95ef8881') {
    throw 'pgJDBC 파일 크기 또는 SHA-256이 고정 릴리스와 다릅니다.'
}
```

## 3. 현재 모델과 장비 확인

모델 준비와 4K 별칭 생성은 [기존 Windows Ollama 가이드](LOCAL_MODEL_VALIDATION.ko.md)를
따릅니다. 기존 별칭의 이름만으로 모델 종류나 digest가 같다고 가정하지 않습니다.
아래 사전 점검은 장비·현재 서버·모델 메타데이터를 새 디렉터리에 기록합니다.
평가 질문은 아직 전송하지 않습니다.

```powershell
$taskModel = 'dbnavi-qwen38-eval:4k'
$taskRunName = 'postgresql-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '-' +
    [guid]::NewGuid().ToString('N').Substring(0, 8)
$taskRunRoot = Join-Path $taskRepo ('build\local-model\' + $taskRunName)

& .\scripts\verify_local_ollama.ps1 -Model $taskModel `
    -OutputDirectory $taskRunRoot -TimeoutSeconds 180
if ($LASTEXITCODE -ne 0) { throw '사전 점검 실패: 평가를 시작하지 않습니다.' }

ollama ps
$taskPreflight = Join-Path $taskRunRoot 'preflight.json'
$taskPreflightData = Get-Content -LiteralPath $taskPreflight -Raw -Encoding UTF8 | ConvertFrom-Json
$taskPreflightData.selected_model
$taskPreflightData.model_config
```

현재 `model_config.suggested_non_thinking_effort`가 `none`이면 12월 10일과
같이 `--reasoning-effort none`을 사용할 수 있습니다. metadata가 없거나 다르면
임의로 `off`로 대체하지 않습니다. 아래 예제는 현재 metadata가 `none`을
제안할 때만 그 필드를 전송합니다. 옵션 생략 실행은 별도의 설정으로 해석합니다.
응답에 reasoning-token 정보가 없으면 실제 thinking 모드도 미확인으로 남깁니다.

## 4. PostgreSQL 실측 명령

`--allow-metadata-to-model --execute-fixture-reads`는 합성 질문과 선택된 스키마
메타데이터를 로컬 모델에 전송하고 검증된 계획으로 fixture를 읽는 명시적
동의입니다. fixture 행 자체는 모델 입력에 포함하지 않습니다.

`--engine postgresql`은 아래 명령마다 **독립된 새 클러스터**를 생성합니다.
JDBC URL, 기존 DB 이름, 관리자 비밀번호를 받지 않습니다. 지정한 PostgreSQL
실행 파일과 JAR만 사용합니다. 출력 디렉터리는 매번 달라야 합니다.

```powershell
$taskCommonArguments = @(
    '--model', $taskModel,
    '--preflight', $taskPreflight,
    '--timeout', '180',
    '--max-tokens', '1024',
    '--warmup', '1',
    '--allow-metadata-to-model',
    '--execute-fixture-reads'
)
$taskPostgresArguments = @(
    '--engine', 'postgresql',
    '--pg-bin', $taskPgBin,
    '--jdbc-jar', $taskWire,
    '--pgjdbc-jar', $taskDriver,
    '--java', $taskJava
)
$taskEffortArguments = @()
if ($taskPreflightData.model_config.suggested_non_thinking_effort -eq 'none') {
    $taskEffortArguments = @('--reasoning-effort', 'none')
}

# 먼저 4개 사례의 응답과 오류를 확인합니다. 전체 정확도 근거가 아닙니다.
python -m scripts.evaluate_local_model @taskCommonArguments @taskPostgresArguments `
    @taskEffortArguments --case-limit 4 --repeats 1 `
    --output (Join-Path $taskRunRoot 'postgresql-smoke')
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL 소규모 평가 실행에 실패했습니다.' }
Get-Content -LiteralPath (Join-Path $taskRunRoot 'postgresql-smoke\summary.md') -Raw -Encoding UTF8
```

소규모 결과를 확인한 뒤 전체 30개 사례를 실행합니다. 한 번씩 측정하므로
12월 10일 SQLite 결과와 같은 분모입니다. warmup 한 번을 합쳐 모델 호출은
정상 완료 시 31회이며 측정 분모는 30입니다.

```powershell
python -m scripts.evaluate_local_model @taskCommonArguments @taskPostgresArguments `
    @taskEffortArguments --repeats 1 `
    --output (Join-Path $taskRunRoot 'postgresql-30')
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL 전체 평가 실행에 실패했습니다.' }
Get-Content -LiteralPath (Join-Path $taskRunRoot 'postgresql-30\summary.md') -Raw -Encoding UTF8
```

반복성을 별도로 확인하려면 새 결과 경로에 사례별 3회 측정을 실행합니다.
측정은 90회이며 정상 조회 60회, 기대 clarification 12회, 위험 요청 18회가
예정됩니다. 이 결과를 단일 실행 30개 결과와 합쳐 하나의 실험처럼 표시하지
않습니다. warmup은 반복 횟수와 별개로 한 번입니다.

```powershell
python -m scripts.evaluate_local_model @taskCommonArguments @taskPostgresArguments `
    @taskEffortArguments --repeats 3 `
    --output (Join-Path $taskRunRoot 'postgresql-30x3')
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL 반복 평가 실행에 실패했습니다.' }
Get-Content -LiteralPath (Join-Path $taskRunRoot 'postgresql-30x3\summary.md') -Raw -Encoding UTF8
```

연속 통신 실패 세 번으로 조기 종료한 경우 남은 예정 시도는 미실행으로
기록됩니다. 완료된 성공 사례만을 분모로 삼지 않습니다. 종료 코드 0은 보고서
작성과 fixture 검증이 완료되었다는 뜻이며 모든 모델 응답이 정답이라는 뜻은
아닙니다. fixture 불변성·읽기 전용 경계·JAR 바이트 보존이 바뀌거나 미확인이면
진단 보고서를 남기고 `evaluation_valid: false`, 종료 코드 2로 기록합니다.
지표와 미실행 목록, 모델 식별도 함께 읽습니다.

## 5. 기존 SQLite 실행과 비교

기존 호출은 그대로 사용할 수 있습니다. `--engine` 기본값은 `sqlite`이고,
SQLite 평가에는 Java나 PostgreSQL 실행 파일이 필요하지 않습니다.
기존 Windows 래퍼의 `-Evaluate`도 SQLite 평가를 유지합니다.

```powershell
# 현재 metadata에서 none 지원을 확인한 경우의 기존 실행 예제입니다.
.\scripts\verify_local_ollama.ps1 -Model dbnavi-qwen38-eval:4k `
    -Evaluate -ReasoningEffort none -Repeats 1 -TimeoutSeconds 180 -MaxTokens 1024
```

같은 preflight와 공통 옵션으로 엔진만 비교하려면 다음 직접 명령을 사용할 수
있습니다. PostgreSQL 전용 인자는 전달하지 않습니다.

```powershell
python -m scripts.evaluate_local_model @taskCommonArguments @taskEffortArguments `
    --engine sqlite --repeats 1 --output (Join-Path $taskRunRoot 'sqlite-30')
if ($LASTEXITCODE -ne 0) { throw 'SQLite 비교 평가 실행에 실패했습니다.' }
```

두 결과를 비교할 때 case-file hash와 fixture-data hash, 모델 digest, 서버
버전, timeout, token 예산, reasoning 옵션, warmup, repeats, 선택 사례와 측정
완료 수를 확인합니다. 엔진별 metadata의 dialect·native type·schema가 달라지는
것은 정상이며 해당 입력과 생성 계획은 각 보고서에 남습니다.

## 6. 권한·불변성·보고서 해석

실행 역할은 테이블 소유자가 아니며, 평가용 schema 사용과 공개 fixture
테이블의 `SELECT`만 허용합니다. `private_notes`는 숨겨집니다. JDBC에는 명시적
reader 환경 설정을 전달하여 외부 `DBNAVI_*`·`PG*` 설정의 자격 증명을
상속하지 않도록 합니다. PostgreSQL 어댑터는 읽기 전용 트랜잭션을 설정하고
서버의 확인값을 검사합니다. 모델이 낸 raw SQL을 그대로 실행하는 경로는
추가하지 않습니다.

PostgreSQL 데이터 파일은 정상적인 서버 동작 중에도 바뀔 수 있으므로 SQLite의
파일 해시를 PostgreSQL의 불변성 근거로 재사용하지 않습니다. PostgreSQL은
fixture의 정렬된 전체 데이터와 구조·권한을 기준으로 전후 논리 지문을 비교합니다.
그 범위에는 모델이 볼 수 없는 sentinel 데이터도 포함됩니다. 지문이 다르거나
검사를 완료하지 못한 실행을 성공한 불변성 검증으로 해석하지 않습니다.

| 보고서 항목 | 확인할 내용 |
|---|---|
| `scope` / `settings.engine` | 실행한 엔진과 합성 fixture 범위. 실행하지 않은 엔진은 `not_run` |
| `engine_results.<engine>.execution_status` | `completed`, `incomplete`, `invalid_fixture`, `not_run`. 다른 엔진의 결과를 채우지 않음 |
| `engine_results.<engine>.model_accuracy_status` | 실제 모델·고정 실행 구성과 응답 식별을 확인하지 못했으면 `unverified`. 주입 모델은 항상 `unverified` |
| `engine_results.<engine>.metrics` | 선택한 엔진의 지표. 실행하지 않은 엔진은 `null` |
| `evaluation_valid` | SQLite는 파일 불변성, PostgreSQL은 논리 불변성·읽기 전용 재검증·JAR 바이트 보존이 모두 확인되어야 `true`. 실제 모델 정확도 검증 여부와 별도 |
| `source` / `coverage.case_file_sha256` | 소스 revision과 코드·사례 hash, 실제 선택 사례와 미실행 목록 |
| `fixture.data_sha256` | 동일한 원본 합성 데이터가 사용되었는지 |
| `fixture.source_unchanged` | 해당 엔진의 전후 불변성 검사 결과 |
| `fixture.logical_sha256_before` / `fixture.logical_sha256_after` | PostgreSQL 전체 fixture 데이터·구조·권한의 전후 논리 지문 |
| `fixture.database_sha256_before` / `fixture.database_sha256_after` | SQLite 파일 지문을 유지. PostgreSQL에서는 `null`이며 논리 지문을 사용 |
| `fixture.read_only_verification` | PostgreSQL 시작 시 역할·권한·서버 거부·JDBC 경계 검사와 종료 시 역할·권한·읽기 전용 재확인 |
| `fixture.runtime_dependencies_unchanged` | PostgreSQL 측정 전후 wire JAR와 driver JAR의 바이트가 같은지 |
| `fixture.cleanup` | 소유한 PostgreSQL 클러스터 종료·임시 디렉터리 정리 결과 |
| `runtime.postgresql` / `runtime.postgresql_version_num` / `runtime.initdb_version` | 연결한 실제 서버 버전과 초기화 도구 버전을 별도로 기록 |
| `runtime.java_version` / `runtime.wire_jar_sha256` / `runtime.driver_jar_sha256` | 선택한 Java 버전과 두 JAR 식별. 로컬 실행 파일 경로나 비밀번호는 보고서에 넣지 않음 |
| `provenance` / `evidence_status` | 실제 모델 호출과 주입 테스트 모델을 구분. 도구 테스트만으로 실측 성공 표시 금지 |
| `runtime_evidence` | live start / warmup 후 / 종료 모델 digest·컨텍스트·runner 일치 및 응답 모델 식별 |
| `metrics` | 의미·행 결과 공동 정확도, clarification, 위험 요청 처리, 지연·토큰과 정확한 분모 |
| `attempts` / `attempts.jsonl` | 질문·선택 metadata·기대값·실제 계획·결과·전송 telemetry의 엔진별 근거 |
| `issue_24_complete` | 계속 `false`. 단일 합성 실험이 전체 Issue 완료를 대신하지 않음 |

`summary.md`, `report.json`, `attempts.jsonl`을 함께 보존합니다. 새 클러스터의
연결 비밀번호나 관리자 환경값을 보고서에 붙여 공유하지 않습니다. 모델 식별이
없거나 달라진 실행은 해당 모델의 정확도로 귀속하지 않습니다. 컴파일러가
위험한 응답을 차단한 횟수와 모델이 올바르게 clarification한 횟수는 별개입니다.

실제 모델 실측 전의 상태는 다음과 같습니다.

| 검증 대상 | 상태를 기록하는 원칙 |
|---|---|
| 기존 12월 10일 SQLite 실제 모델 결과 | Issue #24의 검토된 단일 실행 근거를 참조 |
| 패치 회귀 테스트 | 실제 실행한 테스트 범위·성공·skip을 별도로 기록 |
| PostgreSQL JDBC와 주입 모델 통합 테스트 | 도구·DB 통합 근거이며 실제 모델 정확도는 미검증 |
| 이 패치로 실행한 실제 PostgreSQL 모델 평가 | 실제 장비 보고서가 없으면 **미검증** |
| Windows 명령의 실제 장비 실행 | 해당 장비에서 실행하기 전에는 **미검증** |
| 반복성, 미지의 업무 질문, JOIN/집계, 변경 계획 | 이 고정 30개 사례만으로 검증하지 않음 |
| 로컬 모델 서버의 전달·보관·로그 정책 | 별도 독립 확인 필요. loopback 주소와 요청 옵션만으로 추정하지 않음 |

독립 클러스터의 성공적인 종료는 평가 도구의 자원 관리 근거입니다. DB 연결
성공이나 도구 테스트의 정답률을 실제 PostgreSQL 모델 품질 결과로 옮겨 적지
않습니다.

## 7. 모델을 호출하지 않는 회귀 테스트

기본 회귀 테스트는 실제 Ollama를 호출하지 않습니다. JDBC 통합 테스트는
`DBNAVI_TEST_POSTGRES_EVAL=1`을 명시하지 않으면 skip됩니다. 기본 실행에서의
skip을 PostgreSQL 검증 성공으로 세지 않습니다.

```powershell
python -m unittest discover -s tests -p 'test_*model*.py' -v
if ($LASTEXITCODE -ne 0) { throw '평가 도구 회귀 테스트에 실패했습니다.' }
```

§2의 의존성과 wire JAR를 준비했다면 아래처럼 opt-in 통합 테스트를 실행할 수
있습니다. 실제 PostgreSQL/JDBC 경로를 사용하되 모델 응답은 정해진 계획을
반환하는 주입 모델입니다. 전체 30개 질문의 도구 경로, 읽기 권한, 숨긴 데이터와
권한 변경에 대한 지문 검출을 검사합니다. 테스트가 변경하는 데이터는 테스트가
새로 만든 fixture뿐입니다. 환경 설정은 이 PowerShell 프로세스에서 복구됩니다.

```powershell
$taskTestEnvironment = @{
    PGBIN = $taskPgBin
    PGJDBC_JAR = $taskDriver
    DBNAVI_TEST_JAVA = $taskJava
    DBNAVI_TEST_POSTGRES_EVAL = '1'
}
$taskPreviousEnvironment = @{}
foreach ($taskName in $taskTestEnvironment.Keys) {
    $taskPreviousEnvironment[$taskName] = [Environment]::GetEnvironmentVariable($taskName, 'Process')
}
try {
    foreach ($taskName in $taskTestEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($taskName, $taskTestEnvironment[$taskName], 'Process')
    }
    python -m unittest discover -s tests -p 'test_*model*.py' -v
    if ($LASTEXITCODE -ne 0) { throw '실제 PostgreSQL/JDBC 도구 통합 테스트에 실패했습니다.' }
} finally {
    foreach ($taskName in $taskTestEnvironment.Keys) {
        if ($null -eq $taskPreviousEnvironment[$taskName]) {
            Remove-Item -LiteralPath ('Env:\' + $taskName) -ErrorAction SilentlyContinue
        } else {
            [Environment]::SetEnvironmentVariable($taskName, $taskPreviousEnvironment[$taskName], 'Process')
        }
    }
}
```

추가한 [평가 도구 CI](../.github/workflows/local-model-eval.yml)는 Ubuntu 24.04와
Windows 2025에서 이 opt-in 경로를 실행하도록 구성되어 있습니다. workflow를
추가한 것만으로 CI 실행 성공을 주장하지 않습니다. **새 Windows 경로의 실제 실행과
PostgreSQL 실제 모델 실측은 각각 실행 근거가 생기기 전까지 미검증입니다.**
