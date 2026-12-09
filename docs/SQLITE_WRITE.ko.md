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
승인 및 실행 상태는 운영자 소유 로컬 파일에 저장됩니다. 현재 합성 fixture는
원천 UPDATE와 고유 증적을 같은 원천 트랜잭션에 기록하지만, 로컬 승인 저장소와
원천의 커밋까지 하나의 트랜잭션으로 묶거나 독립 승인자를 인증하지는 않습니다.
미확정 상태에서는 원본 초안으로 증적을 확인하는
[읽기 전용 상태 조정 절차](WRITE_RECOVERY.ko.md)를 따릅니다. 증적이 없다는 이유로
롤백을 확정하거나 같은 변경을 재실행하지 않습니다.

PostgreSQL에도 별도의 [합성 변경 경로](POSTGRES_WRITE.ko.md)가 구현되어 있습니다.
일반 SQLite/PostgreSQL 테이블에 대한 쓰기와 JSON/MCP 쓰기는 현재 범위에 없습니다.
