# SQLite 변경 엔진 합성 데이터 실행 가이드

이 버전은 전용 합성 데이터 DB에서만 실제 UPDATE를 지원합니다. 운영 DB 사용 금지.
새 review.sqlite를 생성해야 하며 기존 v1 상태 DB의 승인을 재사용하지 않습니다.

```powershell
python -m dbnavi init-write-demo --db write-demo.sqlite
python -m dbnavi init-change-store --change-state-db write-review.sqlite
$common = @("--db","write-demo.sqlite","--allow-table","write_items","--source-key","47a0a450-5e83-4f93-961d-0754f72b7bad","--change-policy","examples/change-policy.write-demo.example.json","--write-policy","examples/write-sandbox-policy.example.json","--change-state-db","write-review.sqlite")
python -m dbnavi call @common --request spec/extensions/sqlite-local-apply/plan.example.json | Set-Content -Encoding utf8 write-draft.json
$d = Get-Content -Raw write-draft.json | ConvertFrom-Json
@{version="0.1.0-draft";request_id="preview";method="change.preview";params=@{draft=$d.result}} | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 write-preview.json
python -m dbnavi call @common --request write-preview.json
$ref = @{plan_id=$d.result.plan.plan_id;plan_digest=$d.result.plan_digest}
@{version="0.1.0-draft";request_id="approval";method="change.request_approval";params=$ref} | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 write-approval.json
python -m dbnavi call @common --request write-approval.json
python -m dbnavi review-change @common --draft write-draft.json
# 승인 터미널에서 APPROVE 입력 후 별도 실행 검토:
python -m dbnavi apply-change @common --draft write-draft.json --enable-sandbox-write
# 실행 터미널에서 APPLY 입력
python -m dbnavi apply-status @common --draft write-draft.json
```

정상 예제는 id=1의 amount를 12000에서 15000으로 변경하고 id=2는 변경하지 않습니다.
만료시간은 예제 정책에서 300초입니다. APPLYING/COMMIT_UNKNOWN 상태는 재시도하지 마십시오.
승인 및 실행 상태는 운영자 소유 로컬 파일에 저장되며 독립 인증이나 원천 DB와
원자적으로 연동되는 감사는 아닙니다. 합성 예제의 독립 쓰기 엔진이며 일반 SQLite,
PostgreSQL, JSON/MCP 쓰기는 아직 지원하지 않습니다.
