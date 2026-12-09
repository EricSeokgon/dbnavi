# PostgreSQL 변경 엔진 합성 테스트 가이드

PostgreSQL 16의 **새 로컬 폐기용 dbnavi_test**에만 적용합니다. 기존 운영 DB 사용 금지.
관리자가 java-core/sql/demo.sql, java-core/sql/write-demo.sql 순으로 실행하여
읽기 계정과 별도 쓰기 계정, 합성 스키마를 준비합니다. 각각 demo_password,
writer_password psql 변수를 별도 안전한 방식으로 제공하십시오. 실제 비밀번호는
저장소에 넣지 마십시오.

```powershell
$env:DBNAVI_JDBC_URL = "jdbc:postgresql://127.0.0.1:5432/dbnavi_test"
$env:DBNAVI_DB_USER = "dbnavi_reader"
$env:DBNAVI_DB_SCHEMA = "dbnavi_write_demo"
$env:DBNAVI_ALLOWED_TABLES = "write_items"
$env:DBNAVI_WRITE_DB_USER = "dbnavi_writer"
# DBNAVI_DB_PASSWORD / DBNAVI_WRITE_DB_PASSWORD는 별도 안전한 방식으로 설정
python -m dbnavi init-change-store --change-state-db pg-review.sqlite
$common = @("--engine","jdbc","--jdbc-jar","java-core/build/dbnavi-wire.jar","--pgjdbc-jar","C:/drivers/postgresql.jar","--source-key","47a0a450-5e83-4f93-961d-0754f72b7bad","--change-policy","examples/change-policy.postgres-write-demo.example.json","--write-policy","examples/postgres-write-sandbox-policy.example.json","--change-state-db","pg-review.sqlite")
python -m dbnavi call @common --request spec/extensions/postgres-local-apply/plan.example.json | Set-Content -Encoding utf8 pg-draft.json
$d = Get-Content -Raw pg-draft.json | ConvertFrom-Json
@{version="0.1.0-draft";request_id="preview";method="change.preview";params=@{draft=$d.result}} | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 pg-preview.json
python -m dbnavi call @common --request pg-preview.json
$ref = @{plan_id=$d.result.plan.plan_id;plan_digest=$d.result.plan_digest}
@{version="0.1.0-draft";request_id="approval";method="change.request_approval";params=$ref} | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 pg-approval.json
python -m dbnavi call @common --request pg-approval.json
python -m dbnavi review-change @common --draft pg-draft.json
# 별도 운영자 APPROVE 입력 후 실행
python -m dbnavi apply-change @common --draft pg-draft.json --enable-sandbox-write
# APPLY 입력
python -m dbnavi apply-status @common --draft pg-draft.json
```

정상 결과: id=1 amount 12000 → 15000, id=2는 8000 그대로 유지.
APPLYING/COMMIT_UNKNOWN은 재실행 금지. 독립 승인 인증, 일반 운영 DB 적용,
권한의 컬럼 단위 DB 강제, 복구 및 원자적 감사는 미구현입니다.
