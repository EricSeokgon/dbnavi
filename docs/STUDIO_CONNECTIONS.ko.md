# DBNavi Studio 연결 관리

아래 CLI 예시는 Windows PowerShell의 프로젝트 루트에서 실행합니다. 소스 실행에는
Python 3.11 이상 및 Tkinter가 필요합니다. Windows 포터블은 Python·Tk를 동봉하며
시작 화면에서 프로필 저장소를 만들거나 열 수 있습니다. 포터블의 설치·검증 범위는
[Windows 실행 가이드](STUDIO_WINDOWS.ko.md)를 참고하십시오. 예제는 합성 데이터를 사용합니다.

## 1. 처음 한 번 초기화

```powershell
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi init-studio-profiles --profile-db studio-profiles.sqlite
```

기존 파일은 덮어쓰지 않습니다. 이미 생성되어 있다면 초기화 대신 기존
파일을 사용하십시오. 프로파일 파일은 원천 DB와 별도로 보관합니다.

조회 이력과 로컬 통계도 사용할 경우, 별도 감사 파일을 한 번 초기화합니다.
감사 기능을 사용하지 않으면 이 명령은 필요하지 않습니다.

```powershell
python -m dbnavi init-audit --audit-db studio-audit.sqlite
```

이 명령도 기존 파일을 덮어쓰지 않습니다. 프로파일 저장이나 연결 시에는
감사 파일을 자동으로 생성·초기화하지 않습니다.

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
| Audit DB (optional) | 선택 사항. Browse로 초기화한 studio-audit.sqlite 선택 |

Test connection은 읽기 인터페이스와 허용된 테이블의 메타데이터를 확인하며,
원천 데이터 행을 조회하지 않습니다.
Open workspace로 조회 창을 열고 SQL을 실행할 수 있습니다.
Disconnect / Profiles를 누르면 기존 조회 창을 닫고 연결 관리자로 돌아갑니다.
새 연결에는 이전 SQL, 바인딩 값, 결과 Grid, 로드한 이력이 남지 않습니다.
수정은 저장 후 적용되며 Delete는 프로파일만 삭제합니다.

### 저장하지 않은 설정 보호와 복원

이 기능은 **v0.5.0-alpha.11**부터 사용할 수 있습니다. [설계와 검증 범위](rfcs/0039-studio-profile-edits.md)
[공개된 alpha.10](https://github.com/EricSeokgon/dbnavi/releases/tag/v0.5.0-alpha.10)에는 포함되지 않았습니다.

- 저장된 연결을 편집하다 처음 상태로 돌리려면 **Revert changes → Yes**를 선택합니다.
  허용 테이블을 지우거나 잘못된 경로를 입력해 **Save profile**을 누를 수 없을 때도 복원됩니다.
  저장소를 다시 읽어 같은 버전인지 확인하며, 자동으로 저장하거나 연결하지 않습니다.
- 새 프로필은 저장본이 없으므로 **New**로 입력을 초기화합니다.
  프로필 전환, **New**, **Reload**, 창 닫기에서 입력이 사라질 때는 먼저 확인합니다.
  **No**가 기본값이며 입력과 기존 선택을 유지합니다. 저장하려면 **No → Save profile**을 누릅니다.
- 다른 창에서 프로필을 변경하거나 삭제했다면 복원을 중단하고 현재 입력을 남깁니다.
  필요한 설정을 확인해 둔 뒤 **Reload → Yes**로 목록을 새로 읽습니다.
- **Delete**는 저장된 프로필을 삭제합니다. 편집만 취소하려면 **Revert changes**를 사용하세요.

[샘플 연결](STUDIO_DEMO.ko.md)에서 **Demo A - Sales**의 **Allowed tables**를 지우고
**Demo B - Inventory**를 선택해 보세요. **No**를 누르면 판매 프로필에서 편집을 계속할 수 있습니다.
**Revert changes → Yes**를 누르면 허용 테이블이 복원되고 **Test connection**을 다시 누를 수 있습니다.

### 입력 준비 안내와 버튼 상태

[RFC-0037](rfcs/0037-studio-connection-guidance.md)을 포함하는 연결 관리자는 버튼 위에
입력 준비 상태를 별도로 표시합니다. 이 안내가 바뀌어도 하단의 연결 성공·실패 결과를
지우지 않습니다. 파일 선택·편집은 새 연결을 시작하지 않습니다.

| 표시 상태 | 다음 동작 |
|---|---|
| 이름·허용 테이블·주소·계정·경로 형식 안내 | 안내한 입력을 수정합니다. 유효한 입력 형식이 갖춰져야 Save profile이 활성화됩니다. |
| Save this profile before testing or opening. | 새 설정을 Save profile로 저장합니다. |
| Save edited settings before testing or opening. | 변경한 설정을 저장합니다. Test/Open은 미저장 상태에서 비활성화됩니다. |
| Saved settings are ready. | 저장된 설정으로 Test connection 또는 Open workspace를 직접 누릅니다. 실제 접속 성공을 뜻하는 문구는 아닙니다. |

준비 안내는 입력 형식과 저장된 값의 일치만 확인합니다. 입력할 때 파일의 존재·권한,
Java 버전·PATH, JAR 내용, DB·감사 파일이나 비밀번호를 검사하지 않습니다. Save와
Test/Open의 기존 경로 정규화·파일 분리·프로필 revision·원천 검사는 그대로 수행합니다.
Java 입력은 선택 사항이며 비워 둔 기존 JDBC 프로필도 사용할 수 있습니다.

비밀번호 또는 삭제 확인창이 열린 동안에는 중복 작업을 시작하지 않습니다. 확인창
전후로 선택 프로필·입력·지원 범위·창 상태를 비교하고, 입력을 바꿨다가 되돌린 경우도
해당 작업을 취소합니다. 저장소에서 프로필이 수정됐다면 다시 불러와 확인합니다.
잘못된 미저장 초안이 있어도 **Delete**는 별도 확인 후 선택한 저장 프로필만 삭제할 수 있습니다.

### 연결 오류 확인

연결 관리자는 오류 코드에 맞는 고정 안내를 표시하며 원본 예외·명령·비밀번호나 경로를
오류 메시지에 덧붙이지 않습니다. 다음 안내는 점검할 항목이며 실제 원인을 단정한 진단은 아닙니다.

| 오류 코드 | 확인할 내용 |
|---|---|
| INVALID_ARGUMENT | 연결 입력 형식을 확인하고 유효한 설정을 저장합니다. SQL 편집 안내로 표시하지 않습니다. |
| SQL_DENIED | 저장 프로필을 Reload하고 읽기 계정·허용 범위를 확인합니다. 저장할 때는 이름 중복도 확인합니다. |
| SOURCE_UNAVAILABLE · JDBC | 로컬 PostgreSQL, 읽기 계정, Java·두 JAR, 선택형 Audit DB를 확인합니다. Java executable로 기존 Java 21 이상 실행 파일을 지정할 수 있습니다. |
| SOURCE_UNAVAILABLE · SQLite | SQLite 파일과 읽기 권한, 선택형 Audit DB를 확인합니다. |
| QUERY_TIMEOUT | 제한 시간 안에 연결 검사를 마치지 못했습니다. 로컬 원천 상태를 확인한 뒤 직접 다시 검사합니다. |

이 안내만으로 비밀번호 오류, Java 버전 또는 파일 손상을 확정하지 않습니다.
Java/JAR 경로의 Windows 문자 집합 제약과 상세 진단은 아래 PostgreSQL 절 및
[Windows 가이드](STUDIO_WINDOWS.ko.md)를 따릅니다.

## 3. PostgreSQL 연결

loopback 주소에서 실행하는 PostgreSQL과 기존 읽기 전용 계정을 준비합니다.
별도로 설치한 Java 21 이상, 현재 소스와 맞는 DBNavi wire JAR, 신뢰하는 출처의
PostgreSQL JDBC 드라이버가 필요합니다. 앱은 Java나 JAR를 다운로드하거나
PostgreSQL을 설치·시작하지 않습니다.

RFC-0036을 포함하는 소스와 Windows 포터블 연결 관리자는 모두 `jdbc`를 선택할 수
있습니다. 이전 RFC-0033~0035 포터블은 SQLite 범위이므로 새 소스의 JDBC 설명을
그 ZIP의 지원·검증 근거로 사용하지 않습니다. 커밋별 실제 frozen 검증은
[Studio 개발 현황](STUDIO_STATUS.ko.md)에 기록합니다.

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
| Java executable (optional) | Browse로 별도 Java 설치의 `bin/java.exe` 선택. 예: `C:\Program Files\Java\jdk-21\bin\java.exe` |
| Audit DB (optional) | 선택 사항. Browse로 초기화한 로컬 감사 파일 선택 |

실제 설치 경로와 허용 테이블을 입력하고 **Save profile → Test connection →
Open workspace** 순서로 진행합니다. **Java executable (optional)**에는 실행 파일의
절대 경로를 지정합니다. Java와 두 JAR의 전체 경로에는 영문·숫자 중심의 경로를
권장하며 공백은 허용합니다. 이 경로들은 선택한 JDK의 Windows 네이티브 코드 페이지로
손실 없이 표현되어야 합니다. 표현할 수 없는 문자가 있으면 Java 설치의 `java.dll`을
찾지 못하거나 JAR의 `io.dbnavi.WireMain`을 불러오지 못할 수 있습니다. 사용 가능한
문자 범위는 선택한 JDK와 Windows 환경에 따릅니다. Studio·설정·프로필·감사 파일의
한글 경로 검사와 외부 Java/JAR 경로의 지원 범위는 구분합니다. 근거와 대응은
[Windows 실행 가이드](STUDIO_WINDOWS.ko.md)에 있습니다.
SQLite 프로필에서는 이 필드를 사용하지 않습니다.

Java 입력을 비우면 저장된 `java_executable` 키를 생략하고 기존 PATH 사용 방식을
유지합니다. frozen Windows에서는 번들 경로를 제외한 PATH의 절대 경로 항목에서
외부 `java.exe`를 찾습니다. 현재 작업 폴더의 실행 파일이나 `.bat`/`.cmd` 실행기는
이 검색에 사용하지 않습니다. Java를 찾지 못하면 Browse로 실제 `java.exe`를 지정해
저장한 뒤 다시 검사합니다.

기존 JDBC 프로필은 Java 필드를 추가하지 않아도 읽을 수 있습니다. 새 선택형 필드를
저장한 프로필은 이를 모르는 구버전의 엄격한 리더에서 거부될 수 있습니다. Java 필드를
추가하기 위해 프로필 저장소를 다시 초기화하거나 원천 DB를 변경할 필요는 없습니다.

각 Test connection / Open workspace에서 읽기 계정의 비밀번호를 별도로
입력합니다. 비밀번호는 저장되지 않으며 해당 조회 세션 메모리에만 유지합니다.
운영 환경에 필요한 OS 자격증명 저장소, TLS/원격 연결 및 독립 승인 인증은
아직 지원하지 않습니다. 저장된 경로·사용자명도 민감한 설정이므로
프로파일 파일을 Git에 커밋하지 마십시오.

직접 실행하는 기존 studio --db / --engine jdbc 방식은 그대로 유지합니다.
관리형 `--profile-db` 모드에서 감사 파일은 저장 프로파일로 지정합니다.
`--profile-db`와 직접 연결 옵션인 `--audit-db`를 함께 전달하면 계속
거부됩니다. 메타데이터·글로서리의 관리형 프로파일 설정은 별도 범위입니다.

## 4. 선택형 감사 파일 설정

이 절은 [RFC-0030](rfcs/0030-studio-profile-audit.md)의 로컬 증분입니다.
구현과 환경별 검증 상태는 [Studio 개발 현황](STUDIO_STATUS.ko.md)을 참고하십시오.

1. 위 `init-audit` 명령으로 별도 감사 파일을 준비합니다. 이미 초기화한
   파일이 있으면 그대로 사용합니다.
2. 새 프로파일을 만들거나 기존 프로파일을 불러옵니다. SQLite와 JDBC 모두
   **Audit DB (optional)**의 Browse로 기존 감사 파일을 선택할 수 있습니다.
   저장하는 경로는 절대 경로여야 합니다.
3. **Save profile**을 누릅니다. 변경한 설정은 저장한 뒤 Test connection이나
   Open workspace에 적용합니다. 연결 검사 중이거나 작업공간이 열려 있으면
   설정 편집과 Browse를 사용할 수 없습니다.
4. **Test connection**으로 확인한 뒤 **Open workspace**를 누릅니다. 두 작업은
   원천 메타데이터를 조회하기 전에 감사 파일의 형식과 사용 가능 여부를 확인합니다.
   파일이 없거나 올바른 감사 파일이 아니면 연결을 중단하며, 감사 없는 세션으로
   대신 연결하지 않습니다. 연결 검사 자체는 감사 이벤트를 남기지 않습니다.
5. 작업공간에서 조회한 뒤 **History**를 새로고침하거나 Performance의
   **Local audit statistics**를 확인합니다. 자세한 범위는
   [이력 가이드](STUDIO_HISTORY.ko.md)와 [성능 가이드](STUDIO_PERFORMANCE.ko.md)에 있습니다.

감사 파일은 프로파일 저장소 및 SQLite 원천 DB와 다른 파일이어야 합니다.
JDBC에서는 DBNavi wire JAR, 드라이버 JAR 및 선택한 Java 실행 파일과도 분리합니다. 같은 경로뿐 아니라
탐지되는 동일 파일 별칭·하드링크도 Save와 Test/Open에서 거부합니다.
Save는 경로와 설정을 저장하며 감사 파일을 초기화·마이그레이션하거나 시험 쓰기를
하지 않습니다. 연결 검사 성공만으로 이후 감사 이벤트 쓰기까지 보장하지는 않습니다.

이력과 통계는 **선택한 감사 파일 전체 범위**입니다. 여러 프로파일이나 CLI 호출이
같은 파일을 쓰면 다른 세션의 기록도 표시될 수 있으며, 현재 프로파일 전용 이력이
아닙니다. 프로파일별 분리를 원하면 각각 별도 감사 파일을 초기화해 선택합니다.

입력란을 비우고 Save하면 `audit_db` 키를 생략하며 기존의 감사 없는 모드로
돌아갑니다. 프로파일 삭제나 감사 설정 제거는 감사 파일과 기존 이벤트를 삭제하지
않습니다. 프로파일에는 감사 파일의 경로만 저장하며 감사 내용, SQL, 결과 행이나
비밀번호를 저장하지 않습니다.

기존 프로파일은 변경 없이 읽습니다. 새 `audit_db` 필드에는 빈 값이나 `null` 대신
유효한 절대 경로를 저장하고, 사용하지 않으면 필드 자체를 생략합니다. 이 필드를
모르는 구버전의 엄격한 리더는 해당 프로파일을 거부하며 감사 설정을 조용히 무시하지
않습니다.

## 선택형 실행 계획 (alpha.7)

`python -m dbnavi studio --profile-db studio-profiles.sqlite --enable-query-explain`로
관리형 세션에 구조화 Explain을 활성화할 수 있습니다. 감사 파일 선택과 별개의
세션 옵션이며 저장 프로파일은 변경하지 않습니다. 감사 파일을 선택하는 것만으로
Explain이 활성화되지는 않습니다. [실행 계획 가이드](STUDIO_PERFORMANCE.ko.md)를 참고하십시오.

## 통합 검증

`python -m scripts.verify_studio_connections`는 임시 SQLite 원천과 감사 파일로
관리형 연결을 확인합니다. 준비된 폐기용 PostgreSQL 환경에서는 `--postgres`를
추가해 실제 JDBC의 감사 연결·History·통계·비감사 전환과 잘못된 감사 파일의
사전 거절까지 확인합니다. 필요한 환경, 완료 조건 및 CI 근거 구분은
[Studio 통합 검증](STUDIO_VALIDATION.ko.md)에 정리했습니다.

RFC-0036의 Windows CI는 별도의 새 PostgreSQL 17 합성 클러스터와 Java 21을 사용해
실제 포터블 EXE의 프로필 저장·연결 검사·작업공간·메타데이터·바인딩 조회·범위 거절·
감사·이력·종료를 확인하도록 구성했습니다. 실제 통과 여부는 해당 커밋의 CI 근거로
확인합니다. `--check-runtime`은 계속 Java를 호출하지 않는 SQLite 진단이고, 별도
`--check-jdbc-runtime`은 명시적으로 지정한 폐기용 PostgreSQL 자료만 사용하는
추가 진단입니다. 자세한 구성은 [Windows 실행 가이드](STUDIO_WINDOWS.ko.md)에 있습니다.
