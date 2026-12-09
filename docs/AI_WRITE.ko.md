# DBNavi AI 변경 제안 실행 가이드

v0.4.0-alpha.7은 새 v2 합성 샌드박스 전용입니다.
실제 Ollama/Qwen 모델은 별도로 설치하고 로컬 서버를 실행해야 합니다.
모델 서버의 외부 전달과 로그 정책을 직접 확인하고 합성 데이터만 사용합니다.
모델명 YOUR_LOCAL_MODEL은 실제 로컬 서버에 등록된 이름으로 바꿉니다.

## 1. 합성 SQLite와 공통 설정

```powershell
python -m dbnavi init-write-demo --db ai-write.sqlite
python -m dbnavi init-change-store --change-state-db ai-review.sqlite
$common = @("--db","ai-write.sqlite","--allow-table","write_items","--source-key","47a0a450-5e83-4f93-961d-0754f72b7bad","--change-policy","examples/change-policy.write-demo.example.json","--write-policy","examples/write-sandbox-policy.example.json")
$review = $common + @("--change-state-db","ai-review.sqlite")
```

## 2. 자연어 변경 제안 생성

```powershell
python -m dbnavi propose-change "id 1의 amount를 12000에서 15000으로 변경해줘" @common --model YOUR_LOCAL_MODEL --allow-metadata-to-model | Set-Content -Encoding utf8 candidate.json
$c = Get-Content -Raw candidate.json | ConvertFrom-Json
$c | ConvertTo-Json -Depth 30
```

proposed인 경우에도 실제 행 조회·등록·승인·변경은 하지 않습니다.
clarification_required이면 PK/이전 값/이후 값을 더 명확하게 요청합니다.
모델이 실제 질문과 다른 값을 제안할 수 있으므로 요청 내용과 직접 대조합니다.

## 3. 운영자가 검토한 요청을 별도로 등록

```powershell
if ($c.status -ne "proposed") { throw "No candidate" }
# 원래 질문과 $c.request 내용을 검토한 후에만 실행:
$c.request | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 plan-request.json
python -m dbnavi call @review --request plan-request.json | Set-Content -Encoding utf8 draft.json
$d = Get-Content -Raw draft.json | ConvertFrom-Json
if (-not $d.ok) { throw "Plan rejected" }
@{version="0.1.0-draft";request_id="preview";method="change.preview";params=@{draft=$d.result}} | ConvertTo-Json -Depth 30 | Set-Content -Encoding utf8 preview-request.json
python -m dbnavi call @review --request preview-request.json
```

PREVIEWED가 아닌 STALE 등의 상태에서는 진행하지 않습니다.
이전 값이 실제 DB와 일치하는 경우에만 기존 승인 경로로 진행합니다.

## 4. 승인과 실행은 별도 운영자 작업

```powershell
$ref = @{plan_id=$d.result.plan.plan_id;plan_digest=$d.result.plan_digest}
@{version="0.1.0-draft";request_id="approval";method="change.request_approval";params=$ref} | ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 approval-request.json
python -m dbnavi call @review --request approval-request.json
python -m dbnavi review-change @review --draft draft.json
# 실제 내용을 검토하고 APPROVE를 입력한 경우에만 다음 명령 검토:
python -m dbnavi apply-change @review --draft draft.json --enable-sandbox-write
# 최종 APPLY를 별도로 입력
python -m dbnavi reconcile-change @review --draft draft.json
```

PostgreSQL 16에서는 POSTGRES_WRITE.ko.md의 새 v2 합성 스키마 및
별도 JDBC 읽기/쓰기 역할 설정을 사용하고, 공통 인자에서 상태 DB만 제외해
propose-change를 호출합니다. 변경 제안 시 쓰기 비밀번호는 필요하지 않습니다.
실제 운영 데이터 사용, 독립 인증 승인, 자동 실행·자동 보상 변경은 지원하지 않습니다.
AI 정확도는 별도 검증 이슈 #24로 유지합니다.
