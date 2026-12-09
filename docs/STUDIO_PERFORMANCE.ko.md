# DBNavi Studio Performance Analyzer (v0.5.0-alpha.7)

실제 SELECT를 실행하지 않고 기존 구조화 query.explain 기능을 사용합니다.
합성 데이터 전용입니다. 실행 계획 자체는 DB 자원과 잠금을 사용할 수 있습니다.

## 1. 실행 계획 기능 활성화

기존 연결 관리자에서는 명시적인 세션 옵션을 사용합니다.

```powershell
python -m dbnavi studio --profile-db studio-profiles.sqlite --enable-query-explain
```

직접 연결은 기존 환경변수를 사용합니다.

```powershell
$env:DBNAVI_RELATIONAL_READ = "1"
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders
```

PostgreSQL 직접 연결에서도 기존 JDBC 설정에 위 환경변수를 추가합니다.
옵션은 기본 비활성화이며 관리형 프로파일에 영구 저장하지 않습니다.
프로파일의 Audit DB 선택은 감사 이력·통계 설정이며, Explain 활성화와는
별개입니다. 감사 파일만 선택해도 실행 계획 기능이 켜지는 것은 아닙니다.

## 2. 실행 계획 조회

Source explorer에서 orders를 선택하고 Performance 탭을 엽니다.
Selected table COUNT template 버튼으로 구조화 요청을 준비하거나,
ERD에서 선언 FK를 선택하고 Selected ERD FK COUNT template을 누릅니다.
두 번째 버튼은 완전한 명시적 FK 컬럼을 가진 비자기참조 관계만 지원합니다.
요청은 JSON params 객체이며 아래 예제와 같이 수정할 수 있습니다.

```json
{
  "table": "orders",
  "join": null,
  "columns": [],
  "aggregates": [{"function": "count", "column": null}],
  "filters": [{"column": {"table": "orders", "column": "id"}, "op": "=", "value": 1}],
  "max_rows": 100,
  "timeout_ms": 5000
}
```

Explain only를 누르면 실제 SELECT를 실행하지 않고 네이티브 실행 계획과
기존 진단 힌트를 표시합니다. SQLite는 부모 ID 기반 관계, PostgreSQL은
텍스트 들여쓰기 기반 추정 관계입니다. 스캔·인덱스·정렬·조인·집계 등
식별 가능한 라벨을 분류합니다. SQLite에서는 일부 연산 종류가 별도
라벨로 나타나지 않을 수 있습니다. 인덱스가 없다고 항상 느린 것은 아닙니다.

## 3. 계획 비교

Pin baseline으로 기준 계획을 고정합니다. 다른 조건의 계획을 조회한 후
Compare plans를 누릅니다. 동일 요청 여부, 반환 계획 일치 여부, 행 수,
잘림 및 분류별 라벨 수 차이를 확인합니다. 예상 비용이나 노드 개수만으로
성능 우위를 판정하지 않습니다. Refresh/연결 해제 시 기준 계획은 폐기됩니다.

## 4. 조회 통계

직접 연결 또는 관리형 프로파일에 초기화된 별도 감사 DB를 설정하면 사용할 수
있습니다. 감사 파일은 한 번만 초기화하며 기존 파일이 있으면 초기화 명령을
반복하지 않습니다. 직접 연결 예제는 다음과 같습니다.

```powershell
python -m dbnavi init-audit --audit-db audit.sqlite
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders --audit-db audit.sqlite
```

관리형 연결은 `python -m dbnavi studio --profile-db studio-profiles.sqlite`로
연결 관리자를 열고 **Audit DB (optional)**의 Browse로 초기화한 감사 파일을
선택합니다. **Save profile → Test connection → Open workspace** 순서로
적용한 뒤 조회를 실행하고 Local audit statistics를 확인합니다. SQLite와 JDBC
모두 지원하는 선택형 설정이며, 사용하지 않으면 입력란을 비워 저장합니다.
자세한 경로·파일 분리·호환 조건은 [연결 관리 가이드](STUDIO_CONNECTIONS.ko.md)에 있습니다.

`--profile-db`에 `--audit-db`를 혼합하는 방식은 계속 거부됩니다. 프로파일
저장이나 Test/Open은 감사 파일을 만들지 않으며, 감사 파일이 없거나 잘못된
형식이면 연결을 중단합니다. 연결 검사 자체는 통계에 집계할 감사 이벤트를
남기지 않습니다. 이 세션에서 새 Explain을 수행하려면 별도의
`--enable-query-explain`으로 관리형 세션을 시작해야 합니다. 기존 감사 파일의
Explain 기록은 이 옵션 없이도 통계에 포함될 수 있습니다.

Local audit statistics는 해당 감사 파일의 최근 최대 100개 기록을
조회 및 Explain으로 분류하여 성공률, 평균/P95/최대 호스트 경과시간을
표시합니다. **감사 파일 전체 범위**이므로 다른 프로파일·원천 또는 호출 방식이
같은 파일에 기록되어 있을 수 있으며 현재 연결만의 성능 통계는 아닙니다.
호스트 경과시간을 데이터베이스 엔진의 순수 실행시간으로 해석하지 않습니다.
프로파일을 전환하면 이전 감사 저장소나 표시한 통계를 새 세션에 이어받지 않습니다.

실제 쿼리 성능 측정, EXPLAIN ANALYZE, 일반 SQL의 자동 Explain 변환,
자동 인덱스 생성, 영구 계획 저장/내보내기는 미지원입니다.

관리형 감사 설정의 설계는 [RFC-0030](rfcs/0030-studio-profile-audit.md),
구현과 환경별 검증은 [Studio 개발 현황](STUDIO_STATUS.ko.md)을 참고하십시오.
기존 Windows 화면 검사와 새 프로파일 감사 경로의 검증은 구분합니다.
