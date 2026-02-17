# Text-to-SQL 평가 노트 (300문항, No-Leak)

## 1) 평가 설정

- 데이터셋: `var/metadata/mimic_eval_300_noleak.jsonl` (300문항)
- 실행 모드: `service_pipeline`
- DB 타임아웃: `30초`
- Row cap: `5000`
- 기준 리포트: `var/logs/eval_current_300_noleak.jsonl`
- 최신 리포트: `var/logs/eval_after_patch_300_noleak_latest.jsonl`

## 2) 이번 측정에 사용한 파이프라인 구조

### 생성 경로 (`run_oneshot`)

1. 선택적 Clarifier (정의 모호성 해소 목적)
2. 선택적 한국어->영어 보조 번역
3. Planner 의도 정규화
4. Engineer SQL 생성
5. 조건부 Expert 검토
6. Postprocess + 의도 정합성 가드

### 컨텍스트 그라운딩 (RAG/context)

- 컨텍스트 블록: `schemas`, `examples`, `templates`, `glossary`
- 스키마 문서에는 컬럼 타입/NULL 허용 여부, PK, FK 정보 포함
- 소스 파일:
  - `var/metadata/schema_catalog.json`
  - `var/metadata/join_graph.json`

### 실행/복구 경로 (`query.run_query`)

1. 정책 사전 점검(Policy precheck)
2. SQL 실행
3. 실패 시: `learned_rule -> template_repair -> llm_repair`
4. 선택적 zero-result 복구 경로

## 3) 재평가 전에 추가한 내용

### A. Oracle 연결 안정화

- 파일: `backend/app/services/oracle/connection.py`
- 추가 로직:
  - 로컬 Instant Client 디렉터리 자동 탐지
  - 클라이언트 라이브러리 존재 시 Thick 모드 자동 초기화
  - 폴백 동작 유지
- 이유:
  - 이전 실행은 `DPY-3001` 영향이 컸음 (thin 모드에서 native network encryption/data integrity 처리 불가)

### B. 평가 하네스 budget gate 우회 (평가 전용)

- 파일: `scripts/eval_questions.py`
- 추가 플래그: `--respect-budget-gate`
- `service_pipeline` 평가 기본 동작: 프로세스 내부에서 budget gate를 임시 우회해 `Budget limit exceeded`로 300문항이 중간 종료되지 않도록 처리
- 범위: 평가 스크립트 전용 (운영 API 동작에는 미적용)

### C. 이번 실행에 포함된 기존 구조 개선

- Oracle 에러를 구조화 파싱(`error_code`, identifier/group-by 힌트)하여 repair LLM에 전달
- 스키마 그라운딩 텍스트 강화(PK/FK/NULL 정보)
- 일반 흐름에서 Planner 의도 정규화 상시 적용

## 4) 전/후 비교 (동일 300세트)

| 지표 | 이전 | 최신 | 변화량 |
| --- | ---: | ---: | ---: |
| total | 300 | 300 | 0 |
| executed_both | 252 | 266 | +14 |
| match | 179 | 201 | +22 |
| mismatch | 73 | 65 | -8 |
| exec_error | 44 | 33 | -11 |
| no_generated_sql | 0 | 1 | +1 |
| accuracy | 0.7103 | 0.7556 | +0.0453 |
| exec_success_rate | 0.8400 | 0.8867 | +0.0467 |
| row_accuracy | 0.7103 | 0.7406 | +0.0303 |
| col_accuracy | 0.8730 | 0.8872 | +0.0142 |
| demo_used | 0 | 0 | 0 |

## 5) 정확도가 오른 이유

- 정확도 향상은 연결 이슈보다 **SQL 생성/복구 로직 개선** 효과가 큼
- Oracle 에러를 구조화(`error_code`, invalid identifier, group-by 힌트)해서 LLM repair 입력 품질을 높임
- `ORA-00904` 대응 템플릿을 강화해 alias 불일치(`CNT` <-> `*_COUNT`)와 alias scope 오류를 자동 복구
- Postprocess에서 질문에 없는 Top-N 제한(`ROWNUM <= 10`)을 제거하고, 사용자가 명시한 경우에만 Top-N을 적용
- `SELECT DISTINCT ... (sample)` 계열 질문은 정책에서 WHERE 예외를 허용해 불필요한 `oneshot_error`를 감소
- 집계 alias 정합화(`AVG/STDDEV(alias)`)를 넣어 실행 오류를 줄이고 결과 일치율을 개선
- 프롬프트에서 분포형 질문 기본 동작을 “전체 그룹 결과”로 바꿔 과도한 축약 출력으로 인한 mismatch를 완화
- 이번 실행 순효과:
  - 실행 성공 증가(`executed_both +14`)
  - 정확 일치 증가(`match +22`)
  - 실행 실패 감소(`exec_error -11`)

## 6) 재현 명령

### 300문항 재평가 실행 (service pipeline)

```bash
cd text-to-sql
python -B scripts/eval_questions.py \
  --input var/metadata/mimic_eval_300_noleak.jsonl \
  --output var/logs/eval_after_patch_300_noleak_latest.jsonl \
  --execution-mode service_pipeline \
  --ignore-order \
  --max 300
```

### 요약 집계

```bash
python -B scripts/eval_report_summary.py --input var/logs/eval_current_300_noleak.jsonl
python -B scripts/eval_report_summary.py --input var/logs/eval_after_patch_300_noleak_latest.jsonl
```
