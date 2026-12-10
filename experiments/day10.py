"""Reproducible DAY 10 preprocessing, memory, reuse, and alphabet experiments."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import gc
import hashlib
import itertools
import json
import math
import platform
from pathlib import Path
import random
import statistics
import sys
import time
import tracemalloc
from typing import Callable, Iterable, Sequence
import uuid

from experiments.benchmark import _collect_counts, run_benchmark
from experiments.benchmark_stats import summarize_values
from experiments.datasets import DatasetCase, independent_positions
from src.boyer_moore import (
    BoyerMoorePreprocessing,
    boyer_moore_search,
    boyer_moore_search_with_preprocessing,
    boyer_moore_search_with_stats,
    preprocess_boyer_moore,
    preprocess_boyer_moore_with_comparisons,
)
from src.kmp import (
    compute_lps,
    compute_lps_with_comparisons,
    kmp_search,
    kmp_search_with_lps,
    kmp_search_with_lps_and_comparisons,
)
from src.naive import naive_search, naive_search_with_comparisons


ALGORITHMS = ("naive", "kmp", "boyer_moore_both")
STAGE_A_LENGTHS = (5, 10, 50, 100, 1_000, 10_000)
PREPROCESS_SEEDS = (42, 123, 2026)
MEMORY_SCENARIOS = (
    "random_present",
    "random_absent",
    "repeated_full_match",
    "repeated_last_character_mismatch",
    "periodic_present",
)


def _sha256(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _write_csv(
    path: Path, fields: Sequence[str], rows: Sequence[dict[str, object]]
) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def _read_config(path: str | Path) -> dict[str, object]:
    with Path(path).open(encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, dict):
        raise ValueError("configuration root must be a JSON object")
    return config


def _result_dir(root: str | Path, label: str) -> Path:
    started = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = Path(root)
    base.mkdir(parents=True, exist_ok=True)
    while True:
        result = base / f"{label}_{started}_{uuid.uuid4().hex[:8]}"
        try:
            result.mkdir()
            return result
        except FileExistsError:
            continue


def _source_provenance(config_path: Path, source_files: Iterable[str]) -> dict[str, object]:
    root = Path(__file__).resolve().parents[1]
    return {
        "commit": _git("rev-parse", "HEAD"),
        "working_tree_status_at_start": _git("status", "--porcelain"),
        "source_sha256": {
            path: _sha256((root / path).read_bytes()) for path in source_files
        },
        "configuration_file": str(config_path.resolve()),
        "configuration_sha256": _sha256(config_path.read_bytes()),
        "python_version": sys.version,
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "timer": {
            "function": "time.perf_counter_ns",
            "resolution_seconds": time.get_clock_info("perf_counter").resolution,
        },
    }


def _git(*args: str) -> str | None:
    import subprocess

    try:
        return subprocess.check_output(
            ["git", *args], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _write_metadata(
    directory: Path,
    config: dict[str, object],
    config_path: Path,
    source_files: Iterable[str],
    extra: dict[str, object],
) -> None:
    metadata = {
        "run_id": directory.name,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "configuration": config,
        "warmups": config.get("warmups"),
        "repetitions": config.get("repetitions"),
        "provenance": _source_provenance(config_path, source_files),
        **extra,
    }
    (directory / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _pattern_cases() -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for length in STAGE_A_LENGTHS:
        for alphabet_size in (4, 26):
            alphabet = tuple(chr(0x100 + i) for i in range(alphabet_size))
            for seed in PREPROCESS_SEEDS:
                rng = random.Random(seed)
                pattern = "".join(rng.choice(alphabet) for _ in range(length))
                cases.append(
                    {
                        "case_id": f"random_a{alphabet_size}_s{seed}_m{length}",
                        "pattern_type": "uniform_random",
                        "configured_alphabet_size": alphabet_size,
                        "seed": seed,
                        "pattern_length": length,
                        "pattern": pattern,
                    }
                )
        cases.extend(
            (
                {
                    "case_id": f"repeated_m{length}",
                    "pattern_type": "same_character_repeated",
                    "configured_alphabet_size": 1,
                    "seed": None,
                    "pattern_length": length,
                    "pattern": "A" * length,
                },
                {
                    "case_id": f"periodic_ab_m{length}",
                    "pattern_type": "AB_periodic",
                    "configured_alphabet_size": 2,
                    "seed": None,
                    "pattern_length": length,
                    "pattern": ("AB" * ((length + 1) // 2))[:length],
                },
            )
        )
    for case in cases:
        pattern = str(case.pop("pattern"))
        case["pattern_sha256"] = _sha256(pattern)
        case["actual_alphabet_size"] = len(set(pattern))
        case["pattern_bytes_utf8"] = len(pattern.encode("utf-8"))
        case["pattern"] = pattern
    return cases


def _preprocess(algorithm: str, pattern: str) -> object | None:
    if algorithm == "naive":
        return None
    if algorithm == "kmp":
        return compute_lps(pattern)
    return preprocess_boyer_moore(pattern)


def _preprocess_with_comparisons(algorithm: str, pattern: str) -> tuple[object | None, int]:
    if algorithm == "naive":
        return None, 0
    if algorithm == "kmp":
        table, count = compute_lps_with_comparisons(pattern)
        return table, count
    table, count = preprocess_boyer_moore_with_comparisons(pattern)
    return table, count


def _table_metrics(algorithm: str, table: object | None) -> tuple[int, int]:
    if table is None:
        return 0, 0
    if algorithm == "kmp":
        assert isinstance(table, list)
        return len(table), sys.getsizeof(table)
    assert isinstance(table, BoyerMoorePreprocessing)
    entries = len(table.bad_character) + len(table.good_suffix)
    backing_dicts = [
        referent
        for referent in gc.get_referents(table.bad_character)
        if isinstance(referent, dict)
    ]
    if len(backing_dicts) != 1:
        raise RuntimeError("could not inspect the Boyer-Moore mapping backing dict")
    container_bytes = (
        sys.getsizeof(table)
        + sys.getsizeof(table.bad_character)
        + sys.getsizeof(backing_dicts[0])
        + sys.getsizeof(table.good_suffix)
    )
    return entries, container_bytes


def run_preprocessing(
    config_path: str | Path = "configs/preprocessing_experiment.json",
    output_root: str | Path = "results/preprocessing",
) -> Path:
    started_ns = time.perf_counter_ns()
    started_utc = datetime.now(timezone.utc).isoformat()
    config_path = Path(config_path)
    config = _read_config(config_path)
    warmups = int(config["warmups"])
    repetitions = int(config["repetitions"])
    cases = _pattern_cases()
    directory = _result_dir(output_root, str(config["name"]))
    raw: list[dict[str, object]] = []
    counts: list[dict[str, object]] = []
    case_records: list[dict[str, object]] = []
    for case in cases:
        pattern = str(case["pattern"])
        case_records.append({key: value for key, value in case.items() if key != "pattern"})
        length = len(pattern)
        batch_size = min(1_000, max(1, math.ceil(5_000 / length)))
        for algorithm in ALGORITHMS:
            if algorithm == "naive":
                entries, shallow_bytes, comparisons = 0, 0, 0
            else:
                table, comparisons = _preprocess_with_comparisons(algorithm, pattern)
                entries, shallow_bytes = _table_metrics(algorithm, table)
                del table
            counts.append(
                {
                    "case_id": case["case_id"],
                    "algorithm": algorithm,
                    "pattern_length": length,
                    "configured_alphabet_size": case["configured_alphabet_size"],
                    "actual_alphabet_size": case["actual_alphabet_size"],
                    "preprocessing_comparisons": comparisons,
                    "table_entries": entries,
                    "table_container_bytes": shallow_bytes,
                }
            )
            if algorithm == "naive":
                for iteration in range(1, repetitions + 1):
                    raw.append(
                        {
                            "case_id": case["case_id"],
                            "algorithm": algorithm,
                            "iteration": iteration,
                            "preprocessing_ns": 0,
                            "batch_size": 0,
                            "ns_per_preprocessing": 0,
                            "timer_used": False,
                        }
                    )
                continue
            for _ in range(warmups):
                for _ in range(batch_size):
                    discard = _preprocess(algorithm, pattern)
                    del discard
            for iteration in range(1, repetitions + 1):
                started = time.perf_counter_ns()
                for _ in range(batch_size):
                    discard = _preprocess(algorithm, pattern)
                    del discard
                elapsed = time.perf_counter_ns() - started
                raw.append(
                    {
                        "case_id": case["case_id"],
                        "algorithm": algorithm,
                        "iteration": iteration,
                        "preprocessing_ns": elapsed,
                        "batch_size": batch_size,
                        "ns_per_preprocessing": elapsed / batch_size,
                        "timer_used": True,
                    }
                )
    _write_csv(
        directory / "raw.csv",
        ("case_id", "algorithm", "iteration", "preprocessing_ns", "batch_size", "ns_per_preprocessing", "timer_used"),
        raw,
    )
    _write_csv(
        directory / "counts.csv",
        ("case_id", "algorithm", "pattern_length", "configured_alphabet_size", "actual_alphabet_size", "preprocessing_comparisons", "table_entries", "table_container_bytes"),
        counts,
    )
    summary = _summary_rows(
        raw,
        ("case_id", "algorithm"),
        {"preprocessing_ns": "ns_per_preprocessing"},
    )
    _write_csv(directory / "summary.csv", _summary_fields(), summary)
    (directory / "cases.json").write_text(
        json.dumps(case_records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    _write_metadata(
        directory,
        config,
        config_path,
        ("experiments/day10.py", "src/kmp.py", "src/boyer_moore.py", "src/naive.py"),
        {
            "stage": "A",
            "started_at_utc": started_utc,
            "runner_elapsed_seconds": (time.perf_counter_ns() - started_ns) / 1e9,
            "case_count": len(cases),
            "raw_measurement_rows": len(raw),
            "count_rows": len(counts),
            "warmup_repetitions_are_batched": True,
            "batch_target_minimum_ns": 5_000,
            "batch_rule": "min(1000, max(1, ceil(5000 / pattern_length)))",
            "naive_preprocessing": "structural zero; timer not called",
            "table_container_bytes_note": "sum of table/container sys.getsizeof values; excludes referenced integer and character objects; tracemalloc is the allocation measure",
        },
    )
    return directory


def _summary_fields() -> tuple[str, ...]:
    return (
        "group_key",
        "algorithm",
        "metric",
        "sample_count",
        "mean",
        "median",
        "sample_stddev",
        "minimum",
        "maximum",
        "q1",
        "q3",
        "iqr",
        "cv",
    )


def _summary_rows(
    rows: Sequence[dict[str, object]],
    group_fields: Sequence[str],
    metrics: dict[str, str],
) -> list[dict[str, object]]:
    groups: dict[tuple[object, ...], list[dict[str, object]]] = {}
    for row in rows:
        key = tuple(row[field] for field in group_fields)
        groups.setdefault(key, []).append(row)
    output: list[dict[str, object]] = []
    for key, values in sorted(groups.items(), key=lambda item: tuple(map(str, item[0]))):
        for metric, field in metrics.items():
            record: dict[str, object] = {
                "group_key": "|".join(map(str, key)),
                "algorithm": key[-1] if len(key) > 1 else "",
                "metric": metric,
            }
            record.update(summarize_values(float(row[field]) for row in values))
            output.append(record)
    return output


def _memory_measure(function: Callable[[], object]) -> tuple[object, int, int]:
    was_tracing = tracemalloc.is_tracing()
    if was_tracing:
        raise RuntimeError("tracemalloc was already active before memory trial")
    gc.collect()
    tracemalloc.start(1)
    try:
        baseline, _ = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        result = function()
        retained, peak = tracemalloc.get_traced_memory()
        return result, max(0, retained - baseline), max(0, peak - baseline)
    finally:
        tracemalloc.stop()
        if tracemalloc.is_tracing():
            raise RuntimeError("tracemalloc state was not restored")


def _random_alphabet(alphabet_size: int) -> tuple[str, ...]:
    return tuple(chr(0x100 + i) for i in range(alphabet_size))


def _find_positions(text: str, pattern: str) -> list[int]:
    if pattern == "":
        return list(range(len(text) + 1))
    result: list[int] = []
    position = text.find(pattern)
    while position != -1:
        result.append(position)
        position = text.find(pattern, position + 1)
    return result


def _scenario(
    text_length: int, pattern_length: int, kind: str, seed: int = 42
) -> tuple[str, str, int]:
    if kind in ("random_present", "random_absent"):
        alphabet = _random_alphabet(26)
        text_rng = random.Random(seed)
        text = "".join(text_rng.choice(alphabet) for _ in range(text_length))
        if kind == "random_present":
            start = random.Random(seed + 1).randrange(text_length - pattern_length + 1)
            pattern = text[start : start + pattern_length]
        else:
            rng = random.Random(seed + 2)
            pattern = ""
            for _ in range(1_000):
                candidate = "".join(rng.choice(alphabet) for _ in range(pattern_length))
                if text.find(candidate) < 0:
                    pattern = candidate
                    break
            if not pattern:
                raise RuntimeError("could not produce a same-alphabet absent pattern")
        return text, pattern, 26
    if kind == "repeated_full_match":
        return "A" * text_length, "A" * pattern_length, 1
    if kind == "repeated_last_character_mismatch":
        return "A" * text_length, "A" * max(0, pattern_length - 1) + "B", 1
    if kind == "periodic_present":
        return ("AB" * ((text_length + 1) // 2))[:text_length], (
            "AB" * ((pattern_length + 1) // 2)
        )[:pattern_length], 2
    raise ValueError(f"unsupported scenario: {kind}")


def _make_memory_case_records(config: dict[str, object]) -> list[dict[str, object]]:
    result = []
    for n in config["search_text_lengths"]:
        for m in config["search_pattern_lengths"]:
            for kind in MEMORY_SCENARIOS:
                text, pattern, alphabet_size = _scenario(int(n), int(m), kind)
                matches = independent_positions(text, pattern)
                result.append(
                    {
                        "case_id": f"{kind}_n{n}_m{m}",
                        "input_type": kind,
                        "text_length": n,
                        "pattern_length": m,
                        "configured_alphabet_size": alphabet_size,
                        "actual_text_alphabet_size": len(set(text)),
                        "actual_pattern_alphabet_size": len(set(pattern)),
                        "seed": 42 if kind.startswith("random") else None,
                        "text_sha256": _sha256(text),
                        "pattern_sha256": _sha256(pattern),
                        "match_count": len(matches),
                        "text": text,
                        "pattern": pattern,
                        "expected": matches,
                    }
                )
    return result


def run_memory(
    config_path: str | Path = "configs/memory_experiment.json",
    output_root: str | Path = "results/memory",
) -> Path:
    started_ns = time.perf_counter_ns()
    started_utc = datetime.now(timezone.utc).isoformat()
    config_path = Path(config_path)
    config = _read_config(config_path)
    patterns = _pattern_cases()
    memory_cases = _make_memory_case_records(config)
    result_dir = _result_dir(output_root, str(config["name"]))
    raw: list[dict[str, object]] = []
    case_records: list[dict[str, object]] = []
    memory_repetitions = int(config["memory_repetitions"])

    for case in patterns:
        pattern = str(case["pattern"])
        for algorithm in ALGORITHMS:
            for repetition in range(1, memory_repetitions + 1):
                gc_state_before = gc.isenabled()
                if algorithm == "naive":
                    retained, peak, entries = 0, 0, 0
                else:
                    table, retained, peak = _memory_measure(
                        lambda: _preprocess(algorithm, pattern)
                    )
                    entries, _ = _table_metrics(algorithm, table)
                    del table
                raw.append(
                    {
                        "phase": "preprocessing",
                        "case_id": case["case_id"],
                        "algorithm": algorithm,
                        "repetition": repetition,
                        "retained_additional_bytes": retained,
                        "peak_additional_bytes": peak,
                        "result_list_bytes": 0,
                        "table_entries": entries,
                        "gc_enabled_before": gc_state_before,
                        "gc_enabled_after": gc.isenabled(),
                        "tracemalloc_restored": not tracemalloc.is_tracing(),
                    }
                )
        case_records.append(
            {
                key: value
                for key, value in case.items()
                if key != "pattern"
            }
        )

    for case in memory_cases:
        text = str(case["text"])
        pattern = str(case["pattern"])
        expected = case["expected"]
        case_records.append({key: value for key, value in case.items() if key not in ("text", "pattern", "expected")})
        for algorithm in ALGORITHMS:
            for repetition in range(1, memory_repetitions + 1):
                gc_state_before = gc.isenabled()
                table = _preprocess(algorithm, pattern)
                if algorithm == "naive":
                    search_call = lambda: naive_search(text, pattern)
                    full_call = lambda: naive_search(text, pattern)
                elif algorithm == "kmp":
                    assert isinstance(table, list)
                    search_call = lambda: kmp_search_with_lps(text, pattern, table)
                    full_call = lambda: kmp_search(text, pattern)
                else:
                    assert isinstance(table, BoyerMoorePreprocessing)
                    search_call = lambda: boyer_moore_search_with_preprocessing(
                        text, pattern, table, mode="both", experiment_mode="default"
                    )
                    full_call = lambda: boyer_moore_search(
                        text, pattern, mode="both", experiment_mode="default"
                    )
                for phase, function in (("preprocessed_search", search_call), ("whole_execution", full_call)):
                    result, retained, peak = _memory_measure(function)
                    if result != expected:
                        raise AssertionError(
                            f"{algorithm} {phase} result differs from independent oracle"
                        )
                    raw.append(
                        {
                            "phase": phase,
                            "case_id": case["case_id"],
                            "algorithm": algorithm,
                            "repetition": repetition,
                            "retained_additional_bytes": retained,
                            "peak_additional_bytes": peak,
                            "result_list_bytes": retained,
                            "table_entries": _table_metrics(algorithm, table)[0],
                            "gc_enabled_before": gc_state_before,
                            "gc_enabled_after": gc.isenabled(),
                            "tracemalloc_restored": not tracemalloc.is_tracing(),
                        }
                    )
                    del result
                del table
                gc.collect()
    _write_csv(
        result_dir / "memory_raw.csv",
        ("phase", "case_id", "algorithm", "repetition", "retained_additional_bytes", "peak_additional_bytes", "result_list_bytes", "table_entries", "gc_enabled_before", "gc_enabled_after", "tracemalloc_restored"),
        raw,
    )
    summary = _summary_rows(
        raw,
        ("phase", "case_id", "algorithm"),
        {
            "retained_additional_bytes": "retained_additional_bytes",
            "peak_additional_bytes": "peak_additional_bytes",
            "result_list_bytes": "result_list_bytes",
        },
    )
    _write_csv(result_dir / "memory_summary.csv", _summary_fields(), summary)
    (result_dir / "cases.json").write_text(
        json.dumps(case_records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    _write_metadata(
        result_dir,
        config,
        config_path,
        ("experiments/day10.py", "src/kmp.py", "src/boyer_moore.py", "src/naive.py"),
        {
            "stage": "B",
            "started_at_utc": started_utc,
            "runner_elapsed_seconds": (time.perf_counter_ns() - started_ns) / 1e9,
            "preprocessing_pattern_count": len(patterns),
            "search_case_count": len(memory_cases),
            "raw_measurement_rows": len(raw),
            "memory_repetitions_per_condition": memory_repetitions,
            "gc_policy": "gc.collect() before each trial; GC enabled state is preserved and recorded",
            "tracemalloc_policy": "start(1) immediately before allocation phase, baseline current bytes, reset_peak, stop in finally",
            "measurement_scope": "additional traced Python allocations; excludes inputs created before tracing; not process RSS",
            "timing_separation": "no time measurements are performed by this runner",
            "independent_oracle": "input generation and expected positions are computed before tracing",
        },
    )
    return result_dir


def _make_reuse_case(
    n: int, m: int, kind: str, seed: int, text_count: int
) -> dict[str, object]:
    if kind in ("random26_present", "random26_absent", "random4_present", "random4_absent"):
        alphabet_size = 26 if "26" in kind else 4
        alphabet = _random_alphabet(alphabet_size)
        texts: list[str] = []
        for index in range(text_count):
            rng = random.Random(seed + index)
            texts.append("".join(rng.choice(alphabet) for _ in range(n)))
        present = kind.endswith("present")
        if present:
            pattern_rng = random.Random(seed + 1_000_000)
            pattern_start = pattern_rng.randrange(n - m + 1)
            pattern = texts[0][pattern_start : pattern_start + m]
            updated = []
            for index, text in enumerate(texts):
                start = random.Random(seed + index + 2_000_000).randrange(n - m + 1)
                updated.append(text[:start] + pattern + text[start + m :])
            texts = updated
        else:
            pattern_rng = random.Random(seed + 3_000_000)
            pattern = ""
            for _ in range(1_000):
                candidate = "".join(pattern_rng.choice(alphabet) for _ in range(m))
                if all(text.find(candidate) < 0 for text in texts):
                    pattern = candidate
                    break
            if not pattern:
                raise RuntimeError(
                    f"same-alphabet absence search failed: {kind}, n={n}, m={m}, seed={seed}"
                )
        configured_alpha = alphabet_size
        duplicate_texts = False
    elif kind == "repeated_full_match":
        text = "A" * n
        pattern = "A" * m
        texts = [text] * text_count
        configured_alpha = 1
        duplicate_texts = True
    elif kind == "repeated_last_character_mismatch":
        text = "A" * n
        pattern = "A" * (m - 1) + "B"
        texts = [text] * text_count
        configured_alpha = 1
        duplicate_texts = True
    elif kind in ("periodic_present", "periodic_absent"):
        text = ("AB" * ((n + 1) // 2))[:n]
        texts = [text] * text_count
        pattern = ("AB" * ((m + 1) // 2))[:m] if kind.endswith("present") else "A" * m
        configured_alpha = 2
        duplicate_texts = True
    else:
        raise ValueError(f"unsupported repeated search input type: {kind}")
    expected = [_find_positions(text, pattern) for text in texts]
    if kind.endswith("present") or kind == "repeated_full_match":
        if not all(positions for positions in expected):
            raise AssertionError(f"presence condition failed for {kind}")
    else:
        if any(expected):
            raise AssertionError(f"absence condition failed for {kind}")
    return {
        "case_id": f"{kind}_n{n}_m{m}_s{seed}",
        "input_type": kind,
        "text_length": n,
        "pattern_length": m,
        "configured_alphabet_size": configured_alpha,
        "actual_text_alphabet_sizes": [len(set(text)) for text in texts],
        "actual_pattern_alphabet_size": len(set(pattern)),
        "seed": seed,
        "text_count": text_count,
        "duplicate_text_list": duplicate_texts,
        "text_sha256s": [_sha256(text) for text in texts],
        "text_list_sha256": _sha256("".join(_sha256(text) for text in texts)),
        "pattern_sha256": _sha256(pattern),
        "match_counts": [len(positions) for positions in expected],
        "texts": texts,
        "pattern": pattern,
        "expected": expected,
    }


def _run_reuse_strategy(
    strategy: str,
    texts: Sequence[str],
    pattern: str,
    expected: Sequence[list[int]],
) -> tuple[int, int, int, int]:
    started_total = time.perf_counter_ns()
    preprocessing_ns = 0
    first_preprocessing_ns = 0
    search_ns = 0
    retained_table: object | None = None
    if strategy in ("kmp_reuse", "bm_reuse"):
        start = time.perf_counter_ns()
        retained_table = (
            compute_lps(pattern)
            if strategy == "kmp_reuse"
            else preprocess_boyer_moore(pattern)
        )
        first_preprocessing_ns = time.perf_counter_ns() - start
        preprocessing_ns += first_preprocessing_ns
    table_snapshot = _table_fingerprint(strategy, retained_table)
    for index, text in enumerate(texts):
        table = retained_table
        if strategy in ("kmp_each", "bm_each"):
            start = time.perf_counter_ns()
            table = (
                compute_lps(pattern)
                if strategy == "kmp_each"
                else preprocess_boyer_moore(pattern)
            )
            elapsed = time.perf_counter_ns() - start
            preprocessing_ns += elapsed
            if index == 0:
                first_preprocessing_ns = elapsed
        start = time.perf_counter_ns()
        if strategy == "naive":
            result = naive_search(text, pattern)
        elif strategy.startswith("kmp"):
            assert isinstance(table, list)
            result = kmp_search_with_lps(text, pattern, table)
        else:
            assert isinstance(table, BoyerMoorePreprocessing)
            result = boyer_moore_search_with_preprocessing(
                text, pattern, table, mode="both", experiment_mode="default"
            )
        search_ns += time.perf_counter_ns() - start
        if result != expected[index]:
            raise AssertionError(f"{strategy} result differs from independent oracle")
        del result
        if strategy in ("kmp_each", "bm_each"):
            del table
    if _table_fingerprint(strategy, retained_table) != table_snapshot:
        raise AssertionError("reused preprocessing table was modified by search")
    total_ns = time.perf_counter_ns() - started_total
    del retained_table
    return total_ns, first_preprocessing_ns, preprocessing_ns, search_ns


def _table_fingerprint(strategy: str, table: object | None) -> str | None:
    if table is None:
        return None
    if strategy.startswith("kmp"):
        assert isinstance(table, list)
        return _sha256(json.dumps(table, separators=(",", ":")))
    assert isinstance(table, BoyerMoorePreprocessing)
    return _sha256(
        json.dumps(
            {
                "pattern": table.pattern,
                "bad_character": sorted(table.bad_character.items()),
                "good_suffix": table.good_suffix,
            },
            separators=(",", ":"),
        )
    )


def _reuse_counts(
    case: dict[str, object], r: int, strategies: Sequence[str]
) -> list[dict[str, object]]:
    texts = case["texts"][:r]
    expected = case["expected"][:r]
    pattern = str(case["pattern"])
    rows = []
    for strategy in strategies:
        preprocessing_count = (
            r if strategy in ("kmp_each", "bm_each") else
            1 if strategy in ("kmp_reuse", "bm_reuse") else 0
        )
        preprocessing_comparisons = 0
        search_comparisons = 0
        matches = 0
        shift_count = 0
        total_shift = 0
        for text_index, (text, positions) in enumerate(zip(texts, expected)):
            matches += len(positions)
            if strategy == "naive":
                _, comparisons = naive_search_with_comparisons(text, pattern)
            elif strategy.startswith("kmp"):
                lps, comparisons = compute_lps_with_comparisons(pattern)
                _, search_count = kmp_search_with_lps_and_comparisons(text, pattern, lps)
                search_comparisons += search_count
                if strategy == "kmp_each" or text_index == 0:
                    preprocessing_comparisons += comparisons
                del lps
                continue
            else:
                table, comparisons = preprocess_boyer_moore_with_comparisons(pattern)
                _, stats = boyer_moore_search_with_stats(
                    text, pattern, preprocessing=table, mode="both", experiment_mode="default"
                )
                search_comparisons += stats.search_comparisons
                shift_count += stats.pattern_shifts
                total_shift += stats.total_shift_distance
                if strategy == "bm_each" or text_index == 0:
                    preprocessing_comparisons += comparisons
                del table
                continue
            search_comparisons += comparisons
        rows.append(
            {
                "condition_id": f"{case['case_id']}_R{r}",
                "strategy": strategy,
                "search_count": r,
                "preprocessing_count": preprocessing_count,
                "preprocessing_comparisons": preprocessing_comparisons,
                "search_comparisons": search_comparisons,
                "total_comparisons": preprocessing_comparisons + search_comparisons,
                "actual_match_count": matches,
                "bm_pattern_shifts": shift_count,
                "bm_total_shift_distance": total_shift,
                "bm_average_shift_distance": total_shift / shift_count if shift_count else "",
            }
        )
    return rows


def run_reuse(
    config_path: str | Path = "configs/reuse_experiment.json",
    output_root: str | Path = "results/reuse",
) -> Path:
    started_ns = time.perf_counter_ns()
    started_utc = datetime.now(timezone.utc).isoformat()
    config_path = Path(config_path)
    config = _read_config(config_path)
    result_dir = _result_dir(output_root, str(config["name"]))
    raw: list[dict[str, object]] = []
    count_rows: list[dict[str, object]] = []
    case_records: list[dict[str, object]] = []
    skipped: list[dict[str, object]] = []
    strategies = ("naive", "kmp_each", "kmp_reuse", "bm_each", "bm_reuse")
    r_values = [int(value) for value in config["search_counts"]]
    max_batch_seconds = float(config["max_projected_condition_seconds"])
    rng = random.Random(int(config["order_seed"]))
    groups: list[dict[str, object]] = []
    generation_failures: list[dict[str, object]] = []
    for n in config["text_lengths"]:
        for m in config["pattern_lengths"]:
            for kind in config["input_types"]:
                try:
                    groups.append(_make_reuse_case(
                        int(n), int(m), str(kind), int(config["data_seed"]),
                        int(config["max_text_list_length"]),
                    ))
                except RuntimeError as error:
                    failure_id = f"{kind}_n{n}_m{m}_s{config['data_seed']}"
                    generation_failures.append(
                        {
                            "case_id": failure_id,
                            "input_type": kind,
                            "text_length": n,
                            "pattern_length": m,
                            "status": "not_run_generation_failed",
                            "reason": str(error),
                        }
                    )
    for failure in generation_failures:
        case_records.append(failure)
        for r in r_values:
            skipped.append(
                {
                    "case_id": f"{failure['case_id']}_R{r}",
                    "search_count": r,
                    "status": "not_run_generation_failed",
                    "projected_seconds": "",
                    "budget_seconds": max_batch_seconds,
                    "reason": failure["reason"],
                }
            )
    for case in groups:
        case_records.append({key: value for key, value in case.items() if key not in ("texts", "pattern", "expected")})
        previous_r1_medians: dict[str, float] | None = None
        for r in r_values:
            projected = None
            if r != r_values[0] and previous_r1_medians is not None:
                base = sum(previous_r1_medians.values())
                projected = base * r * (int(config["warmups"]) + int(config["repetitions"]))
                if projected / 1e9 > max_batch_seconds:
                    skipped.append(
                        {
                            "case_id": f"{case['case_id']}_R{r}",
                            "search_count": r,
                            "status": "not_run_budget",
                            "projected_seconds": projected / 1e9,
                            "budget_seconds": max_batch_seconds,
                            "reason": "R=1 measured batch medians projected above the predeclared per-condition time budget",
                        }
                    )
                    continue
            measurement_rows: list[dict[str, object]] = []
            for _warmup in range(int(config["warmups"])):
                ordered = list(strategies)
                rng.shuffle(ordered)
                for strategy in ordered:
                    _run_reuse_strategy(
                        strategy, case["texts"][:r], str(case["pattern"]), case["expected"][:r]
                    )
            for iteration in range(1, int(config["repetitions"]) + 1):
                ordered = list(strategies)
                rng.shuffle(ordered)
                for strategy in ordered:
                    total_ns, first_preprocessing_ns, preprocessing_ns, search_ns = _run_reuse_strategy(
                        strategy, case["texts"][:r], str(case["pattern"]), case["expected"][:r]
                    )
                    measurement_rows.append(
                        {
                            "case_id": case["case_id"],
                            "condition_id": f"{case['case_id']}_R{r}",
                            "input_type": case["input_type"],
                            "text_length": case["text_length"],
                            "pattern_length": case["pattern_length"],
                            "configured_alphabet_size": case["configured_alphabet_size"],
                            "actual_pattern_alphabet_size": case["actual_pattern_alphabet_size"],
                            "search_count": r,
                            "iteration": iteration,
                            "strategy": strategy,
                            "preprocessing_ns": preprocessing_ns,
                            "first_preprocessing_ns": first_preprocessing_ns,
                            "preprocessed_search_ns": search_ns,
                            "total_execution_ns": total_ns,
                            "amortized_total_ns_per_search": total_ns / r,
                            "execution_order": ">".join(ordered),
                        }
                    )
            raw.extend(measurement_rows)
            count_rows.extend(_reuse_counts(case, r, strategies))
            if r == r_values[0]:
                previous_r1_medians = {}
                for strategy in strategies:
                    samples = [
                        float(row["total_execution_ns"])
                        for row in measurement_rows
                        if row["strategy"] == strategy
                    ]
                    previous_r1_medians[strategy] = float(statistics.median(samples))

    raw_fields = (
        "case_id", "condition_id", "input_type", "text_length", "pattern_length",
        "configured_alphabet_size", "actual_pattern_alphabet_size", "search_count",
        "iteration", "strategy", "preprocessing_ns", "first_preprocessing_ns",
        "preprocessed_search_ns", "total_execution_ns",
        "amortized_total_ns_per_search", "execution_order",
    )
    _write_csv(result_dir / "raw.csv", raw_fields, raw)
    _write_csv(
        result_dir / "counts.csv",
        tuple(count_rows[0].keys()) if count_rows else (
            "condition_id", "strategy", "search_count", "preprocessing_count",
            "preprocessing_comparisons", "search_comparisons", "total_comparisons",
            "actual_match_count", "bm_pattern_shifts", "bm_total_shift_distance",
            "bm_average_shift_distance",
        ),
        count_rows,
    )
    summary = _summary_rows(
        raw,
        ("condition_id", "strategy"),
        {
            "preprocessing_ns": "preprocessing_ns",
            "preprocessed_search_ns": "preprocessed_search_ns",
            "total_execution_ns": "total_execution_ns",
            "amortized_total_ns_per_search": "amortized_total_ns_per_search",
        },
    )
    _write_csv(result_dir / "summary.csv", _summary_fields(), summary)
    _write_csv(
        result_dir / "unrun.csv",
        ("case_id", "search_count", "status", "projected_seconds", "budget_seconds", "reason"),
        skipped,
    )
    (result_dir / "cases.json").write_text(
        json.dumps(case_records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    _write_metadata(
        result_dir,
        config,
        config_path,
        ("experiments/day10.py", "src/kmp.py", "src/boyer_moore.py", "src/naive.py"),
        {
            "stage": "C",
            "started_at_utc": started_utc,
            "runner_elapsed_seconds": (time.perf_counter_ns() - started_ns) / 1e9,
            "input_group_count": len(groups),
            "generation_failure_count": len(generation_failures),
            "raw_rows": len(raw),
            "count_rows": len(count_rows),
            "unrun_conditions": len(skipped),
            "unit": "one complete R-text search batch per timing sample",
            "warmups": config["warmups"],
            "repetitions": config["repetitions"],
            "predeclared_budget_seconds_per_condition": max_batch_seconds,
            "budget_projection": "sum of strategy R=1 total medians times target R times (warmups + repetitions)",
            "random_text_lists_are_independent": True,
            "repetitive_lists_are_duplicate_text_references": "case metadata flags this explicitly",
        },
    )
    return result_dir


def _alphabet_case(
    n: int, m: int, alphabet_size: int, seed: int, present: bool
) -> tuple[DatasetCase | None, dict[str, object]]:
    alphabet = _random_alphabet(alphabet_size)
    rng = random.Random(seed)
    text = "".join(rng.choice(alphabet) for _ in range(n))
    text_hash = _sha256(text)
    record: dict[str, object] = {
        "n": n,
        "m": m,
        "configured_alphabet_size": alphabet_size,
        "seed": seed,
        "requested_pattern_present": present,
        "text_sha256": text_hash,
        "actual_text_alphabet_size": len(set(text)),
        "status": "pending",
        "generation_method": "shared DAY 7 code-point alphabet; random.Random(seed)",
    }
    if present:
        start = rng.randrange(n - m + 1)
        pattern = text[start : start + m]
        generation_status = "generated_present_substring"
        guarantee = "selected_from_unchanged_shared_text"
        attempts = 1
    else:
        possible_count = alphabet_size**m
        observed: set[str] | None = None
        if possible_count <= 100_000:
            observed = {text[index : index + m] for index in range(n - m + 1)}
            if len(observed) == possible_count:
                record.update(
                    {
                        "status": "not_run_all_patterns_verified_present",
                        "generation_status": "all_possible_patterns_verified_present",
                        "possible_pattern_count": possible_count,
                        "observed_distinct_window_count": len(observed),
                        "absence_search_attempts": 0,
                    }
                )
                return None, record
        pattern = ""
        absence_rng = random.Random(seed + 1_000_000 + m)
        attempts = 0
        for attempts in range(1, 1_001):
            candidate = "".join(absence_rng.choice(alphabet) for _ in range(m))
            is_absent = (
                candidate not in observed
                if observed is not None
                else text.find(candidate) < 0
            )
            if is_absent:
                pattern = candidate
                break
        generation_status = "generated_absent_by_limited_candidate_search"
        if not pattern:
            if observed is not None:
                pattern = next(
                    (
                        "".join(chars)
                        for chars in itertools.product(alphabet, repeat=m)
                        if "".join(chars) not in observed
                    ),
                    "",
                )
                if pattern:
                    generation_status = "generated_absent_by_full_candidate_enumeration"
            if not pattern:
                record.update(
                    {
                        "status": "not_run_limited_search_failed",
                        "generation_status": "limited_candidate_search_failed_not_proof",
                        "possible_pattern_count": possible_count,
                        "absence_search_attempts": 1_000,
                    }
                )
                return None, record
        guarantee = "independent_same_alphabet_absence_check"
    matches = independent_positions(text, pattern)
    if bool(matches) is not present:
        raise AssertionError("alphabet case did not match requested presence condition")
    record.update(
        {
            "status": "generated",
            "generation_status": generation_status,
            "absence_search_attempts": attempts if not present else 0,
            "pattern_sha256": _sha256(pattern),
            "actual_pattern_alphabet_size": len(set(pattern)),
            "actual_pattern_present": bool(matches),
            "match_count": len(matches),
            "selected_pattern_start": start if present else None,
            "absence_guarantee": guarantee if not present else "selected_text_substring",
        }
    )
    case_id_data = {
        "n": n, "m": m, "alphabet_size": alphabet_size, "seed": seed,
        "pattern_present": present, "text_sha256": text_hash, "pattern_sha256": _sha256(pattern),
    }
    case_id = "day10-" + _sha256(json.dumps(case_id_data, sort_keys=True))[:16]
    case = DatasetCase(
        case_id=case_id,
        text=text,
        pattern=pattern,
        input_type="random" if present else "random_absent_same_alphabet",
        generation_input_type="shared_alphabet_control",
        text_length=n,
        pattern_length=m,
        alphabet_size=alphabet_size,
        seed=seed,
        generation_attempts=attempts,
        requested_pattern_present=present,
        actual_pattern_present=bool(matches),
        match_count=len(matches),
        insertion_position="selected_substring" if present else "none",
        actual_insertion_index=None,
        selected_pattern_start=start if present else None,
        absence_mode="not_applicable" if present else "observed",
        absence_guarantee=guarantee,
        character_set_changed=False,
        extra_character_used=False,
        text_sha256=text_hash,
        pattern_sha256=_sha256(pattern),
    )
    record["case_id"] = case_id
    return case, record


def run_alphabet(
    config_path: str | Path = "configs/alphabet_experiment.json",
    output_root: str | Path = "results/alphabet",
    text_lengths: Sequence[int] | None = None,
) -> Path:
    config_path = Path(config_path)
    config = _read_config(config_path)
    selected_text_lengths = (
        [int(value) for value in text_lengths]
        if text_lengths is not None
        else [int(value) for value in config["text_lengths"]]
    )
    target_cases = (
        len(selected_text_lengths)
        * len(config["pattern_lengths"])
        * len(config["alphabet_sizes"])
        * 2
        * len(config["input_seeds"])
    )
    full_matrix_target_cases = (
        len(config["text_lengths"])
        * len(config["pattern_lengths"])
        * len(config["alphabet_sizes"])
        * 2
        * len(config["input_seeds"])
    )
    cases: list[DatasetCase] = []
    records: list[dict[str, object]] = []
    for n in selected_text_lengths:
        for alphabet_size in config["alphabet_sizes"]:
            for seed in config["input_seeds"]:
                for m in config["pattern_lengths"]:
                    for present in (True, False):
                        case, record = _alphabet_case(
                            int(n), int(m), int(alphabet_size), int(seed), present
                        )
                        records.append(record)
                        if case is not None:
                            cases.append(case)
    if not cases:
        raise RuntimeError("alphabet experiment generated no measurable cases")
    benchmark_config = {
        "name": config["name"],
        "purpose": config["purpose"],
        "data_seed": 42,
        "order_seed": config["order_seed"],
        "warmups": config["warmups"],
        "repetitions": config["repetitions"],
        "algorithms": ["naive", "kmp", {"name": "boyer_moore", "mode": "both", "experiment_mode": "default"}],
        "cases": {
            "text_lengths": [], "pattern_lengths": [], "alphabet_sizes": [],
            "pattern_present": [],
        },
    }
    root = Path(output_root)
    result_dir = run_benchmark(
        benchmark_config, root, config_path=config_path, cases_override=cases
    )
    completed_ids = {case.case_id for case in cases}
    for record in records:
        if record.get("case_id") in completed_ids:
            record["status"] = "measured"
        elif str(record["status"]) == "pending":
            record["status"] = "not_run_generation_failure"
    (result_dir / "cases.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    unrun = [
        {
            "n": record["n"],
            "m": record["m"],
            "alphabet_size": record["configured_alphabet_size"],
            "seed": record["seed"],
            "pattern_present": record["requested_pattern_present"],
            "status": record["status"],
            "generation_status": record.get("generation_status", ""),
            "reason": record.get("generation_status", ""),
        }
        for record in records
        if record["status"] != "measured"
    ]
    _write_csv(
        result_dir / "unrun.csv",
        ("n", "m", "alphabet_size", "seed", "pattern_present", "status", "generation_status", "reason"),
        unrun,
    )
    metadata_path = result_dir / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["day10"] = {
        "stage": "D",
        "target_case_count": target_cases,
        "full_matrix_target_case_count": full_matrix_target_cases,
        "selected_text_lengths": selected_text_lengths,
        "generated_and_measured_case_count": len(cases),
        "unrun_case_count": len(unrun),
        "source_sha256": {
            "experiments/day10.py": _sha256(Path(__file__).read_bytes()),
            "src/kmp.py": _sha256((Path(__file__).resolve().parents[1] / "src/kmp.py").read_bytes()),
            "src/boyer_moore.py": _sha256((Path(__file__).resolve().parents[1] / "src/boyer_moore.py").read_bytes()),
            "src/naive.py": _sha256((Path(__file__).resolve().parents[1] / "src/naive.py").read_bytes()),
        },
        "target_configuration_sha256": _sha256(config_path.read_bytes()),
        "run_benchmark_configuration": benchmark_config,
        "ordering": "run_benchmark randomizes algorithm order with seed 2026 for every case and iteration",
        "shared_text_rule": "same n, alphabet size, and seed text is reused across pattern lengths and presence cases",
        "absence_policy": "same configured alphabet only; exhaustive all-pattern validation for alphabet_size**m <= 100000, otherwise 1000 seeded candidates",
    }
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result_dir


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("preprocessing", "memory", "reuse", "alphabet"))
    parser.add_argument("--config")
    parser.add_argument("--output-root")
    parser.add_argument("--text-length", type=int, action="append")
    args = parser.parse_args(argv)
    defaults = {
        "preprocessing": ("configs/preprocessing_experiment.json", "results/preprocessing", run_preprocessing),
        "memory": ("configs/memory_experiment.json", "results/memory", run_memory),
        "reuse": ("configs/reuse_experiment.json", "results/reuse", run_reuse),
        "alphabet": ("configs/alphabet_experiment.json", "results/alphabet", run_alphabet),
    }
    default_config, default_root, runner = defaults[args.stage]
    if args.stage == "alphabet":
        result = run_alphabet(
            args.config or default_config,
            args.output_root or default_root,
            args.text_length,
        )
    else:
        result = runner(args.config or default_config, args.output_root or default_root)
    print(f"Results: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
