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

직접 실행 모드에서 초기화된 별도 감사 DB를 설정한 경우에만 사용할 수 있습니다.

```powershell
python -m dbnavi init-audit --audit-db audit.sqlite
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders --audit-db audit.sqlite
```

Local audit statistics는 해당 감사 파일의 최근 최대 100개 기록을
조회 및 Explain으로 분류하여 성공률, 평균/P95/최대 호스트 경과시간을
표시합니다. 다른 원천 또는 호출 방식이 같은 파일에 기록되어 있을 수
있으며 현재 연결만의 성능 통계는 아닙니다.
실제 쿼리 성능 측정, EXPLAIN ANALYZE, 일반 SQL의 자동 Explain 변환,
자동 인덱스 생성, 영구 계획 저장/내보내기, 관리형 감사 설정은 미지원입니다.
