import csv
import hashlib
import json
import math
import gc
import itertools
from pathlib import Path
import random
import statistics
import tempfile
import unittest
from unittest.mock import patch

from experiments.benchmark import (
    AlgorithmAdapter,
    _algorithm_adapters,
    _expand_cases,
    _run_timing_trials,
    run_benchmark,
)
from experiments.analyze_lengths import (
    _aggregate,
    _pairwise_rank_inversions,
    _rank_groups,
    _slope,
    _winner_label,
)
from experiments.analyze_repetitive import (
    build_bm_rule_comparison,
    theoretical_search_comparisons,
    _validate_summaries,
)
from experiments.benchmark_stats import summarize_raw_rows, summarize_values
from experiments.datasets import (
    generate_case,
    generate_length_case,
    independent_positions,
    _same_alphabet_absent_pattern,
)
from experiments.real_world_datasets import make_dataset_case


def small_config():
    return {
        "name": "test",
        "purpose": "unit_test",
        "data_seed": 42,
        "order_seed": 2026,
        "warmups": 2,
        "repetitions": 3,
        "algorithms": [
            "naive",
            "kmp",
            {
                "name": "boyer_moore",
                "mode": "both",
                "experiment_mode": "default",
            },
        ],
        "cases": {
            "text_lengths": [20],
            "pattern_lengths": [3],
            "alphabet_sizes": [4],
            "pattern_present": [True, False],
        },
    }


class DatasetTests(unittest.TestCase):
    def test_seed_reproduces_input_id_and_hashes(self):
        parameters = dict(
            text_length=80,
            pattern_length=9,
            alphabet_size=26,
            seed=314,
            pattern_present=True,
            insertion_position="middle",
        )
        first = generate_case(**parameters)
        replay = generate_case(**parameters)
        self.assertEqual((first.text, first.pattern), (replay.text, replay.pattern))
        self.assertEqual(first.case_id, replay.case_id)
        self.assertEqual(first.text_sha256, replay.text_sha256)
        self.assertEqual(first.pattern_sha256, replay.pattern_sha256)
        self.assertEqual(first.match_count, len(independent_positions(first.text, first.pattern)))

    def test_guaranteed_and_observed_absence_are_recorded_differently(self):
        guaranteed = generate_case(
            text_length=4,
            pattern_length=5,
            alphabet_size=4,
            seed=42,
            pattern_present=False,
            absence_mode="guaranteed",
        )
        observed = generate_case(
            text_length=4,
            pattern_length=5,
            alphabet_size=4,
            seed=42,
            pattern_present=False,
            absence_mode="observed",
        )
        self.assertFalse(guaranteed.actual_pattern_present)
        self.assertTrue(guaranteed.character_set_changed)
        self.assertTrue(guaranteed.extra_character_used)
        self.assertEqual(
            guaranteed.absence_guarantee,
            "pattern_uses_character_outside_text_alphabet",
        )
        self.assertEqual(guaranteed.input_type, "random_absent_extra_symbol")
        self.assertEqual(guaranteed.generation_input_type, "random")
        self.assertEqual(guaranteed.pattern[0], "\U0010ffff")
        self.assertFalse(observed.actual_pattern_present)
        self.assertFalse(observed.character_set_changed)
        self.assertEqual(
            observed.absence_guarantee, "observed_absence_without_alphabet_change"
        )
        same_alphabet = generate_case(
            text_length=100,
            pattern_length=10,
            alphabet_size=4,
            seed=2026,
            pattern_present=False,
            absence_mode="observed",
        )
        self.assertEqual(same_alphabet.input_type, "random_absent_same_alphabet")
        self.assertFalse(same_alphabet.actual_pattern_present)
        self.assertFalse(same_alphabet.extra_character_used)
        self.assertLessEqual(
            set(same_alphabet.pattern),
            {chr(0x100 + index) for index in range(4)},
        )
        with self.assertRaisesRegex(ValueError, "absence is impossible"):
            _same_alphabet_absent_pattern(
                "Āā", 1, ("Ā", "ā"), random.Random(1)
            )

    def test_specialized_repeated_and_periodic_case_types(self):
        exact = generate_case(
            text_length=12,
            pattern_length=4,
            alphabet_size=2,
            seed=1,
            pattern_present=None,
            input_type="repeated_full_match",
        )
        mismatch = generate_case(
            text_length=12,
            pattern_length=4,
            alphabet_size=2,
            seed=1,
            pattern_present=None,
            input_type="repeated_last_character_mismatch",
        )
        periodic = generate_case(
            text_length=12,
            pattern_length=4,
            alphabet_size=4,
            seed=1,
            pattern_present=True,
            input_type="periodic",
        )
        self.assertEqual(exact.match_count, 9)
        self.assertEqual(mismatch.match_count, 0)
        self.assertGreater(periodic.match_count, 0)
        self.assertEqual(periodic.text, "ABABABABABAB")
        self.assertEqual(periodic.pattern, "ABAB")

    def test_length_case_shares_text_and_samples_absence_with_same_alphabet(self):
        parameters = dict(
            text_length=1_000,
            pattern_length=5,
            alphabet_size=26,
            seed=42,
        )
        present = generate_length_case(**parameters, pattern_present=True)
        absent = generate_length_case(**parameters, pattern_present=False)
        self.assertEqual(present.text, absent.text)
        self.assertEqual(present.text_sha256, absent.text_sha256)
        self.assertTrue(present.actual_pattern_present)
        self.assertFalse(absent.actual_pattern_present)
        self.assertEqual(present.text[present.selected_pattern_start :][:5], present.pattern)
        alphabet = {chr(0x100 + index) for index in range(26)}
        self.assertLessEqual(set(absent.text), alphabet)
        self.assertLessEqual(set(absent.pattern), alphabet)
        self.assertFalse(absent.character_set_changed)
        self.assertFalse(absent.extra_character_used)
        self.assertGreaterEqual(absent.generation_attempts, 1)


class BenchmarkStatsTests(unittest.TestCase):
    def test_known_sample_statistics_and_small_sample_policy(self):
        result = summarize_values([1, 2, 3, 4])
        self.assertEqual(result["sample_count"], 4)
        self.assertEqual(result["mean"], 2.5)
        self.assertEqual(result["median"], 2.5)
        self.assertAlmostEqual(result["sample_stddev"], math.sqrt(5 / 3))
        self.assertEqual(result["q1"], 1.75)
        self.assertEqual(result["q3"], 3.25)
        self.assertEqual(result["iqr"], 1.5)
        self.assertAlmostEqual(result["cv"], math.sqrt(5 / 3) / 2.5)
        singleton = summarize_values([7])
        self.assertIsNone(singleton["sample_stddev"])
        self.assertIsNone(singleton["cv"])

    def test_speedup_uses_case_and_timing_matched_naive_median(self):
        raw = [
            {"case_id": "c1", "algorithm": "naive", "search_ns": 10, "preprocessing_ns": 0, "end_to_end_ns": 11},
            {"case_id": "c1", "algorithm": "kmp", "search_ns": 5, "preprocessing_ns": 2, "end_to_end_ns": 8},
            {"case_id": "c2", "algorithm": "naive", "search_ns": 90, "preprocessing_ns": 0, "end_to_end_ns": 91},
            {"case_id": "c2", "algorithm": "kmp", "search_ns": 30, "preprocessing_ns": 2, "end_to_end_ns": 35},
        ]
        summary = summarize_raw_rows(raw)
        by_key = {
            (row["case_id"], row["algorithm"], row["timing_type"]): row
            for row in summary
        }
        self.assertEqual(
            by_key[("c1", "kmp", "search_ns")]["speedup_vs_naive"], 2.0
        )
        self.assertEqual(
            by_key[("c2", "kmp", "search_ns")]["speedup_vs_naive"], 3.0
        )
        self.assertIsNone(
            by_key[("c1", "naive", "preprocessing_ns")]["speedup_vs_naive"]
        )

    def test_log_log_slope_is_exploratory_linear_regression(self):
        self.assertAlmostEqual(_slope([1, 10, 100], [2, 20, 200]), 1.0)
        self.assertIsNone(_slope([1, 10], [0, 2]))

    def test_pairwise_comparison_and_time_rank_inversions(self):
        inversions = _pairwise_rank_inversions(
            {"naive": 10.0, "kmp": 11.0, "boyer_moore_both": 2.0},
            {"naive": 12.0, "kmp": 9.0, "boyer_moore_both": 1.0},
        )
        self.assertEqual(inversions, ["naive vs kmp"])

    def test_analysis_ranks_preserve_exact_ties(self):
        ranks = {"naive": 1037.0, "kmp": 1037.0, "boyer_moore_both": 228.0}
        self.assertEqual(_winner_label(ranks), "boyer_moore_both")
        self.assertEqual(
            _rank_groups(ranks), "boyer_moore_both>naive=kmp"
        )
        self.assertEqual(_winner_label({"naive": 3.0, "kmp": 3.0}), "naive=kmp")

    def test_seed_aggregation_separates_paired_and_aggregate_speedups(self):
        algorithms = {
            "naive": [10, 100, 1_000],
            "kmp": [8, 70, 900],
            "boyer_moore_both": [5, 10, 500],
        }
        cases = []
        raw_rows = []
        counts = []
        for seed_index, seed in enumerate((42, 123, 2026)):
            case_id = f"case-{seed}"
            cases.append(
                {
                    "case_id": case_id,
                    "text_length": 100,
                    "pattern_length": 5,
                    "actual_pattern_present": False,
                    "seed": seed,
                    "text_sha256": f"text-{seed}",
                    "pattern_sha256": f"pattern-{seed}",
                }
            )
            for algorithm, values in algorithms.items():
                search_ns = values[seed_index]
                raw_rows.append(
                    {
                        "case_id": case_id,
                        "algorithm": algorithm,
                        "preprocessing_ns": "0",
                        "search_ns": str(search_ns),
                        "end_to_end_ns": str(search_ns),
                    }
                )
                counts.append(
                    {
                        "case_id": case_id,
                        "algorithm": algorithm,
                        "preprocessing_comparisons": "0",
                        "search_comparisons": "1",
                        "total_comparisons": "1",
                        "pattern_shifts": "1",
                        "average_shift_distance": "1.0",
                    }
                )
        with tempfile.TemporaryDirectory() as temporary:
            result_dir = Path(temporary)
            (result_dir / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
            with (result_dir / "counts.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=list(counts[0]))
                writer.writeheader()
                writer.writerows(counts)
            _, aggregates, *_ = _aggregate([result_dir], raw_rows)

        bm = next(row for row in aggregates if row["algorithm"] == "boyer_moore_both")
        self.assertEqual(bm["search_ns_paired_speedup_median"], 2.0)
        self.assertEqual(
            bm["search_ns_ratio_of_seed_aggregate_medians_vs_naive"], 10.0
        )
        seed_values = algorithms["boyer_moore_both"]
        expected_cv = statistics.stdev(seed_values) / statistics.mean(seed_values)
        self.assertAlmostEqual(bm["search_ns_seed_median_mean"], statistics.mean(seed_values))
        self.assertAlmostEqual(bm["search_ns_between_seed_sample_cv"], expected_cv)


class BenchmarkExecutionTests(unittest.TestCase):
    def test_boyer_moore_modes_are_selectable_through_adapters(self):
        case = generate_case(
            text_length=30,
            pattern_length=4,
            alphabet_size=4,
            seed=1,
            pattern_present=True,
        )
        adapters = _algorithm_adapters(
            [
                {"name": "boyer_moore", "mode": "bad_character_only"},
                {"name": "boyer_moore", "mode": "good_suffix_only"},
                {"name": "boyer_moore", "mode": "both"},
                {
                    "name": "boyer_moore",
                    "mode": "both",
                    "experiment_mode": "controlled",
                },
            ]
        )
        self.assertEqual(
            [adapter.algorithm_id for adapter in adapters],
            [
                "boyer_moore_bad_character_only",
                "boyer_moore_good_suffix_only",
                "boyer_moore_both",
                "boyer_moore_both_controlled",
            ],
        )
        result = _run_timing_trials(
            case,
            adapters,
            independent_positions(case.text, case.pattern),
            1,
            2,
            random.Random(2026),
        )
        self.assertEqual(len(result), 8)

    def test_timing_separates_preprocessing_search_and_end_to_end(self):
        case = generate_case(
            text_length=5,
            pattern_length=1,
            alphabet_size=2,
            seed=1,
            pattern_present=True,
        )
        expected = independent_positions(case.text, case.pattern)
        adapter = AlgorithmAdapter(
            "fake",
            "KMP",
            "",
            "",
            lambda _pattern: ["table"],
            lambda text, pattern, _table: independent_positions(text, pattern),
            lambda text, pattern: independent_positions(text, pattern),
        )
        ticks = iter((0, 10, 20, 50, 100, 160))
        with patch(
            "experiments.benchmark.time.perf_counter_ns",
            side_effect=lambda: next(ticks),
        ):
            result = _run_timing_trials(
                case, [adapter], expected, 0, 1, random.Random(2026)
            )[0]
        self.assertEqual(result.preprocessing_ns, 10)
        self.assertEqual(result.search_ns, 30)
        self.assertEqual(result.end_to_end_ns, 60)

    def test_previous_result_lists_are_released_outside_timed_calls(self):
        case = generate_case(
            text_length=5,
            pattern_length=1,
            alphabet_size=2,
            seed=1,
            pattern_present=True,
        )
        expected = independent_positions(case.text, case.pattern)
        events = []
        search_counter = itertools.count()
        end_counter = itertools.count()

        class TrackedPositions(list):
            def __init__(self, values, label):
                super().__init__(values)
                self.label = label

            def __del__(self):
                events.append(f"{self.label}_released")

        class TrackedTable:
            def __init__(self, label):
                self.label = label

            def __del__(self):
                events.append(f"{self.label}_released")

        table_counter = itertools.count()

        def preprocess(_pattern):
            return TrackedTable(f"table{next(table_counter)}")

        def search(_text, _pattern, _table):
            label = f"search{next(search_counter)}"
            return TrackedPositions(expected, label)

        def end_to_end(_text, _pattern):
            label = f"end{next(end_counter)}"
            return TrackedPositions(expected, label)

        adapter = AlgorithmAdapter(
            "tracked",
            "KMP",
            "",
            "",
            preprocess,
            search,
            end_to_end,
        )
        ticks = itertools.count()

        def clock():
            value = next(ticks)
            events.append(f"clock{value}")
            return value * 10

        with patch("experiments.benchmark.time.perf_counter_ns", side_effect=clock):
            _run_timing_trials(
                case, [adapter], expected, 0, 2, random.Random(2026)
            )
        self.assertLess(events.index("search0_released"), events.index("clock4"))
        self.assertLess(events.index("table0_released"), events.index("clock4"))
        self.assertLess(events.index("end0_released"), events.index("clock6"))

    def test_timing_path_never_calls_instrumented_apis(self):
        case = generate_case(
            text_length=10,
            pattern_length=2,
            alphabet_size=2,
            seed=1,
            pattern_present=True,
        )
        with (
            patch("experiments.benchmark.naive_search_with_comparisons", side_effect=AssertionError),
            patch("experiments.benchmark.kmp_search_with_comparisons", side_effect=AssertionError),
            patch("experiments.benchmark.boyer_moore_search_with_stats", side_effect=AssertionError),
            patch("experiments.benchmark.preprocess_boyer_moore_with_comparisons", side_effect=AssertionError),
            patch("experiments.benchmark.compute_lps_with_comparisons", side_effect=AssertionError),
        ):
            result = _run_timing_trials(
                case,
                _algorithm_adapters(
                    ["naive", "kmp", {"name": "boyer_moore", "mode": "both"}]
                ),
                independent_positions(case.text, case.pattern),
                1,
                2,
                random.Random(2026),
            )
        self.assertEqual(len(result), 6)

    def test_reference_mismatch_fails_the_experiment(self):
        case = generate_case(
            text_length=10,
            pattern_length=2,
            alphabet_size=2,
            seed=1,
            pattern_present=True,
        )
        broken = AlgorithmAdapter(
            "broken", "KMP", "", "", lambda _pattern: object(),
            lambda _text, _pattern, _table: [], lambda _text, _pattern: []
        )
        with self.assertRaisesRegex(AssertionError, "disagrees with the reference"):
            previous_gc_state = gc.isenabled()
            gc.enable()
            try:
                _run_timing_trials(
                    case,
                    [broken],
                    independent_positions(case.text, case.pattern),
                    0,
                    1,
                    random.Random(1),
                )
            finally:
                self.assertTrue(gc.isenabled())
                if not previous_gc_state:
                    gc.disable()

    def test_repetitions_order_warmups_and_persisted_csv_json(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            output_root = Path(temporary_directory)
            configuration = small_config()
            config_path = output_root / "config.json"
            config_path.write_text(
                json.dumps(configuration, sort_keys=True), encoding="utf-8"
            )
            first_dir = run_benchmark(
                configuration, output_root, config_path=config_path
            )
            second_dir = run_benchmark(small_config(), output_root)
            self.assertNotEqual(first_dir, second_dir)
            self.assertEqual(
                {path.name for path in first_dir.iterdir()},
                {"raw.csv", "counts.csv", "summary.csv", "metadata.json", "cases.json"},
            )
            with (first_dir / "raw.csv").open(newline="", encoding="utf-8") as file:
                raw_rows = list(csv.DictReader(file))
            self.assertEqual(len(raw_rows), 2 * 3 * 3)
            for algorithm in ("naive", "kmp", "boyer_moore_both"):
                algorithm_rows = [
                    row for row in raw_rows if row["algorithm"] == algorithm
                ]
                self.assertEqual(
                    [int(row["iteration"]) for row in algorithm_rows[:3]],
                    [1, 2, 3],
                )
                if algorithm == "naive":
                    self.assertTrue(
                        all(row["preprocessing_ns"] == "0" for row in algorithm_rows)
                    )
            for case in {row["case_id"] for row in raw_rows}:
                case_rows = [row for row in raw_rows if row["case_id"] == case]
                expected_algorithms = {"naive", "kmp", "boyer_moore_both"}
                for iteration in (1, 2, 3):
                    iteration_rows = [
                        row
                        for row in case_rows
                        if int(row["iteration"]) == iteration
                    ]
                    self.assertEqual(
                        {row["algorithm"] for row in iteration_rows},
                        expected_algorithms,
                    )
                    self.assertEqual(
                        len({row["execution_order"] for row in iteration_rows}), 1
                    )
                    self.assertEqual(
                        set(iteration_rows[0]["execution_order"].split(">")),
                        expected_algorithms,
                    )

            with (second_dir / "raw.csv").open(newline="", encoding="utf-8") as file:
                second_raw = list(csv.DictReader(file))
            self.assertEqual(
                [row["execution_order"] for row in raw_rows],
                [row["execution_order"] for row in second_raw],
            )

            with (first_dir / "counts.csv").open(newline="", encoding="utf-8") as file:
                count_rows = list(csv.DictReader(file))
            self.assertEqual(len(count_rows), 2 * 3)
            self.assertEqual(
                count_rows[0]["instrumented_result_verified"], "True"
            )
            self.assertEqual(count_rows[0]["pattern_shifts"], "")

            with (first_dir / "cases.json").open(encoding="utf-8") as file:
                cases = json.load(file)
            self.assertEqual(len(cases), 2)
            self.assertTrue(all(case["text_sha256"] for case in cases))
            with (first_dir / "metadata.json").open(encoding="utf-8") as file:
                metadata = json.load(file)
            self.assertEqual(metadata["raw_measurement_row_count"], len(raw_rows))
            self.assertEqual(metadata["count_measurement_row_count"], len(count_rows))
            self.assertEqual(metadata["timer"]["function"], "time.perf_counter_ns")
            self.assertEqual(
                set(metadata["source_sha256"]),
                {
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
                },
            )
            self.assertTrue(metadata["configuration_sha256"])
            self.assertEqual(
                metadata["configuration_file_sha256"],
                hashlib.sha256(config_path.read_bytes()).hexdigest(),
            )

            recomputed = summarize_raw_rows(raw_rows)
            with (first_dir / "summary.csv").open(newline="", encoding="utf-8") as file:
                saved_summary = list(csv.DictReader(file))
            self.assertEqual(len(saved_summary), len(recomputed))
            for saved, calculated in zip(saved_summary, recomputed):
                for field in (
                    "case_id",
                    "algorithm",
                    "timing_type",
                    "sample_count",
                    "mean",
                    "median",
                    "sample_stddev",
                    "q1",
                    "q3",
                    "iqr",
                    "speedup_vs_naive",
                ):
                    expected = calculated[field]
                    actual = saved[field]
                    if expected is None:
                        self.assertEqual(actual, "")
                    elif field in ("case_id", "algorithm", "timing_type"):
                        self.assertEqual(actual, expected)
                    else:
                        self.assertAlmostEqual(float(actual), float(expected))

    def test_custom_dataset_cases_use_the_existing_benchmark_protocol(self):
        case = make_dataset_case(
            text="ACGTACGT",
            dataset_type="random_dna",
            pattern_length=3,
            pattern_present=True,
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            result_dir = run_benchmark(
                small_config(),
                temporary_directory,
                cases_override=[case],
            )
            with (result_dir / "raw.csv").open(newline="", encoding="utf-8") as file:
                raw_rows = list(csv.DictReader(file))
            with (result_dir / "counts.csv").open(newline="", encoding="utf-8") as file:
                count_rows = list(csv.DictReader(file))
        self.assertEqual(len(raw_rows), 9)
        self.assertEqual(len(count_rows), 3)
        self.assertEqual(
            {row["algorithm"] for row in count_rows},
            {"naive", "kmp", "boyer_moore_both"},
        )

    def test_pilot_configuration_has_sixteen_conditions(self):
        config_path = Path(__file__).parents[1] / "configs" / "pilot.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        cases = _expand_cases(config)
        self.assertEqual(len(cases), 16)

    def test_length_experiment_expands_96_explicit_seeded_cases(self):
        config_path = Path(__file__).parents[1] / "configs" / "length_experiment.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        cases = _expand_cases(config)
        self.assertEqual(len(cases), 96)
        self.assertEqual({case.seed for case in cases}, {42, 123, 2026})
        self.assertEqual({case.alphabet_size for case in cases}, {26})
        self.assertTrue(
            all(case.actual_pattern_present == case.requested_pattern_present for case in cases)
        )
        for text_length in (1_000, 10_000, 100_000, 1_000_000):
            for seed in (42, 123, 2026):
                group = [
                    case
                    for case in cases
                    if case.text_length == text_length and case.seed == seed
                ]
                self.assertEqual(len(group), 8)
                self.assertEqual(len({case.text_sha256 for case in group}), 1)
            self.assertEqual(
                len(
                    {
                        case.text_sha256
                        for case in cases
                        if case.text_length == text_length
                    }
                ),
                3,
            )
        absent = [case for case in cases if not case.requested_pattern_present]
        self.assertTrue(
            all(
                case.input_type == "random_absent_same_alphabet"
                and case.absence_mode == "observed"
                and not case.character_set_changed
                and not case.extra_character_used
                for case in absent
            )
        )

    def test_repetitive_experiment_expands_deterministic_48_cases(self):
        config_path = Path(__file__).parents[1] / "configs" / "repetitive_experiment.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        cases = _expand_cases(config)
        self.assertEqual(len(cases), 48)
        self.assertEqual(
            {case.input_type for case in cases},
            {
                "repeated_full_match",
                "repeated_last_character_mismatch",
                "periodic",
            },
        )
        self.assertEqual({case.seed for case in cases}, {2026})
        for case in cases:
            if case.input_type == "repeated_full_match":
                self.assertEqual(case.text, "A" * case.text_length)
                self.assertEqual(case.pattern, "A" * case.pattern_length)
                self.assertEqual(case.match_count, case.text_length - case.pattern_length + 1)
            elif case.input_type == "repeated_last_character_mismatch":
                self.assertEqual(case.text, "A" * case.text_length)
                self.assertEqual(
                    case.pattern,
                    "A" * (case.pattern_length - 1) + "B",
                )
                self.assertEqual(case.match_count, 0)
            else:
                self.assertEqual(
                    case.text,
                    ("AB" * ((case.text_length + 1) // 2))[: case.text_length],
                )
                self.assertEqual(
                    case.pattern,
                    ("AB" * ((case.pattern_length + 1) // 2))[: case.pattern_length],
                )

    def test_boyer_moore_rule_case_definitions_expand_to_fourteen_inputs(self):
        config_path = Path(__file__).parents[1] / "configs" / "repetitive_experiment.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))["bm_rule_experiment"]
        cases = _expand_cases(config)
        self.assertEqual(len(cases), 14)
        self.assertEqual(
            sum(
                case.input_type in ("random", "random_absent_same_alphabet")
                for case in cases
            ),
            8,
        )
        self.assertEqual(
            sum(
                case.input_type
                in (
                    "repeated_full_match",
                    "repeated_last_character_mismatch",
                    "periodic",
                )
                for case in cases
            ),
            6,
        )
        self.assertTrue(
            all(
                case.actual_pattern_present == case.requested_pattern_present
                for case in cases
            )
        )


class RepetitiveAnalysisTests(unittest.TestCase):
    def test_summary_audit_uses_keys_not_stage_concatenation_order(self):
        raw = [
            {
                "case_id": "stage-a",
                "algorithm": "naive",
                "preprocessing_ns": "0",
                "search_ns": "10",
                "end_to_end_ns": "10",
            },
            {
                "case_id": "stage-b",
                "algorithm": "naive",
                "preprocessing_ns": "0",
                "search_ns": "20",
                "end_to_end_ns": "20",
            },
        ]
        saved = [
            {
                key: "" if value is None else str(value)
                for key, value in row.items()
            }
            for row in summarize_raw_rows(raw)
        ]
        self.assertTrue(_validate_summaries(raw, list(reversed(saved))))

    def test_theoretical_comparison_formulas_match_small_constructed_inputs(self):
        from src.boyer_moore import boyer_moore_search_with_stats
        from src.kmp import kmp_search_with_comparisons
        from src.naive import naive_search_with_comparisons

        for n in range(2, 9):
            for m in range(2, n + 1):
                cases = (
                    ("repeated_full_match", "A" * n, "A" * m),
                    ("repeated_last_character_mismatch", "A" * n, "A" * (m - 1) + "B"),
                    (
                        "periodic",
                        ("AB" * ((n + 1) // 2))[:n],
                        ("AB" * ((m + 1) // 2))[:m],
                    ),
                )
                for input_type, text, pattern in cases:
                    _, naive_comparisons = naive_search_with_comparisons(text, pattern)
                    _, _, kmp_comparisons = kmp_search_with_comparisons(text, pattern)
                    _, bm_stats = boyer_moore_search_with_stats(text, pattern)
                    measured = {
                        "naive": naive_comparisons,
                        "kmp": kmp_comparisons,
                        "boyer_moore_both": bm_stats.search_comparisons,
                    }
                    for algorithm, count in measured.items():
                        self.assertEqual(
                            theoretical_search_comparisons(
                                input_type, algorithm, n, m
                            ),
                            count,
                            (input_type, algorithm, n, m),
                        )

    def test_boyer_moore_rule_comparison_keeps_experiment_modes_separate(self):
        case = generate_case(
            text_length=12,
            pattern_length=4,
            alphabet_size=2,
            seed=2026,
            pattern_present=True,
            input_type="periodic",
        )
        cases = [case.metadata()]
        counts = []
        raw = []
        for mode in ("bad_character_only", "good_suffix_only", "both"):
            for experiment_mode in ("default", "controlled"):
                algorithm = f"boyer_moore_{mode}"
                if experiment_mode == "controlled":
                    algorithm += "_controlled"
                counts.append(
                    {
                        "case_id": case.case_id,
                        "algorithm": algorithm,
                        "mode": mode,
                        "experiment_mode": experiment_mode,
                        "preprocessing_comparisons": "3",
                        "search_comparisons": "8",
                        "pattern_shifts": "4",
                        "total_shift_distance": "8",
                        "average_shift_distance": "2.0",
                        "match_count": str(case.match_count),
                        "instrumented_result_verified": "True",
                    }
                )
                for value in (100, 120):
                    raw.append(
                        {
                            "case_id": case.case_id,
                            "algorithm": algorithm,
                            "search_ns": str(value),
                        }
                    )
        rows = build_bm_rule_comparison(cases, counts, raw)
        self.assertEqual(len(rows), 6)
        self.assertEqual(
            {row["experiment_mode"] for row in rows},
            {"default", "controlled"},
        )
        self.assertEqual({row["text_sha256"] for row in rows}, {case.text_sha256})
        self.assertEqual({row["pattern_sha256"] for row in rows}, {case.pattern_sha256})
        self.assertTrue(all(row["search_median_ns"] == 110.0 for row in rows))


if __name__ == "__main__":
    unittest.main()
