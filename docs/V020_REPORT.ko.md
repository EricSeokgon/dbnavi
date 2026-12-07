# DBNavi v0.2.0-alpha.1 개발 프리뷰

명세 버전 0.1.0-draft 유지. 기존 M1 소스에 Java JSON Wire와 공통 CLI 및 MCP 라우팅을 추가했다. 전체 v0.2.0 정식 릴리스가 아니다.

## 완료한 작업

- Java 21 WireJson/WireMain: UTF-8, 엄격한 JSON 구문, 중복 키, 숫자 범위, 유효 Unicode 및 깊이 검증, 512 KiB 요청/1 MiB 응답 제한, 공통 응답.
- Python `dbnavi/wire.py`: 동일한 JSON 검증, 로컬 JVM subprocess 호출, 요청 ID 검증, 프로세스 시간 제한, 오류 정보 보호.
- CLI `--engine sqlite|jdbc`; SQLite 기본 동작 유지. JDBC 연결은 운영자가 사전에 구성하며 모델이 URL/비밀번호/실행 파일을 선택하지 못한다.
- MCP v2 공통 브리지: 동일한 4개 도구를 두 엔진에 연결하는 코드. 실제 SDK/호스트 통합 미검증.
- RFC-0003 및 Python/Java 교차 테스트. GitHub Actions에 실제 PostgreSQL + 공식 SDK MCP stdio smoke test 추가.

## 실제 로컬 테스트

OpenJDK 21 및 Python 3.13 환경. Python unittest 45건(기존 25, 신규 20; 신규에는 Java 프로세스 교차 검증 10건 포함), Java 자체 검증 59개 항목(기존 38, 신규 21). 모두 통과. 두 수치의 합 104는 서로 다른 테스트 실행 항목의 합이며 완전한 표준 적합성/보안 인증을 의미하지 않는다. PostgreSQL 서버와 JDBC 드라이버, MCP SDK가 없고 외부 의존성 다운로드에 필요한 DNS 접근도 불가하여 실제 통합 테스트는 실행하지 못했다. CI는 작성만 완료했다. `java-preview-test-output.txt`, `python-preview-test-output.txt` 참조.

## Windows 실행 가이드

Python 3.11 이상, JDK 21 필요. ZIP 압축 해제 후 `dbnavi-v020` 폴더에서 실행.

```powershell
python -m pip install -e ".[test]"
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi call --db demo.sqlite --allow-table customers --allow-table orders --request spec/examples/query.json
powershell -File java-core/build-wire.ps1
python -m unittest discover -s tests -v
```

PostgreSQL 연결은 반드시 폐기 가능한 로컬 테스트 DB만 사용. `java-core/README.md`의 전용 읽기 계정/테스트 DB 준비와 환경변수 설정을 따른다. `PGJDBC_JAR`는 운영자가 직접 내려받은 신뢰할 수 있는 드라이버 절대 경로. 비밀번호는 로컬에서만 설정, 커밋 금지.

```powershell
python -m dbnavi call --engine jdbc --jdbc-jar java-core/build/dbnavi-wire.jar --pgjdbc-jar $env:PGJDBC_JAR --request spec/examples/capabilities.json
python -m dbnavi call --engine jdbc --jdbc-jar java-core/build/dbnavi-wire.jar --pgjdbc-jar $env:PGJDBC_JAR --request spec/examples/query-postgres.json
```

`capabilities.get`은 연결 설정 및 구현 기능만 반환하며 실제 DB 연결 상태를 검증하지 않는다. 두 번째 호출부터 실제 DB 연결 필요. MCP는 `python -m pip install -e ".[mcp]"` 후 `examples/mcp-jdbc-config.example.json`의 경로를 수정하고 신뢰한 로컬 호스트로 연결한다. 호스트 프로세스에 운영자가 DB 환경변수를 안전하게 전달해야 한다. 예시에는 비밀번호를 넣지 않았다. `python -m scripts.verify_live --postgres`는 폐기 가능한 PostgreSQL을 준비한 뒤 실행한다.

## 결정 사항 및 한계

기존 Java 무의존성 정책을 유지하여 제한된 자체 JSON codec을 구현했다. 실서비스 배포 전에 널리 검증된 JSON 라이브러리 도입 또는 보안 리뷰가 필요하다. 한 요청마다 JVM이 시작되므로 오버헤드가 존재하며 향후 지속형 프로세스/풀 도입 검토. 읽기 정책은 SQLite와 PostgreSQL에 따라 허용 SQL 범위가 다르다. 실제 LLM 요청, 데이터 쓰기, FK 신규 표준, 추가 DBMS, GUI 및 REST 서버는 이번 범위에 포함하지 않았다. 운영 데이터/환자정보 사용 금지. GitHub 저장소가 조회되지 않아 실제 Push, Issue, Actions 실행 없음. 프로젝트명 및 라이선스 검토 필요.

## 다음 게이트

1. GitHub 저장소 생성 및 패키지 Push, CI 실제 PostgreSQL/MCP 결과 확인.
2. 공통 결과 schema, 메타데이터 ID 및 canonical type RFC, PostgreSQL FK 모델, composite key 테스트.
3. MySQL adapter와 표준 호환성 테스트, 이후 Denodo/Trino.
