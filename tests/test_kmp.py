import unittest
from itertools import product

from src.kmp import (
    compute_lps,
    compute_lps_with_comparisons,
    kmp_search,
    kmp_search_with_comparisons,
    kmp_search_with_lps,
    kmp_search_with_lps_and_comparisons,
)
from src.naive import naive_search, naive_search_with_comparisons


class KmpTests(unittest.TestCase):
    def test_lps_examples(self):
        cases = (
            ("", []),
            ("A", [0]),
            ("ABCD", [0, 0, 0, 0]),
            ("AAAA", [0, 1, 2, 3]),
            ("ABABAC", [0, 0, 1, 2, 3, 0]),
            ("AABAACAABAA", [0, 1, 0, 1, 2, 0, 1, 2, 3, 4, 5]),
        )
        for pattern, expected in cases:
            with self.subTest(pattern=pattern):
                self.assertEqual(compute_lps(pattern), expected)

    def test_search_examples(self):
        cases = (
            ("hello world", "world", [6]),
            ("abcabcabc", "abc", [0, 3, 6]),
            ("AAAAA", "AAA", [0, 1, 2]),
            ("abcdef", "xyz", []),
            ("abc", "", [0, 1, 2, 3]),
            ("ab", "abc", []),
            ("가나다가😀가", "가", [0, 3, 5]),
            ("café☕café", "fé", [2, 7]),
        )
        for text, pattern, expected in cases:
            with self.subTest(text=text, pattern=pattern):
                self.assertEqual(kmp_search(text, pattern), expected)

    def test_search_with_precomputed_lps(self):
        text = "ABABABACABABAC"
        pattern = "ABABAC"
        lps = compute_lps(pattern)
        self.assertEqual(kmp_search_with_lps(text, pattern, lps), [2, 8])

    def test_precomputed_lps_reused_without_mutation(self):
        pattern = "ABABAC"
        lps = compute_lps(pattern)
        original_lps = lps.copy()
        cases = (
            ("ABABABACABABAC", [2, 8]),
            ("ABABAC", [0]),
            ("ZZABABAC", [2]),
            ("ABC", []),
        )

        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(kmp_search_with_lps(text, pattern, lps), expected)
                self.assertEqual(lps, original_lps)

        counted, _ = kmp_search_with_lps_and_comparisons(
            "ABABABACABABAC", pattern, lps
        )
        self.assertEqual(counted, [2, 8])
        self.assertEqual(lps, original_lps)

    def test_counting_apis_match_uninstrumented_results(self):
        text, pattern = "AAAAAA", "AAAAB"
        expected = kmp_search(text, pattern)
        counted, preprocessing_comparisons, search_comparisons = (
            kmp_search_with_comparisons(text, pattern)
        )
        lps, lps_comparisons = compute_lps_with_comparisons(pattern)
        counted_search, reused_search_comparisons = (
            kmp_search_with_lps_and_comparisons(text, pattern, lps)
        )

        self.assertEqual(counted, expected)
        self.assertEqual(counted_search, expected)
        self.assertEqual(preprocessing_comparisons, lps_comparisons)
        self.assertEqual(search_comparisons, reused_search_comparisons)
        self.assertGreater(preprocessing_comparisons, 0)
        self.assertGreater(search_comparisons, 0)

    def test_comparison_counts_on_repeated_input(self):
        text, pattern = "A" * 40, "A" * 15 + "B"
        _, naive_comparisons = naive_search_with_comparisons(text, pattern)
        positions, preprocessing_comparisons, search_comparisons = (
            kmp_search_with_comparisons(text, pattern)
        )

        self.assertEqual(positions, [])
        self.assertEqual(naive_comparisons, 400)
        self.assertEqual(preprocessing_comparisons, 29)
        self.assertEqual(search_comparisons, 65)

    def test_exhaustive_binary_strings_against_references(self):
        checked = 0
        for text_length in range(8):
            for text_characters in product("AB", repeat=text_length):
                text = "".join(text_characters)
                for pattern_length in range(5):
                    for pattern_characters in product("AB", repeat=pattern_length):
                        pattern = "".join(pattern_characters)
                        expected = [
                            start
                            for start in range(len(text) - len(pattern) + 1)
                            if text[start : start + len(pattern)] == pattern
                        ]
                        ordinary = kmp_search(text, pattern)
                        counted, _, _ = kmp_search_with_comparisons(text, pattern)
                        naive = naive_search(text, pattern)
                        with self.subTest(text=text, pattern=pattern):
                            self.assertEqual(ordinary, expected)
                            self.assertEqual(counted, expected)
                            self.assertEqual(ordinary, counted)
                            self.assertEqual(ordinary, naive)
                        checked += 1

        self.assertEqual(checked, 7905)
        print(f"KMP exhaustive input combinations checked: {checked}")

    def test_exhaustive_lps_against_prefix_suffix_reference(self):
        checked = 0
        for pattern_length in range(9):
            for characters in product("AB", repeat=pattern_length):
                pattern = "".join(characters)
                expected = [0] * pattern_length
                for end in range(pattern_length):
                    prefix_suffix_lengths = [
                        length
                        for length in range(1, end + 1)
                        if pattern[:length] == pattern[end - length + 1 : end + 1]
                    ]
                    expected[end] = max(prefix_suffix_lengths, default=0)

                with self.subTest(pattern=pattern):
                    self.assertEqual(compute_lps(pattern), expected)
                checked += 1

        self.assertEqual(checked, 511)
        print(f"KMP exhaustive LPS patterns checked: {checked}")


if __name__ == "__main__":
    unittest.main()
