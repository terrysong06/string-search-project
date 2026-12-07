"""Validate and aggregate DAY 7 length-experiment result directories."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import uuid

from experiments.benchmark import _expand_cases
from experiments.benchmark_stats import quartile, summarize_raw_rows


ALGORITHMS = ("naive", "kmp", "boyer_moore_both")
TIMINGS = ("search_ns", "end_to_end_ns")
UNCERTAINTY_MARGIN = 1.05


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _median(values: list[int | float]) -> float:
    return float(statistics.median(values))


def _sample_stddev(values: list[float]) -> float | None:
    return statistics.stdev(values) if len(values) > 1 else None


def _slope(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2 or any(value <= 0 for value in xs + ys):
        return None
    log_x = [math.log(value) for value in xs]
    log_y = [math.log(value) for value in ys]
    mean_x = statistics.fmean(log_x)
    mean_y = statistics.fmean(log_y)
    denominator = sum((value - mean_x) ** 2 for value in log_x)
    if denominator == 0:
        return None
    return sum(
        (x - mean_x) * (y - mean_y) for x, y in zip(log_x, log_y)
    ) / denominator


def _pairwise_rank_inversions(
    time_values: dict[str, float], comparison_values: dict[str, float]
) -> list[str]:
    algorithms = tuple(time_values)
    inversions = []
    for index, first in enumerate(algorithms):
        for second in algorithms[index + 1 :]:
            time_difference = time_values[first] - time_values[second]
            comparison_difference = (
                comparison_values[first] - comparison_values[second]
            )
            if time_difference * comparison_difference < 0:
                inversions.append(f"{first} vs {second}")
    return inversions


def _rank_groups(values: dict[str, float]) -> str:
    groups: list[tuple[float, list[str]]] = []
    for algorithm, value in sorted(values.items(), key=lambda item: item[1]):
        if groups and value == groups[-1][0]:
            groups[-1][1].append(algorithm)
        else:
            groups.append((value, [algorithm]))
    return ">".join("=".join(algorithms) for _, algorithms in groups)


def _winner_label(values: dict[str, float]) -> str:
    best = min(values.values())
    return "=".join(
        algorithm for algorithm, value in values.items() if value == best
    )


def _validate_results(result_dirs: list[Path]) -> tuple[list[dict[str, object]], dict[str, object]]:
    cases_by_id: dict[str, dict[str, object]] = {}
    raw_rows: list[dict[str, str]] = []
    count_rows: list[dict[str, str]] = []
    stage_summaries: list[dict[str, object]] = []
    source_checks: list[dict[str, object]] = []
    recorded_analysis_hashes: dict[str, str] = {}

    for result_dir in result_dirs:
        metadata = json.loads((result_dir / "metadata.json").read_text(encoding="utf-8"))
        cases = json.loads((result_dir / "cases.json").read_text(encoding="utf-8"))
        case_lookup = {case["case_id"]: case for case in cases}
        raw = _read_csv(result_dir / "raw.csv")
        counts = _read_csv(result_dir / "counts.csv")
        saved_summary = _read_csv(result_dir / "summary.csv")
        config = metadata["configuration"]
        regenerated = {
            case.case_id: case.metadata() for case in _expand_cases(config)
        }
        cases_ok = len(cases) == metadata["input_case_count"]
        row_ok = len(raw) == metadata["raw_measurement_row_count"]
        count_ok = len(counts) == metadata["count_measurement_row_count"]
        expected_rows = len(cases) * len(ALGORITHMS) * int(metadata["repetitions"])
        expected_counts = len(cases) * len(ALGORITHMS)
        repeats_ok = len(raw) == expected_rows
        counts_ok = len(counts) == expected_counts
        instrumentation_ok = all(
            row["instrumented_result_verified"] == "True" for row in counts
        ) and all(
            row["case_id"] in case_lookup
            and int(row["match_count"]) == int(case_lookup[row["case_id"]]["match_count"])
            for row in counts
        )
        seed_metadata_ok = metadata.get("input_seeds") == [42, 123, 2026]

        observed_rows: dict[tuple[str, str], list[dict[str, str]]] = {}
        for row in raw:
            observed_rows.setdefault((row["case_id"], row["algorithm"]), []).append(row)
        per_case_rows_ok = all(
            len(rows) == int(metadata["repetitions"])
            and {int(row["iteration"]) for row in rows}
            == set(range(1, int(metadata["repetitions"]) + 1))
            for rows in observed_rows.values()
        )
        algorithm_coverage_ok = all(
            {algorithm for case_id, algorithm in observed_rows if case_id == case["case_id"]}
            == set(ALGORITHMS)
            for case in cases
        )
        regeneration_ok = all(
            case["case_id"] in regenerated
            and regenerated[case["case_id"]]["text_sha256"] == case["text_sha256"]
            and regenerated[case["case_id"]]["pattern_sha256"] == case["pattern_sha256"]
            and regenerated[case["case_id"]]["match_count"] == case["match_count"]
            for case in cases
        )
        shared_text_ok = True
        grouped_texts: dict[tuple[int, int], set[str]] = {}
        for case in cases:
            case_id = str(case["case_id"])
            if case_id in cases_by_id:
                raise ValueError(f"duplicate case_id across stages: {case_id}")
            cases_by_id[case_id] = case
            grouped_texts.setdefault(
                (int(case["text_length"]), int(case["seed"])), set()
            ).add(str(case["text_sha256"]))
            if case["requested_pattern_present"] is False:
                shared_text_ok &= (
                    case["match_count"] == 0
                    and not case["character_set_changed"]
                    and not case["extra_character_used"]
                    and case["absence_mode"] == "observed"
                )
            elif case["requested_pattern_present"] is True:
                shared_text_ok &= case["match_count"] > 0
            else:
                shared_text_ok = False
        shared_text_ok &= all(len(hashes) == 1 for hashes in grouped_texts.values())

        summary_recomputed = summarize_raw_rows(raw)
        summary_ok = len(saved_summary) == len(summary_recomputed)
        if summary_ok:
            for saved, computed in zip(saved_summary, summary_recomputed):
                for key in computed:
                    actual = saved.get(key, "")
                    expected = computed[key]
                    if expected is None:
                        summary_ok &= actual == ""
                    elif key in ("case_id", "algorithm", "timing_type"):
                        summary_ok &= actual == str(expected)
                    else:
                        summary_ok &= math.isclose(
                            float(actual), float(expected), rel_tol=1e-12, abs_tol=1e-9
                        )

        recorded_hashes = metadata["source_sha256"]
        for relative_path, expected_hash in recorded_hashes.items():
            if relative_path == "experiments/analyze_lengths.py":
                recorded_analysis_hashes[metadata["run_id"]] = expected_hash
                continue
            path = Path(__file__).resolve().parents[1] / relative_path
            actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            source_checks.append(
                {
                    "stage": metadata["run_id"],
                    "path": relative_path,
                    "matches": actual_hash == expected_hash,
                }
            )
        config_path = metadata.get("configuration_file")
        config_file_ok = bool(config_path and Path(config_path).is_file())
        if config_file_ok:
            actual_config_hash = hashlib.sha256(Path(config_path).read_bytes()).hexdigest()
            config_file_ok = actual_config_hash == metadata["configuration_file_sha256"]

        checks = {
            "case_count": cases_ok,
            "raw_row_count": row_ok and repeats_ok,
            "count_row_count": count_ok and counts_ok,
            "independent_instrumented_results": instrumentation_ok,
            "exact_repetitions_and_warmups_excluded": (
                per_case_rows_ok
                and metadata["warmups"] == 3
                and metadata["repetitions"] == 20
            ),
            "algorithm_coverage": algorithm_coverage_ok,
            "regenerated_inputs_and_independent_match_counts": regeneration_ok,
            "shared_text_and_same_alphabet_absence": shared_text_ok,
            "summary_recomputed_from_raw": summary_ok,
            "explicit_three_input_seeds": seed_metadata_ok,
            "config_file_hash": config_file_ok,
            "measurement_environment_recorded": all(
                metadata.get(key)
                for key in ("python_version", "operating_system", "hardware", "timer")
            ),
        }
        stage_summaries.append(
            {
                "stage": metadata["run_id"],
                "input_cases": len(cases),
                "raw_rows": len(raw),
                "count_rows": len(counts),
                "summary_rows": len(saved_summary),
                "checks": checks,
                "passed": all(checks.values()),
            }
        )
        raw_rows.extend(raw)
        count_rows.extend(counts)

    if not all(row["matches"] for row in source_checks):
        for stage in stage_summaries:
            stage["passed"] = False
    if any(not stage["passed"] for stage in stage_summaries):
        raise ValueError(
            "post-run validation failed: "
            + json.dumps(stage_summaries, ensure_ascii=False)
        )
    return (
        raw_rows,
        {
            "stages": stage_summaries,
            "source_hash_checks": source_checks,
            "analysis_source_sha256_at_measurement": recorded_analysis_hashes,
            "analysis_source_sha256_current": hashlib.sha256(
                Path(__file__).read_bytes()
            ).hexdigest(),
            "total_cases": len(cases_by_id),
            "total_raw_rows": len(raw_rows),
            "total_count_rows": len(count_rows),
        },
    )


def _aggregate(
    result_dirs: list[Path], raw_rows: list[dict[str, str]]
) -> tuple[
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
    list[dict[str, object]],
]:
    cases = {
        case["case_id"]: case
        for result_dir in result_dirs
        for case in json.loads((result_dir / "cases.json").read_text(encoding="utf-8"))
    }
    counts = {
        (row["case_id"], row["algorithm"]): row
        for result_dir in result_dirs
        for row in _read_csv(result_dir / "counts.csv")
    }
    case_measurements: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in raw_rows:
        case_measurements.setdefault((row["case_id"], row["algorithm"]), []).append(row)

    seed_rows: list[dict[str, object]] = []
    for (case_id, algorithm), rows in sorted(case_measurements.items()):
        case = cases[case_id]
        record: dict[str, object] = {
            "case_id": case_id,
            "text_length": case["text_length"],
            "pattern_length": case["pattern_length"],
            "pattern_present": case["actual_pattern_present"],
            "seed": case["seed"],
            "text_sha256": case["text_sha256"],
            "pattern_sha256": case["pattern_sha256"],
            "algorithm": algorithm,
        }
        for timing in ("preprocessing_ns", *TIMINGS):
            record[f"{timing}_median"] = _median(
                [int(row[timing]) for row in rows]
            )
        count = counts[(case_id, algorithm)]
        for metric in (
            "preprocessing_comparisons",
            "search_comparisons",
            "total_comparisons",
            "pattern_shifts",
            "average_shift_distance",
        ):
            record[metric] = count[metric]
        seed_rows.append(record)

    naive_by_case = {
        row["case_id"]: row for row in seed_rows if row["algorithm"] == "naive"
    }
    for row in seed_rows:
        naive = naive_by_case[row["case_id"]]
        for timing in TIMINGS:
            baseline = float(naive[f"{timing}_median"])
            value = float(row[f"{timing}_median"])
            row[f"{timing}_speedup_vs_naive"] = baseline / value if value else None

    group_fields = ("text_length", "pattern_length", "pattern_present", "algorithm")
    grouped: dict[tuple[object, ...], list[dict[str, object]]] = {}
    for row in seed_rows:
        key = tuple(row[field] for field in group_fields)
        grouped.setdefault(key, []).append(row)
    aggregated: list[dict[str, object]] = []
    for key, rows in sorted(grouped.items(), key=lambda item: tuple(map(str, item[0]))):
        record = dict(zip(group_fields, key))
        record["input_seed_count"] = len(rows)
        for timing in ("preprocessing_ns", *TIMINGS):
            values = [float(row[f"{timing}_median"]) for row in rows]
            mean = statistics.fmean(values)
            sample_stddev = _sample_stddev(values)
            record[f"{timing}_seed_median_median"] = _median(values)
            record[f"{timing}_seed_median_mean"] = mean
            record[f"{timing}_between_seed_sample_stddev"] = sample_stddev
            record[f"{timing}_between_seed_sample_cv"] = (
                sample_stddev / mean
                if sample_stddev is not None and mean != 0
                else None
            )
        for timing in TIMINGS:
            paired_speedups = [
                float(row[f"{timing}_speedup_vs_naive"])
                for row in rows
                if row[f"{timing}_speedup_vs_naive"] is not None
            ]
            record[f"{timing}_paired_speedup_median"] = (
                _median(paired_speedups) if paired_speedups else None
            )
        for metric in ("preprocessing_comparisons", "search_comparisons", "total_comparisons"):
            record[f"{metric}_seed_median"] = _median(
                [int(row[metric]) for row in rows]
            )
        shift_values = [
            float(row["average_shift_distance"])
            for row in rows
            if row["average_shift_distance"] not in ("", None)
        ]
        record["average_shift_distance_seed_median"] = (
            _median(shift_values) if shift_values else None
        )
        aggregated.append(record)

    aggregate_by_key = {
        (
            row["text_length"],
            row["pattern_length"],
            row["pattern_present"],
            row["algorithm"],
        ): row
        for row in aggregated
    }
    for row in aggregated:
        naive = aggregate_by_key[
            (
                row["text_length"],
                row["pattern_length"],
                row["pattern_present"],
                "naive",
            )
        ]
        for timing in TIMINGS:
            denominator = float(row[f"{timing}_seed_median_median"])
            numerator = float(naive[f"{timing}_seed_median_median"])
            row[f"{timing}_ratio_of_seed_aggregate_medians_vs_naive"] = (
                numerator / denominator if denominator else None
            )

    def metric_for(
        n: object, m: object, present: object, algorithm: str, metric: str
    ) -> float:
        for row in aggregated:
            if (
                row["text_length"] == n
                and row["pattern_length"] == m
                and row["pattern_present"] == present
                and row["algorithm"] == algorithm
            ):
                return float(row[metric])
        raise KeyError((n, m, present, algorithm, metric))

    keys = sorted(
        {
            (row["text_length"], row["pattern_length"], row["pattern_present"])
            for row in aggregated
        },
        key=lambda item: (int(item[0]), int(item[1]), bool(item[2])),
    )
    selection_map: list[dict[str, object]] = []
    for n, m, present in keys:
        search_times = {
            algorithm: metric_for(n, m, present, algorithm, "search_ns_seed_median_median")
            for algorithm in ALGORITHMS
        }
        end_times = {
            algorithm: metric_for(n, m, present, algorithm, "end_to_end_ns_seed_median_median")
            for algorithm in ALGORITHMS
        }
        search_winner = _winner_label(search_times)
        end_winner = _winner_label(end_times)
        search_counts = {
            algorithm: metric_for(n, m, present, algorithm, "search_comparisons_seed_median")
            for algorithm in ALGORITHMS
        }
        total_counts = {
            algorithm: metric_for(n, m, present, algorithm, "total_comparisons_seed_median")
            for algorithm in ALGORITHMS
        }
        search_count_winner = _winner_label(search_counts)
        total_count_winner = _winner_label(total_counts)
        comparison_time_inversions = _pairwise_rank_inversions(
            search_times, search_counts
        )
        seed_winners: dict[str, list[str]] = {timing: [] for timing in TIMINGS}
        for seed in (42, 123, 2026):
            candidates = [
                row for row in seed_rows
                if row["text_length"] == n
                and row["pattern_length"] == m
                and row["pattern_present"] == present
                and row["seed"] == seed
            ]
            for timing in TIMINGS:
                seed_winners[timing].append(
                    _winner_label(
                        {
                            str(row["algorithm"]): float(row[f"{timing}_median"])
                            for row in candidates
                        }
                    )
                )
        search_margin = sorted(search_times.values())[1] / min(search_times.values())
        end_margin = sorted(end_times.values())[1] / min(end_times.values())
        record = {
            "text_length": n,
            "pattern_length": m,
            "pattern_present": present,
            "search_time_winner": search_winner,
            "end_to_end_time_winner": end_winner,
            "search_comparison_count_winner": search_count_winner,
            "total_comparison_count_winner": total_count_winner,
            "search_time_rank": _rank_groups(search_times),
            "search_comparison_rank": _rank_groups(search_counts),
            "search_comparison_time_rank_inversions": "|".join(
                comparison_time_inversions
            ),
            "search_comparison_time_ranking_differs": bool(
                comparison_time_inversions
            ),
            "search_winner_margin_second_over_first": search_margin,
            "end_to_end_winner_margin_second_over_first": end_margin,
            "search_winners_by_seed": "|".join(seed_winners["search_ns"]),
            "end_to_end_winners_by_seed": "|".join(seed_winners["end_to_end_ns"]),
            "search_seed_winner_consistent": len(set(seed_winners["search_ns"])) == 1,
            "end_to_end_seed_winner_consistent": len(set(seed_winners["end_to_end_ns"])) == 1,
            "search_vs_end_to_end_winner_differs": search_winner != end_winner,
            "comparison_vs_search_time_winner_differs": (
                search_count_winner != search_winner
            ),
            "uncertain_search_result": (
                len(set(seed_winners["search_ns"])) != 1
                or search_margin <= UNCERTAINTY_MARGIN
            ),
            "uncertain_end_to_end_result": (
                len(set(seed_winners["end_to_end_ns"])) != 1
                or end_margin <= UNCERTAINTY_MARGIN
            ),
        }
        selection_map.append(record)

    length_scaling = []
    fixed_m_present = sorted(
        {(int(row["pattern_length"]), bool(row["pattern_present"])) for row in aggregated}
    )
    for m, present in fixed_m_present:
        for algorithm in ALGORITHMS:
            ordered = sorted(
                [
                    row for row in aggregated
                    if row["pattern_length"] == m
                    and row["pattern_present"] is present
                    and row["algorithm"] == algorithm
                ],
                key=lambda row: int(row["text_length"]),
            )
            times = [float(row["search_ns_seed_median_median"]) for row in ordered]
            comparisons = [float(row["search_comparisons_seed_median"]) for row in ordered]
            for index, row in enumerate(ordered):
                previous = ordered[index - 1] if index else None
                length_scaling.append(
                    {
                        "pattern_length": m,
                        "pattern_present": present,
                        "algorithm": algorithm,
                        "text_length": row["text_length"],
                        "search_ns_per_text_character": (
                            float(row["search_ns_seed_median_median"])
                            / int(row["text_length"])
                        ),
                        "search_comparisons_per_text_character": (
                            float(row["search_comparisons_seed_median"])
                            / int(row["text_length"])
                        ),
                        "time_growth_vs_previous_length": (
                            float(row["search_ns_seed_median_median"])
                            / float(previous["search_ns_seed_median_median"])
                            if previous
                            else None
                        ),
                        "comparison_growth_vs_previous_length": (
                            float(row["search_comparisons_seed_median"])
                            / float(previous["search_comparisons_seed_median"])
                            if previous and float(previous["search_comparisons_seed_median"])
                            else None
                        ),
                        "exploratory_log_log_time_slope_all_lengths": _slope(
                            [int(item["text_length"]) for item in ordered], times
                        ),
                        "exploratory_log_log_search_comparison_slope_all_lengths": _slope(
                            [int(item["text_length"]) for item in ordered], comparisons
                        ),
                    }
                )

    pattern_scaling = []
    fixed_n_present = sorted(
        {(int(row["text_length"]), bool(row["pattern_present"])) for row in aggregated}
    )
    for n, present in fixed_n_present:
        for algorithm in ALGORITHMS:
            ordered = sorted(
                [
                    row for row in aggregated
                    if row["text_length"] == n
                    and row["pattern_present"] is present
                    and row["algorithm"] == algorithm
                ],
                key=lambda row: int(row["pattern_length"]),
            )
            for row in ordered:
                pattern_scaling.append(
                    {
                        "text_length": n,
                        "pattern_present": present,
                        "algorithm": algorithm,
                        "pattern_length": row["pattern_length"],
                        "search_ns_seed_median_median": row[
                            "search_ns_seed_median_median"
                        ],
                        "preprocessing_ns_seed_median_median": row[
                            "preprocessing_ns_seed_median_median"
                        ],
                        "end_to_end_ns_seed_median_median": row[
                            "end_to_end_ns_seed_median_median"
                        ],
                        "search_comparisons_seed_median": row[
                            "search_comparisons_seed_median"
                        ],
                        "preprocessing_comparisons_seed_median": row[
                            "preprocessing_comparisons_seed_median"
                        ],
                        "average_shift_distance_seed_median": row[
                            "average_shift_distance_seed_median"
                        ],
                    }
                )
    return seed_rows, aggregated, selection_map, length_scaling, pattern_scaling


def analyze(result_dirs: list[Path], output_root: Path = Path("results")) -> Path:
    result_dirs = [Path(path) for path in result_dirs]
    _, validation = _validate_results(result_dirs)
    raw_rows = [
        row for result_dir in result_dirs for row in _read_csv(result_dir / "raw.csv")
    ]
    seed_rows, aggregated, selection_map, length_scaling, pattern_scaling = _aggregate(
        result_dirs, raw_rows
    )
    output_root.mkdir(parents=True, exist_ok=True)
    output_dir = output_root / (
        "length_analysis_"
        f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_"
        f"{uuid.uuid4().hex[:8]}"
    )
    output_dir.mkdir()
    _write_csv(output_dir / "seed_medians.csv", seed_rows)
    _write_csv(output_dir / "seed_aggregate.csv", aggregated)
    _write_csv(output_dir / "selection_map.csv", selection_map)
    _write_csv(output_dir / "length_scaling.csv", length_scaling)
    _write_csv(output_dir / "pattern_scaling.csv", pattern_scaling)
    all_summary_rows = [
        row for result_dir in result_dirs for row in _read_csv(result_dir / "summary.csv")
    ]
    case_lookup = {
        case["case_id"]: case
        for result_dir in result_dirs
        for case in json.loads((result_dir / "cases.json").read_text(encoding="utf-8"))
    }
    search_summary = [
        row for row in all_summary_rows if row["timing_type"] == "search_ns"
    ]
    iqr_cutoff = quartile(
        [float(row["iqr"]) for row in search_summary if row["iqr"] != ""], 0.95
    )
    variability = []
    for row in search_summary:
        cv = float(row["cv"]) if row["cv"] != "" else None
        iqr = float(row["iqr"]) if row["iqr"] != "" else None
        case = case_lookup[row["case_id"]]
        variability.append(
            {
                "case_id": row["case_id"],
                "text_length": case["text_length"],
                "pattern_length": case["pattern_length"],
                "pattern_present": case["actual_pattern_present"],
                "seed": case["seed"],
                "algorithm": row["algorithm"],
                "search_cv": cv,
                "search_iqr_ns": iqr,
                "high_cv": cv is not None and cv >= 0.20,
                "high_iqr_relative_to_p95": (
                    iqr is not None and iqr_cutoff is not None and iqr >= iqr_cutoff
                ),
            }
        )
    _write_csv(output_dir / "variability.csv", variability)
    findings = {
        **validation,
        "selection_uncertainty_margin_threshold": UNCERTAINTY_MARGIN,
        "selection_uncertainty_is_statistical_significance_test": False,
        "between_seed_cv_definition": (
            "sample standard deviation of the three per-seed repeated-run medians "
            "divided by their arithmetic mean"
        ),
        "rank_tie_policy": (
            "exact ties are joined with '='; pairwise rank inversions require "
            "strictly opposite ordering and exclude tied pairs"
        ),
        "interpretation": (
            "All repeated timing values are summarized within input first. "
            "Across-input summaries use the three per-seed medians; they do not "
            "treat 60 timings as independent input samples."
        ),
        "winner_counts": {
            algorithm: sum(
                algorithm in str(row["search_time_winner"]).split("=")
                for row in selection_map
            )
            for algorithm in ALGORITHMS
        },
        "certain_search_winner_counts": {
            algorithm: sum(
                algorithm in str(row["search_time_winner"]).split("=")
                and not row["uncertain_search_result"]
                for row in selection_map
            )
            for algorithm in ALGORITHMS
        },
        "conditions_with_search_end_to_end_winner_change": sum(
            bool(row["search_vs_end_to_end_winner_differs"]) for row in selection_map
        ),
        "conditions_with_comparison_time_winner_change": sum(
            bool(row["comparison_vs_search_time_winner_differs"])
            for row in selection_map
        ),
        "conditions_with_search_comparison_time_rank_inversion": sum(
            bool(row["search_comparison_time_ranking_differs"])
            for row in selection_map
        ),
        "conditions_with_seed_dependent_search_winner": sum(
            not bool(row["search_seed_winner_consistent"]) for row in selection_map
        ),
        "high_cv_search_groups": sum(bool(row["high_cv"]) for row in variability),
        "search_iqr_p95_ns": iqr_cutoff,
    }
    (output_dir / "validation.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "findings.json").write_text(
        json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"analysis_dir={output_dir}")
    return output_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result_dirs", nargs="+", type=Path)
    parser.add_argument("--output-root", type=Path, default=Path("results"))
    arguments = parser.parse_args()
    analyze(arguments.result_dirs, arguments.output_root)


if __name__ == "__main__":
    main()
