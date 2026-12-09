# DBNavi Studio SQL Editor 실행 가이드

v0.5.0-alpha.4는 기존 읽기 전용 Studio의 SQL workspace를 확장합니다.
합성 SQLite 또는 로컬 PostgreSQL 테스트 DB를 사용합니다.

```powershell
python -m dbnavi studio --profile-db studio-profiles.sqlite
```

기존 직접 연결 방법도 그대로 사용할 수 있습니다.

```powershell
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders
```

SQL workspace에서 New query를 누르면 새 탭을 열 수 있습니다.
최대 5개 탭이며 SQL, 바인딩, 제한값과 마지막 조회 결과가 분리됩니다.
Format keywords는 문자열·주석·공백을 유지하고 지원하는 키워드의
대소문자만 정리합니다. 복잡하거나 모호한 문법은 변경하지 않습니다.
Ctrl+Space 또는 Complete는 현재 접근 가능한 테이블과 최근 조회한
선택 테이블의 컬럼을 후보로 표시합니다. 직접 선택한 경우에만 삽입합니다.

```sql
SELECT id, amount
FROM orders
WHERE customer_id = ?
ORDER BY id
```

Bind values에 [1]을 입력하고 Check inputs로 입력 제한과 JSON을
검사합니다. Run read query 또는 Ctrl+Enter를 누르면 기존 엔진에서
SQL 및 권한을 검증하고 조회를 수행합니다. 입력 검사 통과는
SQL 실행 허용이나 문법 검증을 의미하지 않습니다.

결과 Grid 컬럼 헤더를 누르면 반환된 결과만 정렬하며 다시 누르면
방향이 바뀝니다. Search returned cells에서 반환된 표시 값을 검색합니다.
정렬/검색은 실제 DB를 다시 조회하지 않으며 잘린 값의 원문이나 반환되지
않은 행은 검색하지 않습니다. Refresh는 모든 탭의 결과를 제거하지만
편집 SQL은 유지합니다. 연결 해제 시 탭과 결과는 모두 폐기합니다.

alpha.8의 [History 탭](STUDIO_HISTORY.ko.md)은 명시적으로 설정한 로컬
감사 파일에서 실행 시각·상태·건수 등 조회 메타데이터를 보여 줍니다.
SQL 본문·바인드 값·결과 행을 저장하거나 과거 SQL을 복원·재실행하지 않습니다.
연결 관리자에서는 프로파일의 선택 항목인 **Audit DB (optional)**로 초기화한
감사 파일을 지정합니다. 직접 연결에서는 기존 `--audit-db` 설정을 사용합니다.
두 방식 모두 선택한 감사 파일 전체 범위의 기록을 표시합니다.
[프로파일 감사 설정](STUDIO_CONNECTIONS.ko.md)을 참고하십시오.

[AI query 탭](STUDIO_AI.ko.md)은 별도의 질문·선택 메타데이터를 이용하여
검토 가능한 읽기 제안을 생성합니다. SQL 편집기 내용이나 기존 결과를 모델에
자동 전송하지 않으며, AI 제안을 SQL 편집기로 자동 삽입하지 않습니다.
SQL 탭의 영구 저장, 전체 SQL 구문 분석·자동 재작성 및 결과 내보내기는
아직 제공하지 않습니다. 전체 기능 상태는 [Studio 개발 현황](STUDIO_STATUS.ko.md)을 참고하십시오.
