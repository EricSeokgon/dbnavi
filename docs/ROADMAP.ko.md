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

## 초기 스프린트 계획 (이력)

아래 목록과 alpha 2 기록은 초기 계획·당시 상태를 보존한 것입니다.
현재 Studio 우선순위와 검증 근거는 [Studio 개발 현황](STUDIO_STATUS.ko.md)을 참고하십시오.

1. GitHub 저장소 및 라이선스 확정, 이슈/RFC 공개 운영.
2. Java 21 JDBC Adapter SPI, PostgreSQL 읽기 전용 역할 및 통합 테스트.
3. MCP v2 SDK 실제 호스트 연동, 툴 응답 오류 및 인증/정책 검증.
4. 표준 스키마에 정규화 타입, 안정적 객체 ID, 스키마 변경 검출을 추가.
5. 메타데이터 정책과 테스트 벤치마크를 확정하고 GUI는 후속으로 분리.

## alpha 2 진행 현황 (당시 기록)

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
실제 Ollama의 합성 SQLite 읽기 평가는 운영자 환경에서 완료했지만,
AI 변경 후보의 실제 모델 품질과 PostgreSQL 실측은 별도 범위입니다.
[모델 평가 #24](https://github.com/EricSeokgon/dbnavi/issues/24)는 열린 상태이며,
이번 로컬 근거와 원격 이슈 반영 상태는 [Studio 개발 현황](STUDIO_STATUS.ko.md)에서 구분합니다.

## v0.5 DBNavi Studio 단계

| 버전 | 목표 | 상태 |
|---|---|---|
| alpha.1 | Tk 데스크톱 읽기 전용 작업공간, 기본 탐색·조회 Grid | 구현·기준 소스 CI 통합 검증 확인 |
| alpha.2 | 로컬 연결 프로파일 CRUD, 접속 검증, 단일 작업공간 전환 | 구현·기준 소스 CI 통합 검증 확인 |
| alpha.3 | 탐색 검색 및 선언 FK 기반 선택 범위 ERD | 구현·기준 소스 CI 통합 검증 확인 |
| alpha.4 | SQL 편집 탭, 키워드 표시/정리, 메타데이터 완성, 결과 검색/정렬 | 구현·기준 소스 CI 통합 검증 확인 |
| alpha.5 | AI Query Assistant, 명시 동의 및 검토 후 단일 테이블 조회 | 구현·기준 소스 CI 확인; 로컬 실제 모델 읽기 확인 |
| alpha.6 | 별도 합성 변경 창, 실제 값 검증/승인/최종 적용 및 증적 확인 | 구현·기준 소스 CI 통합 검증 확인 |
| alpha.7 | 구조화 Explain 트리, 진단, 계획 비교 및 감사 통계 | 구현·기준 소스 CI 통합 검증 확인 |
| alpha.8 | 조회·변경 이력 및 증적 확인 | 구현·기준 소스 CI 확인; [#76](https://github.com/EricSeokgon/dbnavi/issues/76) 종료 |

기준 소스는 `fbac5152439d8265c504f1978600c8f4cdc3f503`입니다.
[Python·Studio CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48315230587)와
[Java·PostgreSQL CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48315230627)의
성공을 확인했습니다. 이 결과는 이후의 로컬 정렬 보완·모델 설정·입력 안내
수정까지 원격에서 검증했다는 의미는 아닙니다.

Studio는 기존 Core Read 계약을 재사용합니다.
[Studio MVP #9](https://github.com/EricSeokgon/dbnavi/issues/9)와
[모델 평가 #24](https://github.com/EricSeokgon/dbnavi/issues/24)는 열린 상태입니다.
독립 승인 인증, 운영 쓰기, 더 넓은 실제 모델 평가와 Windows 수동 사용성
검증은 남아 있습니다. 운영자 Windows의 기본 합성 SQLite Tk 검사는
아래 최근 증분에서 별도로 확인했습니다.

## Studio의 최근 증분

이번 로컬 보완은 [RFC-0029](rfcs/0029-studio-ai-readiness.md)의 AI 입력 준비 상태 안내입니다.
AI 목록의 테이블 미선택을 정확히 안내하고, 유효한 입력과 새로운
동의가 있을 때만 제안을 시작하도록 구현했습니다. 전체 Python 회귀는
349개 중 336개 통과·13개 건너뜀입니다. 이후 운영자 Windows 로그에서
AI 표적 25개와 실제 Tk SQLite의 탐색·ERD·SQL·AI 경로 성공도 확인했습니다.
추가로 연결 관리 1개, 성능 1개, 이력 2개, 별도 합성 변경 2개의 PASS를
확인하여 **5개 Tk 스크립트의 총 10개 PASS**를 확보했습니다. 모두 기본
합성 SQLite 모드이며, AI 부분은 모의 모델입니다. 앞선 실제 Qwen 조회
확인과 구분하고 PostgreSQL·운영 DB·전체 화면 수동 QA로 확대하지 않습니다.

## 연결 프로필 감사 설정 추가

**[RFC-0030](rfcs/0030-studio-profile-audit.md) 구현·개발 환경 회귀·Windows SQLite 검증을 완료했습니다.**
SQLite/JDBC 프로필에서 초기화한 별도 감사 파일을 선택하면 기존 History와
감사 통계를 사용할 수 있습니다. 선택 필드를 생략한 기존 프로필은 그대로
읽으며, 파일 전체 이력 범위와 원천·프로필·JAR 파일 분리를 유지합니다.
프로필 검사 26개가 모두 통과했고 전체 Python 회귀는 366개 중 353개 통과,
13개 건너뜀입니다. 이후 사용자 Windows에서 표적 26개(1.680초, 건너뜀 없음)와
확장한 실제 Tk 감사·History·통계·프로필 전환 시나리오도 통과했습니다.
앞서 확보한 Windows 10 PASS와 이 새 시나리오는 범위가 겹치므로 독립 검사
개수로 합산하지 않습니다. 새 감사 경로의 실제 PostgreSQL 실행, Windows
수동 사용성 및 원격 반영·배포 준비는 별도 우선순위로
관리합니다. 검증 근거와 상세 범위는
[Studio 개발 현황](STUDIO_STATUS.ko.md)에 기록합니다.

## 최신 변경 통합과 PostgreSQL 감사 검증

최근 정렬 지시·모델 설정·입력 준비 안내·프로필 감사 보완을 동일한 개발 기준에
정리합니다. 오래된 README·명세 소개와 변경 가이드의 현재 범위를 바로잡고,
기존 실제 Tk PostgreSQL 연결 smoke에 `audit_db`·History·통계·비감사 전환 및
잘못된 감사 파일의 사전 거절을 추가합니다. 제품·명세 계약이나 버전을 바꾸는
증분은 아닙니다.

완료 근거는 변경이 포함된 정확한 커밋의 필수 CI와 실제 실행 단계입니다.
스크립트 추가나 과거 CI 성공만으로 완료 처리하지 않습니다.
[환경·실행·완료 조건](STUDIO_VALIDATION.ko.md)을 기준으로 확인합니다.
이 통합은 PR #81 및 정확한 main 커밋의 CI에서 완료했습니다. 이후 PR #82의
명시적 SQL 파일 열기·저장도 통합했으며, RFC-0032의 표시 결과 CSV도
[PR #83](https://github.com/EricSeokgon/dbnavi/pull/83)의 기능 커밋에서 구현·로컬 회귀와
Windows Studio 및 실제 Tk SQLite/PostgreSQL CI 검증을 완료했습니다. 각각의 기준
커밋과 검증 근거는 [Studio 개발 현황](STUDIO_STATUS.ko.md)에 구분해 기록합니다.
사용자 Windows PostgreSQL, 실제 PostgreSQL 모델 평가, 설치 패키지,
DB 전체·원본 값 내보내기와 자동 세션 복원은 후속 범위입니다.

## Windows 실행·배포 편의 증분

[RFC-0033](rfcs/0033-studio-windows-portable.md)은 명시적 프로필 선택 시작 화면과
Windows x64 SQLite 폴더형 포터블을 다룹니다. 새 파일의 배타적 생성, 기존 JDBC
프로필 보존, 표준 스트림이 없는 시작 오류 처리, 실제 frozen 실행 환경 진단과
패키지 출처·해시 검증을 포함합니다. [PR #84](https://github.com/EricSeokgon/dbnavi/pull/84)의
기능 커밋에서 실제 Windows EXE·최종 ZIP 재실행 및 기존 SQLite/PostgreSQL CI를
통과했습니다. 새 기능 63개를 포함한 로컬 전체 검사는 501개 중 488개 통과·13개
환경 건너뜀이며, 정확한 커밋·산출물은 [Studio 개발 현황](STUDIO_STATUS.ko.md)에
기록합니다. 후속 [RFC-0036](rfcs/0036-studio-portable-jdbc.md)은 선택적인 Java
실행 경로, frozen Windows의 외부 Java 환경 분리, 실제 PostgreSQL 진단과 최종 ZIP
재검증을 구현합니다. 해당 기능 커밋의 CI 근거는 [개발 현황 12절](STUDIO_STATUS.ko.md)에
기록합니다. Java/JAR는 외부 설치이며 비밀번호를 저장하지 않습니다. 설치 프로그램·
코드 서명과 사용자 장비의 네이티브 파일 선택창·DPI 수동 확인은 별도 단계로 유지합니다.

## 연결 설정 안내 증분

[RFC-0037](rfcs/0037-studio-connection-guidance.md)은 입력 형식·저장 상태에 맞는
준비 안내와 버튼 제어, 연결 오류별 고정 점검 안내, 비밀번호·삭제 확인창의 상태
재확인을 추가합니다. 입력 중 원천이나 Java를 실행하지 않으며 기존 프로필 형식과
명시적인 실제 연결 검사를 유지합니다. 해당 커밋의 검증은
[Studio 개발 현황 13절](STUDIO_STATUS.ko.md)에 기록합니다.
