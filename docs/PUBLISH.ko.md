# GitHub 최초 등록 가이드

대상: `EricSeokgon/dbnavi` (Public 예정), 브랜치 `main`. 기존 저장소가 있으면 덮어쓰지 않는다. 공개 전에 전체 파일과 라이선스·이름을 검토한다. 실제 DB 접속 정보, 토큰, 환자 정보 등의 민감 데이터는 추가하지 않는다. CI의 비밀번호 문자열은 폐기 가능한 테스트 컨테이너에서만 사용하는 가상 값이다.

## 방법 A — GitHub CLI로 저장소 생성 및 소스 Push

Git, GitHub CLI를 Windows에 설치한 상태에서 ZIP 압축을 풀고 `dbnavi-v020` 폴더로 이동한다. 아래는 아직 Git 저장소가 아닌 새 압축 해제 폴더용이다. `gh auth login`으로 브라우저 로그인 후 계정이 EricSeokgon인지 확인한다.

```powershell
gh auth status
gh api user --jq .login
git init -b main
git add .
git diff --cached --stat
git status --short
git commit -m "feat: bootstrap DBNavi v0.2 preview and open interface"
gh repo create EricSeokgon/dbnavi --public --description "The Open Database Interface for AI" --source . --remote origin --push
```

`gh repo create`는 새 저장소에만 사용한다. 기존 저장소가 발견되거나 오류가 발생하면 덮어쓰기/강제 푸시하지 않는다. Git 사용자 이름/이메일이 설정되지 않아 커밋이 실패하면 본인의 Git 설정을 먼저 완료한다.

## 방법 B — 웹에서 빈 저장소 먼저 생성한 경우

https://github.com/new 에서 `EricSeokgon/dbnavi`를 Public으로 생성한다. README, LICENSE, .gitignore는 추가하지 않는다(이미 소스에 포함). 압축 해제한 새 폴더에서 방법 A의 `git init`부터 `git commit`까지 실행한 다음:

```powershell
git remote add origin https://github.com/EricSeokgon/dbnavi.git
git push -u origin main
```

방법 A와 B 중 하나만 사용한다. GitHub 연결에서 새 저장소에 대한 접근 권한을 허용해야 ChatGPT가 기존 저장소에 변경/이슈/PR을 작성할 수 있다. 저장소가 생성되고 소스를 올린 뒤 Actions에서 Python 및 Java CI 결과를 확인한다. 초기 이슈 후보는 INITIAL_ISSUES.md에 있다. 아직 GitHub에 생성된 이슈가 아니다.
