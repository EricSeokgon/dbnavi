# DBNavi Studio 연결 관리 (v0.5.0-alpha.2)

Windows PowerShell에서 프로젝트 루트로 이동합니다. Python 3.11 이상 및
Tkinter가 필요합니다. 합성 데이터만 사용하십시오.

## 1. 처음 한 번 초기화

```powershell
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi init-studio-profiles --profile-db studio-profiles.sqlite
```

기존 파일은 덮어쓰지 않습니다. 이미 생성되어 있다면 초기화 대신 기존
파일을 사용하십시오. 프로파일 파일은 원천 DB와 별도로 보관합니다.

## 2. 연결 관리자 실행

```powershell
python -m dbnavi studio --profile-db studio-profiles.sqlite
```

New 버튼으로 새 설정을 입력한 후 Save profile을 누릅니다.

| SQLite 설정 | 예시 |
|---|---|
| Profile name | Local SQLite |
| Engine | sqlite |
| Allowed tables | customers,orders |
| SQLite file | Browse 버튼으로 demo.sqlite 선택 |

Test connection은 실제 읽기 인터페이스와 허용된 테이블 목록을 확인합니다.
Open workspace로 조회 창을 열고 SQL을 실행할 수 있습니다.
Disconnect / Profiles를 누르면 기존 조회 창을 닫고 연결 관리자로 돌아갑니다.
새 연결에는 이전 SQL, 바인딩 값, 결과 Grid가 남지 않습니다.
수정은 저장 후 적용되며 Delete는 프로파일만 삭제합니다.

## 3. PostgreSQL 연결

PostgreSQL 16 폐기용 합성 DB와 기존 읽기 전용 계정을 준비합니다.
Java 21, DBNavi wire JAR, pgjdbc JAR가 필요합니다.

| PostgreSQL 설정 | 예시 |
|---|---|
| Profile name | Local PostgreSQL |
| Engine | jdbc |
| Allowed tables | customers,orders |
| JDBC URL | jdbc:postgresql://127.0.0.1:5432/dbnavi_test |
| Reader user | dbnavi_reader |
| Schema | dbnavi_demo |
| DBNavi wire JAR | Browse로 java-core/build/dbnavi-wire.jar 선택 |
| PostgreSQL driver JAR | 설치한 PostgreSQL JDBC 드라이버 선택 |

각 Test connection / Open workspace에서 읽기 계정의 비밀번호를 별도로
입력합니다. 비밀번호는 저장되지 않으며 해당 조회 세션 메모리에만 유지합니다.
운영 환경에 필요한 OS 자격증명 저장소, TLS/원격 연결 및 독립 승인 인증은
아직 지원하지 않습니다. 저장된 경로·사용자명도 민감한 설정이므로
프로파일 파일을 Git에 커밋하지 마십시오.

직접 실행하는 기존 studio --db / --engine jdbc 방식은 그대로 유지합니다.
관리형 --profile-db 모드에서는 직접 연결 옵션과 감사/메타데이터/글로서리
옵션을 혼합하지 않습니다. 이 기능은 다음 단계에서 확장합니다.

## 선택형 실행 계획 (alpha.7)
`python -m dbnavi studio --profile-db studio-profiles.sqlite --enable-query-explain`로 관리형 세션에 구조화 Explain을 활성화할 수 있습니다. 저장 프로파일은 변경하지 않습니다. [실행 계획 가이드](STUDIO_PERFORMANCE.ko.md)를 참고하십시오.
