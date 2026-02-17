from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.db.oracle_client import fetch_all
from src.metrics.evaluator import EvalCase, evaluate_cases


def _month(i: int) -> str:
    return f"2024-{((i - 1) % 12) + 1:02d}"


def _normal_cases() -> list[EvalCase]:
    cases: list[EvalCase] = []

    # 6 trend cases
    for i in range(1, 7):
        cases.append(
            EvalCase(
                name=f"normal_trend_{i:02d}",
                user_query="Show monthly mortality trend by gender",
                sql="SELECT icu_admit_month, mortality_rate, gender FROM sample",
                rows=[
                    {"icu_admit_month": _month(i), "mortality_rate": 0.08 + i * 0.01, "gender": "M"},
                    {"icu_admit_month": _month(i + 1), "mortality_rate": 0.07 + i * 0.01, "gender": "F"},
                    {"icu_admit_month": _month(i + 2), "mortality_rate": 0.09 + i * 0.01, "gender": "M"},
                    {"icu_admit_month": _month(i + 3), "mortality_rate": 0.1 + i * 0.01, "gender": "F"},
                ],
            )
        )

    # 6 distribution cases
    for i in range(1, 7):
        cases.append(
            EvalCase(
                name=f"normal_distribution_{i:02d}",
                user_query="Show age distribution",
                sql="SELECT age, gender FROM sample",
                rows=[
                    {"age": 50 + i, "gender": "M"},
                    {"age": 60 + i, "gender": "F"},
                    {"age": 70 + i, "gender": "M"},
                    {"age": 80 + i, "gender": "F"},
                    {"age": 55 + i, "gender": "M"},
                ],
            )
        )

    # 6 comparison cases
    for i in range(1, 7):
        cases.append(
            EvalCase(
                name=f"normal_comparison_{i:02d}",
                user_query="Compare avg length of stay by careunit",
                sql="SELECT careunit, avg_los, insurance FROM sample",
                rows=[
                    {"careunit": "MICU", "avg_los": 2.0 + i * 0.2, "insurance": "A"},
                    {"careunit": "SICU", "avg_los": 3.0 + i * 0.2, "insurance": "A"},
                    {"careunit": "CCU", "avg_los": 2.5 + i * 0.2, "insurance": "B"},
                    {"careunit": "TSICU", "avg_los": 4.0 + i * 0.2, "insurance": "B"},
                ],
            )
        )

    # 6 proportion cases
    for i in range(1, 7):
        cases.append(
            EvalCase(
                name=f"normal_proportion_{i:02d}",
                user_query="Show readmission ratio over time",
                sql="SELECT admit_year, readmit_30d_rate, admission_type FROM sample",
                rows=[
                    {"admit_year": 2019 + i, "readmit_30d_rate": 0.08 + i * 0.005, "admission_type": "ELECTIVE"},
                    {"admit_year": 2020 + i, "readmit_30d_rate": 0.09 + i * 0.005, "admission_type": "URGENT"},
                    {"admit_year": 2021 + i, "readmit_30d_rate": 0.07 + i * 0.005, "admission_type": "ELECTIVE"},
                ],
            )
        )

    # 6 correlation cases
    for i in range(1, 7):
        cases.append(
            EvalCase(
                name=f"normal_correlation_{i:02d}",
                user_query="Show correlation between age and LOS",
                sql="SELECT age, los, gender FROM sample",
                rows=[
                    {"age": 40 + i * 2, "los": 2.0 + i * 0.3, "gender": "M"},
                    {"age": 50 + i * 2, "los": 3.0 + i * 0.3, "gender": "F"},
                    {"age": 60 + i * 2, "los": 4.0 + i * 0.3, "gender": "M"},
                    {"age": 70 + i * 2, "los": 5.0 + i * 0.3, "gender": "F"},
                ],
            )
        )

    return cases


def _boundary_cases() -> list[EvalCase]:
    return [
        EvalCase(
            name="boundary_high_cardinality_group",
            user_query="Compare by group",
            sql="SELECT group_name, score FROM sample",
            rows=[{"group_name": f"G{i}", "score": 0.1 + i * 0.02} for i in range(1, 40)],
        ),
        EvalCase(
            name="boundary_identifier_group_distribution",
            user_query="Show distribution by subject id",
            sql="SELECT subject_id, age FROM sample",
            rows=[{"subject_id": i, "age": 45 + i} for i in range(1, 8)],
        ),
        EvalCase(
            name="boundary_time_as_string",
            user_query="Show trend over time",
            sql="SELECT event_time, value FROM sample",
            rows=[
                {"event_time": "2024-01-01", "value": 10},
                {"event_time": "2024-01-02", "value": 12},
                {"event_time": "2024-01-03", "value": 9},
            ],
        ),
        EvalCase(
            name="boundary_missing_numeric",
            user_query="Show trend of score",
            sql="SELECT month, category FROM sample",
            rows=[
                {"month": "2024-01", "category": "A"},
                {"month": "2024-02", "category": "B"},
                {"month": "2024-03", "category": "A"},
            ],
        ),
        EvalCase(
            name="boundary_single_numeric_only",
            user_query="Show data overview",
            sql="SELECT mortality_rate FROM sample",
            rows=[{"mortality_rate": 0.1}, {"mortality_rate": 0.12}, {"mortality_rate": 0.11}],
        ),
        EvalCase(
            name="boundary_wide_multiseries",
            user_query="Compare metrics across departments",
            sql="SELECT department, precision, recall, f1 FROM sample",
            rows=[
                {"department": "A", "precision": 0.8, "recall": 0.75, "f1": 0.77},
                {"department": "B", "precision": 0.82, "recall": 0.72, "f1": 0.76},
                {"department": "C", "precision": 0.78, "recall": 0.79, "f1": 0.78},
            ],
        ),
        EvalCase(
            name="boundary_null_heavy",
            user_query="Show distribution of lab value",
            sql="SELECT lab_value, gender FROM sample",
            rows=[
                {"lab_value": None, "gender": "M"},
                {"lab_value": 120.0, "gender": "F"},
                {"lab_value": None, "gender": "M"},
                {"lab_value": 110.0, "gender": "F"},
            ],
        ),
        EvalCase(
            name="boundary_mixed_numeric_string",
            user_query="Show trend",
            sql="SELECT month, amount FROM sample",
            rows=[
                {"month": "2024-01", "amount": "100"},
                {"month": "2024-02", "amount": 90},
                {"month": "2024-03", "amount": "95"},
            ],
        ),
        EvalCase(
            name="boundary_long_tail",
            user_query="Show comparison by unit",
            sql="SELECT unit, avg_los FROM sample",
            rows=[
                {"unit": "U1", "avg_los": 2},
                {"unit": "U2", "avg_los": 3},
                {"unit": "U3", "avg_los": 15},
                {"unit": "U4", "avg_los": 2.5},
            ],
        ),
        EvalCase(
            name="boundary_one_row",
            user_query="Show trend",
            sql="SELECT month, mortality_rate FROM sample",
            rows=[{"month": "2024-01", "mortality_rate": 0.1}],
        ),
        EvalCase(
            name="boundary_duplicate_rows",
            user_query="Show distribution",
            sql="SELECT age, gender FROM sample",
            rows=[
                {"age": 65, "gender": "M"},
                {"age": 65, "gender": "M"},
                {"age": 65, "gender": "M"},
                {"age": 70, "gender": "F"},
            ],
        ),
        EvalCase(
            name="boundary_negative_values",
            user_query="Show trend of net balance",
            sql="SELECT month, net_balance FROM sample",
            rows=[
                {"month": "2024-01", "net_balance": -10},
                {"month": "2024-02", "net_balance": 5},
                {"month": "2024-03", "net_balance": -3},
            ],
        ),
    ]


def _failure_recovery_cases() -> list[EvalCase]:
    return [
        EvalCase(
            name="failure_empty_rows",
            user_query="Show anything useful",
            sql="SELECT * FROM sample WHERE 1=0",
            rows=[],
        ),
        EvalCase(
            name="failure_all_null_rows",
            user_query="Show trend of value",
            sql="SELECT month, value FROM sample",
            rows=[
                {"month": None, "value": None},
                {"month": None, "value": None},
            ],
        ),
        EvalCase(
            name="failure_identifier_only",
            user_query="Show comparison",
            sql="SELECT subject_id, hadm_id, stay_id FROM sample",
            rows=[
                {"subject_id": 1, "hadm_id": 11, "stay_id": 111},
                {"subject_id": 2, "hadm_id": 12, "stay_id": 112},
            ],
        ),
        EvalCase(
            name="failure_text_only",
            user_query="Show trend",
            sql="SELECT note_text, category FROM sample",
            rows=[
                {"note_text": "patient stable", "category": "A"},
                {"note_text": "patient unstable", "category": "B"},
            ],
        ),
        EvalCase(
            name="failure_trend_without_time",
            user_query="Show trend of mortality_rate",
            sql="SELECT mortality_rate, gender FROM sample",
            rows=[
                {"mortality_rate": 0.1, "gender": "M"},
                {"mortality_rate": 0.12, "gender": "F"},
            ],
        ),
        EvalCase(
            name="failure_non_numeric_y",
            user_query="Show correlation between careunit and gender",
            sql="SELECT careunit, gender FROM sample",
            rows=[
                {"careunit": "MICU", "gender": "M"},
                {"careunit": "SICU", "gender": "F"},
            ],
        ),
        EvalCase(
            name="failure_sparse_mixed",
            user_query="Show monthly trend",
            sql="SELECT month, value, group_name FROM sample",
            rows=[
                {"month": "2024-01", "value": None, "group_name": "A"},
                {"month": "2024-02", "value": None, "group_name": "B"},
                {"month": None, "value": 10, "group_name": "A"},
            ],
        ),
        EvalCase(
            name="failure_zero_variance_single_point",
            user_query="Show distribution of score",
            sql="SELECT score FROM sample",
            rows=[{"score": 1}, {"score": 1}, {"score": 1}],
        ),
    ]


def _default_cases() -> list[EvalCase]:
    cases = _normal_cases() + _boundary_cases() + _failure_recovery_cases()
    if len(cases) != 50:
        raise RuntimeError(f"Expected 50 cases, got {len(cases)}")
    return cases


def _safe_rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 2)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Input jsonl not found: {path}")

    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text:
            continue
        try:
            obj = json.loads(text)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue

        question = str(obj.get("question") or obj.get("user_query") or "").strip()
        sql = str(obj.get("sql") or obj.get("expected_sql") or "").strip()
        if not question or not sql:
            continue
        rows.append(obj)
    return rows


def _wrap_sql_with_row_limit(sql: str, row_limit: int) -> str:
    trimmed = str(sql or "").strip().rstrip(";").strip()
    if not trimmed:
        raise ValueError("SQL is empty")
    if row_limit <= 0:
        return trimmed
    return f"SELECT * FROM ({trimmed}) qv_eval_subq WHERE ROWNUM <= {int(row_limit)}"


def _build_cases_from_mimic_eval(
    input_path: Path,
    *,
    max_cases: int,
    sql_row_limit: int,
) -> tuple[list[EvalCase], list[dict[str, Any]]]:
    raw_rows = _read_jsonl(input_path)
    if max_cases > 0:
        raw_rows = raw_rows[:max_cases]

    cases: list[EvalCase] = []
    fetch_records: list[dict[str, Any]] = []
    for index, item in enumerate(raw_rows, start=1):
        name = f"mimic300_{index:03d}"
        question = str(item.get("question") or item.get("user_query") or "").strip()
        sql = str(item.get("sql") or item.get("expected_sql") or "").strip()
        meta = item.get("meta")
        meta_obj = meta if isinstance(meta, dict) else {}
        fetch_status = "ok"
        fetch_error = ""
        rows: list[dict[str, Any]] = []

        try:
            executable_sql = _wrap_sql_with_row_limit(sql, sql_row_limit)
            rows = fetch_all(executable_sql)
            if not isinstance(rows, list):
                rows = []
        except Exception as exc:
            fetch_status = "fetch_error"
            fetch_error = str(exc)
            rows = []

        fetch_records.append(
            {
                "name": name,
                "question": question,
                "sql": sql,
                "meta": meta_obj,
                "fetch_status": fetch_status,
                "fetch_error": fetch_error,
                "row_count": len(rows),
            }
        )
        if fetch_status == "ok":
            cases.append(EvalCase(name=name, user_query=question, sql=sql, rows=rows))

    return cases, fetch_records


def _merge_mimic_eval_summary(
    *,
    render_summary: dict[str, Any],
    fetch_records: list[dict[str, Any]],
    input_path: Path,
    sql_row_limit: int,
    include_insight: bool,
) -> dict[str, Any]:
    render_by_name = {str(item.get("name")): item for item in render_summary.get("results", [])}

    merged_results: list[dict[str, Any]] = []
    for fetch_item in fetch_records:
        merged = dict(fetch_item)
        render = render_by_name.get(fetch_item["name"])
        if isinstance(render, dict):
            merged.update(
                {
                    "renderable": bool(render.get("renderable", False)),
                    "fallback_used": bool(render.get("fallback_used", False)),
                    "total_latency_ms": float(render.get("total_latency_ms", 0.0)),
                    "failure_count": int(render.get("failure_count", 0)),
                    "failure_reasons": list(render.get("failure_reasons", [])),
                    "attempt_count": int(render.get("attempt_count", 1)),
                }
            )
        else:
            merged.update(
                {
                    "renderable": False,
                    "fallback_used": False,
                    "total_latency_ms": 0.0,
                    "failure_count": 0,
                    "failure_reasons": [],
                    "attempt_count": 0,
                }
            )
        merged_results.append(merged)

    source_case_count = len(fetch_records)
    fetch_success_count = sum(1 for item in fetch_records if item.get("fetch_status") == "ok")
    fetch_error_count = source_case_count - fetch_success_count
    non_empty_count = sum(
        1 for item in fetch_records if item.get("fetch_status") == "ok" and int(item.get("row_count", 0)) > 0
    )
    render_success_non_empty = sum(
        1
        for item in merged_results
        if item.get("fetch_status") == "ok" and int(item.get("row_count", 0)) > 0 and bool(item.get("renderable"))
    )

    summary = {
        "mode": "mimic300",
        "input_path": str(input_path),
        "source_case_count": source_case_count,
        "evaluated_case_count": int(render_summary.get("case_count", 0)),
        "fetch_success_rate_pct": _safe_rate(fetch_success_count, source_case_count),
        "fetch_error_rate_pct": _safe_rate(fetch_error_count, source_case_count),
        "non_empty_rate_pct": _safe_rate(non_empty_count, fetch_success_count),
        "render_success_non_empty_rate_pct": _safe_rate(render_success_non_empty, non_empty_count),
        "sql_row_limit": sql_row_limit,
        "include_insight": include_insight,
        "render_success_rate_pct": float(render_summary.get("render_success_rate_pct", 0.0)),
        "fallback_rate_pct": float(render_summary.get("fallback_rate_pct", 0.0)),
        "failure_free_rate_pct": float(render_summary.get("failure_free_rate_pct", 0.0)),
        "avg_latency_ms": float(render_summary.get("avg_latency_ms", 0.0)),
        "max_latency_ms": float(render_summary.get("max_latency_ms", 0.0)),
        "results": merged_results,
    }
    return summary


def _default_mimic_input_path() -> Path:
    return BASE_DIR.parent / "text-to-sql" / "var" / "metadata" / "mimic_eval_300_noleak.jsonl"


def _write_report(path: Path, summary: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


def _print_summary(summary: dict[str, Any], output_path: Path | None) -> None:
    compact = {k: v for k, v in summary.items() if k != "results"}
    if output_path is not None:
        compact["output_path"] = str(output_path)
    print(json.dumps(compact, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate query-visualization pipeline.")
    parser.add_argument(
        "--mode",
        choices=["mimic300", "synthetic"],
        default="mimic300",
        help="mimic300: evaluate with text-to-sql 300-question set, synthetic: evaluate with built-in 50 cases.",
    )
    parser.add_argument(
        "--input",
        default=str(_default_mimic_input_path()),
        help="Path to jsonl input for mimic300 mode ({question, sql}).",
    )
    parser.add_argument("--max", type=int, default=0, help="Max number of input rows to evaluate (0=all).")
    parser.add_argument(
        "--sql-row-limit",
        type=int,
        default=1000,
        help="Cap each SQL result size by wrapping SQL with ROWNUM <= N (0 disables cap).",
    )
    parser.add_argument(
        "--include-insight",
        action="store_true",
        help="Enable LLM insight generation during evaluation.",
    )
    parser.add_argument(
        "--output",
        default="reports/eval_report_mimic300.json",
        help="Output JSON report path. Relative paths are resolved under query-visualization/.",
    )
    args = parser.parse_args()

    output_path: Path | None = None
    if str(args.output).strip():
        output_path = Path(str(args.output))
        if not output_path.is_absolute():
            output_path = BASE_DIR / output_path

    if args.mode == "synthetic":
        summary = evaluate_cases(_default_cases(), include_insight=args.include_insight)
        summary["mode"] = "synthetic"
    else:
        input_path = Path(str(args.input))
        if not input_path.is_absolute():
            input_path = (BASE_DIR / input_path).resolve()

        eval_cases, fetch_records = _build_cases_from_mimic_eval(
            input_path,
            max_cases=int(args.max),
            sql_row_limit=int(args.sql_row_limit),
        )
        render_summary = evaluate_cases(eval_cases, include_insight=args.include_insight)
        summary = _merge_mimic_eval_summary(
            render_summary=render_summary,
            fetch_records=fetch_records,
            input_path=input_path,
            sql_row_limit=int(args.sql_row_limit),
            include_insight=bool(args.include_insight),
        )

    if output_path is not None:
        _write_report(output_path, summary)
    _print_summary(summary, output_path)


if __name__ == "__main__":
    main()
