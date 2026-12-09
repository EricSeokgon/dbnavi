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
| Select tables | orders |
| Natural language question | 고객 1의 주문 ID와 금액을 조회해줘 |
| Rows | 100 |
| Timeout ms | 1500 |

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

Review exact request의 질문, 테이블, SQL, 파라미터, 한도 및 모델 설명을
직접 대조합니다. Run reviewed read를 누르고 확인하면 정확히 해당
요청만 기존 읽기 엔진으로 한 번 실행합니다. 결과는 AI 탭의 Grid에
표시하며 모델에 다시 보내지 않습니다. 취소하면 실행하지 않습니다.
질문/모델/선택 테이블/한도를 바꾸거나 Refresh하면 기존 제안이 무효화됩니다.

## 4. 오류 진단과 재생성

QUERY_FAILED일 때만 Suggest correction once를 사용할 수 있습니다.
새 동의를 체크하고 수정 제안을 생성한 후 별도로 검토 및 승인합니다.
권한 오류, 타임아웃, 감사/연결 실패에는 수정 재시도를 제공하지 않습니다.
동일한 계획은 다시 실행하지 않습니다. 오류 원문은 모델에 전달하지 않습니다.

GUI의 지원 범위는 단일 테이블 SELECT 및 COUNT입니다. JOIN/집계형
구조화 요청은 기존 CLI 지원 범위를 참고하십시오. AI 쓰기, 영구 설정/대화
저장, 독립 승인 인증, 운영 환경 지원은 아직 제공하지 않습니다.
실제 Ollama/Qwen 정확도 검증은 #24에서 보류 중입니다.
