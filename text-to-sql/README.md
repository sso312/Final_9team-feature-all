# text-to-sql 변경 정리 (local `feature-clean` vs remote `origin/feature`)

## 1) 비교 기준
- 기준 브랜치(원격): `origin/feature` (`898579b080e2`)
- 로컬 기준: `feature-clean` `HEAD` (`afb22ba29b69`)
- 기준 커밋 메시지: `all_01` (작성자 `sso312`, `2026-02-18T20:05:20+09:00`)
- 비교 명령: `git diff --name-status origin/feature -- text-to-sql`

## 2) 전체 차이 요약
- 변경 파일 수: 총 `36개`
- 상태별 개수: `M 20`, `A 6`, `D 10`
- 라인 변화량: `+1713 / -6512`

## 3) 파일 단위 차이
### Added (A)
- `text-to-sql/scripts/build_external_rag_docs.py`
- `text-to-sql/scripts/build_table_value_profiles.py`
- `text-to-sql/var/metadata/README.md`
- `text-to-sql/var/metadata/external_rag_docs.jsonl`
- `text-to-sql/var/metadata/table_value_profile_summary.json`
- `text-to-sql/var/metadata/table_value_profiles.jsonl`

### Deleted (D)
- `text-to-sql/ui/app/admin/page.tsx`
- `text-to-sql/ui/app/ask/page.tsx`
- `text-to-sql/ui/app/globals.css`
- `text-to-sql/ui/app/layout.tsx`
- `text-to-sql/ui/app/page.tsx`
- `text-to-sql/ui/app/results/[qid]/page.tsx`
- `text-to-sql/ui/app/review/[qid]/page.tsx`
- `text-to-sql/ui/next.config.js`
- `text-to-sql/ui/package.json`
- `text-to-sql/var/metadata/mimic_eval_chunk_2b_2.jsonl`

### Modified (M)
- `text-to-sql/README.md`
- `text-to-sql/backend/app/core/config.py`
- `text-to-sql/backend/app/services/agents/orchestrator.py`
- `text-to-sql/backend/app/services/agents/prompts.py`
- `text-to-sql/backend/app/services/cost_tracker.py`
- `text-to-sql/backend/app/services/logging_store/store.py`
- `text-to-sql/backend/app/services/oracle/connection.py`
- `text-to-sql/backend/app/services/policy/gate.py`
- `text-to-sql/backend/app/services/rag/indexer.py`
- `text-to-sql/backend/app/services/rag/retrieval.py`
- `text-to-sql/deploy/compose/docker-compose.yml`
- `text-to-sql/deploy/docker/Dockerfile.ui`
- `text-to-sql/docs/PROJECT_OVERVIEW_KO.md`
- `text-to-sql/scripts/clean_rag_metadata.py`
- `text-to-sql/var/logs/cost_state.json`
- `text-to-sql/var/logs/events.jsonl`
- `text-to-sql/var/metadata/join_graph.json`
- `text-to-sql/var/metadata/schema_catalog.json`
- `text-to-sql/var/metadata/sql_error_repair_rules.json`
- `text-to-sql/var/metadata/sql_examples_augmented.jsonl`

## 4) 내가 한 작업 상세 정리
### A. SQL 생성/정책/연결 안정화
- `backend/app/core/config.py`
  - `MONGO_VECTOR_INDEX` 기본값을 `rag_vector_index`로 지정.
- `backend/app/services/agents/orchestrator.py`
  - `_precheck_oneshot_sql` 추가로 정책 사전검사 예외를 래핑.
  - `DUAL` 관련 table-scope 오류를 runtime repair로 지연 처리하는 분기 추가.
- `backend/app/services/agents/prompts.py`
  - 프롬프트에 `FROM DUAL` 억제 규칙 추가.
  - `ICUSTAYS + LABEVENTS + D_LABITEMS + ADMISSIONS` 기반 lactate/mortality 질의 가이드 강화.
- `backend/app/services/policy/gate.py`
  - table scope 검사 시 Oracle pseudo-table `DUAL` 허용.
- `backend/app/services/oracle/connection.py`
  - `tcps://` 연결 실패(예: `ORA-28759`) 시 TCP DSN으로 폴백 재시도 로직 추가.

### B. 비용/로그 저장소 고도화
- `backend/app/services/cost_tracker.py`
  - 파일 저장만 쓰던 구조에서 runtime `state_store` 연동 지원 추가.
  - `cost_state`, `budget_config`를 store 사용 가능하도록 key 기반 persist/load 분기 추가.
- `backend/app/services/logging_store/store.py`
  - 이벤트 로그를 MongoDB(`app_events`)에 저장/조회/치환하는 경로 추가.
  - Mongo 실패 시 기존 JSONL 파일 방식으로 자동 폴백 유지.

### C. RAG 컨텍스트 확장
- `backend/app/services/rag/indexer.py`
  - `external_rag_docs.jsonl`를 glossary 소스로 병합.
  - `table_value_profiles.jsonl`를 `table_profile` 문서로 색인.
- `backend/app/services/rag/retrieval.py`
  - `table_profile` 타입 캐시/검색/중복제거/스코어링 경로 추가.
  - 최종 glossary 컨텍스트에 `table_profile` 히트를 병합하도록 변경.

### D. 스크립트/메타데이터 파이프라인 추가
- `scripts/build_external_rag_docs.py` (신규)
  - `derived_variables.json`, `mimiciv_sql_metadata.json`를 읽어 `external_rag_docs.jsonl` 생성.
- `scripts/build_table_value_profiles.py` (신규)
  - Oracle 메타/샘플 스캔으로 low-cardinality value profile 생성.
  - 결과를 `table_value_profiles.jsonl`로 출력하고 테이블 fallback 컬럼도 보강.
- `scripts/clean_rag_metadata.py`
  - `sql_examples_augmented.jsonl` dedupe 대상 추가.
  - `table_value_profiles.jsonl` dedupe 로직 추가.

### E. 배포/UI/운영 데이터 정리
- `deploy/compose/docker-compose.yml`
  - API Mongo 변수의 compose fallback 제거(환경파일 기반으로 고정).
  - UI에 `VIS_API_BASE_URL`/`extra_hosts(host.docker.internal)` 추가.
- `deploy/docker/Dockerfile.ui`
  - `VIS_API_BASE_URL` build arg/env 추가.
- `text-to-sql/ui/*` 삭제
  - 레거시 내부 UI 일괄 제거(현재는 repo root UI 사용 전제로 정리).
- `var/logs/events.jsonl`
  - 로그 라인 수 `3160 -> 99`로 축소 정리.
- `var/logs/cost_state.json`
  - 누적 비용 상태 갱신(`total_krw: 6022 -> 6088`).

### F. 메타데이터 파일 변경 포인트
- `var/metadata/external_rag_docs.jsonl` 추가(33 라인).
- `var/metadata/table_value_profiles.jsonl` 추가(66 라인).
- `var/metadata/table_value_profile_summary.json` 추가(24개 테이블 커버리지 요약).
- `var/metadata/sql_examples_augmented.jsonl` 신규 예시 2건 추가.
- `var/metadata/sql_error_repair_rules.json`에 `no_rows_returned` repair rule 1건 추가.
- `var/metadata/schema_catalog.json`이 `owner=TEAM9_USER`, `tables={}` 상태로 축소됨.
- `var/metadata/join_graph.json`이 `owner=TEAM9_USER`, `edges=[]` 상태로 축소됨.

## 5) 참고
- `docs/PROJECT_OVERVIEW_KO.md`는 이번 변경에서 한글 인코딩이 깨진 상태로 변경됨(문서 복구 필요).
- 원격 `feature-all` 업로드를 위해 이 README 변경을 별도 커밋/푸시함.
