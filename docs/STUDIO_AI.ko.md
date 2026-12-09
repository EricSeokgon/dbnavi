# DBNavi Studio AI Query Assistant (v0.5.0-alpha.5)

기존 읽기 전용 Studio에 자연어 조회 제안과 사용자 검토를 추가합니다.
합성 데이터만 사용하십시오. 실제 모델 서버의 설치/실행은 별도로
준비하고 외부 전달 및 로그 설정을 확인해야 합니다.

## 1. Studio 실행

```powershell
python -m dbnavi studio --profile-db studio-profiles.sqlite
```

직접 연결 모드도 기존과 동일합니다.

```powershell
python -m dbnavi studio --db demo.sqlite --allow-table customers --allow-table orders
```

연결 후 AI query 탭을 엽니다.

## 2. 질문 및 모델 설정

| 항목 | 예시 |
|---|---|
| Local endpoint | http://127.0.0.1:11434/v1/chat/completions |
| Model name | 실제 로컬 서버에 등록된 모델명 |
| Model timeout (s) | 기본 20, 범위 1~600초. 이번 평가 조건은 180 |
| Reasoning effort | 기본 Server default. 이번 평가 조건은 none |
| AI tables (1–4; separate from Source explorer) | orders |
| Natural language question | 고객 1의 주문 ID와 금액을 조회해줘 |
| Rows | 100 |
| DB timeout (ms) | 1500 — DB 조회에만 적용 |

**AI query 안의 AI tables (1–4; separate from Source explorer) 목록에서 테이블을 직접 선택합니다.**
왼쪽 Source explorer의 선택과는 별개입니다. 테이블이 목록에 표시되는 것만으로
선택된 상태가 되지는 않습니다. 입력을 마친 뒤 전송 동의를 체크합니다.

생성 버튼 근처의 준비 상태 안내는 테이블 선택, 질문, 모델과 제한값,
전송 동의 중 다음에 필요한 항목을 표시합니다. 선택한 테이블이 0개이거나
4개를 초과하는 경우 및 필수 입력이 유효하지 않은 경우에는 Generate proposal이
비활성화됩니다. 이 준비 상태 검사는 현재 화면 입력만 확인하며 모델을 호출하지
않습니다. [입력 안내 계약](rfcs/0029-studio-ai-readiness.md)

모델 호출 시간과 DB 조회 시간을 별도로 설정합니다. `Model timeout (s)`의
180은 모델 응답을 기다리는 기존 HTTP 전송 제한 시간이며, DB 쿼리의
1500ms를 변경하지 않습니다. 전체 작업을 정확히 180초에 중단하는 별도
취소 기능은 아닙니다.

`Server default`는 reasoning 필드를 전송하지 않습니다. `none`은 문자열
`none`을 명시적으로 전송하므로 서로 다릅니다. 선택 가능한 명칭은
`off`, `none`, `low`, `medium`, `high`, `xhigh`이며, 실제 선택은 서버와
모델이 지원하는 값이어야 합니다. 평가에서 지원을 확인한
`dbnavi-qwen38-eval:4k`에는 180초와 `none`을 선택할 수 있습니다.
응답에 추론 토큰이 보고되지 않았다는 이유만으로 실제 서버의 thinking
모드를 확정하지 않습니다. 설정은 현재 화면 메모리에만 유지되며 연결
프로필에 저장하지 않습니다. [설정 계약](rfcs/0028-query-model-controls.md)

각 모델 호출 전 질문과 선택 메타데이터 전송에 동의합니다.
메타데이터에는 선택 테이블의 컬럼명/타입/설명 및 선언 관계가
포함될 수 있습니다. 실제 행 데이터, 비밀번호, 편집기 SQL이나
이전 조회 결과를 모델에 전달하지 않습니다. 질문 자체의 민감 값도
주의하십시오. 로컬 모델이 외부로 전달하지 않는지는 별도 검증해야 합니다.

## 3. 제안 검토와 실행

Generate proposal을 선택하면 기존 QueryAgent가 구조화된 제안을
검증하여 SQL과 바인딩 파라미터를 생성합니다. 실제 조회하지 않습니다.
예시 SQL은 다음과 같습니다(모의 모델 예제이며 실제 모델 결과는 다를 수 있습니다).

```sql
SELECT id, amount FROM orders WHERE customer_id = ? ORDER BY id ASC
```

Review exact request의 질문, 테이블, 모델 호출 설정, SQL, 파라미터, 한도 및 모델 설명을
직접 대조합니다. Run reviewed read를 누르고 확인하면 정확히 해당
요청만 기존 읽기 엔진으로 한 번 실행합니다. 결과는 AI 탭의 Grid에
표시하며 모델에 다시 보내지 않습니다. 취소하면 실행하지 않습니다.
질문/모델/선택 테이블/한도 또는 모델 timeout/reasoning 설정을 바꾸면
기존 제안과 전송 동의가 초기화됩니다. Refresh도 기존 제안을 무효화합니다.

## 4. 오류 진단과 재생성

QUERY_FAILED일 때만 Suggest correction once를 사용할 수 있습니다.
새 동의를 체크하고 수정 제안을 생성한 후 별도로 검토 및 승인합니다.
수정 제안에는 처음 선택한 모델 timeout과 reasoning 설정을 그대로 사용합니다.
권한 오류, 타임아웃, 감사/연결 실패에는 수정 재시도를 제공하지 않습니다.
동일한 계획은 다시 실행하지 않습니다. 오류 원문은 모델에 전달하지 않습니다.

GUI의 지원 범위는 단일 테이블 SELECT 및 COUNT입니다. JOIN/집계형
구조화 요청은 기존 CLI 지원 범위를 참고하십시오. AI 쓰기, 영구 설정/대화
저장, 독립 승인 인증, 운영 환경 지원은 아직 제공하지 않습니다.
2026-12-10 운영자 제공 자료에서 고정 합성 SQLite 30개 사례와
Windows Studio의 단일 데모 조회를 확인했습니다. 실제 PostgreSQL 모델 평가와
더 넓은 업무 질의·정책 검증을 포함한 #24 전체는 계속 열려 있습니다.
검증 범위와 현재 작업은 [Studio 개발 현황](STUDIO_STATUS.ko.md)을 참고합니다.

## 5. CLI에서 같은 모델 설정 사용

새 합성 데모를 만든 뒤, 기존 `ask` 명령에도 모델 호출 설정을 지정할 수 있습니다.

```powershell
python -m dbnavi init-demo --db demo-model-controls.sqlite
python -m dbnavi ask "orders의 id와 amount를 amount 내림차순으로 보여 주세요." --db demo-model-controls.sqlite --allow-table orders --table orders --model dbnavi-qwen38-eval:4k --llm-timeout 180 --reasoning-effort none --timeout-ms 1500 --allow-metadata-to-model
```

첫 명령은 기존 파일을 덮어쓰지 않습니다. `ask`의 기본 동작은 제안 생성이며,
실제 조회는 `--execute`를 추가한 경우에도 기존 대화형 검토와 `EXECUTE`
확인이 필요합니다. 위의 새 데모는 주문 3개를 포함하며, 앞선 모델 평가의
15개 주문 fixture와 별개의 데이터입니다. Studio에서 같은 데모를 열려면
`python -m dbnavi studio --db demo-model-controls.sqlite --allow-table orders`를 실행합니다.
