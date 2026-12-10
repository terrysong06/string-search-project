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
from experiments.day10 import _result_dir, _sha256, _write_csv


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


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
    timing_by_case_algo: dict[tuple[str, str], list[float]] = {}
    for row in raw:
        timing_by_case_algo.setdefault((row["case_id"], row["algorithm"]), []).append(
            float(row["end_to_end_ns"])
        )
    count_by_case_algo = {
        (row["case_id"], row["algorithm"]): row for row in counts
    }
    seed_rows: list[dict[str, object]] = []
    for case_id, case in completed.items():
        medians = {
            algorithm: statistics.median(timing_by_case_algo[(case_id, algorithm)])
            for algorithm in ("naive", "kmp", "boyer_moore_both")
        }
        naive = medians["naive"]
        for algorithm, median in medians.items():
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
                    "end_to_end_median_ns": median,
                    "paired_speedup_vs_naive": naive / median if median else "",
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
        paired = [float(row["paired_speedup_vs_naive"]) for row in values]
        naive_values = [
            float(row["end_to_end_median_ns"])
            for row in seed_rows
            if all(str(row[field]) == key[index] for index, field in enumerate(key_fields[:-1]))
            and row["algorithm"] == "naive"
        ]
        aggregate.append(
            {
                **dict(zip(key_fields, key)),
                "seed_count": len(values),
                "end_to_end_median_of_seed_medians_ns": statistics.median(medians),
                "end_to_end_seed_mean_ns": statistics.fmean(medians),
                "end_to_end_seed_sample_stddev_ns": statistics.stdev(medians) if len(medians) >= 2 else "",
                "paired_speedup_median": statistics.median(paired),
                "ratio_of_aggregate_medians_vs_naive": (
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
