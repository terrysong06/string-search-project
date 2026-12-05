import unittest
from itertools import product

from src.boyer_moore import (
    bad_character_shift,
    boyer_moore_search,
    boyer_moore_search_with_preprocessing,
    boyer_moore_search_with_stats,
    good_suffix_shift,
    preprocess_boyer_moore,
    preprocess_boyer_moore_with_comparisons,
)
from src.kmp import kmp_search, kmp_search_with_comparisons
from src.naive import naive_search, naive_search_with_comparisons


RULE_MODES = ("bad_character_only", "good_suffix_only", "both")


def sliced_positions(text, pattern):
    if not pattern:
        return list(range(len(text) + 1))
    return [
        start
        for start in range(len(text) - len(pattern) + 1)
        if text[start : start + len(pattern)] == pattern
    ]


def good_suffix_reference(pattern, mismatch_index):
    """Find the smallest safe shift by checking the known matched characters."""
    pattern_length = len(pattern)
    if mismatch_index < -1 or mismatch_index >= pattern_length:
        raise ValueError("mismatch index is outside the pattern")

    for distance in range(1, pattern_length + 1):
        overlaps_match = all(
            pattern[index - distance] == pattern[index]
            for index in range(max(mismatch_index + 1, distance), pattern_length)
        )
        preceding_character_is_safe = (
            mismatch_index - distance < 0
            or pattern[mismatch_index - distance] != pattern[mismatch_index]
            if mismatch_index >= 0
            else True
        )
        if overlaps_match and preceding_character_is_safe:
            return distance
    raise AssertionError("no safe good-suffix shift found")


class BoyerMooreTests(unittest.TestCase):
    def test_bad_character_preprocessing_and_shifts(self):
        tables = preprocess_boyer_moore("ABCAAB")
        self.assertEqual(dict(tables.bad_character), {"A": 4, "B": 5, "C": 2})
        self.assertEqual(bad_character_shift(tables.bad_character, "C", 5), 3)
        self.assertEqual(bad_character_shift(tables.bad_character, "A", 2), 1)
        self.assertEqual(bad_character_shift(tables.bad_character, "Z", 5), 6)
        for character in "ABCZ":
            self.assertGreater(
                bad_character_shift(tables.bad_character, character, 5), 0
            )

    def test_both_rules_choose_the_larger_safe_mismatch_shift(self):
        cases = (
            ("AAC", "AAB", 2, "C", 3, 1),
            ("BAB", "AAB", 0, "B", 1, 3),
        )
        for text, pattern, mismatch_index, character, bad_shift, suffix_shift in cases:
            tables = preprocess_boyer_moore(pattern)
            self.assertEqual(
                bad_character_shift(tables.bad_character, character, mismatch_index),
                bad_shift,
            )
            self.assertEqual(
                good_suffix_shift(tables.good_suffix, mismatch_index), suffix_shift
            )
            for mode, expected_shift in (
                ("bad_character_only", bad_shift),
                ("good_suffix_only", suffix_shift),
                ("both", max(bad_shift, suffix_shift)),
            ):
                with self.subTest(
                    pattern=pattern, mismatch_index=mismatch_index, mode=mode
                ):
                    positions, stats = boyer_moore_search_with_stats(
                        text, pattern, mode=mode
                    )
                    self.assertEqual(positions, [])
                    self.assertEqual(stats.pattern_shifts, 1)
                    self.assertEqual(stats.total_shift_distance, expected_shift)
                    self.assertGreater(stats.total_shift_distance, 0)

    def test_good_suffix_preprocessing_and_independent_shifts(self):
        checked = 0
        for pattern_length in range(1, 8):
            for characters in product("AB", repeat=pattern_length):
                pattern = "".join(characters)
                tables = preprocess_boyer_moore(pattern)
                for mismatch_index in range(pattern_length):
                    shift = good_suffix_shift(tables.good_suffix, mismatch_index)
                    with self.subTest(pattern=pattern, mismatch_index=mismatch_index):
                        self.assertGreater(shift, 0)
                        self.assertEqual(
                            shift,
                            good_suffix_reference(pattern, mismatch_index),
                        )
                    checked += 1
                self.assertGreater(tables.good_suffix[0], 0)
                self.assertEqual(
                    tables.good_suffix[0],
                    good_suffix_reference(pattern, -1),
                    msg=f"full-match shift for {pattern!r}",
                )

        self.assertEqual(checked, 1538)

    def test_overlapping_matches_and_repeated_occurrences(self):
        for mode in RULE_MODES:
            with self.subTest(mode=mode):
                self.assertEqual(
                    boyer_moore_search("AAAAA", "AAA", mode=mode), [0, 1, 2]
                )
                self.assertEqual(
                    boyer_moore_search("abcabcabc", "abc", mode=mode), [0, 3, 6]
                )

    def test_post_match_shift_changes_mode_comparison_counts(self):
        text, pattern = "ABCDABCD", "ABCD"
        results = {
            mode: boyer_moore_search_with_stats(text, pattern, mode=mode)
            for mode in RULE_MODES
        }

        for positions, _ in results.values():
            self.assertEqual(positions, [0, 4])
        self.assertEqual(results["bad_character_only"][1].search_comparisons, 9)
        self.assertEqual(results["bad_character_only"][1].pattern_shifts, 3)
        self.assertEqual(results["good_suffix_only"][1].search_comparisons, 8)
        self.assertEqual(results["good_suffix_only"][1].pattern_shifts, 2)
        self.assertEqual(results["both"], results["good_suffix_only"])

    def test_boundaries_and_match_absence(self):
        cases = (
            ("", "A", []),
            ("ABC", "", [0, 1, 2, 3]),
            ("", "", [0]),
            ("AB", "ABC", []),
            ("abcdef", "xyz", []),
            ("hello world", "world", [6]),
        )
        for text, pattern, expected in cases:
            for mode in RULE_MODES:
                with self.subTest(text=text, pattern=pattern, mode=mode):
                    self.assertEqual(
                        boyer_moore_search(text, pattern, mode=mode), expected
                    )

    def test_korean_and_unicode(self):
        self.assertEqual(boyer_moore_search("가나다가😀가", "가"), [0, 3, 5])
        self.assertEqual(boyer_moore_search("café☕café", "fé"), [2, 7])

    def test_preprocessing_is_reusable_and_unchanged(self):
        pattern = "ABABAC"
        tables = preprocess_boyer_moore(pattern)
        bad_character_before = dict(tables.bad_character)
        good_suffix_before = tables.good_suffix
        cases = (
            ("ABABABACABABAC", [2, 8]),
            ("ABABAC", [0]),
            ("ZZABABAC", [2]),
            ("ABC", []),
        )
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(
                    boyer_moore_search_with_preprocessing(text, pattern, tables),
                    expected,
                )
                self.assertEqual(dict(tables.bad_character), bad_character_before)
                self.assertEqual(tables.good_suffix, good_suffix_before)

        with self.assertRaises(TypeError):
            tables.bad_character["Z"] = 0
        with self.assertRaises(ValueError):
            boyer_moore_search_with_preprocessing("ABABAC", "ABC", tables)

    def test_counting_apis_and_shift_statistics(self):
        text, pattern = "ABABABACABABAC", "ABABAC"
        for mode in RULE_MODES:
            with self.subTest(mode=mode):
                expected = boyer_moore_search(text, pattern, mode=mode)
                counted, stats = boyer_moore_search_with_stats(
                    text, pattern, mode=mode
                )
                tables, preprocessing_comparisons = (
                    preprocess_boyer_moore_with_comparisons(pattern)
                )
                reused, reused_stats = boyer_moore_search_with_stats(
                    text, pattern, preprocessing=tables, mode=mode
                )
                self.assertEqual(counted, expected)
                self.assertEqual(reused, expected)
                self.assertEqual(
                    stats.preprocessing_comparisons, preprocessing_comparisons
                )
                self.assertEqual(reused_stats.preprocessing_comparisons, 0)
                self.assertEqual(
                    stats.search_comparisons, reused_stats.search_comparisons
                )
                self.assertEqual(stats.pattern_shifts, reused_stats.pattern_shifts)
                self.assertEqual(
                    stats.total_shift_distance, reused_stats.total_shift_distance
                )
                self.assertGreater(stats.search_comparisons, 0)
                self.assertGreater(stats.pattern_shifts, 0)
                self.assertGreater(stats.total_shift_distance, 0)
                self.assertEqual(
                    stats.average_shift_distance,
                    stats.total_shift_distance / stats.pattern_shifts,
                )

    def test_empty_and_too_long_counting_stats_are_zero(self):
        for text, pattern, expected in (("", "A", []), ("ABC", "", [0, 1, 2, 3])):
            for mode in RULE_MODES:
                with self.subTest(text=text, pattern=pattern, mode=mode):
                    positions, stats = boyer_moore_search_with_stats(
                        text, pattern, mode=mode
                    )
                    self.assertEqual(positions, expected)
                    self.assertEqual(stats.search_comparisons, 0)
                    self.assertEqual(stats.pattern_shifts, 0)
                    self.assertEqual(stats.total_shift_distance, 0)
                    self.assertEqual(stats.average_shift_distance, 0)

    def test_exhaustive_binary_strings_against_independent_references(self):
        checked = 0
        for text_length in range(8):
            for text_characters in product("AB", repeat=text_length):
                text = "".join(text_characters)
                for pattern_length in range(5):
                    for pattern_characters in product("AB", repeat=pattern_length):
                        pattern = "".join(pattern_characters)
                        expected = sliced_positions(text, pattern)
                        naive = naive_search(text, pattern)
                        kmp = kmp_search(text, pattern)
                        for mode in RULE_MODES:
                            ordinary = boyer_moore_search(text, pattern, mode=mode)
                            counted, _ = boyer_moore_search_with_stats(
                                text, pattern, mode=mode
                            )
                            controlled = boyer_moore_search(
                                text,
                                pattern,
                                mode=mode,
                                experiment_mode="controlled",
                            )
                            controlled_counted, _ = boyer_moore_search_with_stats(
                                text,
                                pattern,
                                mode=mode,
                                experiment_mode="controlled",
                            )
                            with self.subTest(
                                text=text, pattern=pattern, mode=mode
                            ):
                                self.assertEqual(ordinary, expected)
                                self.assertEqual(counted, expected)
                                self.assertEqual(controlled, expected)
                                self.assertEqual(controlled_counted, expected)
                                self.assertEqual(ordinary, naive)
                                self.assertEqual(ordinary, kmp)
                        checked += 1

        self.assertEqual(checked, 7905)
        print(f"Boyer-Moore exhaustive input combinations checked: {checked}")

    def test_exhaustive_ternary_strings_against_independent_references(self):
        checked = 0
        for text_length in range(7):
            for text_characters in product("ABC", repeat=text_length):
                text = "".join(text_characters)
                for pattern_length in range(5):
                    for pattern_characters in product("ABC", repeat=pattern_length):
                        pattern = "".join(pattern_characters)
                        expected = sliced_positions(text, pattern)
                        naive = naive_search(text, pattern)
                        counted_naive, _ = naive_search_with_comparisons(text, pattern)
                        kmp = kmp_search(text, pattern)
                        counted_kmp, _, _ = kmp_search_with_comparisons(
                            text, pattern
                        )
                        self.assertEqual(naive, expected)
                        self.assertEqual(counted_naive, expected)
                        self.assertEqual(kmp, expected)
                        self.assertEqual(counted_kmp, expected)

                        for mode in RULE_MODES:
                            ordinary = boyer_moore_search(text, pattern, mode=mode)
                            counted, _ = boyer_moore_search_with_stats(
                                text, pattern, mode=mode
                            )
                            controlled = boyer_moore_search(
                                text,
                                pattern,
                                mode=mode,
                                experiment_mode="controlled",
                            )
                            controlled_counted, _ = boyer_moore_search_with_stats(
                                text,
                                pattern,
                                mode=mode,
                                experiment_mode="controlled",
                            )
                            self.assertEqual(ordinary, expected)
                            self.assertEqual(counted, expected)
                            self.assertEqual(controlled, expected)
                            self.assertEqual(controlled_counted, expected)
                        checked += 1

        self.assertEqual(checked, 132253)
        print(f"Ternary exhaustive input combinations checked: {checked}")

    def test_repeated_full_matches_without_galil_rule(self):
        text_length = 1000
        text = "A" * text_length
        print("Repeated full matches (search comparisons, match count):")
        for pattern_length in (5, 10, 50, 100):
            pattern = "A" * pattern_length
            expected_matches = text_length - pattern_length + 1
            theoretical_comparisons = expected_matches * pattern_length

            naive_positions, naive_comparisons = naive_search_with_comparisons(
                text, pattern
            )
            kmp_positions, _, kmp_comparisons = kmp_search_with_comparisons(
                text, pattern
            )
            expected_positions = list(range(expected_matches))
            self.assertEqual(naive_positions, expected_positions)
            self.assertEqual(kmp_positions, expected_positions)
            self.assertEqual(naive_comparisons, theoretical_comparisons)
            self.assertEqual(kmp_comparisons, text_length)

            mode_results = []
            for mode in RULE_MODES:
                positions, stats = boyer_moore_search_with_stats(
                    text, pattern, mode=mode
                )
                self.assertEqual(positions, expected_positions)
                self.assertEqual(stats.search_comparisons, theoretical_comparisons)
                self.assertEqual(stats.pattern_shifts, expected_matches)
                self.assertEqual(stats.total_shift_distance, expected_matches)
                self.assertEqual(stats.average_shift_distance, 1.0)
                mode_results.append(
                    f"{mode}={stats.search_comparisons}/{len(positions)}"
                )

            print(
                f"  m={pattern_length}: theory={theoretical_comparisons}, "
                f"Naive={naive_comparisons}/{len(naive_positions)}, "
                f"KMP={kmp_comparisons}/{len(kmp_positions)}, "
                + ", ".join(mode_results)
            )

    def test_preprocessing_comparison_count_is_separate(self):
        pattern = "ABABAC"
        tables, preprocessing_comparisons = preprocess_boyer_moore_with_comparisons(
            pattern
        )
        self.assertEqual(tables, preprocess_boyer_moore(pattern))
        positions, stats = boyer_moore_search_with_stats(
            "ABABABACABABAC", pattern
        )
        self.assertEqual(positions, [2, 8])
        self.assertEqual(stats.preprocessing_comparisons, preprocessing_comparisons)
        self.assertNotEqual(
            stats.preprocessing_comparisons, stats.search_comparisons
        )
        _, reused_stats = boyer_moore_search_with_stats(
            "ABABABACABABAC", pattern, preprocessing=tables
        )
        self.assertEqual(reused_stats.preprocessing_comparisons, 0)
        self.assertEqual(reused_stats.search_comparisons, stats.search_comparisons)


if __name__ == "__main__":
    unittest.main()
