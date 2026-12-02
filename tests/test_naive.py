import unittest
from itertools import product

from src.naive import naive_search, naive_search_with_comparisons


class NaiveSearchTests(unittest.TestCase):
    def test_single_match(self):
        self.assertEqual(naive_search("hello world", "world"), [6])

    def test_multiple_matches(self):
        self.assertEqual(naive_search("abcabcabc", "abc"), [0, 3, 6])

    def test_abcabc(self):
        self.assertEqual(naive_search("ABCABC", "ABC"), [0, 3])

    def test_overlapping_matches(self):
        self.assertEqual(naive_search("AAAAA", "AAA"), [0, 1, 2])

    def test_pattern_not_found(self):
        self.assertEqual(naive_search("abcdef", "xyz"), [])

    def test_pattern_longer_than_text(self):
        self.assertEqual(naive_search("ab", "abc"), [])

    def test_empty_text(self):
        self.assertEqual(naive_search("", "a"), [])

    def test_empty_pattern(self):
        self.assertEqual(naive_search("abc", ""), [0, 1, 2, 3])

    def test_both_empty(self):
        self.assertEqual(naive_search("", ""), [0])

    def test_text_equals_pattern(self):
        self.assertEqual(naive_search("pattern", "pattern"), [0])

    def test_korean_and_unicode(self):
        self.assertEqual(naive_search("가나다가😀가", "가"), [0, 3, 5])
        self.assertEqual(naive_search("café☕café", "fé"), [2, 7])

    def test_counting_search_returns_same_positions(self):
        expected = naive_search("ABABABA", "ABA")
        positions, _ = naive_search_with_comparisons("ABABABA", "ABA")
        self.assertEqual(positions, expected)

    def test_theoretical_comparison_counts(self):
        cases = (
            ("AAAAA", "AAA", 9),
            ("AAAAA", "B", 5),
            ("AAAAAA", "AAAB", 12),
            ("ABC", "", 0),
        )
        for text, pattern, expected in cases:
            with self.subTest(text=text, pattern=pattern):
                _, comparisons = naive_search_with_comparisons(text, pattern)
                self.assertEqual(comparisons, expected)

    def test_exhaustive_binary_strings_against_slicing_reference(self):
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

                        positions = naive_search(text, pattern)
                        counted_positions, comparisons = (
                            naive_search_with_comparisons(text, pattern)
                        )
                        with self.subTest(text=text, pattern=pattern):
                            self.assertEqual(positions, expected)
                            self.assertEqual(counted_positions, expected)
                            self.assertEqual(counted_positions, positions)
                            if 1 <= len(pattern) <= len(text):
                                comparison_bound = (
                                    len(text) - len(pattern) + 1
                                ) * len(pattern)
                                self.assertLessEqual(comparisons, comparison_bound)
                        checked += 1

        self.assertEqual(checked, 7905)
        print(f"Exhaustive input combinations checked: {checked}")


if __name__ == "__main__":
    unittest.main()
