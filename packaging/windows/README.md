# DBNavi Studio — Windows x64 portable preview

이 ZIP은 Python, Tcl/Tk와 SQLite 런타임을 포함한 Windows x64용 Studio 미리보기입니다.
압축을 새 폴더에 모두 푼 다음 **DBNaviStudio.exe**를 실행하십시오. `_internal` 폴더도
함께 유지해야 합니다. 별도 Python 설치나 관리자 권한을 요구하지 않습니다.

## 시작하기

- **Open profile store**: 기존 Studio 프로필 저장소를 선택합니다.
- **Create profile store**: 선택한 새 파일에 빈 프로필 저장소를 만듭니다. 기존 파일을 덮어쓰지 않습니다.
- **Explain**: 필요할 때만 켭니다. 기본값은 꺼짐입니다.

시작 화면은 DB를 자동 연결하거나 모델을 호출하지 않습니다. 기존 프로필 파일을
열어 연결 관리자에서 SQLite 프로필을 선택하고 평소처럼 접속하십시오. 사용자 DB,
프로필, 감사 파일, SQL·CSV 파일은 프로그램 폴더 밖의 사용자가 관리하는 경로에
보관하는 것이 업데이트에 편리합니다.

이 포터블 미리보기는 **SQLite**를 지원합니다. 기존 JDBC 프로필은 그대로 보존하지만
이 실행 파일에서 접속하지 않습니다. Java/JAR, Ollama 서버, 모델 파일은 포함하지 않습니다.
별도로 실행한 로컬 모델은 기존 AI query의 주소·모델 설정과 명시적인 동의 절차를
통해 사용합니다. 새 모델 품질 평가 결과를 의미하지 않습니다.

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
선택창, 화면 배율·DPI와 접근성의 수동 확인을 대신하지 않습니다.

## 산출물 확인과 업데이트

`manifest.json`에 실제 소스 커밋, 제품·빌드 도구 버전, 구성 파일의 크기·SHA-256을
기록했습니다. manifest 자체는 자기 해시 목록에서 제외됩니다. `verification.json`은
동일한 실행 파일을 별도 경로에서 검사한 결과이며, CI는 최종 ZIP을 다시 풀어 실행하고
파일 내용이 바뀌지 않는 것까지 확인합니다. ZIP 전체 SHA-256은 해당 CI 실행의 요약에
표시합니다. 실행 결과와 provenance는 바이트 단위 재현 빌드나 코드 서명을 뜻하지 않습니다.

이 산출물은 **서명된 릴리스나 설치 프로그램이 아닌 포터블 미리보기**입니다. Windows가
게시자를 확인할 수 없는 실행 파일로 표시할 수 있습니다. 출처와 해당 CI의 SHA-256을
확인해 사용하십시오. 설치·제거 등록, 자동 업데이트, ARM64와 포터블 PostgreSQL 지원은
후속 범위입니다.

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
