# DBNavi Studio — Database Explorer 및 ERD

v0.5.0-alpha.3에서 기존 읽기 전용 Studio에 테이블 검색 및 선언 FK 기반
ERD를 추가합니다. 합성 DB만 사용하십시오.

## 실행

```powershell
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders
```

이미 초기화한 파일은 덮어쓰지 않습니다. 연결 관리자를 이용하는 경우
[연결 관리 실행 가이드](STUDIO_CONNECTIONS.ko.md)의 방식으로 연결해도 됩니다.

## 화면 사용

1. Source explorer의 Search table / schema에서 이름을 검색합니다.
   검색은 대소문자를 구분하지 않으며 schema.table 형태도 지원합니다.
2. 1~12개 테이블이 표시되는 상태에서 Build ERD for filtered tables를
   누릅니다. 검색어가 없으면 현재 허용된 전체 목록이 대상입니다.
3. ERD 탭에서 PK 순서, FK 표시, 컬럼명 및 Native type을 확인합니다.
   화살표는 FK를 선언한 테이블에서 참조 대상 테이블로 향합니다.
4. Declared FK constraints 목록에서 관계 하나를 선택하면 선을 강조하고
   순서가 보존된 FK 컬럼 쌍을 아래 상세 Grid에 표시합니다.
5. 테이블 카드를 더블 클릭하면 기존 Table details를 새로 조회합니다.
   실제 행은 조회하지 않습니다.

합성 예제의 관계는 orders.customer_id → customers.id 입니다.
복합 FK는 한 제약조건의 여러 컬럼 쌍으로 표시하며 암시적 참조 컬럼은
implicit; not named로 표시합니다. 관계 밖 테이블은 추가로 describe하지
않습니다. 허용 범위 밖 관계는 알 수 없으며 FK만으로 1:N 또는 필수 관계라고
단정하지 않습니다.

## 현재 범위와 제한

ERD 최대 12개 테이블, 총 384개 컬럼, 64개 FK 제약조건, 192개 FK 쌍.
탐색 범위를 초과하면 검색으로 좁힌 뒤 다시 구성합니다.
이 기능은 독립적인 메타데이터 요청에 기반하므로 원자적 스키마 스냅샷이
아닙니다. 새로고침 또는 검색 변경 시 기존 ERD를 폐기합니다.
강제 취소, 관계 자동 추론, 다중 스키마 확장, 모델링 편집, 이미지 내보내기,
실제 데이터 조회/쓰기 및 AI 호출은 이 ERD 기능에서 지원하지 않습니다.
