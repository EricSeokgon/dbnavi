# Studio Windows 포터블 실행 가이드

**v0.5.0-alpha.11**부터 연결 관리자에서 저장한 설정으로 돌아가려면
**Revert changes → Yes**를 선택하세요. 저장하지 않은 설정을 유지하려면
프로필 전환 확인창에서 **No**를 누르세요. [연결 가이드](STUDIO_CONNECTIONS.ko.md)

**v0.5.0-alpha.10**부터 시작 화면에서 **Create demo profiles**를 선택하면
판매·재고 샘플 두 개와 예제 SQL을 한 폴더에 만들 수 있습니다.
[샘플 실행 가이드](STUDIO_DEMO.ko.md)에서 연결 전환 순서와 예상 결과를 확인하세요.
기존 [alpha.9 포터블](https://github.com/EricSeokgon/dbnavi/releases/tag/v0.5.0-alpha.9)에는 이 버튼이 없습니다.

## 실행 범위

Windows x64용 포터블 미리보기는 Python·Tk·SQLite 런타임을 한 폴더에 포함합니다.
ZIP 전체를 풀고 `DBNaviStudio/DBNaviStudio.exe`를 실행합니다. `_internal` 폴더와
동봉 파일도 함께 유지합니다. 프로그램 폴더를 옮길 때는 그 폴더 전체를 옮깁니다.

RFC-0036을 포함하는 포터블은 **SQLite와 외부 Java를 사용하는 로컬 PostgreSQL의
기존 읽기 작업공간**을 지원합니다. 탐색·ERD·SQL 편집 및
명시적 SQL 파일 저장·표시 결과 CSV·AI 읽기 검토·선택형 감사 파일의 이력/통계를
기존 흐름으로 사용합니다. 원천 연결과 모델 전송은 계속 각 화면의 명시적 동작을
요구합니다. Ollama 서버와 모델은 별도로 실행하며 실행 파일에 모델을 포함하지 않습니다.

연결 관리자의 **Engine**에서 `sqlite` 또는 `jdbc`를 선택합니다. 기존 JDBC 프로필도
같은 저장·검사·열기 흐름으로 사용하며 Java 실행 파일을 선택형 필드로 지정할 수
있습니다. Java·DBNavi wire JAR·PostgreSQL JDBC 드라이버·PostgreSQL 서버는 별도
설치가 필요하고 ZIP에 포함하지 않습니다. 앱이 이를 다운로드하거나 서버를 자동
시작하지 않습니다. 이전 RFC-0033~0035 포터블은 계속 SQLite 범위입니다.

Core Read 계약은 `0.1.0-draft`를 유지합니다. 포터블 ZIP은 코드 서명 전 단계의
테스트용 빌드입니다. 설치·제거 프로그램, 자동 업데이트, 레지스트리 등록,
파일 연결과 자동 프로필 탐색은 제공하지 않습니다.

## 처음 실행하기

1. ZIP을 쓰기 가능한 새 폴더에 풉니다. ZIP 안에서 EXE만 꺼내 실행하지 말고
   `DBNaviStudio.exe`와 `_internal`이 들어 있는 폴더 전체를 보관합니다.
2. `DBNaviStudio.exe`를 실행합니다. 샘플을 사용하려면 **Create demo profiles**에서
   로컬 폴더를 선택하고 5단계로 이동합니다.
3. 연결 프로필 저장소가 있다면 **Open profile store**로 그 파일을 고릅니다.
   이 파일은 연결 설정용 저장소이며 조회할 SQLite 원천 DB와 구분합니다.
4. 처음이라면 **Create profile store**로 새 저장소 파일 이름을 정합니다.
   기존 파일을 덮어쓰지 않으며 폴더를 자동 생성하지 않습니다.
5. 기존 SQLite 프로필이 있다면 해당 프로필을 선택하고 **Test connection →
   Open workspace** 순서로 진행합니다. 설정을 수정했다면 먼저 **Save profile**을 누릅니다.
6. 새 연결은 **New**를 누르고 **Profile name**, **Engine: sqlite**, **Allowed tables**,
   **SQLite file**을 입력합니다. `SQLite file`의 **Browse**로 조회할 기존 원천 DB를
   선택하고, 실제로 존재하는 허용 테이블 이름을 소문자·쉼표 구분으로 지정합니다.
   이후 **Save profile → Test connection → Open workspace** 순서로 진행합니다.

시작 화면에서 파일 선택을 취소하거나 잘못된 파일을 고르면 다시 선택할 수 있습니다.
잘못된 기존 파일을 새 저장소로 자동 초기화하지 않습니다. 마지막 선택 경로나
비밀번호를 시작 화면에서 별도로 저장하지 않습니다.

**Create profile store**는 연결 설정용 파일만 만듭니다. **SQLite file**에는 이미 있는 조회 대상 DB를
지정합니다. **Audit DB (optional)**은 이미 초기화한 별도 감사 파일이 있을 때만
선택하고, 없으면 비워 둡니다. 원천 DB·프로필·감사 파일을 같은 파일로 지정하지
않습니다. 감사 파일을 지정하지 않은 연결에서는 감사 기반 History·통계가 제공되지 않습니다.

Explain 선택은 기존 관리형 프로필의 별도 opt-in입니다. 켜지 않은 경우 기존 기본
정책을 유지하며, 켜더라도 실제 실행이나 자동 튜닝을 허용하는 것은 아닙니다.

## PostgreSQL 연결하기

RFC-0037을 포함한 연결 관리자에서는 입력 준비 안내에 따라 필수 설정을 채우고
저장합니다. 미저장 편집이 있으면 Test/Open이 비활성화되며, 입력 안내는 기존 연결
결과 메시지와 별도로 표시합니다. 입력 중 파일·Java·DB를 자동 검사하지 않습니다.
오류별 점검 항목과 확인창 상태 보호는 [연결 관리 가이드](STUDIO_CONNECTIONS.ko.md)에 있습니다.

먼저 loopback 주소에서 실행 중인 PostgreSQL과 조회 권한만 가진 계정, 별도 Java 21
이상, 현재 DBNavi 소스에 맞는 wire JAR 및 신뢰하는 PostgreSQL JDBC 드라이버 JAR를
준비합니다. Java와 두 JAR는 프로그램 번들 밖의 영문·숫자 중심 경로에 보관하는
것을 권장합니다. 공백은 허용하며 실제 경로를 Browse로 선택합니다.

1. 연결 관리자에서 **New → Engine: jdbc**를 선택합니다.
2. **JDBC URL (loopback)**에 `jdbc:postgresql://127.0.0.1:5432/dbnavi_test`와 같은
   실제 로컬 DB 주소를 입력하고 **Reader user**, **Schema**, **Allowed tables**를 지정합니다.
3. **DBNavi wire JAR**와 **PostgreSQL driver JAR**의 Browse로 각각의 기존 JAR를 선택합니다.
4. **Java executable (optional)**의 Browse로 별도 Java 설치의 `bin/java.exe`를
   선택합니다. 예를 들어 `C:\Program Files\Java\jdk-21\bin\java.exe`이며 실제 설치
   경로를 사용합니다. Java 설치 경로는 영문·숫자 중심의 경로를 사용하고 공백은 허용합니다.
5. **Save profile → Test connection → Open workspace** 순서로 진행합니다.
   검사와 열기마다 읽기 계정의 비밀번호를 입력하며 프로필에는 저장하지 않습니다.

Java 필드를 비우면 기존처럼 PATH를 사용합니다. frozen Windows에서는 번들 경로를
제외한 PATH에서 외부 `java.exe`를 선택하며 현재 작업 폴더나 배치 파일을 대신
실행하지 않습니다. 기존 Java 필드 없는 JDBC 프로필을 자동 변환하지 않습니다.
연결이 실패하면 먼저 Browse로 실제 Java 실행 파일을 지정해 저장합니다.
프로필 필드·감사 파일 분리·비밀번호 범위는 [연결 관리 가이드](STUDIO_CONNECTIONS.ko.md)에 있습니다.

Java 설치 경로와 두 JAR의 전체 경로는 **선택한 JDK의 Windows 네이티브 코드
페이지로 변환했다가 되돌려도 손실 없이 표현되어야** 합니다. Java 21 실행기는
자체 DLL 탐색과 클래스경로 인자 처리에 이 코드 페이지의 영향을 받습니다.
표현할 수 없는 문자가 Java 설치 경로에 있으면 `java -version`부터
`could not find java.dll`로 실패할 수 있고, JAR 경로에 있으면
`Could not find or load main class io.dbnavi.WireMain`으로 연결에 실패할 수 있습니다.
실제 Windows CI에서도 이 두 실패를 확인했습니다.

이 경우 Java와 JAR를 영문·숫자·공백으로 된 경로에 준비하고 프로필에서 다시
선택해 저장합니다. 사용 가능한 문자 범위는 선택한 JDK와 Windows 환경에 따릅니다.
Studio EXE·설정·프로필·감사 파일의 한글 경로 검사는 유지하며 외부 Java/JAR 경로의
지원 범위와 구분합니다.
[OpenJDK 21 실행기 소스](https://github.com/openjdk/jdk21u/blob/44be5c6faa2608aa81e9bf95d7aeb669a5308e1c/src/java.base/windows/native/libjli/java_md.c),
[Windows 명령행 인자 처리](https://github.com/openjdk/jdk21u/blob/44be5c6faa2608aa81e9bf95d7aeb669a5308e1c/src/java.base/windows/native/libjli/cmdtoargs.c),
[Adoptium의 동일 오류 보고](https://github.com/adoptium/adoptium-support/issues/1066).

## 키보드 사용

시작 화면은 **Open profile store**, 연결 관리자는 **Profile name**, 작업공간은
탐색기 검색칸에 초기 포커스를 요청합니다. Tab / Shift+Tab으로 일반 컨트롤을
이동하고, 작업공간의 **Keyboard (F1)** 버튼이나 F1로 단축키를 확인합니다.

| 키 | 동작 |
|---|---|
| F6 / Shift+F6 | 다음 / 이전 포커스를 받을 수 있는 컨트롤로 이동. SQL·질문·검토 텍스트에서도 빠져나올 수 있습니다. |
| Ctrl+F6 / Ctrl+Shift+F6 | 다음 / 이전 작업공간 화면으로 이동. 포커스는 선택한 화면의 탭 제목으로 이동합니다. |
| Ctrl+PageUp / Ctrl+PageDown | SQL workspace 안에서 이전 / 다음 SQL 쿼리 탭으로 이동합니다. |
| F1 | 단축키 도움말을 표시합니다. |
| SQL 편집기의 Ctrl+F | alpha.12부터 현재 SQL 탭에서 찾기를 엽니다. |
| SQL 편집기의 Ctrl+H | alpha.13부터 [찾기 및 바꾸기](STUDIO_SQL.ko.md)를 엽니다. **Replace**로 한 곳을, **Replace all**로 현재 탭의 모든 일치 항목을 바꿉니다. |
| SQL 편집기의 Ctrl+Z | 마지막 편집을 취소합니다. 전체 바꾸기도 한 번에 되돌립니다. |
| F3 / Shift+F3 | 다음 / 이전 일치 위치를 표시합니다. 찾기 입력 칸에서는 Enter / Shift+Enter도 사용할 수 있습니다. |
| Esc | 찾기와 바꾸기 입력값을 지우고 편집기로 돌아갑니다. 이미 바꾼 SQL은 유지됩니다. |
| SQL 편집기의 Tab | 기존처럼 탭 문자를 입력합니다. |

화면·쿼리 탭 전환은 작업 중에는 시작하지 않습니다. F6의 포커스 이동은 사용할
수 있습니다. 쿼리 탭을 바꾸면 찾기·바꾸기 입력값과 실행 취소 기록이 초기화됩니다.
SQL, 바인딩, 제한값, 반환 결과, 결과 검색·정렬, 미저장 상태는 탭마다 유지됩니다. 읽기 전용 요청 검토 텍스트도
키보드로 접근할 수 있습니다.

위 이동 키는 조회·연결·모델 전송을 시작하지 않습니다. 기존 SQL 편집기의
**Ctrl+Enter는 명시적인 조회 실행**이며, AI는 별도의 전송 동의·제안 생성·정확한
요청 검토·실행 확인을 계속 사용합니다. 기존 Ctrl+O, Ctrl+S, Ctrl+Shift+S 및
Ctrl+Space는 SQL 편집기에 그대로 적용합니다.

프로필의 **Browse**는 현재 편집할 수 있는 SQLite/JDBC 파일 필드에만 적용합니다.
파일 선택을 취소하면 입력을 보존하고, 선택 중 프로필·폼·연결 상태가 달라지면
반환된 경로를 적용하지 않습니다. 파일 선택창이나 경로 처리 오류는 고정된 안내를
표시합니다. 성공해도 미저장 경로 필드만 바꾸며 연결하려면 기존 저장·검사 절차를
따릅니다.

## 큰 글꼴과 작은 창에서 사용하기

RFC-0035를 포함하는 소스는 현재 Tk 배율과 글꼴을 기준으로 일반 Studio의 표 행
높이를 계산합니다. 작업 버튼은 창 너비에 맞춰 다음 줄로 배치되고, 안내·상태
문구는 할당된 너비에서 줄바꿈합니다. 초기·최소 창 크기는 Tk가 보고한 화면 크기
안으로 제한합니다. 실제 Windows 작업 영역이나 모니터 위치를 탐지하지는 않습니다.

시작 화면, 연결 관리자의 오른쪽 입력 폼과 일반 작업공간의 각 화면에 가로·세로
스크롤바를 제공합니다. 영역이 작으면 해당 스크롤바로 이동하거나 Tab / Shift+Tab,
작업공간의 F6 / Shift+F6로 컨트롤에 포커스를 옮깁니다. 포커스를 받은 컨트롤은
해당 영역 안에서 보이도록 이동합니다. SQL 편집기·검토 텍스트·표의 기존 스크롤은
유지하며 전역 마우스 휠 동작은 추가하지 않습니다.

창 크기와 포커스를 바꾸어도 입력 필드, SQL·바인딩·제한값·결과·검색·정렬,
파일·미저장 상태, AI 동의와 정확한 요청 검토는 유지합니다. 연결·조회·모델 전송과
SQL 파일·표시 CSV 저장은 계속 기존의 명시적 작업과 확인 절차를 사용합니다.
ERD 관계 표와 탐색 컨트롤은 포함하지만 **ERD 캔버스 카드의 글꼴 배치와 별도
합성 변경 운영자 창은 이 배율 대응 범위에서 제외**합니다.

이 구현은 해당 기능 커밋의 실제 Tk·Windows 소스/frozen 검증을 통과했습니다.
내장 진단은 새 Tk 창마다 위젯 생성 전에 96/120/144 DPI에 해당하는 배율을 설정하여 100%/125%/150%
조건을 검사합니다. 이는 실제 Windows 설정의 배율 변경이나 배율이 다른 모니터
사이에서 창을 옮긴 검증이 아닙니다. 제품 실행 시에는 Tk 배율을 읽기만 하며
OS DPI 설정이나 프로세스 DPI 인식 수준을 변경하지 않습니다. 사용자 장비의
모니터 전환·네이티브 파일 선택창·스크린리더 사용성은 별도로 확인해야 합니다.

## 명시적인 저장소로 시작하기

PowerShell에서 실행 파일과 기존 프로필 저장소의 실제 경로를 사용합니다.
Windows GUI EXE의 완료를 기다려야 하는 진단 작업에는 `Start-Process -Wait`를
사용하고 반환된 프로세스의 `ExitCode`를 확인합니다.

```powershell
$taskExe = 'C:\Tools\DBNaviStudio\DBNaviStudio.exe'
$taskProfiles = 'C:\AIworkspace\dbnavi-ollama-eval\studio-profiles.sqlite'

Start-Process -FilePath $taskExe -ArgumentList @(
    '--profile-db', ('"' + $taskProfiles + '"')
)
```

Explain opt-in을 사용하려면 위 인자 목록에 `--enable-query-explain`을 추가합니다.
프로필 파일 이름은 예시이며 실제로 사용하는 저장소를 선택해야 합니다.

## 실행 환경 진단

`--check-runtime REPORT.json`은 새 보고서 파일에 실행 환경 검사 결과를 기록합니다.
검사는 자신의 임시 폴더와 합성 SQLite 데이터를 만들고 시작 화면·연결 관리·조회·
SQL 파일·CSV·키보드 탐색 흐름을 자동 확인한 뒤 정리합니다. 키보드 검사는 실제
Tk 위젯에 포커스를 두고 키 이벤트를 보내며, 보고서에 `tk_keyboard_navigation`을
기록합니다. RFC-0035를 포함하는 소스/frozen 진단에는 아래 세 배율 검사도
필수이며, 포터블 검증기는 누락된 보고서를 거절합니다. 파일 선택 응답은 진단 내부에서
자동화하며 사용자의 원천 DB나 프로필을 입력받지 않습니다. 모델이나 Java를
호출하지 않습니다. 보고서는 경로·SQL·행 데이터·환경 변수 값·원본 예외를 담지 않습니다.

| 필수 진단 | 합성 Tk 배율 | 확인 범위 |
|---|---|---|
| `tk_layout_100` | 96 DPI · `96/72` pixels/point | 시작·연결 관리·일반 작업공간의 100% 기준 |
| `tk_layout_125` | 120 DPI · `120/72` pixels/point | 같은 창의 125% 기준 |
| `tk_layout_150` | 144 DPI · `144/72` pixels/point | 같은 창의 150% 기준 |

각 창은 새 Tk root에서 만들고 검사 후 원래 배율을 복구합니다. 진단 전용으로
시작 창 700×400/620×360, 연결 관리자 1000×660/960×620, 작업공간 1100×720/1000×660의
물리 픽셀 크기까지 요청하되 창 관리자가 보고한 최대 크기 안으로 제한합니다.
최대 크기가 작아도 컨트롤 가려짐 검사 조건은 동일합니다. 포커스 후 주요 컨트롤의 가려짐, 버튼 요청 크기,
표 행과 글꼴 높이, 전후 상태 보존을 검사하고 레이아웃 중 원천·모델·접속 검사·
저장·파일 선택 호출은 실패로 처리합니다. 해당 진단 구현의 실제 실행 결과는
정확한 커밋의 CI와 함께 기록하며, 이전 ZIP의 보고서는 새 배율 검증 근거가 아닙니다.

```powershell
$taskExe = 'C:\Tools\DBNaviStudio\DBNaviStudio.exe'
$taskReport = Join-Path ([System.IO.Path]::GetTempPath()) `
    ('dbnavi-runtime-' + [guid]::NewGuid().ToString('N') + '.json')

$taskProcess = Start-Process -FilePath $taskExe -ArgumentList @(
    '--check-runtime', ('"' + $taskReport + '"')
) -Wait -PassThru

if ($taskProcess.ExitCode -ne 0) {
    throw "실행 환경 검사에 실패했습니다. 보고서 생성 여부를 확인해 주세요: $taskReport"
}
Get-Content -LiteralPath $taskReport -Raw -Encoding UTF8
```

기존 보고서 이름은 재사용하지 않습니다. 보고서 파일은 새 파일로만 만들며 부모
폴더가 이미 있어야 합니다. 코드 0은 통과, 1은 진단 실패, 2는 보고서 경로나 인자의
사전 거절입니다. `--check-runtime`은 프로필 실행·Explain 인자와 함께 사용하지 않습니다.

### 외부 Java와 PostgreSQL 진단

`--check-jdbc-runtime REPORT.json --jdbc-check-config CONFIG.json`은 기존 SQLite
진단과 별개입니다. 운영 DB가 아닌, `java-core/sql/demo.sql`의 합성 테이블·값과
읽기 계정을 준비한 **폐기용 PostgreSQL**만 명시적으로 지정합니다. 진단은 이 서버를
생성하거나 쓰기 SQL을 실행하지 않습니다. 임시 프로필·감사 파일을 만들고 실제 Tk
프로필 저장·연결 검사·작업공간 열기, 메타데이터, 매개변수 조회, 허용 범위 거절,
감사·이력 및 정상 종료를 확인합니다. 모델을 호출하지 않습니다.

설정 파일은 다음 정확한 필드만 포함합니다. 모든 파일 경로는 실제 외부 파일의
절대 경로이며 비밀번호 필드를 추가하지 않습니다.

```json
{
  "schema_version": 1,
  "jdbc_url": "jdbc:postgresql://127.0.0.1:55432/dbnavi_portable_check",
  "user": "dbnavi_reader",
  "schema": "dbnavi_demo",
  "wire_jar": "C:\\DBNavi dependencies\\dbnavi-wire.jar",
  "driver_jar": "C:\\DBNavi dependencies\\postgresql.jar",
  "java_executable": "C:\\Program Files\\Java\\jdk-21\\bin\\java.exe"
}
```

읽기 계정 비밀번호는 해당 진단 프로세스가 상속하는
`DBNAVI_STUDIO_CHECK_PASSWORD` 환경 변수로만 전달합니다. 명령행 인자·설정 JSON·
진단 보고서에는 넣지 않습니다. 이 추가 진단의 보고서도 새 파일만 허용하며 경로·SQL·
행 데이터·원본 예외를 기록하지 않습니다. 코드 0은 통과, 1은 설정 또는 진단 실패,
2는 보고서 경로·명령행 인자의 사전 거절입니다. 두 진단 옵션이나 프로필 실행·Explain
옵션을 한 실행에 섞지 않습니다.

정상 보고서는 `scope: jdbc_portable_external`, `frozen: true`와 정해진 JDBC 검사 목록을
가집니다. 소스 Python에서 통과한 보고서나 SQLite 진단만 통과한 보고서를 실제
frozen JDBC 검증으로 표시하지 않습니다. 자동 진단과 실제 Windows 장비의 파일
선택창·OS 배율·혼합 DPI 모니터·스크린리더 수동 확인은 구분합니다.

## 파일 선택·연결이 실패할 때

| 상황 | 확인할 내용 |
|---|---|
| Open profile store 실패 | 원천 DB가 아닌 실제 Studio 프로필 저장소를 골랐는지와 읽기 권한을 확인합니다. 잘못된 파일을 초기화하지 않고 다시 선택합니다. |
| Create profile store 실패 | 이미 있는 파일을 재사용하지 않고 새 이름을 지정합니다. 부모 폴더가 이미 있고 쓰기 가능한지 확인합니다. |
| Test connection 실패 | 원천 DB 경로, 실제 허용 테이블 이름, 선택형 감사 파일을 확인합니다. 수정했으면 Save profile 후 다시 검사합니다. |
| Browse 파일 선택 실패 | 접근 가능한 기존 파일을 다시 선택합니다. 취소·오류·선택 중 폼 변경 시 현재 입력을 유지하며 자동 접속하지 않습니다. |
| 이전 ZIP에서 JDBC 프로필의 버튼 비활성 | RFC-0033~0035 ZIP은 SQLite 범위입니다. JDBC를 포함한 커밋과 실제 frozen 검증 근거를 확인한 뒤 해당 새 ZIP을 사용합니다. |
| JDBC 연결 실패 | loopback DB·읽기 계정·스키마·허용 테이블과 JAR 경로를 확인합니다. Java executable에 실제 Java 21 이상 `java.exe`를 지정해 저장합니다. 감사 파일을 지정했다면 유효한 별도 파일인지도 확인합니다. |
| Java DLL 또는 `io.dbnavi.WireMain`을 찾지 못함 | Java와 두 JAR의 전체 경로를 해당 JDK의 Windows 네이티브 코드 페이지에서 표현할 수 있는지 확인합니다. 영문·숫자·공백 경로의 기존 파일을 다시 선택해 저장합니다. |
| 프로그램 시작·동봉 런타임 문제 | EXE와 `_internal`이 같은 압축 해제 폴더에 있는지 확인하고 위 내장 진단을 실행합니다. 보고서의 status·failure 항목과 종료 코드를 함께 확인합니다. |

## Python 소스에서 사용하는 경우

기존 CLI 명령을 그대로 사용할 수 있습니다. 새 시작 화면은 다음으로 엽니다.

```powershell
python -m dbnavi.studio_launcher
```

프로젝트를 설치한 Python 환경에는 `dbnavi-studio` GUI 진입점도 제공합니다.
소스 실행에서는 기존 JDBC 기능이 유지되며 신뢰하는 Java/JAR와 기존 연결 조건이
필요합니다. 상세 설정은 [연결 관리 가이드](STUDIO_CONNECTIONS.ko.md)를 따릅니다.

## 빌드·검증 근거

개발자가 직접 빌드하려면 Windows x64의 Python 3.12와 변경·미추적 파일이 없는
커밋된 checkout을 사용합니다. 출력은 기존 부모 폴더 아래의 새 경로로 지정합니다.
다음 명령은 저장소 루트에서 실행합니다.

```powershell
python -m pip install --disable-pip-version-check pyinstaller==6.22.3
if ($LASTEXITCODE -ne 0) { throw '빌드 도구 설치에 실패했습니다.' }

$taskOutput = Join-Path ([System.IO.Path]::GetTempPath()) `
    ('dbnavi-portable-' + [guid]::NewGuid().ToString('N'))
python -m scripts.build_studio_windows --output-directory $taskOutput
if ($LASTEXITCODE -ne 0) { throw '포터블 빌드 또는 실행 검증에 실패했습니다.' }
Get-Content -LiteralPath (Join-Path $taskOutput 'build-result.json') -Raw -Encoding UTF8
```

검사에 성공하면 출력 경로에 `DBNaviStudio-windows-x64.zip`, `.zip.sha256`,
`build-result.json`이 생성됩니다. 기존 출력 폴더를 삭제하거나 재사용하지 않습니다.
빌드 전과 manifest 작성 전 모두 실제 HEAD와 깨끗한 checkout 상태를 확인합니다.

위 기본 명령은 **SQLite 진단만 수행**하며 `scope: sqlite_portable`을 기록합니다.
JDBC 코드가 포함되어 있어도 이 결과만으로 frozen PostgreSQL 검증을 주장하지
않습니다. 폐기용 fixture를 별도로 준비했다면 `--jdbc-check-config CONFIG.json`과
해당 프로세스의 `DBNAVI_STUDIO_CHECK_PASSWORD`를 제공해 두 진단을 요구합니다.
두 진단이 모두 통과한 빌드의 scope는 `sqlite_jdbc_external_portable`입니다.

포터블 빌드는 기존 Reference conformance CI의 Windows job에 포함합니다.
실제 checkout 커밋, Python·PyInstaller·Windows·아키텍처, 포함 파일의 SHA-256과
크기를 기록합니다. PR의 임시 merge checkout을 PR head로 잘못 표시하지 않고,
기능 미리보기와 main 통합 빌드는 각각 성공한 push 실행의 정확한 커밋·산출물로
특정합니다. 기능 미리보기를 main 빌드로 표시하지 않습니다.

RFC-0036의 CI 경로는 `scripts/verify_studio_windows_postgres.ps1`을 사용합니다.
이 스크립트는 Windows CI의 `PGBIN`, `JAVA_HOME`, `RUNNER_TEMP`를 전제로 하며 일반
사용자의 DB 초기화 명령이 아닙니다. runner의 PostgreSQL 17 실행 파일로 새 임시
클러스터를 만들고, 기존 설치 서비스나 PGDATA는 변경하지 않습니다. Java 21을 외부
영문·공백 경로로 복사한 뒤 전체 파일 수·크기·SHA-256과 필수 DLL을 확인합니다.
JAR도 별도의 영문·공백 경로에서 사용합니다. 포터블 EXE·설정·프로필·감사 파일은
계속 별도의 한글·공백 경로로 검사합니다. 외부 Java/JAR의 한글 경로가 이 Windows
JDK에서 검증되었다고 표시하지 않습니다.
소스에서 wire JAR를 빌드하며 고정한 공식 pgJDBC 릴리스의
크기·SHA-256을 확인합니다. 원천 fixture는 검사 후 종료·정리하고 외부 Java·JAR·DB는
배포 ZIP에 넣지 않습니다.

검증은 빌드한 EXE를 checkout 밖의 공백·한글 경로에 두고 별도 작업 디렉터리에서
수행합니다. Python/Tcl 환경 재정의와 PATH의 Python 경로를 제거하고 실제 frozen
진단을 실행합니다. no-argument 시작과 기존 프로필 실행 창도 해당 자식 프로세스
범위에서 열고 닫습니다. ZIP의 파일 내용과 검사한 번들이 일치하는지도 확인합니다.
JDBC 설정을 제공한 CI 빌드는 복사한 번들과 최종 ZIP을 다시 푼 EXE에서 **각각 SQLite와
JDBC 진단을 모두 요구**합니다. 기존 보고서 덮어쓰기 거절, 설정과 Java/JAR의 바이트
보존도 확인합니다. JDBC 보고서가 누락되거나 어느 단계든 실패하면 업로드하지 않습니다.

CI 호스트에는 빌드용 Python이 설치되어 있습니다. 이 검증은 Python 경로에 기대지
않고 동봉 런타임으로 실행하는 근거이며, 모든 Windows 장비를 검사한 결과는 아닙니다.
검증된 기능 커밋의 frozen 환경은 Windows Server 2025 x64, Python 3.12.10,
Tcl/Tk 8.6.15, SQLite 3.49.1이며 실제 버전은 각 산출물의 manifest·진단에서 확인합니다.
RFC-0034의 생성된 Tk 키 이벤트 검사는 소스 Windows와 frozen EXE에서 수행합니다.
이는 사용자 장비의 실제 키 입력·네이티브 파일 선택창·화면 배율/DPI·스크린리더를
수동 확인한 근거와 구분합니다. 실제 Ollama 품질 평가도 별도로 기록합니다.

### RFC-0037 검증 산출물

[PR #91](https://github.com/EricSeokgon/dbnavi/pull/91)의 기능 커밋
`f1ee4f8183b9349328fd9a7f853ecd0a64455a2a`는
[Windows 포터블 job](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/job/149939201038)에서
복사한 번들과 최종 ZIP의 실제 EXE 실행을 모두 통과했습니다. 기존 SQLite 13개·JDBC 11개
진단 단계에 새 입력 준비·미저장 연결 차단·완료 상태 보존 검사를 포함하며,
최종 ZIP 검증 12개와 임시 PostgreSQL 종료를 확인했습니다.

| 항목 | 확인한 값 |
|---|---|
| 다운로드 | [DBNaviStudio-windows-x64.zip](https://github.com/EricSeokgon/dbnavi/actions/runs/48772281803/artifacts/16517338935) |
| 검증 범위 | `sqlite_jdbc_external_portable` |
| 소스 커밋 | `f1ee4f8183b9349328fd9a7f853ecd0a64455a2a` |
| ZIP 크기 / 파일 수 | 14,336,712 bytes / 1,008개 |
| ZIP SHA-256 | `7576ae6f78799dd144cf33c0836722d55a9f68178cb68d4e85b17cbe6f65373c` |
| 산출물 만료 | 2026-12-25 20:23:08 KST |

소스 SHA·크기·digest를 빌드 보고서와 산출물 API에서 대조했습니다. Windows 소스 검사는
395개 중 393개 통과·2개 플랫폼 건너뜀(39.631초)이며 실제 Tk 배율·키보드 진단도 통과했습니다.
준비 안내는 파일 존재·Java/JAR 버전·인증 성공을 확정하는 진단이 아닙니다. 자동화 검사와
사용자 장비의 네이티브 대화상자·실제 OS DPI 확인은 별도로 관리합니다.

### 이전 RFC-0036 검증 산출물

[PR #88](https://github.com/EricSeokgon/dbnavi/pull/88)의 기능 커밋
`42ba4b021be3d2bcdd12b23d912d809733e81338`은
[Windows 포터블 job](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121/job/149114828154)에서
복사한 번들과 최종 ZIP의 실제 EXE 실행을 모두 통과했습니다. 두 실행에서 SQLite
필수 검사 13개와 JDBC 필수 검사 11개가 모두 포함되며 최종 번들 검증 항목 12개도
통과했습니다. 검사에 사용한 별도 PostgreSQL 클러스터의 종료·정리까지 확인했습니다.

| 항목 | 확인한 값 |
|---|---|
| 다운로드 | [DBNaviStudio-windows-x64.zip](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121/artifacts/16401445326) |
| 검증 범위 | `sqlite_jdbc_external_portable` |
| 소스 커밋 | `42ba4b021be3d2bcdd12b23d912d809733e81338` |
| ZIP 크기 / 파일 수 | 14,325,960 bytes / 1,008개 |
| ZIP SHA-256 | `0fee245a69731d87c70018feeb6aca6a50673e8782997382ec0d00219d08e393` |
| 산출물 만료 | 2026-12-24 20:30:40 KST |

GitHub 산출물의 소스 커밋·파일 크기·digest를 빌드 결과의 커밋·ZIP 크기·SHA-256과
대조했습니다. 같은 [Reference 실행](https://github.com/EricSeokgon/dbnavi/actions/runs/48535833121)의
Windows 소스 테스트는 **361개 실행 / 359개 통과 / 2개 skip**, 33.953초입니다.
이 링크는 검증한 기능 커밋의 결과이며 이후 문서 커밋이나 main 통합 결과는 각각의
CI 근거로 확인합니다.

실제 통과한 외부 Java·JAR 경로는 영문·공백 경로입니다. 포터블 EXE·설정·프로필·
감사 파일은 한글·공백 경로에서 확인했습니다. Java/JAR의 네이티브 코드 페이지
제약을 해결한 것으로 표시하지 않으며 위 PostgreSQL 설정 안내를 따릅니다.

### 이전 RFC-0035 근거

RFC-0035의 소스/frozen 배율 진단과 최종 ZIP 실행 검증은 기능 커밋
`be25e983fad5fa5a10df33a878b5b0f814734a7e`의
[Reference CI](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033083)에서 통과했습니다.
당시 [SQLite 기능 ZIP](https://github.com/EricSeokgon/dbnavi/actions/runs/48506033083/artifacts/16384935229)은
`tk_layout_100`, `tk_layout_125`, `tk_layout_150`을 모두 포함합니다. 이전 RFC-0033/0034
ZIP과 이후 커밋의 빌드는 각각의 보고서·manifest·ZIP 해시로 확인합니다. 이 세 검사를
통과해도 Windows OS 배율 변경이나 혼합 DPI 모니터 전환의 수동 검증을 대신하지 않습니다.

### 배포 자료와 보관

프로젝트와 수집한 런타임 라이선스, 사용 설명, 검증 보고서 및 manifest를 동봉합니다.
도구 버전과 파일 해시는 빌드 출처와 파일 확인을 위한 값이며 바이트 단위 재현 빌드를
보장하지 않습니다.

GitHub Actions 산출물은 이 workflow에서 14일 보관하도록 설정합니다. GitHub에서
직접 다운로드하려면 로그인과 저장소 읽기 권한이 필요하며, 만료 후에는 동일 커밋을
다시 빌드해 새 검증 결과와 산출물 해시를 확인해야 합니다.
[GitHub 산출물 다운로드](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts)

설계와 검증 계약은 [RFC-0033](rfcs/0033-studio-windows-portable.md),
[RFC-0035](rfcs/0035-studio-scaled-layout.md)와
[RFC-0036](rfcs/0036-studio-portable-jdbc.md), 전체 현황은
[Studio 개발 현황](STUDIO_STATUS.ko.md)을 참고하십시오.
