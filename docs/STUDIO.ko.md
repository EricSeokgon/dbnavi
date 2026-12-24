# DBNavi Studio 실행 가이드

Studio를 처음 사용한다면 [판매·재고 샘플 가이드](STUDIO_DEMO.ko.md)를 참고하세요. **Create demo profiles**는 [배포된 alpha.9 포터블](https://github.com/EricSeokgon/dbnavi/releases/tag/v0.5.0-alpha.9) 이후에 추가한 기능입니다.

실행 가능한 Python/Tkinter 데스크톱 GUI입니다. 기본 작업공간은
v0.5.0-alpha.1에서 도입했으며, 아래에는 alpha.2부터 alpha.13까지 추가한
기능을 함께 안내합니다. 일반 Studio는 기존 읽기 전용 엔진을 재사용합니다.
별도 합성 변경 창의 범위와 검증 상태는 [개발 현황](STUDIO_STATUS.ko.md)을 참고하십시오.
아래의 Windows 소스 실행에는 Python 3.11 이상과 Tkinter가 포함된 Python 설치가 필요합니다.
별도 GUI 프레임워크 설치는 필요하지 않습니다. Linux에서 Tkinter가 없으면
배포판의 python3-tk 패키지 등을 별도로 설치합니다.

별도 시작 화면은 `python -m dbnavi.studio_launcher`로 엽니다. Windows x64 SQLite
포터블 미리보기와 기존 프로필 열기·생성, 동봉 런타임 진단은
[Windows 실행 가이드](STUDIO_WINDOWS.ko.md)에 구분해 설명합니다.

alpha.11부터 연결 관리자에서 저장하지 않은 설정을 버리기 전에 확인합니다.
[연결 설정 복원 방법](STUDIO_CONNECTIONS.ko.md)에서 **Revert changes** 사용 예를 확인하세요.

## 1. Windows / SQLite 실행

프로젝트 루트에서 PowerShell로 실행합니다. demo.sqlite가 이미 있다면
init-demo를 다시 실행하지 말고 기존 합성 DB를 사용하거나 새 이름을 지정합니다.

```powershell
python -m dbnavi --version
python -c "import tkinter; print(tkinter.TkVersion)"
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders
```

선택형 조회 이력이 필요하다면 별도 audit.sqlite를 init-audit로 생성하고
studio 명령에 --audit-db audit.sqlite를 추가합니다. 기존 이력의 transport는 cli입니다.

## 2. 화면 사용

왼쪽 Source explorer에서 허용된 테이블만 확인할 수 있습니다.
테이블을 선택하고 Describe table을 누르면 컬럼, 타입, NULL 여부, PK 및
선언된 FK를 표시합니다. 이때 실제 데이터 행은 조회하지 않습니다.
Insert SELECT template 버튼은 SQL workspace에 조회 SQL을 작성합니다.
기존 편집 내용이 있으면 교체 여부를 확인합니다.

SQL workspace에서 아래 SQL을 입력한 뒤 Bind values에 [1]을 입력합니다.
Rows는 100, Timeout은 1500(ms)로 두고 Run read query를 선택합니다.
Ctrl+Enter도 지원합니다.

```sql
SELECT id, amount
FROM orders
WHERE customer_id = ?
ORDER BY id
```

합성 SQLite의 예제 결과는 (1,12000), (2,8000)입니다.
반환 건수/소요시간과 서버 결과 제한 여부를 표시합니다.
문자열은 JSON 따옴표로 표시하고 긴 셀은 clipped로 표시합니다.
실패한 조회는 이전 결과를 지우며 오류 코드와 고정 안내를 제공합니다.

## 3. PostgreSQL / JDBC 실행

PostgreSQL 16의 별도 폐기용 합성 DB와 Java 21, pgjdbc 드라이버,
기존 DBNavi wire JAR를 사용합니다. README의 읽기 계정 초기 설정을
완료한 다음 환경변수 DBNAVI_JDBC_URL, DBNAVI_DB_USER,
DBNAVI_DB_PASSWORD, DBNAVI_DB_SCHEMA, DBNAVI_ALLOWED_TABLES를 기존
읽기 설정과 동일하게 지정합니다. 비밀번호를 명령어 또는 소스에 기록하지 않습니다.

```powershell
./java-core/build-wire.ps1
python -m dbnavi studio --engine jdbc --jdbc-jar java-core/build/dbnavi-wire.jar --pgjdbc-jar C:/drivers/postgresql.jar
```

JDBC 경로와 환경변수는 실제 설치 경로에 맞게 지정합니다.
SQL 지원 범위는 PostgreSQL 제한 SELECT 어댑터를 따릅니다.

## 4. 제공 범위와 후속 작업

연결 프로파일, 테이블 검색·선언 FK ERD, 메타데이터 자동완성, AI 조회,
별도 합성 변경 창, 실행 계획 분석 및 이력 화면은 alpha.2~8에서 추가했습니다.
alpha.9부터 SQL 파일을 열고 저장할 수 있습니다. 현재 검색·정렬된
반환 표시 셀만 저장하는 **Export displayed CSV**도
[PR #83](https://github.com/EricSeokgon/dbnavi/pull/83)의 기능 커밋에서 구현·로컬 및
원격 CI 검증을 완료했습니다. 원본 DB 전체를 내보내거나 잘린 값을 복구하지
않으며 표시 문자열·타입 태그·잘림 표시는 CSV에 남습니다. 각 기능의 사용 절차는
아래 가이드로 연결됩니다. 프로파일에 비밀번호를
저장하는 기능, 여러 DB 동시 연결, DB 전체·원본 값 내보내기, 강제 취소와 Windows 설치
패키지는 아직 제공하지 않습니다. 일반 Studio에서 운영 데이터 변경을
수행하는 기능도 제공하지 않습니다.

기준 소스의 Linux SQLite/PostgreSQL Tk 통합 경로와 Windows 컨트롤러 CI는
확인되어 있습니다. 사용자 Windows에서는 기본 합성 SQLite의 5개 Tk 검사와
추가 관리형 프로필 감사·History·통계 경로를 확인했습니다. 실제 로컬 모델의
AI 제안·검토·데모 결과 표시도 별도로 확인했으며, 전체 화면의 수동 사용성
검증과는 구분합니다.
기준 CI, 로컬 보완 작업 및 실제 모델 확인 범위는
[개발 현황과 검증 근거](STUDIO_STATUS.ko.md)에 정리합니다.

## 연결 관리자 추가 (alpha.2)
새 로컬 연결 프로파일 관리자는 [연결 관리 실행 가이드](STUDIO_CONNECTIONS.ko.md)를 참고하십시오. 위 직접 실행 방식은 유지합니다.

## 테이블 검색 및 ERD (alpha.3)
[ERD 실행 가이드](STUDIO_ERD.ko.md)를 참고하십시오. 표시 대상은 조회 정책상 보이는 테이블의 선언 FK이며 실제 행을 읽지 않습니다.

## SQL Editor 및 결과 탐색 (alpha.4부터)

alpha.12부터 SQL 본문에서 **Ctrl+F**를 누르면 현재 탭의 텍스트를 찾을 수 있습니다.
**F3**와 **Shift+F3**는 일치하는 위치를 순서대로 표시합니다. alpha.13부터는 **Ctrl+H**로
해당 위치만 바꾸거나 현재 탭에서 모두 바꿀 수 있습니다. SQL 편집기에서 **Ctrl+Z**를 누르면
전체 바꾸기도 한 번에 되돌립니다. 조회 결과는 별도의 **Search returned cells**에서 검색합니다.

[SQL Editor 실행 가이드](STUDIO_SQL.ko.md)를 참고하십시오. 최대 5개 로컬 편집 탭, 키워드 강조/정리, 명시적 메타데이터 자동완성, 반환 결과 검색/정렬을 제공합니다.
같은 가이드에서 Open SQL / Save SQL / Save SQL as와
Export displayed CSV의 파일 형식·확인 절차·검증 범위를 설명합니다.

## AI Query Assistant (alpha.5)
[AI Query 실행 가이드](STUDIO_AI.ko.md)를 참고하십시오. 선택 메타데이터와 명시 동의 기반 제안, 검토 후 1회 실행, 오류 진단/재제안 기능을 제공합니다. 로컬 보완에는 모델 제한 시간과 reasoning 옵션도 포함됩니다. 합성 SQLite의 실제 모델 평가 결과와 남은 품질 검증 범위는 [개발 현황](STUDIO_STATUS.ko.md)을 참고하십시오.

## Governed Write 운영자 창 (alpha.6)
일반 Studio는 읽기 전용으로 유지됩니다. 별도 합성 환경의 [변경 운영자 창 실행 가이드](STUDIO_CHANGE.ko.md)를 참고하십시오.

## Performance Analyzer (alpha.7)
[실행 계획 및 성능 분석 가이드](STUDIO_PERFORMANCE.ko.md)를 참고하십시오. 실제 SELECT를 실행하지 않는 구조화 Explain, 계획 비교, 선택적 로컬 감사 통계를 제공합니다.

## 조회 이력

직접 연결에 초기화된 `--audit-db`를 지정한 경우 History 탭에서 최근 최대 100개 메타데이터 기록을 읽을 수 있습니다. 파일 범위 및 변경 증적 확인 절차는 [이력 가이드](STUDIO_HISTORY.ko.md)를 참고하십시오.
