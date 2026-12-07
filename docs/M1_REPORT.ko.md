# DBNavi v0.1.0-alpha.2 — M1 진행 보고서

## 구현 범위

- 기존 Python/SQLite Core Read 및 계약 유지 (동일 명세 버전 0.1.0-draft).
- Java 21의 독립적인 in-process Map 요청/응답 실행 서비스 및 Adapter SPI 구현.
- PostgreSQL JDBC 어댑터 초기 구현: 명시적 스키마/테이블 허용 목록, 읽기 전용 트랜잭션, metadata(PK/컬럼/설명), 제한 SELECT 컴파일러, 파라미터 바인딩 및 조회 제한.
- PostgreSQL 통합 테스트 코드, 폐기 가능한 DB 초기화 SQL, GitHub Actions 워크플로 추가.
- 기존 공개 명세 및 RFC 유지. 제한 SQL 기능 플래그 및 FK 미지원 명시. 표준 타입/교차 언어 JSON 검증은 미완료.

## 검증 결과 (2026-12-07)

| 구분 | 결과 | 증빙 |
|---|---|---|
| Python 회귀 테스트 | 25/25 통과 | python-regression-output.txt |
| Java 21 컴파일 | 성공 | build.sh |
| Java 로컬 계약/SQL 정책 | 38/38 검증 항목 통과 | java-test-output.txt |
| 실제 PostgreSQL | 미수행 (서버·JDBC 드라이버 부재) | PostgresIntegration.java 작성 |
| GitHub Actions | 실행 미검증 | .github/workflows/java-ci.yml |
| 실제 MCP | 미수행 | 기존 Python 브리지 유지 |

## 한계 및 결정

Java 초기 단계는 JDK만으로 빌드 가능하게 구성했다. Spring Boot, Maven/Gradle, JSON 전송 및 MCP는 다음 단계에 통합한다. 보안 우선으로 단일 테이블 제한 SELECT만 제공하며 임의 SQL·조인·CTE·쓰기·FK 조회는 PostgreSQL 어댑터에서 미지원한다. 데이터베이스 전용 읽기 계정, 신뢰된 스키마, 격리 테스트 DB가 필요하다. 정책 로컬 테스트 통과는 침투 테스트 또는 DB 운영 안전성 보증이 아니다. 실제 통합 테스트 결과에 따라 카탈로그 SQL과 JDBC 동작을 수정해야 할 수 있다. 명세 또는 제품이 공식 표준으로 인정된 상태가 아니다.

GitHub 계정 인증 확인 완료. 신규 저장소 생성 작업을 지원하는 연결 기능이 없으므로 원격 생성·커밋·Issue 등록은 미수행이다. 저장소 이름과 Apache 2.0 라이선스는 기존 기획에 따른 잠정 설정이다. 프로젝트 내 모든 예시는 가상 데이터만 사용한다.
