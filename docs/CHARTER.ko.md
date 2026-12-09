# DBNavi 프로젝트 헌장 v0.1

**One Interface. Any Database. Any AI.**

DBNavi(가칭)는 AI가 여러 DBMS의 구조와 의미를 이해하고, 데이터를 읽고, 검증 및 승인된 변경을 수행하기 위한 공개 인터페이스를 지향한다. 공식 표준으로 승인된 것은 아니다.

## 제품과 표준의 분리

| 구성 | 책임 |
|---|---|
| DBNavi Spec | 벤더 중립 명세 및 호환성 계약 |
| DBNavi Core | 정책, 메타데이터, 실행 엔진 |
| DBNavi Connectors | DBMS 및 데이터 플랫폼별 어댑터 |
| DBNavi MCP / CLI / SDK | AI·자동화 연동 |
| DBNavi Studio | 사람이 관리·검토·승인하는 데스크톱 클라이언트 |
| DBNavi Conformance | 독립 구현 및 어댑터 호환성 검증 |

## 설계 원칙

- Specification First: 명세, JSON Schema, 예제와 호환성 테스트 우선.
- Vendor Neutral: MCP, JDBC, ODBC, ADBC 재사용; DBMS·LLM·언어 비종속.
- Secure by Design: DB 자체 권한, 최소 권한, 기본 읽기 전용, 승인과 실행 주체 분리, 감사.
- Semantics First: 업무 용어, 기술 메타데이터, 선언/추론 관계, 민감정보, 출처 구분.
- Local First: 로컬 실행, 모델 호출 선택, 폐쇄망 지원 목표.
- Open Governance: 공개 RFC, 리뷰, 명세와 구현 버전 분리, 독립 구현 가능.

## 경쟁 및 협력

DBHub와 Google MCP Toolbox는 다중 DB와 MCP 연동을 이미 제공한다. DBNavi는 그 기능을 독점적으로 제공한다고 주장하지 않는다. 차별화 가설은 특정 도구나 언어를 넘어 공통 작업 계약과 변경 승인 상태 모델, 공개 호환성 테스트를 제공하는 것이다. 실증은 독립 어댑터/클라이언트 및 비교 벤치마크로 수행한다.

## 기술 결정

최초 검증에는 설치 부담이 낮은 Python 3.11+ 표준 라이브러리와 SQLite를 사용했다.
현재는 Python CLI/Tk Studio와 SQLite 및 Java 21/JDBC PostgreSQL 어댑터를 제공한다.
Java 21/JDBC 제품형 엔진으로 발전시키는 방향을 유지하며, 초기에 검토한
Electron/React는 후속 GUI 방식 검토 대상으로 구분한다. PostgreSQL 연결·권한·시간
제한의 검증을 기반으로 Oracle, MySQL, SQL Server, Denodo, Trino 확장을 추진한다.
Iceberg는 Trino/Spark 또는 Catalog API를 통한 접근이 적합하며 SQL DB와 동일하게
가정하지 않는다.

## 운영과 거버넌스

코드와 명세의 초기 라이선스 제안: Apache-2.0. 최초 공개 전 권리자/프로젝트명, 상표 및 패키지명, 드라이버 배포 라이선스를 검토한다. RFC는 Draft → Review → Accepted/Rejected → Implemented 순으로 공개 검토하고 결정 근거를 남긴다. 초기 maintainer가 결정하되 장기적으로 독립 구현자와 기술위원회를 도입한다. 프로젝트가 성숙하면 MCP 생태계와의 협력 및 공식 표준화 경로를 검토한다.

## 공개 전 완료 조건

- 최소 2개 DBMS에 대한 공통 Read 계약 및 부정 테스트 통과
- 독립 클라이언트 또는 두 번째 언어 구현과 호환성 검증
- MCP SDK/실제 호스트 end-to-end 테스트
- 정책 우회·프롬프트 인젝션·데이터 유출·자원 고갈 대응 검토
- 한국어/영어 문서, 최소 사용 예제, 재현 가능한 테스트 및 릴리스 절차

현재 구현 범위는 제한된 SQLite/PostgreSQL 조회, Python/Tk Studio, 선택형 로컬
모델 계획 생성과 별도 정책·검토·최종 적용을 요구하는 고정 합성 변경이다.
일반 운영 DB 쓰기, 독립 승인자 인증과 표준화 완료를 의미하지 않는다.
구현과 커밋·환경별 검증 근거는 [Studio 개발 현황](STUDIO_STATUS.ko.md)에서 구분한다.

## 조사 자료

- https://github.com/chrisryugj/kordoc
- https://github.com/bytebase/dbhub
- https://github.com/googleapis/mcp-toolbox
- https://arrow.apache.org/adbc/
- https://modelcontextprotocol.io/specification/2026-07-28
- https://py.sdk.modelcontextprotocol.io/
