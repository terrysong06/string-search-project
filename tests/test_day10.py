import gc
import csv
import json
from pathlib import Path
import tempfile
import tracemalloc
import unittest

from experiments.analyze_day10 import analyze, break_even_estimate
from experiments.day10 import (
    _alphabet_case,
    _make_reuse_case,
    _memory_measure,
    _pattern_cases,
    _reuse_counts,
    _run_reuse_strategy,
    run_alphabet,
    run_memory,
    run_preprocessing,
    run_reuse,
)
from experiments.datasets import generate_length_case


class Day10PreprocessingTests(unittest.TestCase):
    def test_preprocessing_cases_cover_seeded_and_unique_deterministic_patterns(self):
        cases = _pattern_cases()
        self.assertEqual(len(cases), 48)
        deterministic = [
            row for row in cases
            if row["pattern_type"] != "uniform_random"
        ]
        self.assertEqual(len(deterministic), 12)
        self.assertEqual(len({row["pattern_sha256"] for row in deterministic}), 12)
        self.assertEqual(
            {row["pattern_length"] for row in cases},
            {5, 10, 50, 100, 1_000, 10_000},
        )


class Day10MemoryTests(unittest.TestCase):
    def test_tracemalloc_is_stopped_and_gc_state_is_preserved(self):
        previous_gc_state = gc.isenabled()
        result, retained, peak = _memory_measure(lambda: [bytearray(32)])
        self.assertEqual(len(result), 1)
        self.assertGreaterEqual(peak, retained)
        self.assertFalse(tracemalloc.is_tracing())
        self.assertEqual(gc.isenabled(), previous_gc_state)

    def test_tracemalloc_is_stopped_when_measured_call_fails(self):
        with self.assertRaisesRegex(RuntimeError, "measurement failure"):
            _memory_measure(lambda: (_ for _ in ()).throw(RuntimeError("measurement failure")))
        self.assertFalse(tracemalloc.is_tracing())


class Day10ReuseTests(unittest.TestCase):
    def test_reuse_strategies_return_same_results_and_count_preprocessing_once(self):
        case = _make_reuse_case(80, 5, "random26_present", 42, 3)
        texts = case["texts"]
        expected = case["expected"]
        pattern = case["pattern"]
        for strategy in ("naive", "kmp_each", "kmp_reuse", "bm_each", "bm_reuse"):
            total, first_preprocess, preprocess, search = _run_reuse_strategy(
                strategy, texts, pattern, expected
            )
            self.assertGreaterEqual(total, preprocess + search)
            self.assertGreaterEqual(first_preprocess, 0)
        rows = {
            row["strategy"]: row
            for row in _reuse_counts(
                case, 3, ("naive", "kmp_each", "kmp_reuse", "bm_each", "bm_reuse")
            )
        }
        self.assertEqual(rows["kmp_each"]["preprocessing_count"], 3)
        self.assertEqual(rows["kmp_reuse"]["preprocessing_count"], 1)
        self.assertEqual(rows["bm_each"]["preprocessing_count"], 3)
        self.assertEqual(rows["bm_reuse"]["preprocessing_count"], 1)
        self.assertEqual(
            rows["kmp_each"]["search_comparisons"],
            rows["kmp_reuse"]["search_comparisons"],
        )
        self.assertEqual(
            rows["bm_each"]["search_comparisons"],
            rows["bm_reuse"]["search_comparisons"],
        )

    def test_periodic_repeated_text_list_is_explicitly_marked(self):
        case = _make_reuse_case(40, 6, "periodic_present", 42, 5)
        self.assertTrue(case["duplicate_text_list"])
        self.assertEqual(len(set(case["text_sha256s"])), 1)


class Day10AlphabetTests(unittest.TestCase):
    def test_same_n_alphabet_and_seed_share_text_across_pattern_lengths(self):
        short, short_record = _alphabet_case(100, 5, 4, 42, True)
        long, long_record = _alphabet_case(100, 10, 4, 42, False)
        self.assertIsNotNone(short)
        self.assertIsNotNone(long)
        self.assertEqual(short_record["text_sha256"], long_record["text_sha256"])
        self.assertEqual(short.text, long.text)
        self.assertFalse(long_record["actual_pattern_present"])
        day7_case = generate_length_case(
            text_length=100,
            pattern_length=5,
            alphabet_size=4,
            seed=42,
            pattern_present=True,
        )
        self.assertEqual(short.text_sha256, day7_case.text_sha256)
        self.assertEqual(short.pattern_sha256, day7_case.pattern_sha256)

    def test_full_candidate_validation_records_impossibility_without_fabrication(self):
        case, record = _alphabet_case(20, 1, 2, 42, False)
        self.assertIsNone(case)
        self.assertEqual(record["status"], "not_run_all_patterns_verified_present")
        self.assertEqual(record["generation_status"], "all_possible_patterns_verified_present")
        self.assertEqual(record["possible_pattern_count"], 2)

    def test_break_even_integer_rule_and_no_finite_case(self):
        self.assertEqual(break_even_estimate(10, 8, 6), (5.0, 6, "finite_estimate"))
        self.assertEqual(
            break_even_estimate(10, 5, 5),
            ("", "", "no_finite_break_even_when_S_N_le_S_A"),
        )
        self.assertEqual(break_even_estimate(0, 10, 5), (0.0, 1, "finite_estimate"))


class Day10RunnerSmokeTests(unittest.TestCase):
    def test_preprocessing_runner_writes_raw_counts_and_metadata(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = json.loads(Path("configs/preprocessing_experiment.json").read_text())
            config.update({"warmups": 0, "repetitions": 1})
            config_path = Path(temporary) / "preprocessing.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            directory = run_preprocessing(config_path, Path(temporary) / "results")
            with (directory / "raw.csv").open(encoding="utf-8") as file:
                self.assertEqual(sum(1 for _ in file) - 1, 144)
            metadata = json.loads((directory / "metadata.json").read_text())
            self.assertEqual(metadata["case_count"], 48)
            self.assertIn("experiments/day10.py", metadata["provenance"]["source_sha256"])

    def test_memory_runner_keeps_tracing_separate_and_restores_state(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = json.loads(Path("configs/memory_experiment.json").read_text())
            config.update(
                {
                    "memory_repetitions": 1,
                    "preprocessing_pattern_lengths": [5],
                    "search_text_lengths": [100],
                    "search_pattern_lengths": [5],
                }
            )
            config_path = Path(temporary) / "memory.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            directory = run_memory(config_path, Path(temporary) / "results")
            self.assertFalse(tracemalloc.is_tracing())
            metadata = json.loads((directory / "metadata.json").read_text())
            self.assertEqual(metadata["stage"], "B")
            self.assertIn("not process RSS", metadata["measurement_scope"])

    def test_reuse_runner_records_batch_rows_and_unrun_schema(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = json.loads(Path("configs/reuse_experiment.json").read_text())
            config.update(
                {
                    "warmups": 0,
                    "repetitions": 1,
                    "search_counts": [1, 2],
                    "text_lengths": [30],
                    "pattern_lengths": [5],
                    "input_types": ["random4_present", "repeated_full_match", "periodic_absent"],
                    "max_text_list_length": 2,
                }
            )
            config_path = Path(temporary) / "reuse.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            directory = run_reuse(config_path, Path(temporary) / "results")
            with (directory / "raw.csv").open(newline="", encoding="utf-8") as file:
                self.assertEqual(len(list(csv.DictReader(file))), 30)
            with (directory / "counts.csv").open(newline="", encoding="utf-8") as file:
                counts = list(csv.DictReader(file))
            self.assertTrue(counts)
            self.assertEqual(
                {row["preprocessing_count"] for row in counts if row["strategy"] == "kmp_reuse"},
                {"1"},
            )

    def test_alphabet_runner_records_generated_and_unrun_conditions(self):
        with tempfile.TemporaryDirectory() as temporary:
            config = json.loads(Path("configs/alphabet_experiment.json").read_text())
            config.update(
                {
                    "warmups": 0,
                    "repetitions": 1,
                    "input_seeds": [42],
                    "text_lengths": [20],
                    "pattern_lengths": [1],
                    "alphabet_sizes": [2],
                }
            )
            config_path = Path(temporary) / "alphabet.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            directory = run_alphabet(config_path, Path(temporary) / "results")
            records = json.loads((directory / "cases.json").read_text())
            self.assertEqual(len(records), 2)
            self.assertTrue(any(row["status"] == "measured" for row in records))
            self.assertTrue(any(row["status"].startswith("not_run_") for row in records))
            metadata = json.loads((directory / "metadata.json").read_text())
            self.assertEqual(metadata["day10"]["target_case_count"], 2)

    def test_analyzer_writes_recomputed_summaries_and_break_even_rows(self):
        with tempfile.TemporaryDirectory() as temporary:
            preprocessing_config = json.loads(
                Path("configs/preprocessing_experiment.json").read_text()
            )
            preprocessing_config.update({"warmups": 0, "repetitions": 1})
            preprocessing_path = Path(temporary) / "preprocessing.json"
            preprocessing_path.write_text(json.dumps(preprocessing_config))
            preprocessing = run_preprocessing(
                preprocessing_path, Path(temporary) / "preprocessing"
            )

            memory_config = json.loads(Path("configs/memory_experiment.json").read_text())
            memory_config.update(
                {
                    "memory_repetitions": 1,
                    "preprocessing_pattern_lengths": [5],
                    "search_text_lengths": [30],
                    "search_pattern_lengths": [5],
                }
            )
            memory_path = Path(temporary) / "memory.json"
            memory_path.write_text(json.dumps(memory_config))
            memory = run_memory(memory_path, Path(temporary) / "memory")

            reuse_config = json.loads(Path("configs/reuse_experiment.json").read_text())
            reuse_config.update(
                {
                    "warmups": 0,
                    "repetitions": 1,
                    "search_counts": [1, 2],
                    "text_lengths": [30],
                    "pattern_lengths": [5],
                    "input_types": ["random4_present"],
                    "max_text_list_length": 2,
                }
            )
            reuse_path = Path(temporary) / "reuse.json"
            reuse_path.write_text(json.dumps(reuse_config))
            reuse = run_reuse(reuse_path, Path(temporary) / "reuse")

            alphabet_config = json.loads(Path("configs/alphabet_experiment.json").read_text())
            alphabet_config.update(
                {
                    "warmups": 0,
                    "repetitions": 1,
                    "input_seeds": [42],
                    "text_lengths": [20],
                    "pattern_lengths": [1],
                    "alphabet_sizes": [2],
                }
            )
            alphabet_path = Path(temporary) / "alphabet.json"
            alphabet_path.write_text(json.dumps(alphabet_config))
            alphabet = run_alphabet(alphabet_path, Path(temporary) / "alphabet")

            analysis = analyze(
                preprocessing,
                memory,
                reuse,
                [alphabet],
                Path(temporary) / "analysis",
            )
            self.assertTrue((analysis / "preprocessing_analysis.csv").exists())
            self.assertTrue((analysis / "memory_ranges.csv").exists())
            self.assertTrue((analysis / "break_even_analysis.csv").exists())
            self.assertTrue((analysis / "alphabet_winners.csv").exists())
            validation = json.loads((analysis / "validation.json").read_text())
            self.assertIn("all_stage_data_valid", validation)


if __name__ == "__main__":
    unittest.main()
