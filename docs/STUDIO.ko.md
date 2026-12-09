# DBNavi Studio 실행 가이드 (v0.5.0-alpha.1)

실행 가능한 Python/Tkinter 데스크톱 GUI입니다. 첫 버전은 기존 읽기 전용
엔진을 재사용하며, 운영 DB 사용이나 데이터 변경은 지원하지 않습니다.
Windows에서는 Python 3.11 이상과 Tkinter가 포함된 Python 설치가 필요합니다.
별도 GUI 프레임워크 설치는 필요하지 않습니다. Linux에서 Tkinter가 없으면
배포판의 python3-tk 패키지 등을 별도로 설치합니다.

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

## 4. 현재 미지원 기능

저장된 연결 프로파일/비밀번호 관리자, 여러 DB 동시 연결, ERD,
SQL 자동완성, 실제 AI 모델 연동, GUI 변경 승인·UPDATE, 내보내기,
강제 취소, 패키징된 Windows 설치 프로그램은 후속 단계입니다.
실제 Tk 위젯 검증은 Linux 가상 디스플레이에서 수행하도록 CI를 구성했으며
Windows에서는 Tk 설치와 컨트롤러 검증을 수행합니다. Windows 실제 화면의
사용성 검증은 별도로 필요합니다.

## 연결 관리자 추가 (alpha.2)
새 로컬 연결 프로파일 관리자는 [연결 관리 실행 가이드](STUDIO_CONNECTIONS.ko.md)를 참고하십시오. 위 직접 실행 방식은 유지합니다.

## 테이블 검색 및 ERD (alpha.3)
[ERD 실행 가이드](STUDIO_ERD.ko.md)를 참고하십시오. 표시 대상은 조회 정책상 보이는 테이블의 선언 FK이며 실제 행을 읽지 않습니다.

## SQL Editor 및 결과 탐색 (alpha.4)
[SQL Editor 실행 가이드](STUDIO_SQL.ko.md)를 참고하십시오. 최대 5개 로컬 편집 탭, 키워드 강조/정리, 명시적 메타데이터 자동완성, 반환 결과 검색/정렬을 제공합니다.

## AI Query Assistant (alpha.5)
[AI Query 실행 가이드](STUDIO_AI.ko.md)를 참고하십시오. 선택 메타데이터와 명시 동의 기반 제안, 검토 후 1회 실행, 오류 진단/재제안 기능을 제공합니다. 실제 모델 품질은 별도 검증 과제입니다.

## Governed Write 운영자 창 (alpha.6)
일반 Studio는 읽기 전용으로 유지됩니다. 별도 합성 환경의 [변경 운영자 창 실행 가이드](STUDIO_CHANGE.ko.md)를 참고하십시오.

## Performance Analyzer (alpha.7)
[실행 계획 및 성능 분석 가이드](STUDIO_PERFORMANCE.ko.md)를 참고하십시오. 실제 SELECT를 실행하지 않는 구조화 Explain, 계획 비교, 선택적 로컬 감사 통계를 제공합니다.

## 조회 이력

직접 연결에 초기화된 `--audit-db`를 지정한 경우 History 탭에서 최근 최대 100개 메타데이터 기록을 읽을 수 있습니다. 파일 범위 및 변경 증적 확인 절차는 [이력 가이드](STUDIO_HISTORY.ko.md)를 참고하십시오.
