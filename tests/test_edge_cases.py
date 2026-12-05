import unittest

from src.boyer_moore import (
    boyer_moore_search,
    boyer_moore_search_with_preprocessing,
    boyer_moore_search_with_stats,
    preprocess_boyer_moore,
)
from src.kmp import (
    compute_lps,
    kmp_search,
    kmp_search_with_comparisons,
    kmp_search_with_lps,
)
from src.naive import naive_search, naive_search_with_comparisons


RULE_MODES = ("bad_character_only", "good_suffix_only", "both")
CASES = (
    ("한글English가", "English", [2]),
    ("숫자 12\t공백\n!@#$", "\t공백\n", [5]),
    ("a😀b😀c", "😀", [1, 3]),
    ("AAAAAA", "AAA", [0, 1, 2, 3]),
    ("same", "same", [0]),
    ("ab", "abc", []),
    ("", "x", []),
    ("", "", [0]),
    ("abc", "", [0, 1, 2, 3]),
    ("e\u0301é", "e\u0301", [0]),
    ("e\u0301é", "é", [2]),
)


class EdgeCaseTests(unittest.TestCase):
    def test_unicode_and_boundary_cases_across_all_apis(self):
        for text, pattern, expected in CASES:
            with self.subTest(text=text, pattern=pattern):
                self.assertEqual(naive_search(text, pattern), expected)
                counted_naive, _ = naive_search_with_comparisons(text, pattern)
                self.assertEqual(counted_naive, expected)

                self.assertEqual(kmp_search(text, pattern), expected)
                counted_kmp, _, _ = kmp_search_with_comparisons(text, pattern)
                self.assertEqual(counted_kmp, expected)
                lps = compute_lps(pattern)
                lps_before = lps.copy()
                self.assertEqual(kmp_search_with_lps(text, pattern, lps), expected)
                self.assertEqual(lps, lps_before)

                tables = preprocess_boyer_moore(pattern)
                bad_character_before = dict(tables.bad_character)
                good_suffix_before = tables.good_suffix
                for mode in RULE_MODES:
                    for experiment_mode in ("default", "controlled"):
                        with self.subTest(
                            mode=mode, experiment_mode=experiment_mode
                        ):
                            self.assertEqual(
                                boyer_moore_search(
                                    text,
                                    pattern,
                                    mode=mode,
                                    experiment_mode=experiment_mode,
                                ),
                                expected,
                            )
                            counted, stats = boyer_moore_search_with_stats(
                                text,
                                pattern,
                                mode=mode,
                                experiment_mode=experiment_mode,
                            )
                            self.assertEqual(counted, expected)
                            self.assertEqual(
                                boyer_moore_search_with_preprocessing(
                                    text,
                                    pattern,
                                    tables,
                                    mode=mode,
                                    experiment_mode=experiment_mode,
                                ),
                                expected,
                            )
                            self.assertGreaterEqual(stats.search_comparisons, 0)
                self.assertEqual(dict(tables.bad_character), bad_character_before)
                self.assertEqual(tables.good_suffix, good_suffix_before)

    def test_controlled_mode_uses_one_shift_after_every_full_match(self):
        text, pattern = "ABCDABCD", "ABCD"
        tables = preprocess_boyer_moore(pattern)
        expected_traces = {
            "bad_character_only": (
                ((0, 4, 1), (1, 1, 3), (4, 4, 1)),
                ((0, 4, 1), (1, 1, 3), (4, 4, 1)),
            ),
            "good_suffix_only": (
                ((0, 4, 4), (4, 4, 4)),
                (
                    (0, 4, 1),
                    (1, 1, 1),
                    (2, 1, 1),
                    (3, 1, 1),
                    (4, 4, 1),
                ),
            ),
            "both": (
                ((0, 4, 4), (4, 4, 4)),
                ((0, 4, 1), (1, 1, 3), (4, 4, 1)),
            ),
        }
        print(
            "Boyer-Moore trace (alignment/comparisons/shift), "
            "then aggregate comparisons/shifts/distance:"
        )
        for mode in RULE_MODES:
            expected_stats = tuple(
                (
                    sum(step[1] for step in trace),
                    len(trace),
                    sum(step[2] for step in trace),
                )
                for trace in expected_traces[mode]
            )
            with self.subTest(mode=mode):
                positions, stats = boyer_moore_search_with_stats(
                    text, pattern, preprocessing=tables, mode=mode
                )
                controlled_positions, controlled_stats = (
                    boyer_moore_search_with_stats(
                        text,
                        pattern,
                        preprocessing=tables,
                        mode=mode,
                        experiment_mode="controlled",
                    )
                )
                self.assertEqual(positions, [0, 4])
                self.assertEqual(controlled_positions, positions)
                self.assertEqual(
                    (
                        stats.search_comparisons,
                        stats.pattern_shifts,
                        stats.total_shift_distance,
                    ),
                    expected_stats[0],
                )
                self.assertEqual(
                    (
                        controlled_stats.search_comparisons,
                        controlled_stats.pattern_shifts,
                        controlled_stats.total_shift_distance,
                    ),
                    expected_stats[1],
                )
                self.assertEqual(stats.preprocessing_comparisons, 0)
                self.assertEqual(controlled_stats.preprocessing_comparisons, 0)
                print(
                    f"  {mode}: default_trace={expected_traces[mode][0]}, "
                    f"stats={expected_stats[0]}; "
                    f"controlled_trace={expected_traces[mode][1]}, "
                    f"stats={expected_stats[1]}"
                )


if __name__ == "__main__":
    unittest.main()
