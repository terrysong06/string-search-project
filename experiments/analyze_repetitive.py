"""Audit and compare DAY 8 repetitive-string benchmark results."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import uuid

from experiments.benchmark import _expand_cases
from experiments.benchmark_stats import summarize_raw_rows
from experiments.datasets import independent_positions


ALGORITHMS = ("naive", "kmp", "boyer_moore_both")
INPUT_TYPES = (
    "repeated_full_match",
    "repeated_last_character_mismatch",
    "periodic",
)


def theoretical_search_comparisons(
    input_type: str, algorithm: str, text_length: int, pattern_length: int
) -> int | None:
    """Return exact comparison counts for the configured DAY 8 constructions."""
    if text_length < pattern_length or pattern_length < 2:
        raise ValueError("theory requires text_length >= pattern_length >= 2")
    alignments = text_length - pattern_length + 1
    matches = (
        (alignments + 1) // 2 if input_type == "periodic" else
        alignments if input_type == "repeated_full_match" else 0
    )
    if input_type == "repeated_full_match":
        if algorithm in ("naive", "boyer_moore_both"):
            return alignments * pattern_length
        if algorithm == "kmp":
            return text_length
    elif input_type == "repeated_last_character_mismatch":
        if algorithm == "naive":
            return alignments * pattern_length
        if algorithm == "kmp":
            return 2 * text_length - pattern_length + 1
        if algorithm == "boyer_moore_both":
            return alignments
    elif input_type == "periodic":
        if algorithm == "naive":
            return matches * pattern_length + alignments - matches
        if algorithm == "kmp":
            return text_length
        if algorithm == "boyer_moore_both":
            return matches * pattern_length
    return None


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def _load_result_directories(
    directories: list[Path],
) -> tuple[
    list[dict[str, object]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, str]],
    list[dict[str, object]],
]:
    cases: list[dict[str, object]] = []
    raw: list[dict[str, str]] = []
    counts: list[dict[str, str]] = []
    summaries: list[dict[str, str]] = []
    metadata: list[dict[str, object]] = []
    for directory in directories:
        cases.extend(json.loads((directory / "cases.json").read_text(encoding="utf-8")))
        raw.extend(_read_csv(directory / "raw.csv"))
        counts.extend(_read_csv(directory / "counts.csv"))
        summaries.extend(_read_csv(directory / "summary.csv"))
        metadata.append(
            json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
        )
    return cases, raw, counts, summaries, metadata


def _validate_summaries(raw: list[dict[str, str]], saved: list[dict[str, str]]) -> bool:
    recalculated = summarize_raw_rows(raw)
    if len(recalculated) != len(saved):
        return False
    saved_by_key = {
        (row["case_id"], row["algorithm"], row["timing_type"]): row
        for row in saved
    }
    if len(saved_by_key) != len(saved):
        return False
    for expected in recalculated:
        key = (
            str(expected["case_id"]),
            str(expected["algorithm"]),
            str(expected["timing_type"]),
        )
        actual = saved_by_key.get(key)
        if actual is None:
            return False
        for field, value in expected.items():
            saved_value = actual.get(field, "")
            if value is None:
                if saved_value:
                    return False
            elif isinstance(value, (int, float)):
                if not saved_value or not _close(float(value), float(saved_value)):
                    return False
            elif str(value) != saved_value:
                return False
    return True


def _close(left: float, right: float) -> bool:
    return abs(left - right) <= max(1e-8, abs(left) * 1e-12)


def _validate_provenance(metadata_rows: list[dict[str, object]]) -> bool:
    repository_root = Path(__file__).resolve().parents[1]
    for metadata in metadata_rows:
        hashes = metadata["source_sha256"]
        if not isinstance(hashes, dict):
            return False
        for relative_path, expected_hash in hashes.items():
            if not isinstance(expected_hash, str):
                return False
            source = repository_root / str(relative_path)
            actual_hash = (
                hashlib.sha256(source.read_bytes()).hexdigest()
                if source.is_file()
                else None
            )
            if actual_hash != expected_hash:
                git_record = metadata.get("git", {})
                commit = (
                    git_record.get("commit")
                    if isinstance(git_record, dict)
                    else None
                )
                if not commit:
                    return False
                try:
                    committed_source = subprocess.check_output(
                        ["git", "show", f"{commit}:{relative_path}"],
                        cwd=repository_root,
                        stderr=subprocess.DEVNULL,
                    )
                except (OSError, subprocess.CalledProcessError):
                    return False
                if hashlib.sha256(committed_source).hexdigest() != expected_hash:
                    return False
        config_path = metadata.get("configuration_file")
        config_hash = metadata.get("configuration_file_sha256")
        if config_path and config_hash:
            if hashlib.sha256(Path(str(config_path)).read_bytes()).hexdigest() != config_hash:
                return False
    return True


def _validate_case_replay(
    cases: list[dict[str, object]], metadata_rows: list[dict[str, object]]
) -> bool:
    actual_cases = {str(case["case_id"]): case for case in cases}
    for metadata in metadata_rows:
        configuration = metadata.get("configuration")
        if not isinstance(configuration, dict):
            return False
        expected_cases = _expand_cases(configuration)
        for expected in expected_cases:
            actual = actual_cases.get(expected.case_id)
            if actual != expected.metadata():
                return False
    return True


def _audit_main_results(
    cases: list[dict[str, object]],
    counts: list[dict[str, str]],
    raw: list[dict[str, str]],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    by_case = {str(case["case_id"]): case for case in cases}
    theory_rows = []
    result_rows = []
    for row in counts:
        case = by_case[row["case_id"]]
        input_type = str(case["input_type"])
        algorithm = row["algorithm"]
        n = int(case["text_length"])
        m = int(case["pattern_length"])
        observed = int(row["search_comparisons"])
        expected = theoretical_search_comparisons(input_type, algorithm, n, m)
        theory_rows.append(
            {
                "case_id": row["case_id"],
                "input_type": input_type,
                "text_length": n,
                "pattern_length": m,
                "algorithm": algorithm,
                "preprocessing_comparisons": row["preprocessing_comparisons"],
                "theoretical_search_comparisons": expected,
                "measured_search_comparisons": observed,
                "difference": observed - expected if expected is not None else "",
                "matches": row["match_count"],
                "pattern_shifts": row["pattern_shifts"],
                "total_shift_distance": row["total_shift_distance"],
                "average_shift_distance": row["average_shift_distance"],
            }
        )
        result_rows.append(
            {
                "case_id": row["case_id"],
                "input_type": input_type,
                "text_length": n,
                "pattern_length": m,
                "algorithm": algorithm,
                "search_median_ns": _summary_median(raw, row["case_id"], algorithm, "search_ns"),
                "end_to_end_median_ns": _summary_median(raw, row["case_id"], algorithm, "end_to_end_ns"),
                "preprocessing_comparisons": row["preprocessing_comparisons"],
                "search_comparisons": observed,
                "match_count": row["match_count"],
                "pattern_shifts": row["pattern_shifts"],
                "total_shift_distance": row["total_shift_distance"],
                "average_shift_distance": row["average_shift_distance"],
                "naive_search_speedup": "",
                "naive_end_to_end_speedup": "",
            }
        )
    for row in result_rows:
        if row["algorithm"] == "naive":
            continue
        naive_search = _find_metric(
            result_rows, row["case_id"], "naive", "search_median_ns"
        )
        naive_end = _find_metric(
            result_rows, row["case_id"], "naive", "end_to_end_median_ns"
        )
        if row["search_median_ns"] and naive_search:
            row["naive_search_speedup"] = float(naive_search) / float(row["search_median_ns"])
        if row["end_to_end_median_ns"] and naive_end:
            row["naive_end_to_end_speedup"] = float(naive_end) / float(row["end_to_end_median_ns"])
    return theory_rows, result_rows


def _summary_median(
    raw: list[dict[str, str]], case_id: str, algorithm: str, timing_type: str
) -> float | None:
    values = [
        int(row[timing_type])
        for row in raw
        if row["case_id"] == case_id and row["algorithm"] == algorithm
    ]
    return float(statistics.median(values)) if values else None


def _find_metric(
    rows: list[dict[str, object]], case_id: str, algorithm: str, metric: str
) -> object:
    return next(
        row[metric]
        for row in rows
        if row["case_id"] == case_id and row["algorithm"] == algorithm
    )


def build_bm_rule_comparison(
    cases: list[dict[str, object]],
    counts: list[dict[str, str]],
    raw: list[dict[str, str]],
) -> list[dict[str, object]]:
    """Join rule-specific metrics while keeping default and controlled runs apart."""
    by_case = {str(case["case_id"]): case for case in cases}
    rows = []
    for count in counts:
        case = by_case[count["case_id"]]
        algorithm = count["algorithm"]
        if not algorithm.startswith("boyer_moore_"):
            continue
        rows.append(
            {
                "case_id": count["case_id"],
                "input_type": case["input_type"],
                "text_length": case["text_length"],
                "pattern_length": case["pattern_length"],
                "alphabet_size": case["alphabet_size"],
                "match_count": count["match_count"],
                "text_sha256": case["text_sha256"],
                "pattern_sha256": case["pattern_sha256"],
                "mode": count["mode"],
                "experiment_mode": count["experiment_mode"],
                "search_median_ns": _summary_median(
                    raw, count["case_id"], algorithm, "search_ns"
                ),
                "preprocessing_comparisons": count["preprocessing_comparisons"],
                "search_comparisons": count["search_comparisons"],
                "pattern_shifts": count["pattern_shifts"],
                "total_shift_distance": count["total_shift_distance"],
                "average_shift_distance": count["average_shift_distance"],
                "instrumented_result_verified": count["instrumented_result_verified"],
            }
        )
    return rows


def _audit_rule_inputs(
    cases: list[dict[str, object]],
    rows: list[dict[str, object]],
) -> dict[str, object]:
    by_case: dict[str, list[dict[str, object]]] = {}
    for row in rows:
        by_case.setdefault(str(row["case_id"]), []).append(row)
    expected_modes = {
        (mode, experiment_mode)
        for mode in ("bad_character_only", "good_suffix_only", "both")
        for experiment_mode in ("default", "controlled")
    }
    same_input = True
    complete_modes = True
    for case in cases:
        case_rows = by_case.get(str(case["case_id"]), [])
        combinations = {
            (str(row["mode"]), str(row["experiment_mode"])) for row in case_rows
        }
        complete_modes &= combinations == expected_modes
        hashes = {
            (row["text_sha256"], row["pattern_sha256"]) for row in case_rows
        }
        same_input &= len(hashes) == 1
    return {
        "input_count": len(cases),
        "rule_mode_combinations_per_input": len(expected_modes),
        "all_rule_modes_present_per_input": complete_modes,
        "identical_text_and_pattern_hashes_across_modes": same_input,
    }


def compare_day7(
    repetitive_cases: list[dict[str, object]],
    repetitive_counts: list[dict[str, str]],
    repetitive_raw: list[dict[str, str]],
    day7_directories: list[Path],
) -> list[dict[str, object]]:
    if not day7_directories:
        return []
    day7_cases, day7_raw, day7_counts, _, _ = _load_result_directories(day7_directories)
    day7_case_by_id = {str(case["case_id"]): case for case in day7_cases}
    per_seed: dict[
        tuple[int, int, bool, str], dict[str, list[float]]
    ] = {}
    for case in day7_cases:
        n = int(case["text_length"])
        m = int(case["pattern_length"])
        present = bool(case["actual_pattern_present"])
        case_id = str(case["case_id"])
        for algorithm in ALGORITHMS:
            timings = [
                row for row in day7_raw
                if row["case_id"] == case_id and row["algorithm"] == algorithm
            ]
            counter = next(
                row for row in day7_counts
                if row["case_id"] == case_id and row["algorithm"] == algorithm
            )
            group = per_seed.setdefault(
                (n, m, present, algorithm),
                {"search": [], "end_to_end": [], "comparisons": [], "shifts": []},
            )
            group["search"].append(
                float(statistics.median(int(row["search_ns"]) for row in timings))
            )
            group["end_to_end"].append(
                float(statistics.median(int(row["end_to_end_ns"]) for row in timings))
            )
            group["comparisons"].append(float(counter["search_comparisons"]))
            if algorithm == "boyer_moore_both":
                group["shifts"].append(float(counter["average_shift_distance"]))

    day7_summary: dict[tuple[int, int, bool, str], dict[str, float]] = {}
    for key, values in per_seed.items():
        day7_summary[key] = {
            metric: float(statistics.median(samples))
            for metric, samples in values.items()
            if samples
        }

    rows: list[dict[str, object]] = []
    for case in repetitive_cases:
        n = int(case["text_length"])
        m = int(case["pattern_length"])
        input_type = str(case["input_type"])
        present = bool(case["actual_pattern_present"])
        for algorithm in ALGORITHMS:
            repeated_count = next(
                row for row in repetitive_counts
                if row["case_id"] == case["case_id"] and row["algorithm"] == algorithm
            )
            previous = day7_summary.get((n, m, present, algorithm), {})
            day7_ns = previous.get("search")
            day7_comparisons = previous.get("comparisons")
            current_ns = _summary_median(
                repetitive_raw, str(case["case_id"]), algorithm, "search_ns"
            )
            current_end = _summary_median(
                repetitive_raw, str(case["case_id"]), algorithm, "end_to_end_ns"
            )
            day7_end = previous.get("end_to_end")
            rows.append(
                {
                    "repetitive_case_id": case["case_id"],
                    "input_type": input_type,
                    "text_length": n,
                    "pattern_length": m,
                    "actual_pattern_present": present,
                    "repetitive_match_count": case["match_count"],
                    "algorithm": algorithm,
                    "day7_random_seed_count": len(
                        {
                            int(day7_case_by_id[row["case_id"]]["seed"])
                            for row in day7_raw
                            if int(day7_case_by_id[row["case_id"]]["text_length"]) == n
                            and int(day7_case_by_id[row["case_id"]]["pattern_length"]) == m
                            and bool(day7_case_by_id[row["case_id"]]["actual_pattern_present"]) == present
                            and row["algorithm"] == algorithm
                        }
                    ),
                    "day7_search_median_ns": day7_ns,
                    "repetitive_search_median_ns": current_ns,
                    "day7_end_to_end_median_ns": day7_end,
                    "repetitive_end_to_end_median_ns": current_end,
                    "day7_search_comparisons_median": day7_comparisons,
                    "repetitive_search_comparisons": repeated_count["search_comparisons"],
                    "day7_bm_average_shift_distance_median": previous.get("shifts", ""),
                    "repetitive_bm_average_shift_distance": (
                        repeated_count["average_shift_distance"]
                        if algorithm == "boyer_moore_both"
                        else ""
                    ),
                    "day7_naive_search_speedup": "",
                    "repetitive_naive_search_speedup": "",
                }
            )
    for row in rows:
        if row["algorithm"] != "naive":
            day7_naive = next(
                item for item in rows
                if item["repetitive_case_id"] == row["repetitive_case_id"]
                and item["algorithm"] == "naive"
            )
            if row["day7_search_median_ns"] and day7_naive["day7_search_median_ns"]:
                row["day7_naive_search_speedup"] = (
                    float(day7_naive["day7_search_median_ns"])
                    / float(row["day7_search_median_ns"])
                )
            if row["repetitive_search_median_ns"] and day7_naive["repetitive_search_median_ns"]:
                row["repetitive_naive_search_speedup"] = (
                    float(day7_naive["repetitive_search_median_ns"])
                    / float(row["repetitive_search_median_ns"])
                )
    return rows


def analyze(
    stage_directories: list[Path],
    rule_directory: Path | None = None,
    day7_directories: list[Path] | None = None,
    output_root: Path = Path("results"),
) -> Path:
    cases, raw, counts, summaries, metadata = _load_result_directories(stage_directories)
    theory_rows, main_rows = _audit_main_results(cases, counts, raw)
    theoretical_mismatches = [
        row for row in theory_rows
        if row["theoretical_search_comparisons"] is not None
        and row["difference"] != 0
    ]
    verified_counts = all(
        row["instrumented_result_verified"] == "True"
        and int(row["match_count"]) == int(
            next(case for case in cases if case["case_id"] == row["case_id"])["match_count"]
        )
        for row in counts
    )
    expected_raw = len(cases) * len(ALGORITHMS) * 20
    expected_counts = len(cases) * len(ALGORITHMS)
    expected_summary = expected_counts * 3
    condition_keys = {
        (
            int(case["text_length"]),
            int(case["pattern_length"]),
            str(case["input_type"]),
        )
        for case in cases
    }
    if len(condition_keys) != len(cases):
        raise AssertionError("duplicate repetitive input conditions were measured")
    expected_condition_keys = {
        (n, m, input_type)
        for n in (1_000, 10_000, 100_000, 1_000_000)
        for m in (5, 10, 50, 100)
        for input_type in INPUT_TYPES
    }
    if not condition_keys <= expected_condition_keys:
        raise AssertionError("results contain conditions outside the DAY 8 matrix")
    unrun_conditions = [
        {
            "text_length": n,
            "pattern_length": m,
            "input_type": input_type,
        }
        for n, m, input_type in sorted(expected_condition_keys - condition_keys)
    ]
    if len(raw) != expected_raw or len(counts) != expected_counts:
        raise AssertionError(
            f"unexpected result rows: raw={len(raw)} counts={len(counts)} "
            f"for {len(cases)} cases"
        )
    if len(summaries) != expected_summary:
        raise AssertionError(
            f"unexpected summary rows: {len(summaries)} != {expected_summary}"
        )
    if any(int(row["iteration"]) < 1 for row in raw):
        raise AssertionError("warmup timing rows were persisted")
    if not _validate_summaries(raw, summaries):
        raise AssertionError("saved summaries differ from raw CSV recalculation")
    if not verified_counts:
        raise AssertionError("instrumented results or match counts failed verification")
    cases_replayed = _validate_case_replay(cases, metadata)
    if not cases_replayed:
        raise AssertionError("saved input hashes or metadata differ from regenerated cases")
    if not _validate_provenance(metadata):
        raise AssertionError("measured source or configuration hash mismatch")

    rule_rows: list[dict[str, object]] = []
    rule_audit: dict[str, object] | None = None
    if rule_directory is not None:
        rule_cases, rule_raw, rule_counts, rule_summaries, rule_metadata = (
            _load_result_directories([rule_directory])
        )
        rule_rows = build_bm_rule_comparison(rule_cases, rule_counts, rule_raw)
        rule_audit = _audit_rule_inputs(rule_cases, rule_rows)
        if not all(rule_audit.values()):
            raise AssertionError("BM rule inputs or mode coverage are inconsistent")
        if len(rule_raw) != len(rule_cases) * 6 * 20:
            raise AssertionError("unexpected BM rule timing row count")
        if len(rule_counts) != len(rule_cases) * 6:
            raise AssertionError("unexpected BM rule count row count")
        if len(rule_summaries) != len(rule_counts) * 3:
            raise AssertionError("unexpected BM rule summary row count")
        if not _validate_summaries(rule_raw, rule_summaries):
            raise AssertionError("BM rule summaries differ from raw CSV")
        if not _validate_provenance(rule_metadata):
            raise AssertionError("BM rule source or configuration hash mismatch")
        if not _validate_case_replay(rule_cases, rule_metadata):
            raise AssertionError("BM rule input hashes differ from regenerated inputs")
        if any(row["instrumented_result_verified"] != "True" for row in rule_counts):
            raise AssertionError("BM rule instrumented result verification failed")
        rule_case_by_id = {str(case["case_id"]): case for case in rule_cases}
        if any(
            int(row["match_count"])
            != int(rule_case_by_id[row["case_id"]]["match_count"])
            for row in rule_counts
        ):
            raise AssertionError("BM rule match counts differ from regenerated inputs")
        rule_audit.update(
            {
                "raw_measurement_rows": len(rule_raw),
                "count_measurement_rows": len(rule_counts),
                "summary_rows": len(rule_summaries),
                "summary_recalculated": True,
                "source_and_configuration_hashes_verified": True,
                "input_sha256_replay_verified": True,
            }
        )
        metadata.extend(rule_metadata)

    day7_rows = compare_day7(
        cases,
        counts,
        raw,
        day7_directories or [],
    )
    output_root.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = output_root / f"repetitive_analysis_{timestamp}_{uuid.uuid4().hex[:8]}"
    output.mkdir()
    _write_csv(output / "theory_comparison.csv", theory_rows)
    _write_csv(output / "repetitive_summary.csv", main_rows)
    if rule_rows:
        _write_csv(output / "bm_rule_comparison.csv", rule_rows)
    if day7_rows:
        _write_csv(output / "day7_comparison.csv", day7_rows)
    stage_summaries = []
    for item in metadata:
        stage_config = item.get("configuration", {})
        if (
            not isinstance(stage_config, dict)
            or not str(stage_config.get("name", "")).startswith(
                "repetitive_stage_"
            )
        ):
            continue
        stage_case_matrix = (
            stage_config.get("cases", {})
        )
        if not isinstance(stage_case_matrix, dict):
            continue
        lengths = stage_case_matrix.get("text_lengths", [])
        if len(lengths) != 1:
            continue
        started = datetime.fromisoformat(str(item["started_at_utc"]))
        completed = datetime.fromisoformat(str(item["completed_at_utc"]))
        stage_summaries.append(
            {
                "stage": next(
                    (
                        stage for stage, length in {
                            "A": 1_000,
                            "B": 10_000,
                            "C": 100_000,
                            "D": 1_000_000,
                        }.items()
                        if int(lengths[0]) == length
                    ),
                    "unknown",
                ),
                "text_length": int(lengths[0]),
                "elapsed_seconds": (completed - started).total_seconds(),
                "input_case_count": item["input_case_count"],
                "raw_measurement_rows": item["raw_measurement_row_count"],
                "count_measurement_rows": item["count_measurement_row_count"],
            }
        )
    high_variability = [
        {
            "case_id": row["case_id"],
            "algorithm": row["algorithm"],
            "timing_type": row["timing_type"],
            "cv": float(row["cv"]),
            "iqr_ns": float(row["iqr"]),
        }
        for row in summaries
        if row.get("cv") and float(row["cv"]) >= 0.20 and row.get("iqr")
    ]
    high_search_variability = [
        row for row in high_variability if row["timing_type"] == "search_ns"
    ]
    report = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "stage_directories": [str(path) for path in stage_directories],
        "rule_directory": str(rule_directory) if rule_directory else None,
        "day7_directories": [str(path) for path in day7_directories or []],
        "completed_input_conditions": len(condition_keys),
        "expected_full_input_conditions": 48,
        "stage_summaries": stage_summaries,
        "raw_measurement_rows": len(raw),
        "count_measurement_rows": len(counts),
        "summary_rows": len(summaries),
        "raw_rows_expected_for_completed_conditions": expected_raw,
        "counts_expected_for_completed_conditions": expected_counts,
        "summary_expected_for_completed_conditions": expected_summary,
        "theoretical_comparison_rows": len(theory_rows),
        "theoretical_comparison_mismatches": theoretical_mismatches,
        "raw_summary_recalculated": True,
        "instrumented_results_verified": verified_counts,
        "input_sha256_replay_verified": cases_replayed,
        "source_and_configuration_hashes_verified": True,
        "boyer_moore_rules": rule_audit,
        "measurement_commit": (
            metadata[0]["git"]["commit"] if metadata else None
        ),
        "result_condition_ids": [str(case["case_id"]) for case in cases],
        "unrun_main_conditions": unrun_conditions,
        "high_variability_groups_cv_0_20_or_more": high_variability,
        "high_variability_group_count": len(high_variability),
        "high_variability_search_group_count": len(high_search_variability),
        "maximum_search_cv": max(
            (row["cv"] for row in high_search_variability), default=None
        ),
        "maximum_search_iqr_ns": max(
            (row["iqr_ns"] for row in high_search_variability), default=None
        ),
    }
    (output / "analysis.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage-dirs", nargs="+", required=True, type=Path)
    parser.add_argument("--rules-dir", type=Path)
    parser.add_argument("--day7-dirs", nargs="*", default=[], type=Path)
    parser.add_argument("--output-root", default="results", type=Path)
    arguments = parser.parse_args()
    result = analyze(
        arguments.stage_dirs,
        arguments.rules_dir,
        arguments.day7_dirs,
        arguments.output_root,
    )
    print(f"analysis_dir={result}")


if __name__ == "__main__":
    main()
