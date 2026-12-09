"""Reproducible, uninstrumented runtime benchmarks for string search."""

from __future__ import annotations

import argparse
import csv
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import gc
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
import time
import uuid
from typing import Callable, Iterator, Sequence, cast

from experiments.benchmark_stats import summarize_raw_rows
from experiments.datasets import (
    ALPHABET_SIZES,
    DatasetCase,
    INPUT_TYPES,
    generate_case,
    generate_length_case,
    independent_positions,
)
from src.boyer_moore import (
    ExperimentMode,
    BoyerMoorePreprocessing,
    RuleMode,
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
    kmp_search_with_comparisons,
    kmp_search_with_lps,
)
from src.naive import naive_search, naive_search_with_comparisons


@dataclass(frozen=True)
class AlgorithmAdapter:
    algorithm_id: str
    name: str
    mode: str
    experiment_mode: str
    preprocess: Callable[[str], object | None]
    search_preprocessed: Callable[[str, str, object | None], list[int]]
    end_to_end: Callable[[str, str], list[int]]


def _algorithm_adapters(configurations: Sequence[object]) -> list[AlgorithmAdapter]:
    adapters = []
    for item in configurations:
        if isinstance(item, str):
            configuration: dict[str, object] = {"name": item}
        elif isinstance(item, dict):
            configuration = item
        else:
            raise ValueError("each algorithm must be a name or an object")

        name = configuration.get("name")
        mode = configuration.get("mode", "both")
        experiment_mode = configuration.get("experiment_mode", "default")
        if name == "naive":
            adapters.append(
                AlgorithmAdapter(
                    "naive",
                    "Naive Search",
                    "",
                    "",
                    lambda pattern: None,
                    lambda text, pattern, _table: naive_search(text, pattern),
                    naive_search,
                )
            )
        elif name == "kmp":
            def search_kmp_with_table(
                text: str, pattern: str, table: object | None
            ) -> list[int]:
                if not isinstance(table, list):
                    raise TypeError("KMP preprocessing must be an LPS list")
                return kmp_search_with_lps(text, pattern, table)

            adapters.append(
                AlgorithmAdapter(
                    "kmp",
                    "KMP",
                    "",
                    "",
                    compute_lps,
                    search_kmp_with_table,
                    kmp_search,
                )
            )
        elif name == "boyer_moore":
            if not isinstance(mode, str) or mode not in (
                "both",
                "bad_character_only",
                "good_suffix_only",
            ):
                raise ValueError("invalid Boyer-Moore mode")
            if not isinstance(experiment_mode, str) or experiment_mode not in (
                "default",
                "controlled",
            ):
                raise ValueError("invalid Boyer-Moore experiment_mode")
            selected_mode = cast(RuleMode, mode)
            selected_experiment_mode = cast(ExperimentMode, experiment_mode)
            algorithm_id = f"boyer_moore_{mode}"
            if experiment_mode == "controlled":
                algorithm_id += "_controlled"

            def search_boyer_moore_with_table(
                text: str,
                pattern: str,
                table: object | None,
                bm_mode: RuleMode = selected_mode,
                bm_experiment: ExperimentMode = selected_experiment_mode,
            ) -> list[int]:
                if not isinstance(table, BoyerMoorePreprocessing):
                    raise TypeError("Boyer-Moore preprocessing table is invalid")
                return boyer_moore_search_with_preprocessing(
                    text,
                    pattern,
                    table,
                    mode=bm_mode,
                    experiment_mode=bm_experiment,
                )

            def search_boyer_moore_end_to_end(
                text: str,
                pattern: str,
                bm_mode: RuleMode = selected_mode,
                bm_experiment: ExperimentMode = selected_experiment_mode,
            ) -> list[int]:
                return boyer_moore_search(
                    text,
                    pattern,
                    mode=bm_mode,
                    experiment_mode=bm_experiment,
                )

            adapters.append(
                AlgorithmAdapter(
                    algorithm_id,
                    f"Boyer-Moore ({mode.replace('_', ' ').title()})",
                    str(mode),
                    str(experiment_mode),
                    preprocess_boyer_moore,
                    search_boyer_moore_with_table,
                    search_boyer_moore_end_to_end,
                )
            )
        else:
            raise ValueError(f"unsupported algorithm: {name!r}")

    identifiers = [adapter.algorithm_id for adapter in adapters]
    if not adapters or len(set(identifiers)) != len(identifiers):
        raise ValueError("algorithms must be non-empty and have unique configurations")
    return adapters


@dataclass
class _TimingResult:
    iteration: int
    execution_order: str
    algorithm_id: str
    preprocessing_ns: int
    search_ns: int
    end_to_end_ns: int


@contextmanager
def _gc_disabled() -> Iterator[None]:
    was_enabled = gc.isenabled()
    if was_enabled:
        gc.disable()
    try:
        yield
    finally:
        if was_enabled:
            gc.enable()


def _call_timed(function: Callable[[], object]) -> tuple[object, int]:
    started = time.perf_counter_ns()
    result = function()
    elapsed = time.perf_counter_ns() - started
    return result, elapsed


def _run_timing_trials(
    case: DatasetCase,
    adapters: Sequence[AlgorithmAdapter],
    expected: list[int],
    warmups: int,
    repeats: int,
    order_rng: random.Random,
) -> list[_TimingResult]:
    """Run only uninstrumented APIs; validation remains outside timer boundaries."""
    measurements: list[_TimingResult] = []
    with _gc_disabled():
        for iteration in range(-warmups, repeats):
            ordered_adapters = list(adapters)
            order_rng.shuffle(ordered_adapters)
            execution_order = ">".join(
                adapter.algorithm_id for adapter in ordered_adapters
            )
            for adapter in ordered_adapters:
                _tables, preprocessing_ns = 0, 0
                if adapter.name != "Naive Search":
                    _tables, preprocessing_ns = _call_timed(
                        lambda: adapter.preprocess(case.pattern)
                    )
                if iteration < 0:
                    positions = adapter.search_preprocessed(
                        case.text, case.pattern, _tables
                    )
                    if positions != expected:
                        raise AssertionError(
                            f"{adapter.algorithm_id} preprocessed search disagrees "
                            f"with the reference for {case.case_id}"
                        )
                    del positions
                    del _tables
                    _call_timed(
                        lambda: adapter.end_to_end(case.text, case.pattern)
                    )
                    continue

                search_result, search_ns = _call_timed(
                    lambda: adapter.search_preprocessed(
                        case.text, case.pattern, _tables
                    )
                )
                if search_result != expected:
                    raise AssertionError(
                        f"{adapter.algorithm_id} search disagrees with the "
                        f"reference for {case.case_id}"
                    )
                del search_result
                del _tables
                end_result, end_to_end_ns = _call_timed(
                    lambda: adapter.end_to_end(case.text, case.pattern)
                )
                if end_result != expected:
                    raise AssertionError(
                        f"{adapter.algorithm_id} end-to-end search disagrees "
                        f"with the reference for {case.case_id}"
                    )
                del end_result
                measurements.append(
                    _TimingResult(
                        iteration=iteration + 1,
                        execution_order=execution_order,
                        algorithm_id=adapter.algorithm_id,
                        preprocessing_ns=preprocessing_ns,
                        search_ns=search_ns,
                        end_to_end_ns=end_to_end_ns,
                    )
                )
    return measurements


def _collect_counts(
    case: DatasetCase,
    adapters: Sequence[AlgorithmAdapter],
    expected: list[int],
) -> list[dict[str, object]]:
    rows = []
    for adapter in adapters:
        ordinary = adapter.end_to_end(case.text, case.pattern)
        if ordinary != expected:
            raise AssertionError(
                f"{adapter.algorithm_id} ordinary search disagrees with "
                f"the reference for {case.case_id}"
            )
        if adapter.algorithm_id == "naive":
            counted, search_comparisons = naive_search_with_comparisons(
                case.text, case.pattern
            )
            preprocessing_comparisons = 0
            pattern_shifts = total_shift_distance = average_shift_distance = ""
        elif adapter.algorithm_id == "kmp":
            counted, preprocessing_comparisons, search_comparisons = (
                kmp_search_with_comparisons(case.text, case.pattern)
            )
            pattern_shifts = total_shift_distance = average_shift_distance = ""
        else:
            tables, preprocessing_comparisons = (
                preprocess_boyer_moore_with_comparisons(case.pattern)
            )
            counted, stats = boyer_moore_search_with_stats(
                case.text,
                case.pattern,
                preprocessing=tables,
                mode=adapter.mode,  # type: ignore[arg-type]
                experiment_mode=adapter.experiment_mode,  # type: ignore[arg-type]
            )
            search_comparisons = stats.search_comparisons
            pattern_shifts = stats.pattern_shifts
            total_shift_distance = stats.total_shift_distance
            average_shift_distance = stats.average_shift_distance
        if counted != ordinary or counted != expected:
            raise AssertionError(
                f"instrumented {adapter.algorithm_id} result disagrees with "
                f"ordinary search or reference for {case.case_id}"
            )
        rows.append(
            {
                "case_id": case.case_id,
                "algorithm": adapter.algorithm_id,
                "mode": adapter.mode,
                "experiment_mode": adapter.experiment_mode,
                "preprocessing_comparisons": preprocessing_comparisons,
                "search_comparisons": search_comparisons,
                "total_comparisons": preprocessing_comparisons
                + search_comparisons,
                "match_count": len(counted),
                "pattern_shifts": pattern_shifts,
                "total_shift_distance": total_shift_distance,
                "average_shift_distance": average_shift_distance,
                "instrumented_result_verified": True,
            }
        )
    return rows


def _write_csv(path: Path, fieldnames: Sequence[str], rows: Sequence[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def _available_resource_info() -> dict[str, object]:
    cpu_model = platform.processor() or None
    core_ids: set[tuple[str, str]] = set()
    try:
        with Path("/proc/cpuinfo").open(encoding="utf-8") as cpuinfo:
            processor_id: str | None = None
            physical_id: str | None = None
            core_id: str | None = None
            for line in cpuinfo:
                if line.startswith("processor"):
                    processor_id = line.split(":", 1)[1].strip()
                elif line.startswith("physical id"):
                    physical_id = line.split(":", 1)[1].strip()
                elif line.startswith("core id"):
                    core_id = line.split(":", 1)[1].strip()
                elif not line.strip():
                    if processor_id is not None and physical_id is not None and core_id is not None:
                        core_ids.add((physical_id, core_id))
                    processor_id = physical_id = core_id = None
                elif line.lower().startswith("model name"):
                    cpu_model = line.split(":", 1)[1].strip()
    except OSError:
        pass

    memory_total_bytes = None
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                memory_total_bytes = int(line.split()[1]) * 1024
                break
    except (OSError, ValueError):
        pass

    limits: dict[str, object] = {}
    for name, path in (
        ("memory_max", Path("/sys/fs/cgroup/memory.max")),
        ("cpu_max", Path("/sys/fs/cgroup/cpu.max")),
        ("memory_limit_v1", Path("/sys/fs/cgroup/memory/memory.limit_in_bytes")),
        ("cpu_quota_v1", Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us")),
    ):
        try:
            value = path.read_text(encoding="utf-8").strip()
            if value != "max":
                limits[name] = value
        except OSError:
            continue

    try:
        affinity_cpus = len(os.sched_getaffinity(0))
    except AttributeError:
        affinity_cpus = None
    return {
        "cpu_model": cpu_model,
        "logical_cpu_count": os.cpu_count(),
        "physical_core_count_reported": len(core_ids) or None,
        "process_cpu_affinity_count": affinity_cpus,
        "memory_total_bytes": memory_total_bytes,
        "container_resource_limits": limits,
    }


def _git_metadata() -> dict[str, object]:
    def git(*args: str) -> str | None:
        try:
            return subprocess.check_output(
                ["git", *args], text=True, stderr=subprocess.DEVNULL
            ).strip()
        except (OSError, subprocess.CalledProcessError):
            return None

    status = git("status", "--porcelain", "--untracked-files=normal")
    return {
        "commit": git("rev-parse", "HEAD"),
        "working_tree_changed": bool(status) if status is not None else None,
        "working_tree_status": status,
    }


def _provenance_metadata(
    config: dict[str, object], config_path: str | Path | None
) -> dict[str, object]:
    repository_root = Path(__file__).resolve().parents[1]
    source_paths = (
        "experiments/benchmark.py",
        "experiments/datasets.py",
        "experiments/benchmark_stats.py",
        "experiments/real_world_datasets.py",
        "experiments/run_real_world_stage.py",
        "experiments/analyze_lengths.py",
        "experiments/analyze_repetitive.py",
        "experiments/run_length_stage.py",
        "experiments/run_repetitive_stage.py",
        "src/naive.py",
        "src/kmp.py",
        "src/boyer_moore.py",
    )
    source_hashes = {
        source_path: hashlib.sha256(
            (repository_root / source_path).read_bytes()
        ).hexdigest()
        for source_path in source_paths
    }
    canonical_config = json.dumps(
        config, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    config_record: dict[str, object] = {
        "configuration_sha256": hashlib.sha256(canonical_config).hexdigest(),
        "configuration_file": None,
        "configuration_file_sha256": None,
    }
    if config_path is not None:
        resolved_config = Path(config_path).resolve()
        config_record["configuration_file"] = str(resolved_config)
        config_record["configuration_file_sha256"] = hashlib.sha256(
            resolved_config.read_bytes()
        ).hexdigest()
    return {
        "git": _git_metadata(),
        "source_sha256": source_hashes,
        **config_record,
        "provenance_captured_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def _expand_cases(config: dict[str, object]) -> list[DatasetCase]:
    matrix = config["cases"]
    if not isinstance(matrix, dict):
        raise ValueError("cases must be an object")
    text_lengths = matrix["text_lengths"]
    pattern_lengths = matrix["pattern_lengths"]
    alphabet_sizes = matrix["alphabet_sizes"]
    input_case_specs = matrix.get("input_cases")
    presences = matrix.get("pattern_present")
    if not all(isinstance(values, list) for values in (text_lengths, pattern_lengths, alphabet_sizes)):
        raise ValueError("case matrix axes must be lists")
    if any(size not in ALPHABET_SIZES for size in alphabet_sizes):
        raise ValueError(f"alphabet_sizes must use supported sizes {ALPHABET_SIZES}")
    if input_case_specs is None:
        if not isinstance(presences, list):
            raise ValueError("pattern_present case values must be a list")
        if any(not isinstance(presence, bool) for presence in presences):
            raise ValueError("pattern_present case values must be booleans")
        case_specs = [
            {
                "input_type": config.get("input_type", "random"),
                "pattern_present": presence,
                "absence_mode": config.get("absence_mode", "guaranteed"),
                "seed": None,
                "alphabet_sizes": alphabet_sizes,
            }
            for presence in presences
        ]
    else:
        if not isinstance(input_case_specs, list) or not input_case_specs:
            raise ValueError("input_cases must be a non-empty list")
        if presences is not None:
            raise ValueError("input_cases cannot be combined with pattern_present")
        case_specs = []
        for item in input_case_specs:
            if not isinstance(item, dict):
                raise ValueError("each input_case must be an object")
            input_type = item.get("input_type")
            presence = item.get("pattern_present")
            absence_mode = item.get("absence_mode", config.get("absence_mode", "guaranteed"))
            seed = item.get("seed")
            selected_alphabet_sizes = item.get("alphabet_sizes", alphabet_sizes)
            if input_type not in INPUT_TYPES:
                raise ValueError(f"input_type must be one of {INPUT_TYPES}")
            if not isinstance(presence, bool):
                raise ValueError("input_case pattern_present must be a boolean")
            if absence_mode not in ("guaranteed", "observed"):
                raise ValueError("input_case absence_mode must be guaranteed or observed")
            if seed is not None and (
                not isinstance(seed, int) or isinstance(seed, bool)
            ):
                raise ValueError("input_case seed must be an integer")
            if (
                not isinstance(selected_alphabet_sizes, list)
                or not selected_alphabet_sizes
                or any(size not in ALPHABET_SIZES for size in selected_alphabet_sizes)
            ):
                raise ValueError(f"input_case alphabet_sizes must use {ALPHABET_SIZES}")
            case_specs.append(
                {
                    "input_type": input_type,
                    "pattern_present": presence,
                    "absence_mode": absence_mode,
                    "seed": seed,
                    "alphabet_sizes": selected_alphabet_sizes,
                }
            )
    insertion_position = config.get("insertion_position", "random")
    if isinstance(insertion_position, bool) or not isinstance(
        insertion_position, (str, int)
    ):
        raise ValueError("insertion_position must be a label or an integer index")
    input_seeds = config.get("input_seeds")
    if input_seeds is not None and (
        not isinstance(input_seeds, list)
        or any(not isinstance(seed, int) or isinstance(seed, bool) for seed in input_seeds)
        or len(set(input_seeds)) != len(input_seeds)
    ):
        raise ValueError("input_seeds must be a list of unique integers")
    if input_case_specs is not None and input_seeds is not None:
        raise ValueError("input_cases cannot be combined with multiple input_seeds")
    input_mode = config.get("input_mode", "independent_cases")
    if input_mode not in ("independent_cases", "shared_text_length"):
        raise ValueError("unsupported input_mode")
    if input_case_specs is not None and input_mode != "independent_cases":
        raise ValueError("input_cases require input_mode='independent_cases'")
    if input_mode == "shared_text_length" and input_seeds is None:
        raise ValueError("shared_text_length requires explicit input_seeds")
    if input_mode != "shared_text_length" and input_seeds is not None:
        raise ValueError("input_seeds are only supported by shared_text_length")
    if input_seeds is None:
        base_seed = int(config["data_seed"])
        seeds: Sequence[int] = [base_seed]
    else:
        seeds = input_seeds
    cases = []
    index = 0
    for text_length in text_lengths:
        for pattern_length in pattern_lengths:
            for case_spec in case_specs:
                for alphabet_size in case_spec["alphabet_sizes"]:
                    for seed in seeds:
                        if case_spec["seed"] is not None:
                            case_seed = int(case_spec["seed"])
                        elif input_case_specs is not None:
                            case_seed = base_seed
                        else:
                            case_seed = seed
                        if input_mode == "shared_text_length":
                            case = generate_length_case(
                                text_length=int(text_length),
                                pattern_length=int(pattern_length),
                                alphabet_size=int(alphabet_size),
                                seed=case_seed,
                                pattern_present=bool(case_spec["pattern_present"]),
                            )
                        else:
                            case = generate_case(
                                text_length=int(text_length),
                                pattern_length=int(pattern_length),
                                alphabet_size=int(alphabet_size),
                                seed=case_seed
                                if input_case_specs is not None
                                else base_seed + index,
                                pattern_present=bool(case_spec["pattern_present"]),
                                insertion_position=insertion_position,
                                input_type=str(case_spec["input_type"]),
                                absence_mode=str(case_spec["absence_mode"]),
                            )
                        cases.append(case)
                        index += 1
    if not cases:
        raise ValueError("case matrix must produce at least one input")
    return cases


def _create_result_directory(root: Path, label: str, started_at: datetime) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    timestamp = started_at.strftime("%Y%m%dT%H%M%SZ")
    while True:
        path = root / f"{label}_{timestamp}_{uuid.uuid4().hex[:8]}"
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue


def run_benchmark(
    config: dict[str, object],
    output_root: str | Path | None = None,
    *,
    config_path: str | Path | None = None,
    cases_override: Sequence[DatasetCase] | None = None,
) -> Path:
    """Run a benchmark configuration and write immutable, per-run result files."""
    repetitions = int(config.get("repetitions", 20))
    warmups = int(config.get("warmups", 3))
    if repetitions < 1 or warmups < 0:
        raise ValueError("repetitions must be positive and warmups non-negative")
    algorithm_configurations = config.get("algorithms")
    if not isinstance(algorithm_configurations, list):
        raise ValueError("algorithms must be a list")
    adapters = _algorithm_adapters(algorithm_configurations)
    provenance = _provenance_metadata(config, config_path)
    cases = list(cases_override) if cases_override is not None else _expand_cases(config)
    order_seed = int(config["order_seed"])
    order_rng = random.Random(order_seed)
    started_at = datetime.now(timezone.utc)
    result_root = Path(output_root) if output_root else Path("results")
    result_dir = _create_result_directory(
        result_root, str(config.get("name", "benchmark")), started_at
    )
    run_id = result_dir.name

    case_records = []
    raw_rows: list[dict[str, object]] = []
    count_rows: list[dict[str, object]] = []
    for case in cases:
        expected = independent_positions(case.text, case.pattern)
        if len(expected) != case.match_count:
            raise AssertionError(f"dataset oracle changed for {case.case_id}")
        case_records.append(case.metadata())
        timing_results = _run_timing_trials(
            case, adapters, expected, warmups, repetitions, order_rng
        )
        count_rows.extend(_collect_counts(case, adapters, expected))
        for result in timing_results:
            raw_rows.append(
                {
                    "run_id": run_id,
                    "case_id": case.case_id,
                    "text_length": case.text_length,
                    "pattern_length": case.pattern_length,
                    "alphabet_size": case.alphabet_size,
                    "requested_pattern_present": case.requested_pattern_present,
                    "actual_pattern_present": case.actual_pattern_present,
                    "match_count": case.match_count,
                    "iteration": result.iteration,
                    "execution_order": result.execution_order,
                    "algorithm": result.algorithm_id,
                    "mode": next(
                        adapter.mode
                        for adapter in adapters
                        if adapter.algorithm_id == result.algorithm_id
                    ),
                    "experiment_mode": next(
                        adapter.experiment_mode
                        for adapter in adapters
                        if adapter.algorithm_id == result.algorithm_id
                    ),
                    "preprocessing_ns": result.preprocessing_ns,
                    "search_ns": result.search_ns,
                    "end_to_end_ns": result.end_to_end_ns,
                }
            )

    raw_fields = (
        "run_id",
        "case_id",
        "text_length",
        "pattern_length",
        "alphabet_size",
        "requested_pattern_present",
        "actual_pattern_present",
        "match_count",
        "iteration",
        "execution_order",
        "algorithm",
        "mode",
        "experiment_mode",
        "preprocessing_ns",
        "search_ns",
        "end_to_end_ns",
    )
    _write_csv(result_dir / "raw.csv", raw_fields, raw_rows)
    _write_csv(
        result_dir / "counts.csv",
        (
            "case_id",
            "algorithm",
            "mode",
            "experiment_mode",
            "preprocessing_comparisons",
            "search_comparisons",
            "total_comparisons",
            "match_count",
            "pattern_shifts",
            "total_shift_distance",
            "average_shift_distance",
            "instrumented_result_verified",
        ),
        count_rows,
    )
    with (result_dir / "raw.csv").open(newline="", encoding="utf-8") as file:
        persisted_raw = list(csv.DictReader(file))
    summary = summarize_raw_rows(persisted_raw)
    _write_csv(
        result_dir / "summary.csv",
        (
            "case_id",
            "algorithm",
            "timing_type",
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
            "speedup_vs_naive",
        ),
        summary,
    )
    (result_dir / "cases.json").write_text(
        json.dumps(case_records, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    metadata = {
        "run_id": run_id,
        "started_at_utc": started_at.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "purpose": config.get("purpose", "benchmark"),
        "python_version": sys.version,
        "python_implementation": platform.python_implementation(),
        "operating_system": platform.platform(),
        "hardware": _available_resource_info(),
        "git": provenance["git"],
        "source_sha256": provenance["source_sha256"],
        "configuration_sha256": provenance["configuration_sha256"],
        "configuration_file": provenance["configuration_file"],
        "configuration_file_sha256": provenance["configuration_file_sha256"],
        "provenance_captured_at_utc": provenance["provenance_captured_at_utc"],
        "repetitions": repetitions,
        "warmups": warmups,
        "data_seed": config.get("data_seed"),
        "input_seeds": config.get("input_seeds", []),
        "input_seed_policy": (
            "explicit independent input seeds; no derived master-seed offsets"
            if "input_seeds" in config
            else "data_seed plus case index, for legacy configurations"
        ),
        "order_seed": order_seed,
        "gc_policy": (
            "Garbage collection disabled during all warmup and timing calls, "
            "then restored to its prior state; the same policy applies to all algorithms."
        ),
        "timer": {
            "function": "time.perf_counter_ns",
            "unit": "ns",
            "resolution_seconds": time.get_clock_info("perf_counter").resolution,
            "implementation": time.get_clock_info("perf_counter").implementation,
        },
        "input_case_count": len(cases),
        "raw_measurement_row_count": len(raw_rows),
        "count_measurement_row_count": len(count_rows),
        "configuration": config,
    }
    (result_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return result_dir


def _pilot_report(result_dir: Path) -> str:
    with (result_dir / "cases.json").open(encoding="utf-8") as file:
        cases = json.load(file)
    with (result_dir / "summary.csv").open(newline="", encoding="utf-8") as file:
        summaries = list(csv.DictReader(file))
    with (result_dir / "counts.csv").open(newline="", encoding="utf-8") as file:
        counts = list(csv.DictReader(file))
    summary_by_key = {
        (row["case_id"], row["algorithm"], row["timing_type"]): row
        for row in summaries
    }
    count_by_key = {
        (row["case_id"], row["algorithm"]): row for row in counts
    }
    selected_cases = [
        case
        for case in cases
        if case["text_length"] == 10_000
        and case["pattern_length"] == 50
        and case["alphabet_size"] == 4
    ]
    lines = [
        "Pilot representative conditions (search/e2e medians and search sample SD in ms):",
        "presence algorithm search_median_ms e2e_median_ms search_sd_ms comparisons speedup",
    ]
    for case in selected_cases:
        for algorithm in ("naive", "kmp", "boyer_moore_both"):
            search = summary_by_key[(case["case_id"], algorithm, "search_ns")]
            end_to_end = summary_by_key[
                (case["case_id"], algorithm, "end_to_end_ns")
            ]
            counter = count_by_key[(case["case_id"], algorithm)]
            speedup = search["speedup_vs_naive"]
            search_stddev = search["sample_stddev"]
            lines.append(
                f"{case['actual_pattern_present']} {algorithm} "
                f"{float(search['median']) / 1e6:.6f} "
                f"{float(end_to_end['median']) / 1e6:.6f} "
                f"{float(search_stddev) / 1e6:.6f}"
                if search_stddev not in ("", None)
                else f"{case['actual_pattern_present']} {algorithm} "
                f"{float(search['median']) / 1e6:.6f} "
                f"{float(end_to_end['median']) / 1e6:.6f} NA"
            )
            lines[-1] += (
                f" {counter['total_comparisons']} "
                f"{float(speedup):.6f}x"
                if speedup not in ("", None)
                else f" {counter['total_comparisons']} NA"
            )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="path to a JSON configuration")
    parser.add_argument(
        "--output-root", default="results", help="directory for unique run folders"
    )
    arguments = parser.parse_args(argv)
    config_path = Path(arguments.config).resolve()
    with config_path.open(encoding="utf-8") as file:
        configuration = json.load(file)
    result_dir = run_benchmark(
        configuration, arguments.output_root, config_path=config_path
    )
    print(f"Results: {result_dir}")
    print(f"Input conditions: {len(json.loads((result_dir / 'cases.json').read_text(encoding='utf-8')))}")
    with (result_dir / "raw.csv").open(newline="", encoding="utf-8") as file:
        print(f"Raw timing rows: {sum(1 for _ in csv.DictReader(file))}")
    with (result_dir / "counts.csv").open(newline="", encoding="utf-8") as file:
        print(f"Count rows: {sum(1 for _ in csv.DictReader(file))}")
    print(_pilot_report(result_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
