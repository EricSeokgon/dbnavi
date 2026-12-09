# DBNavi Studio 변경 운영자 창 (v0.5.0-alpha.6)

기존 일반 Studio는 읽기 전용으로 유지합니다. 별도의 studio-change 명령은
새 v2 합성 SQLite/PostgreSQL DB의 write_items.amount 단일 행 변경만 지원합니다.
실제 운영 DB에 적용하지 마십시오.

## 1. Windows / SQLite 실행

```powershell
python -m dbnavi init-write-demo --db studio-write.sqlite
python -m dbnavi init-change-store --change-state-db studio-review.sqlite
$common = @("--db","studio-write.sqlite","--allow-table","write_items","--source-key","47a0a450-5e83-4f93-961d-0754f72b7bad","--change-policy","examples/change-policy.write-demo.example.json","--write-policy","examples/write-sandbox-policy.example.json","--change-state-db","studio-review.sqlite")
python -m dbnavi studio-change @common
```

이미 초기화한 파일은 덮어쓰지 않습니다. 위 실행은 검증/승인 전용입니다.
실제 합성 DB 변경을 검증하려면 같은 설정에 명시적 쓰기 옵션을 추가합니다.

```powershell
python -m dbnavi studio-change @common --enable-sandbox-write
```

## 2. 변경 후보 및 등록

기본 수동 예제: id=1, Expected old amount=12000, New amount=15000.
Validate manual candidate는 메타데이터와 정책만 검증합니다.
선택형 AI 후보는 실제 로컬 모델명과 endpoint, 명시적인 PK/이전/이후 값이
포함된 질문, 매 호출 전 전송 동의가 필요합니다. 예: "id 1의 amount를
12000에서 15000으로 변경해줘". 실제 모델 정확도는 아직 검증하지 않았습니다.
Review and register / save draft에서 후보 전체를 검토하고 REGISTER를
선택한 다음 새 JSON 파일을 지정합니다. 기존 파일은 덮어쓰지 않습니다.
파일에는 이전/이후 값이 포함됩니다. 개인 디렉터리에 보관하십시오.

## 3. 실제 이전 값 검증 및 승인

Verify before values: 실제 행의 PK 및 이전 값이 일치하면 PREVIEWED.
실제 이전 값과 제안된 이후 값 및 직접 대상 건수 1을 표시합니다.
Request approval: APPROVAL_PENDING으로 전환합니다.
Review / decide: 다시 조회한 실제 이전 값과 원본 계획을 표시합니다.
APPROVE 또는 REJECT를 별도로 선택합니다. CANCEL이면 승인하지 않습니다.
승인 후에도 원천 데이터는 아직 변경되지 않습니다.
독립적으로 인증된 승인자가 아니라 로컬 운영자 판단입니다.

## 4. 최종 실행 및 커밋 확인

--enable-sandbox-write를 지정한 창의 APPROVED/READY 상태에서
Final apply confirmation을 누릅니다. 정확한 계획을 다시 검토하고
별도 APPLY 버튼을 선택한 경우에만 기존 트랜잭션 엔진을 호출합니다.
정상 예제는 amount 12000 → 15000, 두 번째 행은 8000 유지입니다.
ROLLBACK, COMMIT_UNKNOWN 등 결과 상태를 표시합니다.
Check commit receipt로 원천 증적을 대조합니다. 증적이 없거나 불일치하면
자동 재실행하지 않습니다. Open registered draft로 재시작 후 원본 계획을
열고 Refresh status / Check commit receipt를 사용할 수 있습니다.
예제 계획은 300초 뒤 만료됩니다.

## 5. PostgreSQL

[기존 PostgreSQL 합성 환경 구성](POSTGRES_WRITE.ko.md)에 따라 새 v2
폐기용 DB와 읽기/쓰기 계정을 준비합니다. 기존 JDBC 공통 인자를 사용하여
studio-change를 실행합니다. --db/--allow-table 대신 JDBC JAR 인자와
기존 운영자 환경변수를 사용하고, PostgreSQL용 두 정책 및 v2 상태 DB를
지정합니다. 실제 변경 모드에서만 별도 쓰기 계정이 필요합니다.

현재 제약: amount 단일 행 UPDATE, 로컬 합성 DB, 별도 운영자 창.
독립 승인자 인증, 운영 DB, 보상 변경, 일반 GUI 쓰기, 실제 모델 정확도
검증(#24), Windows 설치 파일은 별도 과제입니다.

## 변경 이력 및 선택 증적 확인 (alpha.8)

이력 탭에서 세션 원천 바인딩·쓰기 정책에 맞는 최근 등록 기록을 조회합니다. 선택한 기록과 정확히 일치하는 원본 초안을 통해 현재 작업과 별도로 커밋 증적을 확인할 수 있습니다. 자세한 범위와 상태 해석은 [이력 가이드](STUDIO_HISTORY.ko.md)를 참고하십시오.
