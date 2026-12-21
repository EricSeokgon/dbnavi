# DBNavi Studio에서 판매·재고 데이터 조회하기

v0.5.0-alpha.10 · 2026년 12월 21일 · [설계와 검증 범위](rfcs/0038-studio-demo-profiles.md)

이 예제는 처음 연결하는 사용자가 실제 업무 데이터 없이 조회와 연결 전환을 연습할 수 있도록 구성했습니다. 기존 [Windows 포터블 v0.5.0-alpha.9](https://github.com/EricSeokgon/dbnavi/releases/tag/v0.5.0-alpha.9)에는 새 버튼이 없습니다.

## 1. 시작 화면에서 샘플 만들기

| 실행 방법 | 시작 파일 | 준비물 |
|---|---|---|
| Windows x64 포터블 | `DBNaviStudio/DBNaviStudio.exe` | ZIP 전체를 새 폴더에 풀고 `_internal` 폴더와 실행 파일을 함께 둡니다. Python과 Tk가 포함되어 있습니다. |
| Windows 소스 | `Start_Studio.cmd` | Tk와 SQLite 3.37 이상이 포함된 Python 3.11 이상이 필요합니다. |

1. 내려받은 형식에 맞는 시작 파일을 실행합니다. 이 샘플에는 Java와 Ollama가 필요하지 않습니다.
2. **Create demo profiles**를 누르고 본인만 관리하는 로컬 폴더를 선택합니다. 한글과 공백을 포함해도 됩니다. 선택한 폴더 안에 `DBNavi-Demo-`로 시작하는 새 하위 폴더가 생깁니다.
3. 연결 관리자에서 **Demo A - Sales**를 선택합니다. **Test connection**으로 연결을 확인한 뒤 **Open workspace**를 누릅니다.
4. **SQL workspace → Open SQL**에서 새 하위 폴더의 `sales.sql`을 엽니다. SQL을 확인하고 **Run read query** 또는 **Ctrl+Enter**로 실행합니다. 바인딩은 기본값 `[]`로 둡니다.

## 2. 연결을 바꾸고 결과 확인하기

| 순서 | 연결 프로필 | 왼쪽에 보이는 테이블 | 열 파일 | ID 1, 2, 3 순서의 예상 결과 |
|---|---|---|---|---|
| 1 | Demo A - Sales | customers, orders | sales.sql | amount가 12000, 8000, 15000 |
| 2 | Demo B - Inventory | products | inventory.sql | stock이 18, 0, 7 |
| 3 | Demo A - Sales | customers, orders | sales.sql | amount가 12000, 8000, 15000 |

**Disconnect / Profiles**를 누르면 연결 관리자로 돌아옵니다. 다음 프로필을 선택하고 다시 검사한 뒤 작업공간을 엽니다. 새로 열린 편집기의 SQL, 조회 결과, 검색어는 비어 있고 바인딩은 `[]`여야 합니다. 파일을 여는 동작만으로 조회가 실행되지 않습니다.

재고 예제에서 **Search returned cells**에 `0`을 넣으면 재고가 0인 ID 2 한 행이 남습니다. **Export displayed CSV**를 누르면 현재 보이는 결과만 새 파일에 저장할 수 있습니다. 판매 예제에서는 **Build ERD for filtered tables**로 주문과 고객의 관계를 확인할 수 있습니다.

## 3. 다음에 다시 열기

**Open profile store**로 새 폴더의 `profiles.sqlite`를 고릅니다. 이 파일에 두 프로필의 설정이 들어 있습니다. `sales.sqlite`와 `inventory.sqlite`는 조회할 원천입니다. 감사 기록과 모델 연결은 기본으로 설정하지 않습니다.

샘플은 종료 후에도 남습니다. 다시 만들면 새 폴더가 생깁니다. 원천 위치를 절대 경로로 저장하므로 폴더를 옮긴 경우 각 **SQLite file**을 다시 지정하고 저장합니다. 더 이상 필요하지 않으면 Studio를 닫고 개인 SQL과 CSV를 보관한 뒤 해당 샘플 폴더만 지웁니다.

## 4. Windows에서 점검하기

**포터블**은 [Windows 실행 가이드](STUDIO_WINDOWS.ko.md)의 `--check-runtime` 진단을 사용합니다. 이 진단은 임시 폴더에 샘플을 만들고 허용 테이블 목록을 확인합니다.

**소스**에서 판매·재고 간 전환까지 자동으로 점검하려면 프로젝트 루트에서 PowerShell을 열어 다음 명령을 실행합니다.

```powershell
.\Start_Studio.cmd --check
```

화면이 연결된 상태에서 실행합니다. 임시 폴더에 예제를 만들고 판매 → 재고 → 판매 전환과 SQL, CSV, 키보드 탐색, Tk 배율 100%·125%·150%를 자동 점검합니다. 문제가 없으면 `PASS Studio source checks.`가 표시됩니다. 자동 점검 중 파일 선택은 테스트용 경로로 대체합니다.

실제 Windows에서는 배율을 125%와 150%로 각각 설정한 뒤 Studio를 열어 확인합니다. 서로 다른 배율의 모니터가 있으면 열린 창을 옮겨 봅니다.

- Tab과 Shift+Tab으로 시작 화면의 버튼을 빠짐없이 선택할 수 있고 포커스가 보이는지 확인합니다.
- 폴더 선택창에서 취소할 때 새 파일이 생기지 않는지 확인합니다.
- 연결 관리자와 SQL 작업공간에서 입력란과 실행 버튼에 스크롤로 접근할 수 있는지 확인합니다.
- 실제 보조 기술로 버튼 이름과 현재 선택된 프로필을 구분할 수 있는지 확인합니다.

소스 실행 창이 바로 닫히면 PowerShell에서 `python -m dbnavi.studio_launcher` 또는 `py -3 -m dbnavi.studio_launcher`로 실행합니다. 새 폴더 생성에 실패하면 쓰기 가능한 짧은 로컬 경로를 선택합니다. 잠긴 파일이 있다면 미완성 폴더가 남을 수 있습니다.
