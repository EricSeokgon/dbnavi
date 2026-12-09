# 실제 이전 값 검증과 로컬 승인 테스트

합성 SQLite DB를 사용합니다. 실제 UPDATE는 하지 않습니다.

## 1. 초기화 (PowerShell)

```powershell
python -m dbnavi init-demo --db demo.sqlite
python -m dbnavi init-change-store --change-state-db review.sqlite
$common = @("--db","demo.sqlite","--allow-table","customers","--source-key","47a0a450-5e83-4f93-961d-0754f72b7bad","--change-policy","examples/change-policy.sqlite.example.json","--change-state-db","review.sqlite")
python -m dbnavi call @common --request spec/extensions/governed-write-plan/sqlite.example.json | Set-Content -Encoding utf8 draft.json
$d = Get-Content -Raw draft.json | ConvertFrom-Json
```

## 2. 실제 이전 값 검증

```powershell
@{version="0.1.0-draft";request_id="preview-1";method="change.preview";params=@{draft=$d.result}} | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 preview-request.json
python -m dbnavi call @common --request preview-request.json
```

PREVIEWED이면 현재 PK 및 변경 전 값이 일치하는 것입니다. 불일치하면 STALE이며 실제 불일치 값을 반환하지 않습니다.

## 3. 승인 요청 및 별도 운영자 검토

```powershell
$ref = @{plan_id=$d.result.plan.plan_id;plan_digest=$d.result.plan_digest}
@{version="0.1.0-draft";request_id="approval-1";method="change.request_approval";params=$ref} | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 approval-request.json
python -m dbnavi call @common --request approval-request.json
python -m dbnavi review-change @common --draft draft.json
```

터미널에서 실제 전후 값을 검토한 뒤 APPROVE 또는 REJECT를 입력합니다.
APPROVE 후에도 데이터 변경은 실행되지 않습니다. 만료시간은 기본 예제에서 300초입니다.

## 4. 상태 조회

```powershell
@{version="0.1.0-draft";request_id="status-1";method="change.status";params=$ref} | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 status-request.json
python -m dbnavi call @common --request status-request.json
```

APPROVED는 로컬 운영자 검토 기록이며 별도 인증된 승인자나 실행 토큰은 아닙니다.
last_verified_at은 마지막 검증 시점입니다. status 조회 자체는 실제 행을 다시 조회하지 않습니다.
검증 직후에도 원천이 바뀔 수 있으므로 향후 트랜잭션 적용 시 재검증해야 합니다.
draft.json 및 요청 파일에는 실제 값이 포함될 수 있으므로 합성 데이터만 사용하고 저장소에 커밋하지 마십시오.
