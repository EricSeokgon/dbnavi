# DBNavi Studio — Windows x64 portable preview

이 ZIP은 Python, Tcl/Tk와 SQLite 런타임을 포함한 Windows x64용 Studio 미리보기입니다.
압축을 새 폴더에 모두 푼 다음 **DBNaviStudio.exe**를 실행하십시오. `_internal` 폴더도
함께 유지해야 합니다. 별도 Python 설치나 관리자 권한을 요구하지 않습니다.

## 시작하기

- **Open profile store**: 기존 Studio 프로필 저장소를 선택합니다.
- **Create profile store**: 선택한 새 파일에 빈 프로필 저장소를 만듭니다. 기존 파일을 덮어쓰지 않습니다.
- **Explain**: 필요할 때만 켭니다. 기본값은 꺼짐입니다.

시작 화면은 DB를 자동 연결하거나 모델을 호출하지 않습니다. 기존 프로필 파일을
열어 연결 관리자에서 SQLite 또는 JDBC 프로필을 선택하고 평소처럼 접속하십시오. 사용자 DB,
프로필, 감사 파일, SQL·CSV 파일은 프로그램 폴더 밖의 사용자가 관리하는 경로에
보관하는 것이 업데이트에 편리합니다.

이 포터블 미리보기는 **SQLite와 외부 Java를 사용하는 로컬 PostgreSQL**을 지원합니다.
Java/JAR, PostgreSQL 서버, Ollama 서버, 모델 파일은 포함하지 않으며 앱이 내려받거나
설치하지 않습니다. 시작 화면을 열기 위해 Java가 필요한 것은 아닙니다.
별도로 실행한 로컬 모델은 기존 AI query의 주소·모델 설정과 명시적인 동의 절차를
통해 사용합니다. 새 모델 품질 평가 결과를 의미하지 않습니다.

## 연결 입력 안내

연결 폼의 버튼 위에 이름·테이블·주소·경로 형식과 저장 상태를 안내합니다.
입력 형식이 유효하면 **Save profile**, 저장된 설정과 일치하면 **Test connection /
Open workspace**가 활성화됩니다. 미저장 편집은 먼저 저장하십시오. 이 안내는 기존
연결 성공·실패 결과와 별도로 표시하며, 준비됐다는 문구가 실제 접속 성공을 뜻하지는 않습니다.
입력 중 파일·Java·DB를 자동 검사하지 않습니다.

비밀번호·삭제 확인창이 열린 동안에는 중복 작업을 막고, 설정이나 선택한 프로필이
바뀌면 그 확인으로 작업을 시작하지 않습니다. 연결 오류는 점검할 항목을 고정된
문구로 안내하며 비밀번호·원본 예외를 표시하지 않습니다. PostgreSQL 실패 시 아래의
Java·JAR·읽기 계정 설정을 확인하십시오.

## PostgreSQL 연결

loopback 주소에서 실행 중인 PostgreSQL, 조회 권한만 가진 계정, 별도 Java 21 이상,
현재 DBNavi 소스와 맞는 wire JAR 및 신뢰하는 PostgreSQL JDBC 드라이버 JAR가
필요합니다. 외부 Java와 두 JAR는 이 프로그램 폴더 밖의 영문·숫자 중심 경로에
보관하는 것을 권장합니다. 공백은 허용합니다.

1. 연결 관리자에서 **New**, **Engine: jdbc**를 선택합니다.
2. 실제 **JDBC URL (loopback)**, **Reader user**, **Schema**, **Allowed tables**를 입력합니다.
3. **DBNavi wire JAR**, **PostgreSQL driver JAR**의 Browse로 기존 JAR 파일을 선택합니다.
4. **Java executable (optional)**의 Browse로 별도 Java 설치의 `bin/java.exe`를 선택합니다.
   영문·숫자 중심의 Java 설치 경로를 사용하며 공백이 포함된 절대 경로도 가능합니다.
5. **Save profile → Test connection → Open workspace** 순서로 진행합니다.
   읽기 계정 비밀번호는 검사·열기마다 입력하고 프로필에는 저장하지 않습니다.

Java 필드를 비우면 번들 경로를 제외한 PATH에서 외부 `java.exe`를 찾습니다. 현재
작업 폴더의 실행 파일이나 배치 파일은 대신 실행하지 않습니다. Java 필드가 없는
기존 JDBC 프로필도 사용할 수 있으며, 연결 실패 시 실제 Java 실행 파일을 직접
지정해 저장하십시오. 설정을 수정한 뒤에는 다시 Save profile을 눌러야 합니다.
연결 검사 자체는 메타데이터만 확인하며 데이터 조회는 작업공간에서 별도로 실행합니다.

Java와 두 JAR의 전체 경로는 선택한 JDK의 Windows 네이티브 코드 페이지로 변환했다가
되돌려도 손실 없이 표현되어야 합니다. 표현할 수 없는 문자가 있으면 Java 자체의
`java.dll`을 찾지 못하거나 JAR의 `io.dbnavi.WireMain`을 불러오지 못할 수 있습니다.
이 경우 영문·숫자·공백 경로에 준비한 Java와 두 JAR를 다시 선택해 저장하십시오.
사용 가능한 문자 범위는 선택한 JDK와 Windows 환경에 따릅니다. Studio EXE·설정·
프로필·감사 파일의 한글 경로 검사와 외부 Java/JAR 경로의 지원 범위는 구분합니다.
[OpenJDK 21 Windows 인자 처리](https://github.com/openjdk/jdk21u/blob/44be5c6faa2608aa81e9bf95d7aeb669a5308e1c/src/java.base/windows/native/libjli/cmdtoargs.c),
[관련 Adoptium 보고](https://github.com/adoptium/adoptium-support/issues/1066).

## 명시적 실행과 진단

기존 저장소를 직접 지정할 수 있습니다. 경로에 공백이 있으면 따옴표를 사용합니다.

```powershell
& '.\DBNaviStudio.exe' --profile-db 'C:\My work\studio-profiles.sqlite'
```

`--enable-query-explain`은 기존 Explain 선택 옵션입니다. 일반 DBNavi CLI 명령이나
임의 Python 모듈을 이 GUI 실행 파일로 실행하는 기능은 제공하지 않습니다.

문제가 있으면 새 JSON 파일을 지정해 내장 진단을 실행할 수 있습니다. PowerShell에서
프로세스의 종료를 기다려 결과를 확인하는 예시는 다음과 같습니다.

```powershell
$taskReport = Join-Path $PWD ('runtime-' + [guid]::NewGuid().ToString('N') + '.json')
$taskProcess = Start-Process -FilePath '.\DBNaviStudio.exe' `
    -ArgumentList ('--check-runtime "' + $taskReport + '"') -PassThru -Wait
if ($taskProcess.ExitCode -ne 0) { throw 'Studio 런타임 진단에 실패했습니다.' }
Get-Content -LiteralPath $taskReport -Raw -Encoding UTF8
```

진단은 자체 임시 SQLite·프로필·SQL·CSV 자료로 실제 Tk 경로를 확인한 뒤 정리합니다.
사용자 DB·프로필을 진단 입력으로 받지 않고 외부 모델·Java를 호출하지 않습니다.
이미 존재하는 보고서는 덮어쓰지 않습니다. 이 진단은 자동화한 창 흐름이며 실제 파일
선택창, OS 화면 배율·혼합 DPI 모니터와 접근성의 수동 확인을 대신하지 않습니다.

별도 `--check-jdbc-runtime REPORT.json --jdbc-check-config CONFIG.json` 진단은 명시적으로
준비한 폐기용 PostgreSQL 합성 fixture에만 사용합니다. 일반 운영 DB를 진단용으로
지정하지 않습니다. 설정의 정확한 필드는 `schema_version: 1`, `jdbc_url`, `user`,
`schema`, `wire_jar`, `driver_jar`, `java_executable`이며 모든 파일은 실제 외부 파일의
절대 경로입니다. 비밀번호는 `DBNAVI_STUDIO_CHECK_PASSWORD` 환경 변수로만 전달합니다.
명령행·JSON 설정·보고서에 비밀번호를 넣지 않습니다.

이 추가 진단은 임시 프로필·감사 파일과 실제 Java를 사용해 프로필 저장·연결 검사·
메타데이터·매개변수 조회·허용 범위 거절·감사 이력·종료를 확인합니다. 원천 서버를
설치하거나 쓰기 SQL을 실행하지 않고 모델도 호출하지 않습니다. 새 보고서만 허용하며
경로·SQL·행 데이터·원본 예외는 보고하지 않습니다. 두 진단 옵션과 일반 프로필 실행
옵션을 한 번에 섞지 않습니다. 상세 fixture 준비와 옵션은 저장소의
[Windows 가이드](https://github.com/EricSeokgon/dbnavi/blob/main/docs/STUDIO_WINDOWS.ko.md)에 있습니다.

## 산출물 확인과 업데이트

`manifest.json`에 실제 소스 커밋, 제품·빌드 도구 버전, 구성 파일의 크기·SHA-256을
기록했습니다. manifest 자체는 자기 해시 목록에서 제외됩니다. `verification.json`은
동일한 실행 파일을 별도 경로에서 검사한 결과이며, CI는 최종 ZIP을 다시 풀어 실행하고
파일 내용이 바뀌지 않는 것까지 확인합니다. ZIP 전체 SHA-256은 해당 CI 실행의 요약에
표시합니다. 실행 결과와 provenance는 바이트 단위 재현 빌드나 코드 서명을 뜻하지 않습니다.

검증 범위는 `scope`로 확인합니다. `sqlite_portable`은 Java를 호출하지 않는 SQLite
진단만 확인한 빌드입니다. `sqlite_jdbc_external_portable`은 별도 JDBC 설정을 제공해
복사한 번들과 최종 ZIP에서 SQLite·JDBC 진단을 모두 요구하는 빌드입니다.
이때 `verification.json`의 `jdbc_runtime_report`에는 `frozen: true` 및 전체 JDBC
검사 목록이 있어야 합니다. 소스 Python 검사나 이전 SQLite ZIP 결과를 이 EXE의
frozen PostgreSQL 근거로 사용하지 않습니다.

해당 CI 경로는 새 임시 PostgreSQL 17 클러스터와 외부 Java 21을 사용합니다.
Java·JAR는 별도의 영문·공백 경로에서, 포터블 EXE·설정·프로필·감사 파일은 한글·공백
경로에서 검사합니다. 외부 Java/JAR의 한글 경로를 검증한 것으로 표시하지 않습니다. 기존
설치 서비스·PGDATA는 건드리지 않고 fixture를 종료·정리합니다. Java·JAR·DB는 ZIP에
포함하지 않으며 최종 파일 구성·체크섬과 커밋은 해당 산출물 자체에서 확인합니다.

이 산출물은 **서명된 릴리스나 설치 프로그램이 아닌 포터블 미리보기**입니다. Windows가
게시자를 확인할 수 없는 실행 파일로 표시할 수 있습니다. 출처와 해당 CI의 SHA-256을
확인해 사용하십시오. 설치·제거 등록, 자동 업데이트, ARM64와 사용자 장비의 네이티브
DPI·혼합 모니터·스크린리더 수동 검증은 후속 범위입니다.

GitHub Actions 산출물은 **14일 보관**하며, 다운로드에는 GitHub 로그인과 저장소 읽기
권한이 필요합니다. 업데이트는 새 ZIP을 새 폴더에 풀어 기존 사용자 프로필을 여는
방식입니다. 기존 프로그램 폴더에 파일을 섞어 덮어쓰지 마십시오.

## 라이선스

`licenses/`에는 프로젝트, Python, Tcl/Tk와 PyInstaller bootloader의 수집한 원문 고지를
포함합니다. 공식 Windows Python의 결합 `LICENSE.txt`에서 추출한 Tcl/Tk 고지는
완전한 원문 해시로 확인하며, `licenses/NOTICE-SOURCES.json`에 원문·참조 해시와
공식 출처를 기록합니다. Python에 통합된 구성 요소의 고지와 설명은 아래 공식 문서도 참고하십시오.

- https://docs.python.org/3.12/license.html
- https://pyinstaller.org/en/stable/license.html
- https://github.com/EricSeokgon/dbnavi
