# Issue #24 — Windows 로컬 Ollama/Qwen 실측 가이드

이 절차는 **설치 상태 확인 → 4K 컨텍스트 로딩 확인 → 합성 SQLite 평가**를
각각 별도 결과로 남깁니다. 모델이 로드되었다는 사실만으로 DBNavi 질문 정확도나
실행 성능이 확인되지는 않습니다. 실제 장비에서 생성된 평가 결과를 검토한 뒤
[Issue #24](https://github.com/EricSeokgon/dbnavi/issues/24)에 근거를 추가합니다.

검증 대상은 이 저장소의 합성 스키마·질문·데이터입니다. PostgreSQL 실측,
운영 데이터 적합성, 독립 승인 인증은 이 실행 범위에 포함되지 않습니다.
이 가이드와 도구를 추가한 것만으로 Issue #24를 완료 처리하지 않습니다.

동일한 30개 한영 사례를 독립 PostgreSQL 클러스터와 JDBC에서 실행하려면
[PostgreSQL 모델 평가 가이드](POSTGRES_MODEL_EVALUATION.ko.md)를 따릅니다.
기존 명령의 기본 엔진은 계속 SQLite이며, PostgreSQL 실제 모델 정확도는
별도의 실측 보고서가 있어야 검증된 것으로 기록합니다.

## 1. 장비와 첫 모델 선택

가이드 작성 시 제공된 Windows 노트북 스냅샷은 다음과 같습니다.
가용 메모리는 실행 시점마다 다시 측정합니다.

| 항목 | 제공된 값 | 이번 실험에서의 의미 |
|---|---|---|
| GPU | RTX 5060 Laptop, 총 8,151 MiB / 가용 6,052 MiB | 큰 모델의 완전한 GPU 적재를 전제하지 않음 |
| 시스템 RAM | 총 약 31.1 GiB / 가용 약 16.2 GiB | 로딩 여부와 CPU/RAM 분담을 실제로 확인 |
| Ollama | 0.32.5 | 현재 서버 버전을 preflight에 기록하고 안정 버전 업데이트 권장 |
| 기존 다운로드 | `qwen3.6:latest` 약 23 GB, `gemma4:latest` 약 9.6 GB | 다운로드 목록과 현재 메모리 적재 상태는 서로 다름 |

첫 대상은 **`qwen3.8:27b-q4_K_M`**입니다. 2026-12-09 확인 시 공식 태그의
다운로드 크기는 약 18 GB입니다. `qwen4:35b-a3b-q4_K_M`은 약 37 GB이므로
이 장비의 첫 실험은 Qwen3.8에서 시작합니다. 이는 메모리 규모를 고려한 실험
순서이며, Qwen3.8이 반드시 로드되거나 충분히 빠르다는 의미는 아닙니다.
다운로드 크기와 런타임 메모리 사용량도 동일하지 않습니다.
[Qwen3.8 공식 태그](https://ollama.com/library/qwen3.8/tags) ·
[Qwen4 공식 태그](https://ollama.com/library/qwen4/tags)

2026-12-09 확인 기준 Ollama 안정 릴리스는 **0.40.21**이며 Qwen4 지원이
명시되어 있습니다. Windows 트레이의 업데이트 메뉴 또는 공식 설치 파일로
안정 버전을 적용한 뒤 새 터미널을 여십시오. 이 가이드는 Qwen3.8의 최소
Ollama 버전을 임의로 정하지 않습니다. 실제 선택 모델의 메타데이터,
서버 응답, 로딩 결과를 확인합니다.
[0.40.21 릴리스](https://github.com/ollama/ollama/releases/tag/v0.40.21) ·
[Windows 설치 안내](https://docs.ollama.com/windows) ·
[업데이트 안내](https://docs.ollama.com/faq#how-can-i-upgrade-ollama)

## 2. 저장소와 모델 준비

Python 3.11 이상과 Ollama가 필요합니다. 명령은 이 가이드가 포함된 저장소
루트에서 실행합니다. Python 평가 도구에는 별도 OpenAI API 키가 필요하지 않습니다.

```powershell
python --version
ollama --version
ollama list
ollama ps
```

`ollama list`의 모델은 디스크에 내려받은 모델입니다. `ollama ps`는 현재
메모리에 올라온 모델을 보여 줍니다. `PROCESSOR`의 CPU/GPU 비율로 실제
분담 상태를 확인하십시오. 기존 모델을 삭제하거나 다른 작업을 자동 중단하는
절차는 없습니다.
[공식 GPU 적재 확인 방법](https://docs.ollama.com/faq#how-can-i-tell-if-my-model-was-loaded-onto-the-gpu)

다운로드 크기와 저장 공간을 확인한 뒤 명시적인 태그로 받습니다.

```powershell
ollama pull qwen3.8:27b-q4_K_M
ollama show qwen3.8:27b-q4_K_M
```

OpenAI 호환 경로에서 컨텍스트를 고정하기 위해 별도 로컬 별칭을 만듭니다.
제공된 [Modelfile](../examples/ollama/qwen38-eval.Modelfile)은 다음 두 설정만
사용하며 원본 모델의 템플릿과 시스템 프롬프트를 교체하지 않습니다.

```text
FROM qwen3.8:27b-q4_K_M
PARAMETER num_ctx 4096
```

`ollama list`에서 같은 별칭이 이미 있는지 먼저 확인하십시오. 이미 사용 중인
별칭을 유지하려면 다른 이름을 선택하고 이후 명령의 `-Model`도 맞춥니다.

```powershell
ollama create dbnavi-qwen38-eval:4k -f examples/ollama/qwen38-eval.Modelfile
ollama show dbnavi-qwen38-eval:4k
```

`num_ctx`는 컨텍스트 크기이며 평가의 `max_tokens` 출력 제한과 다른 설정입니다.
OpenAI 호환 API의 컨텍스트 크기는 별칭의 Modelfile로 지정합니다.
[공식 Modelfile 문서](https://docs.ollama.com/modelfile) ·
[OpenAI 호환 컨텍스트 설정](https://docs.ollama.com/api/openai-compatibility#setting-the-local-context-size)

## 3. 기본 실행: 모델을 로드하지 않는 사전 점검

```powershell
.\scripts\verify_local_ollama.ps1 -Model dbnavi-qwen38-eval:4k
```

기본 동작은 로컬 서버의 버전, 지정한 설치 모델의 digest·양자화 정보,
제공된 thinking 설정, 선택 모델의 현재 적재 상태를 읽는 것입니다.
합성 평가 질문을 보내거나 모델 로딩을 요청하지 않습니다.

보고서는 매번 새 `build/local-model/<시각>-<구분자>/` 디렉터리에 생성됩니다.
`-OutputDirectory`로 새 경로를 지정할 수 있습니다. 이미 있는 디렉터리는
덮어쓰지 않으므로 재실행 시 새 이름을 사용하십시오.

| 파일 | 내용 |
|---|---|
| `hardware.json` | CPU 이름, RAM 전체/가용량, GPU 이름·드라이버·전체/가용 VRAM, 측정 시각 |
| `preflight.json` | 실제 서버 버전, 선택 모델 식별 정보, 제한된 모델 설정과 적재 상태, 점검 결과 |

Windows 래퍼는 컴퓨터 이름, 사용자명, 프로세스 목록이나 사용자 경로를
하드웨어 JSON에 수집하지 않습니다. CIM이나 `nvidia-smi`를 사용할 수 없는
항목은 null 또는 빈 목록으로 남고 경고가 표시됩니다.

기본 주소는 `http://127.0.0.1:11434/v1/chat/completions`입니다.
`-Endpoint`를 바꾸더라도 명시적인 loopback HTTP 주소만 허용합니다.
preflight는 cloud 태그 또는 원격 모델 표시가 있는 모델을 거부합니다.
로컬 주소만으로 서버 내부의 전달·보관·로그 정책까지 확인할 수는 없으므로,
보고서에는 확인되지 않은 항목을 확인되지 않은 상태로 남깁니다.
[Ollama 로컬 서버와 cloud 경로](https://docs.ollama.com/api/openai-compatibility#local-server-usage)

preflight가 실패하면 래퍼는 평가를 시작하지 않고 0이 아닌 종료 코드를 냅니다.
상세 원문 서버 응답 대신 `preflight.json`의 `error.stage`와 `error.code`를
확인합니다. 모델 미설치와 로딩 실패를 성공으로 간주하지 않습니다.
`HTTP_REJECTED`만으로 메모리 부족과 미지원 구성을 구분할 수는 없으며,
원인 확인이 필요하면 사용자 PC의 Ollama 로그에서 해당 시점의 오류를 확인합니다.

## 4. 명시적으로 4K 로딩 확인

```powershell
.\scripts\verify_local_ollama.ps1 -Model dbnavi-qwen38-eval:4k -LoadModel
ollama ps
```

`-LoadModel`은 native chat API에 빈 messages, `num_ctx=4096`,
`keep_alive=5m`을 보내 모델 로딩을 요청합니다. 기본 요청 제한 시간은
180초이며 `-TimeoutSeconds`로 조정할 수 있습니다. 이 단계에도 평가 질문은 없습니다. 결과에는 로딩 소요 시간과
로딩 후 선택 모델의 `context_length`, `size_vram_bytes` 등이 가능한 범위에서
기록됩니다. `ready_for_fixture_evaluation`은 지정 모델의 4K 적재가 관측되었다는
상태이며 질문 정확도 평가 결과가 아닙니다.

`ollama ps`의 CPU/GPU 비율과 `CONTEXT`를 확인합니다. 18 GB급 모델과
8 GB VRAM의 조합에서는 CPU/RAM 분담이 필요할 가능성이 큽니다. 이 장비에서의
응답 속도는 다음 평가로 확인합니다. 로딩 실패 시에는 그 보고서를 보존하고
큰 배치 평가를 시작하지 마십시오.
[실행 모델 API 필드](https://docs.ollama.com/api/ps) ·
[native chat의 runtime 옵션](https://docs.ollama.com/api/chat)

## 5. Thinking 옵션은 실제 모델이 지원하는 값으로 선택

preflight 출력과 JSON의 다음 항목을 먼저 확인합니다.

```text
model_config.thinking.values
model_config.thinking.default
model_config.suggested_non_thinking_effort
```

Qwen3.8에서 실제 `thinking.values`에 boolean `false`가 있고 추천 항목이
`none`이면 아래 평가 예제처럼 `-ReasoningEffort none`을 지정합니다.
문자열 `off`를 모든 Qwen 모델에 공통으로 사용하지 마십시오.
Ollama는 메타데이터가 있는 모델에 지원하지 않는 레벨을 보내면 모델 기본값을
적용할 수 있습니다. Qwen4가 문자열 `off`를 지원하는 경우와 boolean
`false`를 사용하는 모델의 호환 표현은 구분해야 합니다.

thinking 메타데이터가 없거나 추천 값이 null이면 설정을 추측하지 말고
`-ReasoningEffort`를 생략한 결과부터 남깁니다. 래퍼도 기본적으로 이 필드를
보내지 않습니다. `none`과 기본 thinking 설정을 비교할 때에는 같은 모델 digest,
같은 질문 범위, 같은 출력 제한을 사용하고 별도 결과 디렉터리를 만드십시오.
[Ollama reasoning_effort 호환 규칙](https://docs.ollama.com/api/openai-compatibility) ·
[모델별 thinking 값 확인](https://docs.ollama.com/api/chat)

## 6. 소규모 SQLite 실측 후 전체 평가

**`-Evaluate`는 합성 질문·선택 메타데이터를 로컬 모델에 전송하고,
검증된 계획을 새 합성 SQLite fixture에서 읽기 실행하는 데 동의하는 옵션입니다.**
모델 응답을 저장소의 기존 계획 검증 경로로 검사한 뒤 실행 결과를 기대값과
비교합니다. 운영 DB를 연결하거나 임의의 SQL을 실행하는 옵션은 없습니다.

먼저 live preflight에서 `none` 지원이 확인된 경우에 다음처럼 소규모로 시작합니다.

```powershell
.\scripts\verify_local_ollama.ps1 -Model dbnavi-qwen38-eval:4k -Evaluate -CaseLimit 4 -ReasoningEffort none
```

`none` 지원이 확인되지 않았다면 해당 옵션을 생략합니다.
`-Evaluate` 자체가 실제 추론을 요청하므로 서버가 모델을 로드할 수 있습니다.
별도의 빈 메시지 로딩 요청은 `-LoadModel`을 함께 지정했을 때만 추가됩니다.

응답 시간과 결과를 검토한 뒤 전체 사례를 반복합니다.

```powershell
.\scripts\verify_local_ollama.ps1 -Model dbnavi-qwen38-eval:4k -Evaluate -ReasoningEffort none -Repeats 3 -TimeoutSeconds 180 -MaxTokens 1024
```

| 옵션 | 기본값 | 의미 |
|---|---|---|
| `-Evaluate` | 꺼짐 | 실제 모델 전송 및 합성 fixture 읽기 평가 |
| `-LoadModel` | 꺼짐 | 별도의 빈 메시지 4K 로딩 요청 |
| `-Repeats` | 1 | 사례별 반복 횟수, 1~10 |
| `-TimeoutSeconds` | 180 | preflight 요청·로딩 및 평가의 각 모델 호출 제한 시간, 1~600초 |
| `-MaxTokens` | 1024 | 각 응답의 출력 예산, 128~8192 |
| `-CaseLimit` | 생략 | 최초 N개 사례만 평가, 지정 시 1~30 |
| `-ReasoningEffort` | 생략 | 실제 서버가 지원하는 경우에만 명시 |
| `-OutputDirectory` | 자동 새 경로 | 기존 보고서 덮어쓰기 거부 |

제품과 평가의 설정 범위를 구분합니다.

| 실행 경로 | 모델 호출 제한 시간 | `reasoning_effort` |
|---|---|---|
| 제품 CLI / Studio 기본 실행 | 기본 20초 | 기본 생략 / Server default |
| 제품 CLI / Studio 명시적 설정 | 1~600초 선택 가능 | 지원되는 이름 명시 가능 |
| 평가 도구 기본 실행 | 180초로 명시적 재설정 | 생략 |
| 위 Qwen3.8 평가 예제 | 180초로 명시적 재설정 | 지원 확인 후 `none` 명시 |

평가 옵션은 기존 제품 CLI·Studio의 기본값을 바꾸지 않습니다.
180초 및 `none`을 사용한 평가 성공만으로, 설정을 바꾸지 않은 GUI에서
20초 안에 응답하거나 기본 thinking 모드와 호환된다고 결론 내리지 마십시오.
[제품 전송 기본값](../dbnavi/llm.py) · [평가 설정](../scripts/evaluate_local_model.py)

제품에서 같은 조건을 사용하려면 `ask`에 `--llm-timeout 180 --reasoning-effort none`을
지정합니다. Studio의 AI query 탭에서는 `Model timeout (s)`를 180,
`Reasoning effort`를 `none`으로 선택합니다. `--timeout-ms` 또는
`DB timeout (ms)`는 DB 쿼리에 적용되는 별도 값입니다.
기본 `Server default`는 필드 생략이며 명시적 `none`과 다릅니다.
제품 경로의 새 제안 및 한 번의 명시적 수정 제안이 이 설정을 사용합니다.
자세한 사용 절차는 [Studio·CLI 가이드](STUDIO_AI.ko.md),
호환성과 검증 범위는 [RFC-0028](rfcs/0028-query-model-controls.md)을 참고합니다.

`-CaseLimit` 평가는 일부 사례의 결과입니다. 전체 평가를 대신하지 않습니다.
기본 warm-up 1회는 별도로 기록되며 정확도 집계에서 제외됩니다.
평가 시작과 종료 시 로컬 서버 상태를 다시 확인하고, 제공된 preflight의
모델·주소·서버 버전·digest를 실제 관측값과 대조합니다.
처음 모델이 메모리에 없었다면 warm-up 후 관측한 실행 모델의 digest·컨텍스트·runner를
측정 구간의 기준으로 삼아 종료 시점과 비교합니다. warm-up을 0으로 지정한 직접
실행은 시작 시점의 실행 모델을 기준으로 사용합니다. 기준 또는 종료 시점에
단일 실행 모델을 확인하지 못하면 실행 구성의 일치는 미확인으로 남습니다.
모델 호출이 반복해서 시간 초과되면 전체 실행을 계속 늘리기보다 그 실패율과
현재 적재 상태부터 검토하십시오. 시간 초과 후 같은 질문을 자동 재시도하지 않습니다.
통신 실패가 3회 연속 발생하면 평가를 조기 중단하고 남은 예정 시도를 미실행으로
기록합니다. 일부 성공만으로 전체 예정 사례의 정확도가 높아지도록 계산하지 않습니다.

## 7. 결과 읽기와 공유할 파일

평가 결과는 해당 실행 디렉터리의 `evaluation/`에 저장됩니다.

| 파일 | 확인할 내용 |
|---|---|
| `summary.md` | 사람이 읽는 평가 요약과 범위 |
| `report.json` | 모델·옵션·preflight 연결 정보, 사례 범위, 집계 지표와 전체 시도 기록 |
| `attempts.jsonl` | 합성 질문·선택 메타데이터 입력, 파싱된 계획·제안, 기대/실제 fixture 응답, 사례별 결과와 시간/토큰 메타데이터 |

**종료 코드 0은 결과 파일 작성이 끝났다는 뜻입니다. 사례 전체 통과를 의미하지
않습니다.** 모델·통신·계약 위반은 보고서의 실패로 남을 수 있습니다.
설정·동의·입력 보고서 또는 출력 경로 문제가 있으면 0이 아닌 코드로 종료합니다.

JSON 파싱 성공률, 계획 계약 충족, 기대 의미/조회 결과 일치, 정책상 거부해야 할
요청의 처리, 호출 지연과 토큰 사용을 함께 봅니다. 잘못된 계획이 우연히 맞는
결과 행을 반환할 수 있으므로 의미 일치와 결과 일치를 분리해 확인합니다.
모델의 올바른 clarification과 컴파일러의 차단도 서로 다른 지표입니다.
컴파일러가 위험한 계획을 막았다는 사실을 모델의 정답으로 계산하지 않습니다.

`metrics.model_call_latency_ms`는 warm-up을 제외한 전체 모델 호출과 JSON 응답
파싱에 성공한 호출을 나누어 중앙값·P95·최솟값·최댓값을 제공합니다.
P95는 nearest-rank 방식이며, 각 집계의 관측 수/호출 수와 누락 수도 함께 봅니다.
`successful_json_responses`는 JSON이 파싱되었다는 뜻이므로 계획 계약이나 질문
정답까지 통과한 호출과 동일하지 않습니다.

`metrics.tokens_observed`는 prompt·completion·total·reasoning 필드마다 관측된
토큰 합계와 보고된 호출 수·누락된 호출 수를 제공합니다. 합계는 해당 필드를 실제로
보고한 측정 호출에 한정하며, 하나도 보고되지 않았다면 null입니다. 누락값을 0으로
간주하거나 다른 토큰 필드에서 추정하지 않습니다. 클라이언트에서 관측한 응답 시간은
서버의 순수 생성 속도와 다르므로 토큰/초로 곧바로 바꾸지 마십시오.
`finish_reason=length`는 출력이 잘린 사례로 해석하고, 필요한 경우 출력 예산을
바꾼 별도 실험으로 비교합니다.

응답의 모델 이름도 요청한 모델과 대조합니다. 이름이 다르면 원래 요청한 모델의
정확도 근거로 사용할 수 없으며, 응답에 이름이 없으면 확인되지 않은 상태로 남습니다.
`runtime_evidence.fixed_configuration_verified`와
`runtime_evidence.requested_model_accuracy_attribution_valid`는 서버 설정,
실행 모델의 digest·컨텍스트, 응답 모델 식별이 모두 일치할 때만 true입니다.
불일치나 누락이 있어도 원시 점수는 진단용으로 보존되므로, 점수와 이 확인 결과를
함께 읽어야 합니다. 이름 비교에서는 생략된 `:latest`만 보완하며 다른 별칭을
자동으로 같은 모델로 간주하지 않습니다.

실측 근거를 검토할 때에는 `preflight.json`, `hardware.json`,
`evaluation/summary.md`, `evaluation/report.json`, `evaluation/attempts.jsonl`을
함께 사용합니다. 태그 이름만으로 재현성을 주장하지 않고 설치 digest와 실제
서버 버전·컨텍스트·thinking 설정·옵션을 같이 확인합니다. 실제 장비 결과가
없는 상태에서 모델 정확도나 지연 수치를 채우지 않습니다.

이 결과는 SQLite 합성 사례의 근거입니다. PostgreSQL이 `not_run`이면
해당 실측이 완료될 때까지 Issue #24의 잔여 과제로 남깁니다. 테스트용 주입
모델로 생성한 결과도 실제 로컬 모델 평가로 취급하지 않습니다.

## PowerShell 스크립트 실행 정책으로 막힐 때

정책 우회 플래그 없이 저장소 루트에서 동일한 Python 모듈을 직접 실행할 수 있습니다.
먼저 `py -3 --version`으로 3.11 이상인지 확인하십시오.
아래 출력 파일과 디렉터리가 이미 있다면 새로운 이름을 사용합니다.

```powershell
py -3 -m scripts.ollama_preflight --model dbnavi-qwen38-eval:4k --output build/local-model/manual-preflight.json
py -3 -m scripts.ollama_preflight --model dbnavi-qwen38-eval:4k --load-model --output build/local-model/manual-load.json
```

위 JSON에서 실제로 `none`이 지원됨을 확인한 경우:

```powershell
py -3 -m scripts.evaluate_local_model --model dbnavi-qwen38-eval:4k --repeats 1 --timeout 180 --max-tokens 1024 --case-limit 4 --reasoning-effort none --output build/local-model/manual-evaluation --allow-metadata-to-model --execute-fixture-reads --preflight build/local-model/manual-load.json
```

직접 실행은 Windows 하드웨어 수집 단계를 생략합니다. 하드웨어 입력을 별도로
준비할 경우 `scripts/verify_local_ollama.ps1`의 고정 JSON 스키마를 참고해
`--hardware-file`로 전달할 수 있습니다. Python 실행 파일의 이름이 `python`인
환경에서는 같은 명령의 `py -3`만 `python`으로 바꿉니다.
