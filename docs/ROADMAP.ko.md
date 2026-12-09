# 개발 로드맵 — 목표, 확정 일정 아님

| 마일스톤 | 주요 산출물 | 완료 기준 |
|---|---|---|
| M0 | 명세 초안, SQLite Core Read PoC, CLI, MCP 브리지 초안 | 로컬 테스트, 공개 가능한 소스 및 문서 |
| M1 | Java/JDBC 및 PostgreSQL 어댑터, MCP 통합 | 2개 DB에서 동일 계약 테스트, 읽기 계정과 타임아웃, 실제 MCP 호스트 E2E |
| M2 | 메타데이터 표준, 검색, 스키마 fingerprint, SDK | 선언/추론 구분, 표준 타입, 정책 필터, 독립 클라이언트 |
| M3 | Governed Write | 승인 위조/재사용/변경/동시성/불명확 커밋에 대한 부정 테스트 |
| M4 | DBNavi Studio, 로컬·사내 LLM 옵션 | 연결·탐색·SQL·AI 패널·승인 화면, 데이터 전송 정책 |
| M5 | Oracle, MySQL, SQL Server, Denodo, Trino 등 확장 | 어댑터별 권한/메타데이터/실행 계약 및 공개 호환성 매트릭스 |
| M6 | v1.0 검토, 외부 기여·표준화 협력 | 독립 구현, 공개 RFC/호환성 스위트, 보안 검토, 릴리스 정책 |

## 다음 스프린트 권장 작업

1. GitHub 저장소 및 라이선스 확정, 이슈/RFC 공개 운영.
2. Java 21 JDBC Adapter SPI, PostgreSQL 읽기 전용 역할 및 통합 테스트.
3. MCP v2 SDK 실제 호스트 연동, 툴 응답 오류 및 인증/정책 검증.
4. 표준 스키마에 정규화 타입, 안정적 객체 ID, 스키마 변경 검출을 추가.
5. 메타데이터 정책과 테스트 벤치마크를 확정하고 GUI는 후속으로 분리.

## alpha 2 진행 현황

- Java 21 Core Read SPI 및 PostgreSQL 제한 SELECT 어댑터 소스, 38개 로컬 검증 항목 완료.
- PostgreSQL 통합 테스트 소스와 GitHub Actions 설정 작성(실행 미검증).
- M1 완료 기준은 실제 PostgreSQL 통합, Python/Java JSON 호환성, MCP 호스트 검증이 모두 완료되는 시점으로 유지.

## v0.4 Governed Write 개발 단계

| 개발 단계 | 목표 | 상태 |
|---|---|---|
| alpha.1 | 정책 기반 PK UPDATE 계획, 지문/만료 메타데이터 | 구현 및 통합 검증 완료 |
| alpha.2 | 읽기 전용 변경 미리보기, 실제 PK/이전 값 확인 | alpha.3와 함께 구현, CI 검증 대상 |
| alpha.3 | 로컬 승인 요청/승인/거절/만료 및 상태 조회 | 구현, 독립 인증·실행 토큰 후속 |
| alpha.4 | 합성 SQLite 전용 UPDATE, 트랜잭션 재검증, 1회 실행 기록 | 통합 검증 완료 |
| alpha.5 | PostgreSQL 합성 전용 쓰기 계정·트랜잭션 | 통합 검증 완료 |
| alpha.6 | 원천 트랜잭션 증적, 미확정 상태 조정, 로컬 이력 | 통합 검증 완료 (보상 변경 후속) |
| alpha.7 | AI 변경 후보 제안 및 기존 로컬 승인 경로 연결 | 구현 및 CI 검증 대상 (독립 인증 및 실제 모델 평가 후속) |

실제 데이터 변경은 위 안전성 기준과 어댑터별 검증을 충족한 후에만 활성화합니다.
실제 Ollama/Qwen 모델 평가 #24는 별도 보류 과제입니다.

## v0.5 DBNavi Studio 단계

| 버전 | 목표 | 상태 |
|---|---|---|
| alpha.1 | Tk 데스크톱 읽기 전용 작업공간, 기본 탐색·조회 Grid | 통합 검증 완료 |
| alpha.2 | 로컬 연결 프로파일 CRUD, 접속 검증, 단일 작업공간 전환 | 통합 검증 완료 |
| alpha.3 | 탐색 검색 및 선언 FK 기반 선택 범위 ERD | 통합 검증 완료 |
| alpha.4 | SQL 편집 탭, 키워드 표시/정리, 메타데이터 완성, 결과 검색/정렬 | 통합 검증 완료 |
| alpha.5 | AI Query Assistant, 명시 동의 및 검토 후 단일 테이블 조회 | 통합 검증 완료 |
| alpha.6 | 별도 합성 변경 창, 실제 값 검증/승인/최종 적용 및 증적 확인 | 통합 검증 완료 |
| alpha.7 | 구조화 Explain 트리, 진단, 계획 비교 및 감사 통계 | 통합 검증 완료 |
| alpha.8 | 조회·변경 이력 및 증적 확인 | 구현; 통합 검증 결과는 [#76](https://github.com/EricSeokgon/dbnavi/issues/76) 및 PR/Actions 참고 |

Studio는 기존 Core Read 계약을 재사용합니다. 독립 승인 인증, 운영 쓰기 및 실제 모델 검증 #24는 별도 미완료 과제로 유지합니다.
