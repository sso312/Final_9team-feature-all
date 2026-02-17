# Query Visualization

`query-visualization`은 `text-to-sql` 결과(`user_query`, `sql`, `rows`)를 입력받아 의도 추출, 규칙 기반 차트 생성, 인사이트 생성을 수행하는 API 서비스입니다.

## 빠른 시작

```bash
docker compose -f query-visualization/deploy/compose/docker-compose.yml up -d --build
```

- API: `http://localhost:8080`
- UI: `http://localhost:3001`

## API 계약

### 요청

`POST /visualize`

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| `user_query` | `string` | 1~2000자 |
| `sql` | `string` | 1~2000자 |
| `rows` | `array<object>` | 최대 10,000행 |
| `include_insight` | `boolean` | 선택값, 기본 `true` |

### 응답

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| `sql` | `string` | 원본 SQL |
| `table_preview` | `array<object>` | 상위 20행 미리보기 |
| `analyses` | `array<object>` | 차트 추천 카드 목록 |
| `insight` | `string \| null` | LLM/대체 인사이트 |
| `insight_status` | `string \| null` | `ready` / `fallback` / `deferred` |
| `fallback_used` | `boolean` | 완화 재시도 사용 여부 |
| `fallback_stage` | `string \| null` | 사용된 재시도 단계 |
| `failure_reasons` | `array<string>` | 실패 사유 목록 |
| `attempt_count` | `number` | 시도 횟수(기본 1, 재시도 2) |
| `request_id` | `string \| null` | 추적 ID |
| `total_latency_ms` | `number \| null` | 전체 지연(ms) |
| `stage_latency_ms` | `object` | 단계별 지연(ms) |

### 에러 코드

| 코드 | HTTP | 설명 |
| --- | --- | --- |
| `ROWS_LIMIT_EXCEEDED` | 413 | `rows`가 10,000행 초과 |
| `INVALID_ROWS` | 422 | `rows` 형식 오류 |
| `ANALYSIS_IMPORT_ERROR` | 501 | 분석 모듈 import 실패 |
| `DB_TEST_FAILED` | 500 | DB 테스트 실패 |
| `RATE_LIMITED` | 429 | 사용자/IP 단위 요청 제한 초과 |
| `QUEUE_SATURATED` | 429 | 작업 큐 포화 |
| `QUEUE_ENQUEUE_TIMEOUT` | 429 | 큐 적재 대기 타임아웃 |
| `QUEUE_PROCESS_TIMEOUT` | 504 | 큐 처리 타임아웃 |

## 파이프라인

1. `rows`를 DataFrame으로 변환
2. 경과시간 파생 컬럼 생성(`elapsed_icu_days`, `elapsed_admit_days`)
3. 스키마 요약 생성
4. RAG 문맥 조회
5. 사용자 의도 추출(LLM + fallback)
6. 규칙 엔진으로 차트 플랜 생성(normal)
7. 차트 생성
8. 실패 시 relaxed 모드 재시도
9. 인사이트 생성(실패 시 통계 기반 fallback)

## 최근 개선 사항 (1~8)

1. 인코딩/문구 깨짐 정리
2. 규칙 엔진 후처리 분리(`rule_engine_postprocess.py`)
3. 평가 코드 정비(`src/metrics/evaluator.py`, `scripts/evaluate_pipeline.py`)
4. 테스트 보강(API/분석/규칙 엔진)
5. 구조화 로깅 + `request_id` 추적
6. API 입력 검증/에러 코드 강화
7. RAG 임계값/버전/컨텍스트 길이 가드 추가
8. 응답에 stage latency/fallback 정보 노출

## 평가 지표

평가 스크립트:

```bash
cd query-visualization
python scripts/evaluate_pipeline.py
```

주요 지표:

- `render_success_rate_pct`: 차트 생성 성공률
- `fallback_rate_pct`: fallback 사용 비율
- `failure_free_rate_pct`: 실패 사유 없는 비율
- `avg_latency_ms`: 평균 지연시간
- `max_latency_ms`: 최대 지연시간

기본 케이스 분포:

- Normal: 30
- Boundary: 12
- Failure/Recovery: 8

## 최신 평가 결과 (2026-02-15)

실행 명령:

```bash
python -B scripts/evaluate_pipeline.py
```

요약:

| 지표 | 값 |
| --- | --- |
| `case_count` | `50` |
| `render_success_rate_pct` | `92.0` |
| `fallback_rate_pct` | `8.0` |
| `failure_free_rate_pct` | `0.0` |
| `avg_latency_ms` | `98.44` |
| `max_latency_ms` | `475.55` |

원본 결과 파일:

- `query-visualization/reports/eval_report_50_utf8.json`

참고:

- 해당 실행은 `OPENAI_API_KEY` 없이 수행되어 인사이트 생성은 fallback 경로를 사용했습니다.
- 운영 수준 수치는 `OPENAI_API_KEY`와 연결 가능한 MongoDB 벡터 스토어 환경에서 재측정이 필요합니다.

## 주요 환경 변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `OPENAI_API_KEY` | - | LLM/임베딩 키 |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | 임베딩 모델 |
| `MONGODB_URI` | - | MongoDB Atlas 연결 |
| `RAG_TOP_K` | `6` | RAG Top-K |
| `RAG_MIN_SCORE` | `0.2` | 최소 유사도 점수 |
| `RAG_CONTEXT_MAX_CHARS` | `4000` | 컨텍스트 최대 길이 |
| `RAG_DOC_VERSION` | `v1` | 문서 버전 필터 |
| `OPENAI_TIMEOUT_SEC` | `10` | OpenAI 호출 타임아웃 |
| `LLM_MAX_CONCURRENCY` | `6` | LLM 동시 호출 제한 |
| `RATE_LIMIT_PER_MIN` | `60` | 사용자/IP 분당 요청 제한 |
| `VIS_QUEUE_ENABLED` | `1` | 작업 큐 활성화 여부 |
| `VIS_QUEUE_MAXSIZE` | `200` | 큐 최대 길이 |
| `VIS_QUEUE_WORKERS` | `8` | 워커 수 |
| `VIS_QUEUE_WAIT_TIMEOUT_SEC` | `5` | 큐 적재 대기 시간 |
| `VIS_QUEUE_PROCESS_TIMEOUT_SEC` | `60` | 요청 처리 대기 시간 |

## 부하 테스트

### k6 (설치된 환경)

```bash
k6 run query-visualization/loadtest/k6_visualize.js
```

### Python 비교 스크립트 (1000요청 전/후)

```bash
python -B query-visualization/loadtest/compare_queue.py
```

## 큐/백프레셔 설계

- 구현 위치: `src/api/server.py` (`_VisualizeQueue`)
- 큐 포화 시 즉시 `429` 반환
- 처리 지연 과다 시 `504` 반환
- `/metrics`에서 큐 길이/처리량/타임아웃/메모리 관측 가능

## 1000요청 전/후 비교 (2026-02-15)

측정 조건:

- 총 요청: `1000`
- 동시성: `100`
- 동일 payload, `include_insight=false`
- Before: `VIS_QUEUE_ENABLED=0` (큐 비활성)
- After: `VIS_QUEUE_ENABLED=1` (큐 활성)

결과 파일:

- `query-visualization/reports/loadtest_queue_compare_1000.json`

비교 요약:

| 지표 | Before (큐 OFF) | After (큐 ON) |
| --- | --- | --- |
| `http_200_rate_pct` | `2.7%` | `96.3%` |
| `status_counts` | `200:27, timeout(0):973` | `200:963, 504:37` |
| `tps` | `14.15` | `5.64` |
| `latency_p95_ms` | `25020.44` | `19447.68` |
| `peak_memory_rss_mb` | `196.24` | `252.28` |
| `peak_queue_depth` | `0` | `113` |

해석:

- 큐 ON은 대량 burst에서 완료 안정성(200 성공 비율)을 크게 개선합니다.
- 대신 큐 대기로 인해 처리량(TPS)은 낮아지고 평균 대기 지연은 증가합니다.
- 큐 ON은 버퍼링 때문에 메모리 사용량이 증가합니다.
- 큐 OFF는 타임아웃이 급증해 관측 엔드포인트(`/metrics`)도 마지막에 불안정해질 수 있습니다.
