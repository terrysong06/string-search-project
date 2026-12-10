"""Recompute DAY 10 summaries, reuse break-even estimates, and seed aggregates."""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import statistics
import sys
from typing import Sequence

from experiments.benchmark_stats import summarize_values
from experiments.day10 import (
    _alphabet_case,
    _make_memory_case_records,
    _make_reuse_case,
    _pattern_cases,
    _result_dir,
    _sha256,
    _write_csv,
)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


_STAT_FIELDS = (
    "sample_count", "mean", "median", "sample_stddev", "minimum", "maximum",
    "q1", "q3", "iqr", "cv",
)


def _validate_stats(expected: dict[str, object], saved: dict[str, str]) -> int:
    mismatches = 0
    for field in _STAT_FIELDS:
        actual_value = saved.get(field, "")
        expected_value = expected[field]
        if expected_value is None:
            mismatches += actual_value not in ("", None)
        elif actual_value in ("", None) or not math.isclose(
            float(actual_value), float(expected_value), rel_tol=1e-12, abs_tol=1e-9
        ):
            mismatches += 1
    return mismatches


def _validate_shared_summary(
    raw: list[dict[str, str]],
    saved: list[dict[str, str]],
    key_fields: tuple[str, ...],
    value_fields: tuple[str, ...],
    metric_fields: tuple[str, ...],
) -> dict[str, object]:
    grouped: dict[tuple[str, ...], list[dict[str, str]]] = {}
    for row in raw:
        grouped.setdefault(tuple(row[field] for field in key_fields), []).append(row)
    persisted = {
        (row["group_key"], row["algorithm"], row["metric"]): row for row in saved
    }
    missing = 0
    mismatches = 0
    checked = 0
    for key, values in grouped.items():
        group_key = "|".join(key)
        algorithm = key[-1]
        for metric, value_field in zip(metric_fields, value_fields):
            record = persisted.get((group_key, algorithm, metric))
            if record is None:
                missing += 1
                continue
            checked += 1
            stats = summarize_values(float(row[value_field]) for row in values)
            mismatches += _validate_stats(stats, record)
    return {
        "raw_groups": len(grouped),
        "saved_summary_rows": len(saved),
        "expected_summary_rows": len(grouped) * len(metric_fields),
        "missing_rows": missing,
        "stat_fields_checked": checked * len(_STAT_FIELDS),
        "stat_field_mismatches": mismatches,
        "passed": missing == 0 and mismatches == 0 and len(saved) == len(grouped) * len(metric_fields),
    }


def _validate_benchmark_summary(
    raw: list[dict[str, str]], saved: list[dict[str, str]]
) -> dict[str, object]:
    groups: dict[tuple[str, str, str], list[dict[str, str]]] = {}
    for row in raw:
        key = (row["case_id"], row["algorithm"])
        for field in ("preprocessing_ns", "search_ns", "end_to_end_ns"):
            groups.setdefault((*key, field), []).append(row)
    persisted = {
        (row["case_id"], row["algorithm"], row["timing_type"]): row for row in saved
    }
    medians: dict[tuple[str, str, str], float] = {
        key: statistics.median(float(row[key[2]]) for row in values)
        for key, values in groups.items()
    }
    missing = mismatches = checked = 0
    for key, values in groups.items():
        record = persisted.get(key)
        if record is None:
            missing += 1
            continue
        checked += 1
        stats = summarize_values(float(row[key[2]]) for row in values)
        mismatches += _validate_stats(stats, record)
        naive_median = medians.get((key[0], "naive", key[2]))
        expected_speedup = (
            naive_median / float(stats["median"])
            if naive_median is not None and float(stats["median"]) != 0
            else None
        )
        actual_speedup = record.get("speedup_vs_naive", "")
        checked += 1
        if expected_speedup is None:
            mismatches += actual_speedup not in ("", None)
        elif actual_speedup in ("", None) or not math.isclose(
            float(actual_speedup), expected_speedup, rel_tol=1e-12, abs_tol=1e-9
        ):
            mismatches += 1
    return {
        "raw_groups": len(groups),
        "saved_summary_rows": len(saved),
        "missing_rows": missing,
        "stat_fields_checked": checked * (len(_STAT_FIELDS) + 1),
        "stat_field_mismatches": mismatches,
        "passed": missing == 0 and mismatches == 0 and len(groups) == len(saved),
    }


def _group_counts(
    rows: list[dict[str, str]], key_fields: tuple[str, ...]
) -> dict[str, object]:
    grouped: dict[tuple[str, ...], list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(tuple(row[field] for field in key_fields), []).append(row)
    lengths = [len(values) for values in grouped.values()]
    iterations_ok = all(
        sorted(int(row["iteration"]) for row in values) == list(range(1, len(values) + 1))
        for values in grouped.values()
        if "iteration" in values[0]
    )
    return {
        "groups": len(grouped),
        "rows": len(rows),
        "minimum_rows_per_group": min(lengths) if lengths else 0,
        "maximum_rows_per_group": max(lengths) if lengths else 0,
        "all_iteration_sequences_complete": iterations_ok,
    }


def _check_committed_source(metadata: dict[str, object], source_hashes: dict[str, str]) -> dict[str, object]:
    recorded = metadata.get("provenance", {}).get("source_sha256", {})
    expected_commit = metadata.get("provenance", {}).get("commit")
    current_hashes_match = all(recorded.get(name) == digest for name, digest in source_hashes.items())
    committed_hashes_match = current_hashes_match
    if expected_commit:
        for name, digest in source_hashes.items():
            import subprocess

            try:
                blob = subprocess.check_output(
                    ["git", "show", f"{expected_commit}:{name}"], stderr=subprocess.DEVNULL
                )
            except subprocess.CalledProcessError:
                committed_hashes_match = False
                continue
            committed_hashes_match = committed_hashes_match and _sha256(blob) == digest
    return {
        "measurement_commit": expected_commit,
        "recorded_source_hashes_match": current_hashes_match,
        "measurement_commit_source_hashes_match": committed_hashes_match,
    }


def _validate_results(
    preprocessing: Path,
    memory: Path,
    reuse: Path,
    alphabet_directories: Sequence[Path],
) -> dict[str, object]:
    source_files = (
        "experiments/day10.py",
        "src/kmp.py",
        "src/boyer_moore.py",
        "src/naive.py",
    )
    repository_root = Path(__file__).resolve().parents[1]
    source_hashes = {
        name: _sha256((repository_root / name).read_bytes()) for name in source_files
    }
    stage_reports: dict[str, object] = {}

    p_meta = json.loads((preprocessing / "metadata.json").read_text(encoding="utf-8"))
    p_raw = _read_csv(preprocessing / "raw.csv")
    p_counts = _read_csv(preprocessing / "counts.csv")
    p_summary = _read_csv(preprocessing / "summary.csv")
    p_cases = json.loads((preprocessing / "cases.json").read_text(encoding="utf-8"))
    p_regenerated = _pattern_cases()
    p_hashes_ok = {
        row["case_id"]: row["pattern_sha256"] for row in p_cases
    } == {
        row["case_id"]: row["pattern_sha256"] for row in p_regenerated
    }
    p_groups = _group_counts(p_raw, ("case_id", "algorithm"))
    p_summary_check = _validate_shared_summary(
        p_raw,
        p_summary,
        ("case_id", "algorithm"),
        ("ns_per_preprocessing",),
        ("preprocessing_ns",),
    )
    p_naive_ok = all(
        int(row["preprocessing_ns"]) == 0
        and row["timer_used"] == "False"
        and int(row["batch_size"]) == 0
        for row in p_raw
        if row["algorithm"] == "naive"
    )
    p_stage_complete = (
        len(p_cases) == 48
        and len(p_raw) == 48 * 3 * 20
        and len(p_counts) == 48 * 3
        and p_hashes_ok
        and p_naive_ok
        and p_groups["all_iteration_sequences_complete"]
        and p_summary_check["passed"]
    )
    stage_reports["A_preprocessing"] = {
        "status": "complete" if p_stage_complete else "incomplete_or_invalid",
        "case_count": len(p_cases),
        "raw_rows": len(p_raw),
        "count_rows": len(p_counts),
        "raw_groups": p_groups,
        "summary_recomputed": p_summary_check,
        "input_hashes_reproduced": p_hashes_ok,
        "naive_structural_zero_without_timer": p_naive_ok,
        "source_hashes": _check_committed_source(p_meta, source_hashes),
        "elapsed_seconds": p_meta.get("runner_elapsed_seconds"),
    }

    m_meta = json.loads((memory / "metadata.json").read_text(encoding="utf-8"))
    m_raw = _read_csv(memory / "memory_raw.csv")
    m_summary = _read_csv(memory / "memory_summary.csv")
    m_cases = json.loads((memory / "cases.json").read_text(encoding="utf-8"))
    memory_config = m_meta["configuration"]
    expected_memory_patterns = _pattern_cases()
    expected_memory_search = _make_memory_case_records(memory_config)
    m_case_by_id = {row["case_id"]: row for row in m_cases}
    memory_hashes_ok = True
    for row in expected_memory_patterns + expected_memory_search:
        actual = m_case_by_id.get(row["case_id"])
        if actual is None:
            memory_hashes_ok = False
            continue
        for field in ("text_sha256", "pattern_sha256"):
            if field in row and actual.get(field) != row[field]:
                memory_hashes_ok = False
    m_groups = _group_counts(m_raw, ("phase", "case_id", "algorithm"))
    m_summary_check = _validate_shared_summary(
        m_raw,
        m_summary,
        ("phase", "case_id", "algorithm"),
        ("retained_additional_bytes", "peak_additional_bytes", "result_list_bytes"),
        ("retained_additional_bytes", "peak_additional_bytes", "result_list_bytes"),
    )
    m_trace_ok = all(row["tracemalloc_restored"] == "True" for row in m_raw)
    m_gc_ok = all(row["gc_enabled_before"] == row["gc_enabled_after"] for row in m_raw)
    m_stage_complete = (
        len(m_raw) == 1_320
        and len(m_cases) == 68
        and m_groups["minimum_rows_per_group"] == 5
        and m_groups["maximum_rows_per_group"] == 5
        and m_summary_check["passed"]
        and memory_hashes_ok
        and m_trace_ok
        and m_gc_ok
    )
    stage_reports["B_memory"] = {
        "status": "complete" if m_stage_complete else "incomplete_or_invalid",
        "case_records": len(m_cases),
        "raw_rows": len(m_raw),
        "summary_rows": len(m_summary),
        "raw_groups": m_groups,
        "summary_recomputed": m_summary_check,
        "input_hashes_reproduced": memory_hashes_ok,
        "tracemalloc_restored_every_trial": m_trace_ok,
        "gc_state_preserved_every_trial": m_gc_ok,
        "source_hashes": _check_committed_source(m_meta, source_hashes),
        "elapsed_seconds": m_meta.get("runner_elapsed_seconds"),
    }

    r_meta = json.loads((reuse / "metadata.json").read_text(encoding="utf-8"))
    r_raw = _read_csv(reuse / "raw.csv")
    r_counts = _read_csv(reuse / "counts.csv")
    r_summary = _read_csv(reuse / "summary.csv")
    r_unrun = _read_csv(reuse / "unrun.csv")
    r_cases = json.loads((reuse / "cases.json").read_text(encoding="utf-8"))
    reuse_config = r_meta["configuration"]
    r_reproduced = [
        _make_reuse_case(
            int(n), int(m), str(kind), int(reuse_config["data_seed"]),
            int(reuse_config["max_text_list_length"]),
        )
        for n in reuse_config["text_lengths"]
        for m in reuse_config["pattern_lengths"]
        for kind in reuse_config["input_types"]
    ]
    r_case_by_id = {row["case_id"]: row for row in r_cases}
    r_hashes_ok = True
    for expected in r_reproduced:
        actual = r_case_by_id.get(expected["case_id"])
        if actual is None or any(
            actual.get(field) != expected[field]
            for field in (
                "pattern_sha256", "text_sha256s", "text_list_sha256",
                "duplicate_text_list", "match_counts",
            )
        ):
            r_hashes_ok = False
    r_groups = _group_counts(r_raw, ("condition_id", "strategy"))
    r_summary_check = _validate_shared_summary(
        r_raw,
        r_summary,
        ("condition_id", "strategy"),
        (
            "preprocessing_ns", "preprocessed_search_ns", "total_execution_ns",
            "amortized_total_ns_per_search",
        ),
        (
            "preprocessing_ns", "preprocessed_search_ns", "total_execution_ns",
            "amortized_total_ns_per_search",
        ),
    )
    r_unrun_conditions = {row["case_id"] for row in r_unrun}
    r_measured_conditions = {row["condition_id"] for row in r_raw}
    no_overlap = not (r_unrun_conditions & r_measured_conditions)
    r_stage_complete = (
        len(r_cases) == 24
        and len(r_raw) == 6_300
        and len(r_counts) == 315
        and len(r_unrun) == 9
        and r_groups["minimum_rows_per_group"] == 20
        and r_groups["maximum_rows_per_group"] == 20
        and r_summary_check["passed"]
        and r_hashes_ok
        and no_overlap
    )
    stage_reports["C_reuse"] = {
        "status": "complete_with_predeclared_omissions" if r_stage_complete else "incomplete_or_invalid",
        "input_groups": len(r_cases),
        "raw_rows": len(r_raw),
        "count_rows": len(r_counts),
        "summary_rows": len(r_summary),
        "unrun_rows": len(r_unrun),
        "raw_groups": r_groups,
        "summary_recomputed": r_summary_check,
        "input_lists_reproduced": r_hashes_ok,
        "unrun_conditions_do_not_overlap_measured": no_overlap,
        "source_hashes": _check_committed_source(r_meta, source_hashes),
        "elapsed_seconds": r_meta.get("runner_elapsed_seconds"),
    }

    alphabet_reports = []
    for directory in alphabet_directories:
        a_meta = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
        a_raw = _read_csv(directory / "raw.csv")
        a_counts = _read_csv(directory / "counts.csv")
        a_summary = _read_csv(directory / "summary.csv")
        a_unrun = _read_csv(directory / "unrun.csv")
        a_cases = json.loads((directory / "cases.json").read_text(encoding="utf-8"))
        a_config = json.loads(
            Path(a_meta["configuration_file"]).read_text(encoding="utf-8")
        )
        selected_n = a_meta["day10"]["selected_text_lengths"]
        regenerated: dict[tuple[int, int, int, int, bool], tuple[object, dict[str, object]]] = {}
        for n in selected_n:
            for alphabet_size in a_config["alphabet_sizes"]:
                for seed in a_config["input_seeds"]:
                    for m in a_config["pattern_lengths"]:
                        for present in (True, False):
                            case, record = _alphabet_case(
                                int(n), int(m), int(alphabet_size), int(seed), present
                            )
                            regenerated[(int(n), int(m), int(alphabet_size), int(seed), present)] = (
                                case, record
                            )
        a_hashes_ok = True
        a_measured = 0
        for row in a_cases:
            key = (
                int(row["n"]), int(row["m"]),
                int(row["configured_alphabet_size"]), int(row["seed"]),
                bool(row["requested_pattern_present"]),
            )
            expected_case, expected_record = regenerated[key]
            if expected_case is None:
                a_hashes_ok = a_hashes_ok and row["status"] == expected_record["status"]
                a_hashes_ok = a_hashes_ok and row.get("possible_pattern_count") == expected_record.get("possible_pattern_count")
            else:
                a_hashes_ok = a_hashes_ok and row.get("text_sha256") == expected_case.text_sha256
                a_hashes_ok = a_hashes_ok and row.get("pattern_sha256") == expected_case.pattern_sha256
                a_measured += row["status"] == "measured"
        a_groups = _group_counts(a_raw, ("case_id", "algorithm"))
        a_summary_check = _validate_benchmark_summary(a_raw, a_summary)
        a_stage_complete = (
            a_measured == a_meta["day10"]["generated_and_measured_case_count"]
            and len(a_raw) == a_measured * 3 * 20
            and len(a_counts) == a_measured * 3
            and len(a_unrun) == a_meta["day10"]["unrun_case_count"]
            and a_groups["minimum_rows_per_group"] == 20
            and a_groups["maximum_rows_per_group"] == 20
            and a_summary_check["passed"]
            and a_hashes_ok
        )
        alphabet_reports.append(
            {
                "result_directory": str(directory),
                "status": "complete_with_generation_limits" if a_stage_complete else "incomplete_or_invalid",
                "target_cases": a_meta["day10"]["target_case_count"],
                "measured_cases": a_measured,
                "unrun_cases": len(a_unrun),
                "raw_rows": len(a_raw),
                "count_rows": len(a_counts),
                "summary_rows": len(a_summary),
                "unrun_reasons": dict(
                    __import__("collections").Counter(row["status"] for row in a_unrun)
                ),
                "raw_groups": a_groups,
                "summary_recomputed": a_summary_check,
                "input_hashes_reproduced": a_hashes_ok,
                "source_hashes": {
                    "measurement_commit": a_meta["git"]["commit"],
                    "day10_source_hash_matches": a_meta["day10"]["source_sha256"]["experiments/day10.py"] == source_hashes["experiments/day10.py"],
                },
                "elapsed_seconds": (
                    datetime_from_iso(a_meta["started_at_utc"], a_meta["completed_at_utc"])
                ),
            }
        )
    stage_reports["D_alphabet"] = alphabet_reports
    return {
        "audit_created_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "stages": stage_reports,
        "all_stage_data_valid": (
            p_stage_complete and m_stage_complete and r_stage_complete
            and all(row["status"].startswith("complete") for row in alphabet_reports)
        ),
    }


def datetime_from_iso(start: str, end: str) -> float:
    from datetime import datetime

    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()


def _write_summary(path: Path, rows: list[dict[str, object]]) -> None:
    fields = (
        "group_key", "algorithm", "metric", "sample_count", "mean", "median",
        "sample_stddev", "minimum", "maximum", "q1", "q3", "iqr", "cv",
    )
    _write_csv(path, fields, rows)


def _summaries(
    rows: list[dict[str, str]], groups: tuple[str, ...], metrics: tuple[str, ...]
) -> list[dict[str, object]]:
    bucket: dict[tuple[str, ...], list[dict[str, str]]] = {}
    for row in rows:
        bucket.setdefault(tuple(row[field] for field in groups), []).append(row)
    result: list[dict[str, object]] = []
    for key, values in sorted(bucket.items()):
        for metric in metrics:
            record: dict[str, object] = {
                "group_key": "|".join(key),
                "algorithm": key[-1],
                "metric": metric,
            }
            record.update(summarize_values(float(row[metric]) for row in values))
            result.append(record)
    return result


def _preprocessing_analysis(directory: Path, output: Path) -> None:
    raw = _read_csv(directory / "raw.csv")
    cases = json.loads((directory / "cases.json").read_text(encoding="utf-8"))
    counts = _read_csv(directory / "counts.csv")
    case_by_id = {row["case_id"]: row for row in cases}
    count_by_key = {(row["case_id"], row["algorithm"]): row for row in counts}
    case_samples: dict[tuple[str, int, str, int, str], list[float]] = {}
    for row in raw:
        case = case_by_id[row["case_id"]]
        key = (
            str(case["pattern_type"]),
            int(case["configured_alphabet_size"]),
            row["algorithm"],
            int(case["pattern_length"]),
            row["case_id"],
        )
        case_samples.setdefault(key, []).append(float(row["ns_per_preprocessing"]))
    rows: list[dict[str, object]] = []
    grouped_counts: dict[tuple[str, int, str, int], list[dict[str, str]]] = {}
    case_medians: dict[tuple[str, int, str, int], list[float]] = {}
    for (pattern_type, alphabet_size, algorithm, length, case_id), values in sorted(
        case_samples.items()
    ):
        shape = (pattern_type, alphabet_size, algorithm, length)
        case_medians.setdefault(shape, []).append(statistics.median(values))
        grouped_counts.setdefault(shape, []).append(count_by_key[(case_id, algorithm)])
    by_shape: dict[tuple[str, int, str], list[tuple[int, float, float]]] = {}
    for (pattern_type, alphabet_size, algorithm, length), values in sorted(case_medians.items()):
        pattern_cases = [
            case for case in cases
            if case["pattern_type"] == pattern_type
            and int(case["configured_alphabet_size"]) == alphabet_size
            and case["pattern_length"] == length
        ]
        case_counts = grouped_counts[(pattern_type, alphabet_size, algorithm, length)]
        time_median = statistics.median(values)
        comparison_count = statistics.median(
            int(row["preprocessing_comparisons"]) for row in case_counts
        )
        actual_alphabet_size = statistics.median(
            int(case["actual_alphabet_size"]) for case in pattern_cases
        )
        table_entries = statistics.median(
            int(row["table_entries"]) for row in case_counts
        )
        table_container_bytes = statistics.median(
            int(row["table_container_bytes"]) for row in case_counts
        )
        rows.append(
            {
                "pattern_type": pattern_type,
                "configured_alphabet_size": alphabet_size,
                "algorithm": algorithm,
                "pattern_length": length,
                "preprocessing_ns_median": time_median,
                "preprocessing_comparisons": comparison_count,
                "actual_alphabet_size_median": actual_alphabet_size,
                "table_entries_median": table_entries,
                "table_container_bytes_median": table_container_bytes,
                "measurement_case_count": len(pattern_cases),
            }
        )
        by_shape.setdefault((pattern_type, alphabet_size, algorithm), []).append(
            (length, time_median, float(comparison_count))
        )
    for row in rows:
        shape = (
            str(row["pattern_type"]),
            int(row["configured_alphabet_size"]),
            str(row["algorithm"]),
        )
        values = sorted(by_shape[shape])
        previous: tuple[int, float, float] | None = None
        ratio_by_length: dict[int, tuple[float | str, float | str]] = {}
        for value in values:
            if previous is None:
                ratio_by_length[value[0]] = ("", "")
            else:
                ratio_by_length[value[0]] = (
                    value[1] / previous[1] if previous[1] else "",
                    value[2] / previous[2] if previous[2] else "",
                )
            previous = value
        time_ratio, comparison_ratio = ratio_by_length[int(row["pattern_length"])]
        row["time_ratio_from_previous_length"] = time_ratio
        row["comparison_ratio_from_previous_length"] = comparison_ratio
        lengths = [item[0] for item in values]
        row["time_log_log_slope"] = _slope(
            lengths, [item[1] for item in values]
        )
        row["comparison_log_log_slope"] = _slope(
            lengths, [item[2] for item in values]
        )
    _write_csv(
        output / "preprocessing_analysis.csv",
        (
            "pattern_type", "configured_alphabet_size", "algorithm", "pattern_length",
            "preprocessing_ns_median", "preprocessing_comparisons",
            "actual_alphabet_size_median", "table_entries_median", "table_container_bytes_median",
            "time_ratio_from_previous_length", "comparison_ratio_from_previous_length",
            "measurement_case_count", "time_log_log_slope",
            "comparison_log_log_slope",
        ),
        rows,
    )
    _write_summary(
        output / "preprocessing_summary_recomputed.csv",
        _summaries(raw, ("case_id", "algorithm"), ("ns_per_preprocessing",)),
    )


def _slope(xs: list[int], ys: list[float]) -> float | str:
    if len(xs) < 2 or any(x <= 0 for x in xs) or any(y <= 0 for y in ys):
        return ""
    log_x = [math.log(value) for value in xs]
    log_y = [math.log(value) for value in ys]
    mean_x = statistics.fmean(log_x)
    mean_y = statistics.fmean(log_y)
    denominator = sum((x - mean_x) ** 2 for x in log_x)
    if denominator == 0:
        return ""
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(log_x, log_y)) / denominator


def break_even_estimate(
    preprocessing_ns: float, naive_search_ns: float, algorithm_search_ns: float
) -> tuple[float | str, int | str, str]:
    if naive_search_ns <= algorithm_search_ns:
        return "", "", "no_finite_break_even_when_S_N_le_S_A"
    ratio = preprocessing_ns / (naive_search_ns - algorithm_search_ns)
    return ratio, max(1, math.floor(ratio) + 1), "finite_estimate"


def _memory_analysis(directory: Path, output: Path) -> None:
    raw = _read_csv(directory / "memory_raw.csv")
    metrics = (
        "retained_additional_bytes",
        "peak_additional_bytes",
        "result_list_bytes",
    )
    _write_summary(
        output / "memory_summary_recomputed.csv",
        _summaries(raw, ("phase", "case_id", "algorithm"), metrics),
    )
    bucket: dict[tuple[str, str, str, str], list[int]] = {}
    for row in raw:
        for metric in ("retained_additional_bytes", "peak_additional_bytes"):
            bucket.setdefault((row["phase"], row["case_id"], row["algorithm"], metric), []).append(
                int(row[metric])
            )
    rows = []
    for (phase, case_id, algorithm, metric), values in sorted(bucket.items()):
        rows.append(
            {
                "phase": phase,
                "case_id": case_id,
                "algorithm": algorithm,
                "metric": metric,
                "repetitions": len(values),
                "median_bytes": statistics.median(values),
                "minimum_bytes": min(values),
                "maximum_bytes": max(values),
            }
        )
    _write_csv(
        output / "memory_ranges.csv",
        ("phase", "case_id", "algorithm", "metric", "repetitions", "median_bytes", "minimum_bytes", "maximum_bytes"),
        rows,
    )


def _reuse_analysis(directory: Path, output: Path) -> None:
    raw = _read_csv(directory / "raw.csv")
    groups: dict[str, dict[str, dict[int, list[dict[str, str]]]]] = {}
    for row in raw:
        groups.setdefault(row["case_id"], {}).setdefault(row["strategy"], {}).setdefault(
            int(row["search_count"]), []
        ).append(row)
    break_even_rows: list[dict[str, object]] = []
    actual_rows: list[dict[str, object]] = []
    for case_id, strategies_by_r in sorted(groups.items()):
        if 1 not in strategies_by_r.get("naive", {}):
            continue
        naive_r1 = statistics.median(
            float(row["preprocessed_search_ns"])
            for row in strategies_by_r["naive"][1]
        )
        for algorithm, each_strategy, reuse_strategy in (
            ("kmp", "kmp_each", "kmp_reuse"),
            ("boyer_moore_both", "bm_each", "bm_reuse"),
        ):
            if reuse_strategy not in strategies_by_r or 1 not in strategies_by_r[reuse_strategy]:
                continue
            r1_reuse = strategies_by_r[reuse_strategy][1]
            p = statistics.median(float(row["first_preprocessing_ns"]) for row in r1_reuse)
            sa = statistics.median(float(row["preprocessed_search_ns"]) for row in r1_reuse)
            sn = naive_r1
            ratio, theoretical_minimum, theoretical_note = break_even_estimate(p, sn, sa)
            measured_winner = ""
            for r in sorted(strategies_by_r[reuse_strategy]):
                if r not in strategies_by_r.get("naive", {}):
                    continue
                reused_total = statistics.median(
                    float(row["total_execution_ns"])
                    for row in strategies_by_r[reuse_strategy][r]
                )
                naive_total = statistics.median(
                    float(row["total_execution_ns"])
                    for row in strategies_by_r["naive"][r]
                )
                each_total = (
                    statistics.median(
                        float(row["total_execution_ns"])
                        for row in strategies_by_r[each_strategy][r]
                    )
                    if r in strategies_by_r.get(each_strategy, {})
                    else None
                )
                saving = (
                    (each_total - reused_total) / each_total * 100
                    if each_total not in (None, 0)
                    else ""
                )
                actual_rows.append(
                    {
                        "case_id": case_id,
                        "algorithm": algorithm,
                        "search_count": r,
                        "reuse_total_median_ns": reused_total,
                        "naive_total_median_ns": naive_total,
                        "preprocess_each_total_median_ns": each_total if each_total is not None else "",
                        "reuse_saving_vs_each_percent": saving,
                        "reuse_speedup_vs_naive": naive_total / reused_total if reused_total else "",
                        "reuse_beats_naive": reused_total < naive_total,
                    }
                )
                if not measured_winner and reused_total < naive_total:
                    measured_winner = str(r)
            prediction_rows = []
            for r in sorted(strategies_by_r[reuse_strategy]):
                model_naive = r * sn
                model_each = r * (p + sa)
                model_reuse = p + r * sa
                actual_reuse = statistics.median(
                    float(row["total_execution_ns"])
                    for row in strategies_by_r[reuse_strategy][r]
                )
                prediction_rows.append(
                    {
                        "r": r,
                        "model_reuse_ns": model_reuse,
                        "actual_reuse_ns": actual_reuse,
                        "reuse_model_relative_error_percent": (
                            (actual_reuse - model_reuse) / model_reuse * 100
                            if model_reuse
                            else ""
                        ),
                        "model_naive_ns": model_naive,
                        "model_preprocess_each_ns": model_each,
                    }
                )
            break_even_rows.append(
                {
                    "case_id": case_id,
                    "algorithm": algorithm,
                    "P_median_ns": p,
                    "S_N_median_ns": sn,
                    "S_A_median_ns": sa,
                    "break_even_ratio": ratio,
                    "minimum_integer_R": theoretical_minimum,
                    "model_status": theoretical_note,
                    "first_measured_R_reuse_beats_naive": measured_winner,
                    "actual_model_comparisons": json.dumps(prediction_rows, separators=(",", ":")),
                }
            )
    _write_csv(
        output / "reuse_actual_analysis.csv",
        (
            "case_id", "algorithm", "search_count", "reuse_total_median_ns",
            "naive_total_median_ns", "preprocess_each_total_median_ns",
            "reuse_saving_vs_each_percent", "reuse_speedup_vs_naive",
            "reuse_beats_naive",
        ),
        actual_rows,
    )
    _write_csv(
        output / "break_even_analysis.csv",
        (
            "case_id", "algorithm", "P_median_ns", "S_N_median_ns",
            "S_A_median_ns", "break_even_ratio", "minimum_integer_R",
            "model_status", "first_measured_R_reuse_beats_naive",
            "actual_model_comparisons",
        ),
        break_even_rows,
    )
    _write_summary(
        output / "reuse_summary_recomputed.csv",
        _summaries(
            raw,
            ("condition_id", "strategy"),
            ("preprocessing_ns", "preprocessed_search_ns", "total_execution_ns", "amortized_total_ns_per_search"),
        ),
    )


def _alphabet_analysis(directories: Sequence[Path], output: Path) -> None:
    raw = [
        row
        for directory in directories
        for row in _read_csv(directory / "raw.csv")
    ]
    counts = [
        row
        for directory in directories
        for row in _read_csv(directory / "counts.csv")
    ]
    cases = [
        row
        for directory in directories
        for row in json.loads((directory / "cases.json").read_text(encoding="utf-8"))
    ]
    completed = {row["case_id"]: row for row in cases if row.get("status") == "measured"}
    timing_by_case_algo: dict[tuple[str, str, str], list[float]] = {}
    for row in raw:
        for field in ("preprocessing_ns", "search_ns", "end_to_end_ns"):
            timing_by_case_algo.setdefault(
                (row["case_id"], row["algorithm"], field), []
            ).append(float(row[field]))
    count_by_case_algo = {
        (row["case_id"], row["algorithm"]): row for row in counts
    }
    seed_rows: list[dict[str, object]] = []
    for case_id, case in completed.items():
        medians = {
            algorithm: {
                field: statistics.median(timing_by_case_algo[(case_id, algorithm, field)])
                for field in ("preprocessing_ns", "search_ns", "end_to_end_ns")
            }
            for algorithm in ("naive", "kmp", "boyer_moore_both")
        }
        for algorithm, timing_medians in medians.items():
            count = count_by_case_algo[(case_id, algorithm)]
            seed_rows.append(
                {
                    "case_id": case_id,
                    "n": case["n"],
                    "m": case["m"],
                    "alphabet_size": case["configured_alphabet_size"],
                    "actual_text_alphabet_size": case["actual_text_alphabet_size"],
                    "seed": case["seed"],
                    "pattern_present": case["requested_pattern_present"],
                    "algorithm": algorithm,
                    "preprocessing_median_ns": timing_medians["preprocessing_ns"],
                    "search_median_ns": timing_medians["search_ns"],
                    "end_to_end_median_ns": timing_medians["end_to_end_ns"],
                    "search_paired_speedup_vs_naive": (
                        medians["naive"]["search_ns"] / timing_medians["search_ns"]
                        if timing_medians["search_ns"] else ""
                    ),
                    "end_to_end_paired_speedup_vs_naive": (
                        medians["naive"]["end_to_end_ns"] / timing_medians["end_to_end_ns"]
                        if timing_medians["end_to_end_ns"] else ""
                    ),
                    "search_comparisons": count["search_comparisons"],
                    "preprocessing_comparisons": count["preprocessing_comparisons"],
                    "match_count": count["match_count"],
                    "bm_pattern_shifts": count["pattern_shifts"],
                    "bm_average_shift_distance": count["average_shift_distance"],
                }
            )
    key_fields = ("n", "m", "alphabet_size", "pattern_present", "algorithm")
    grouped: dict[tuple[str, ...], list[dict[str, object]]] = {}
    for row in seed_rows:
        grouped.setdefault(tuple(str(row[field]) for field in key_fields), []).append(row)
    aggregate: list[dict[str, object]] = []
    for key, values in sorted(grouped.items()):
        medians = [float(row["end_to_end_median_ns"]) for row in values]
        search_medians = [float(row["search_median_ns"]) for row in values]
        preprocessing_medians = [float(row["preprocessing_median_ns"]) for row in values]
        paired = [float(row["end_to_end_paired_speedup_vs_naive"]) for row in values]
        paired_search = [float(row["search_paired_speedup_vs_naive"]) for row in values]
        naive_rows = [
            row for row in seed_rows
            if all(
                str(row[field]) == key[index]
                for index, field in enumerate(key_fields[:-1])
            )
            and row["algorithm"] == "naive"
        ]
        naive_values = [float(row["end_to_end_median_ns"]) for row in naive_rows]
        naive_search_values = [float(row["search_median_ns"]) for row in naive_rows]
        aggregate.append(
            {
                **dict(zip(key_fields, key)),
                "seed_count": len(values),
                "preprocessing_median_of_seed_medians_ns": statistics.median(preprocessing_medians),
                "search_median_of_seed_medians_ns": statistics.median(search_medians),
                "end_to_end_median_of_seed_medians_ns": statistics.median(medians),
                "end_to_end_seed_mean_ns": statistics.fmean(medians),
                "end_to_end_seed_sample_stddev_ns": statistics.stdev(medians) if len(medians) >= 2 else "",
                "search_paired_speedup_median": statistics.median(paired_search),
                "end_to_end_paired_speedup_median": statistics.median(paired),
                "search_ratio_of_aggregate_medians_vs_naive": (
                    statistics.median(naive_search_values) / statistics.median(search_medians)
                    if statistics.median(search_medians) else ""
                ),
                "end_to_end_ratio_of_aggregate_medians_vs_naive": (
                    statistics.median(naive_values) / statistics.median(medians)
                    if statistics.median(medians) else ""
                ),
                "search_comparisons_median": statistics.median(float(row["search_comparisons"]) for row in values),
                "actual_match_count_median": statistics.median(float(row["match_count"]) for row in values),
                "bm_average_shift_distance_median": statistics.median(
                    float(row["bm_average_shift_distance"])
                    for row in values if row["algorithm"] == "boyer_moore_both"
                ) if key[-1] == "boyer_moore_both" else "",
            }
        )
    winner_groups: dict[tuple[str, ...], list[dict[str, object]]] = {}
    for row in aggregate:
        key = tuple(str(row[field]) for field in key_fields[:-1])
        winner_groups.setdefault(key, []).append(row)
    winners = []
    for key, values in sorted(winner_groups.items()):
        best = min(float(row["end_to_end_median_of_seed_medians_ns"]) for row in values)
        winner_names = sorted(
            str(row["algorithm"])
            for row in values
            if float(row["end_to_end_median_of_seed_medians_ns"]) == best
        )
        seeds = sorted(
            {
                row["seed"]
                for row in seed_rows
                if str(row["n"]) == key[0]
                and str(row["m"]) == key[1]
                and str(row["alphabet_size"]) == key[2]
                and str(row["pattern_present"]) == key[3]
            }
        )
        seed_winner_records = []
        for seed in seeds:
            seed_group = [
                row for row in seed_rows
                if str(row["n"]) == key[0]
                and str(row["m"]) == key[1]
                and str(row["alphabet_size"]) == key[2]
                and str(row["pattern_present"]) == key[3]
                and row["seed"] == seed
            ]
            seed_best = min(float(row["end_to_end_median_ns"]) for row in seed_group)
            seed_names = sorted(
                str(row["algorithm"])
                for row in seed_group
                if float(row["end_to_end_median_ns"]) == seed_best
            )
            seed_winner_records.append(f"{seed}:{'='.join(seed_names)}")
        winners.append(
            {
                **dict(zip(key_fields[:-1], key)),
                "fastest_algorithm": "=".join(winner_names),
                "fastest_median_ns": best,
                "next_fastest_median_ns": (
                    sorted(
                        float(row["end_to_end_median_of_seed_medians_ns"])
                        for row in values
                    )[len(winner_names)]
                    if len(winner_names) < len(values)
                    else best
                ),
                "winner_margin_percent": (
                    (
                        sorted(
                            float(row["end_to_end_median_of_seed_medians_ns"])
                            for row in values
                        )[len(winner_names)] - best
                    )
                    / best
                    * 100
                    if len(winner_names) < len(values) and best
                    else 0
                ),
                "seed_winners": ";".join(seed_winner_records),
            }
        )
    _write_csv(
        output / "alphabet_seed_medians.csv",
        tuple(seed_rows[0].keys()) if seed_rows else (),
        seed_rows,
    )
    _write_csv(
        output / "alphabet_aggregate.csv",
        tuple(aggregate[0].keys()) if aggregate else (),
        aggregate,
    )
    _write_csv(
        output / "alphabet_winners.csv",
        tuple(winners[0].keys()) if winners else (),
        winners,
    )
    _write_summary(
        output / "alphabet_summary_recomputed.csv",
        _summaries(raw, ("case_id", "algorithm"), ("preprocessing_ns", "search_ns", "end_to_end_ns")),
    )
    repository_root = Path(__file__).resolve().parents[1]
    prior_cases: list[tuple[Path, dict[str, object]]] = []
    for path in repository_root.glob("results/length_stage_*/length_stage_*/cases.json"):
        try:
            records = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        prior_cases.extend((path.parent, row) for row in records)
    prior_matches = []
    for case in cases:
        if case.get("status") != "measured":
            continue
        candidates = [
            (path, old)
            for path, old in prior_cases
            if old.get("text_length") == case.get("n")
            and old.get("pattern_length") == case.get("m")
            and old.get("alphabet_size") == case.get("configured_alphabet_size")
            and old.get("seed") == case.get("seed")
            and old.get("actual_pattern_present") == case.get("requested_pattern_present")
        ]
        match = next(
            (
                (path, old)
                for path, old in candidates
                if old.get("text_sha256") == case.get("text_sha256")
                and old.get("pattern_sha256") == case.get("pattern_sha256")
            ),
            None,
        )
        if match is None:
            prior_matches.append(
                {
                    "day10_case_id": case.get("case_id", ""),
                    "n": case["n"],
                    "m": case["m"],
                    "alphabet_size": case["configured_alphabet_size"],
                    "seed": case["seed"],
                    "pattern_present": case["requested_pattern_present"],
                    "same_text_and_pattern_hash_as_day7": False,
                    "day7_result_directory": "",
                    "source_handling": "new_day10_measurement",
                }
            )
        else:
            path, old = match
            prior_matches.append(
                {
                    "day10_case_id": case.get("case_id", ""),
                    "n": case["n"],
                    "m": case["m"],
                    "alphabet_size": case["configured_alphabet_size"],
                    "seed": case["seed"],
                    "pattern_present": case["requested_pattern_present"],
                    "same_text_and_pattern_hash_as_day7": True,
                    "day7_result_directory": str(path),
                    "source_handling": "new_day10_measurement; day7 raw remains separate",
                }
            )
    _write_csv(
        output / "day7_input_hash_comparison.csv",
        (
            "day10_case_id", "n", "m", "alphabet_size", "seed",
            "pattern_present", "same_text_and_pattern_hash_as_day7",
            "day7_result_directory", "source_handling",
        ),
        prior_matches,
    )


def analyze(
    preprocessing: Path,
    memory: Path,
    reuse: Path,
    alphabet: Sequence[Path] | Path | None = None,
    output_root: Path = Path("results/day10_analysis"),
) -> Path:
    target = _result_dir(output_root, "day10_analysis")
    _preprocessing_analysis(preprocessing, target)
    _memory_analysis(memory, target)
    _reuse_analysis(reuse, target)
    alphabet_directories = (
        [alphabet] if isinstance(alphabet, Path)
        else list(alphabet) if alphabet is not None
        else []
    )
    if alphabet_directories:
        _alphabet_analysis(alphabet_directories, target)
    validation = _validate_results(
        preprocessing, memory, reuse, alphabet_directories
    )
    (target / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    provenance = {
        "input_result_directories": {
            "preprocessing": str(preprocessing.resolve()),
            "memory": str(memory.resolve()),
            "reuse": str(reuse.resolve()),
            "alphabet": [str(path.resolve()) for path in alphabet_directories],
        },
        "input_file_sha256": {
            str(path.resolve()): _sha256(path.read_bytes())
            for directory in (preprocessing, memory, reuse, *alphabet_directories)
            if directory is not None
            for path in directory.iterdir()
            if path.is_file()
        },
        "python_version": sys.version,
        "analysis_scope": "recomputed summaries from preserved raw CSV; model predictions are explicitly separate from measurements",
        "analysis_source_sha256": {
            "experiments/analyze_day10.py": _sha256(Path(__file__).read_bytes()),
        },
        "validation_passed": validation["all_stage_data_valid"],
    }
    (target / "metadata.json").write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
    )
    return target


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preprocessing", type=Path, required=True)
    parser.add_argument("--memory", type=Path, required=True)
    parser.add_argument("--reuse", type=Path, required=True)
    parser.add_argument("--alphabet", type=Path, action="append")
    parser.add_argument("--output-root", type=Path, default=Path("results/day10_analysis"))
    args = parser.parse_args(argv)
    output = analyze(args.preprocessing, args.memory, args.reuse, args.alphabet, args.output_root)
    print(f"Analysis: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
