# DBNavi (가칭)

**하나의 인터페이스로 모든 데이터베이스와 AI를 연결합니다.**

[![Source version](https://img.shields.io/badge/source-v0.5.0--alpha.8-blue)](VERSION) [![Core Read specification](https://img.shields.io/badge/spec-0.1.0--draft-informational)](spec/README.md)

**Source version: `v0.5.0-alpha.8`** · **Specification: `0.1.0-draft`**

현재 체크아웃의 소스 버전 (GitHub 정식 릴리스와 별도)

[기본 브랜치 버전](https://github.com/EricSeokgon/dbnavi/blob/main/VERSION) · [개발 브랜치 버전](https://github.com/EricSeokgon/dbnavi/blob/develop/VERSION) · [변경 이력](CHANGELOG.md) · [Releases](https://github.com/EricSeokgon/dbnavi/releases) · [Tags](https://github.com/EricSeokgon/dbnavi/tags) · [버전 정책](docs/VERSIONING.md)

AI 시대의 범용 데이터베이스 인터페이스를 지향하는 오픈소스 프로젝트 초기 버전입니다. 공식 표준은 아니며, 현재 SQLite 읽기 전용 참조 구현, 공개 명세 초안, Java 21/JDBC PostgreSQL 어댑터 실험 구현을 제공합니다.

## Windows에서 실행하기

저장소를 복제하거나 ZIP을 압축 해제한 후 PowerShell에서 프로젝트 루트로 이동합니다. Python 3.11 이상이 필요합니다. CLI에는 별도 라이브러리가 필요 없습니다.

```powershell
python -m dbnavi --version
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/list.json
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/describe.json
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/query.json
python -m unittest discover -s tests -v
```

`python` 명령이 없다면 설치된 Python에 따라 `py -3`를 사용할 수 있습니다. `init-demo`는 가상의 데이터를 생성하며 기존 파일을 덮어쓰지 않습니다. JSON Schema 검증 테스트까지 실행하려면 `python -m pip install -e ".[test]"`를 추가 실행합니다.

MCP 연동은 선택 기능으로 `python -m pip install -e ".[mcp]"` 실행 후 `examples/mcp-config.example.json`을 실제 절대 경로에 맞게 수정합니다. 공식 SDK v2 대상의 연동 코드이며 PR #11에서 공식 MCP SDK 2.3.0 stdio 연동을 검증했습니다. 다른 데스크톱 호스트 연동은 별도 검증이 필요합니다. 상세 내용은 영어 README를 참조하십시오.

### 실제 Ollama·Qwen 검증 준비 — Issue #24

[Windows 로컬 모델 검증 가이드](docs/LOCAL_MODEL_VALIDATION.ko.md)는 설치된 모델의
정확한 digest·양자화·추론 모드 지원·GPU 메모리 배치를 확인하고, 별도로 생성한 합성
SQLite 데이터에 한국어·영어 질문을 실행합니다. 모델 다운로드/업데이트는 별도 단계입니다.
정확도, 컴파일러 차단, 타임아웃, 응답 시간과 실제 토큰 사용량을 구분해 저장하며,
기존 CLI/Studio의 기본 제한과 실행 승인 흐름을 유지합니다. 이 도구의 CI 통과는 실제
모델 정확도 검증이 아닙니다. PostgreSQL 실모델 결과와 별도 정책 검증까지
[#24](https://github.com/EricSeokgon/dbnavi/issues/24)를 열어 둡니다.

## 기획 및 명세

- [프로젝트 헌장](docs/CHARTER.ko.md)
- [인터페이스 표준 초안](spec/README.md)
- [개발 로드맵](docs/ROADMAP.ko.md)
- [쓰기 승인 표준 초안](docs/rfcs/0002-governed-write.md)
- [테스트 보고서](docs/TEST_REPORT.md)

## 현 단계의 한계

SQLite 실제 실행 및 Java 로컬 계약/SQL 정책 검증을 완료했습니다. PostgreSQL 16 및 공식 MCP SDK stdio 통합 테스트는 PR #11에서 통과했습니다. 실제 데스크톱 호스트 연동, GUI, 내장 LLM, 쓰기 기능, 사용자 인증 및 정책/감사 고도화는 미완료입니다. 운영/개인정보 데이터에 사용하지 마십시오. GitHub에 소스코드를 공개했으며 패키지 릴리스는 아직 진행하지 않았습니다. 프로젝트명과 라이선스는 잠정안입니다.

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
객체 ID, 원본 타입, 타입 힌트, PK 및 허용된 SQLite 및 PostgreSQL FK 관계를 제공합니다. 데이터 값 조회나 민감정보 추론을 수행하지 않습니다. 스키마 간 FK, 정확한 decimal/시간 값 인코딩 및 업무 용어 사전은 후속 개발 대상입니다.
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
터미널에서 SQL 및 파라미터를 검토하고 EXECUTE를 직접 입력해야 실행합니다. 단일 테이블 조회/COUNT(*)만
지원하며 JOIN, SUM, 자동 SQL 수정, 결과 설명 및 쓰기는 미지원입니다. [RFC-0008](docs/rfcs/0008-query-agent.md).

### v0.3.0-alpha.6: FK 기반 조인과 집계 조회
선택 기능을 활성화하고 합성 SQLite 데이터로 실행합니다.
```powershell
$env:DBNAVI_RELATIONAL_READ = "1"
python -m dbnavi call --db demo.sqlite --allow-table orders --allow-table customers --request spec/extensions/relational-read/sqlite.example.json
```
동일 스키마의 선언된 FK로 한 번의 INNER JOIN, 그룹별 COUNT/SUM/AVG/MIN/MAX를 지원합니다. PostgreSQL은 실제 카탈로그 FK ID를 사용합니다. AI 계획은 검토 후 실행하며 실제 모델 정확도 검증은 [#24](https://github.com/EricSeokgon/dbnavi/issues/24)로 보류합니다. [RFC-0009](docs/rfcs/0009-relational-read.md).

### v0.3.0-alpha.7: 실행 없는 쿼리 실행 계획 조회
합성 SQLite DB 기준으로 관계형 조회 프로파일을 활성화합니다.
```powershell
$env:DBNAVI_RELATIONAL_READ = "1"
python -m dbnavi call --db demo.sqlite --allow-table orders --allow-table customers --request spec/extensions/query-explain/sqlite.example.json
```
기존 FK 및 접근 권한을 재검증하며 실제 SELECT는 실행하지 않습니다. EXPLAIN ANALYZE 및 자동 튜닝은 지원하지 않습니다. [RFC-0010](docs/rfcs/0010-query-explain.md). 실제 모델 검증은 #24에서 보류합니다.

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
실행 계획 응답 파일을 분석하여 Scan/Index/Sort/Join/집계 힌트를 제공하고, 최근 최대 100건의 감사 이력을 통계화합니다. 실제 실행시간이나 인덱스 DDL을 생성하지 않습니다. 기존 ask --execute에 --repair-on-failure를 추가하면 QUERY_FAILED에서 REPLAN을 직접 입력한 경우에만 한 번 새 계획을 생성하고 별도 EXECUTE 확인을 요구합니다. 권한 거부·타임아웃·감사 실패는 재생성 대상에서 제외합니다. [RFC-0012](docs/rfcs/0012-query-diagnostics.md). 실제 모델 검증은 #24에서 보류합니다.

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
Tkinter 기반 실제 읽기 전용 GUI입니다. 테이블 탐색, 컬럼/FK 메타데이터, SQL 및 바인딩 파라미터 입력, 결과 Grid를 제공합니다. 기존 SQLite/JDBC 읽기 설정을 사용하며 GUI 쓰기, AI 연동, 연결 저장, 독립 설치 프로그램은 후속 개발입니다. [실행 가이드](docs/STUDIO.ko.md) · [RFC-0019](docs/rfcs/0019-studio-workspace.md).

### v0.5.0-alpha.2: Studio 연결 관리자
```powershell
python -m dbnavi init-studio-profiles --profile-db studio-profiles.sqlite
python -m dbnavi studio --profile-db studio-profiles.sqlite
```
SQLite/PostgreSQL 로컬 연결 등록·수정·삭제·접속 테스트와 작업공간 전환을 지원합니다. 비밀번호는 접속 시 입력하고 저장하지 않습니다. 원격/운영 연결, OS 비밀번호 저장소 및 GUI 변경 기능은 미지원입니다. [실행 가이드](docs/STUDIO_CONNECTIONS.ko.md) · [RFC-0020](docs/rfcs/0020-studio-connections.md).

### v0.5.0-alpha.3: Database Explorer 및 ERD
테이블/스키마 검색 후 1~12개 보이는 테이블의 선언 FK 관계도를 구성합니다. PK 순서, 복합 FK, 자기 참조 및 암시적 참조 컬럼을 표시하고 관계 선택 및 테이블 상세 탐색을 지원합니다. 실제 행 조회나 관계 추론, 쓰기는 하지 않습니다. [실행 가이드](docs/STUDIO_ERD.ko.md) · [RFC-0021](docs/rfcs/0021-studio-erd.md).

### v0.5.0-alpha.4: SQL Editor 및 결과 Grid
최대 5개 메모리 편집 탭, 키워드 강조/대문자화, 보이는 메타데이터의 명시적 자동완성, 입력 제한 검사 및 반환 결과 정렬/검색을 제공합니다. 기존 읽기 전용 정책을 유지합니다. SQL 완전 구문 분석, 이력 저장, 내보내기, AI/쓰기는 후속입니다. [실행 가이드](docs/STUDIO_SQL.ko.md) · [RFC-0022](docs/rfcs/0022-studio-sql-editor.md).

### v0.5.0-alpha.5: Studio AI Query Assistant
읽기 전용 연결의 AI query 탭에서 로컬 모델 및 1~4개 테이블을 선택하고 질문/메타데이터 전송에 동의한 후 제안을 검토합니다. 별도 실행 확인을 받은 단일 테이블 SELECT/COUNT만 수행하며 QUERY_FAILED의 명시적 1회 수정 제안을 지원합니다. 자동 실행, 결과 재전송, AI 설정 영구 저장은 하지 않습니다. [실행 가이드](docs/STUDIO_AI.ko.md) · [RFC-0023](docs/rfcs/0023-studio-ai-query.md). 실제 모델 평가는 #24에서 보류합니다.

### v0.5.0-alpha.6: 합성 데이터 변경 운영자 GUI
별도 studio-change 창에서 수동/동의 기반 AI 변경 후보, 원본 계획 파일 등록, 실제 이전 값 검증, 로컬 승인/거절, 명시적인 쓰기 옵션과 최종 APPLY, 커밋 증적 확인을 제공합니다. 기존 Studio는 읽기 전용입니다. 합성 DB amount 단일 행 UPDATE에 한정합니다. [실행 가이드](docs/STUDIO_CHANGE.ko.md) · [RFC-0024](docs/rfcs/0024-studio-governed-change.md).

### v0.5.0-alpha.7: Studio Performance Analyzer
기존 구조화 Explain을 명시적으로 활성화하면 SQLite/PostgreSQL 실행 계획 트리, 선언 FK 템플릿, 진단 힌트 및 기준 계획 비교를 제공합니다. 별도 감사 DB 설정 시 조회/Explain 통계도 확인할 수 있습니다. 실제 SELECT 실행이나 자동 튜닝, 성능 우위 판정은 하지 않습니다. [실행 가이드](docs/STUDIO_PERFORMANCE.ko.md) · [RFC-0025](docs/rfcs/0025-studio-performance.md).

## Studio 이력 및 증적 확인 (v0.5.0-alpha.8)

History 탭에서 명시적으로 설정한 감사 파일의 최근 기록을 조회하고 작업·상태로 필터링합니다. 별도 합성 변경 창은 세션의 원천 바인딩·쓰기 정책에 맞는 이력을 표시합니다. 선택 기록의 증적 확인에는 정확한 원본 등록 초안이 필요하며 현재 작업 초안을 유지합니다. 저장된 이력과 실제 원천 증적은 구분해 표시합니다. [사용 가이드](docs/STUDIO_HISTORY.ko.md), [RFC-0026](docs/rfcs/0026-studio-history.md)를 참고하십시오.
