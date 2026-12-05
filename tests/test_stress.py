import os
import random
import unittest

from src.boyer_moore import (
    boyer_moore_search,
    boyer_moore_search_with_stats,
)
from src.kmp import kmp_search, kmp_search_with_comparisons
from src.naive import naive_search, naive_search_with_comparisons


TEXT_LENGTHS = (10_000, 100_000, 1_000_000)
PATTERN_LENGTHS = (5, 10, 50, 100)
RULE_MODES = ("bad_character_only", "good_suffix_only", "both")
RUN_STRESS = os.environ.get("STRING_SEARCH_RUN_STRESS") == "1"


def find_positions(text, pattern):
    if not pattern:
        return list(range(len(text) + 1))
    positions = []
    start = text.find(pattern)
    while start != -1:
        positions.append(start)
        start = text.find(pattern, start + 1)
    return positions


def stress_cases():
    rng = random.Random(20261205)
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    cases = []

    for text_length in TEXT_LENGTHS:
        text = "".join(rng.choices(alphabet, k=text_length))
        for pattern_length in PATTERN_LENGTHS:
            pattern = "".join(rng.choices(alphabet, k=pattern_length))
            cases.append(("random", text_length, pattern_length, text, pattern))

    text_length = 10_000
    for pattern_length in PATTERN_LENGTHS:
        cases.append(
            (
                "repeated_full_match",
                text_length,
                pattern_length,
                "A" * text_length,
                "A" * pattern_length,
            )
        )
        cases.append(
            (
                "late_mismatch",
                text_length,
                pattern_length,
                "A" * text_length,
                "A" * (pattern_length - 1) + "B",
            )
        )

    for text_length in TEXT_LENGTHS:
        for pattern_length in PATTERN_LENGTHS:
            pattern = (
                "ABCD" * (pattern_length // 4)
                + "ABCD"[: pattern_length % 4]
            )
            starts = (
                0,
                (text_length - pattern_length) // 2,
                text_length - pattern_length,
            )
            text = list("Z" * text_length)
            for start in starts:
                text[start : start + pattern_length] = pattern
            cases.append(
                (
                    "start_middle_end",
                    text_length,
                    pattern_length,
                    "".join(text),
                    pattern,
                )
            )
    return cases


@unittest.skipUnless(
    RUN_STRESS,
    "Set STRING_SEARCH_RUN_STRESS=1 to run the large-input stress suite.",
)
class LargeInputStressTests(unittest.TestCase):
    def test_selected_large_input_matrix_against_find_reference(self):
        cases = stress_cases()
        self.assertEqual(len(cases), 32)
        print(
            "Stress conditions: 32 combinations; random=12 "
            "(n=10,000/100,000/1,000,000 x m=5/10/50/100), "
            "repeated_full_match=4 and late_mismatch=4 (n=10,000 x all m), "
            "start_middle_end=12 (all n x all m)."
        )

        for kind, text_length, pattern_length, text, pattern in cases:
            expected = find_positions(text, pattern)
            context = (
                f"type={kind}, n={text_length}, m={pattern_length}, "
                f"expected={expected!r}"
            )
            positions = naive_search(text, pattern)
            self.assertEqual(
                positions, expected, msg=f"{context}, naive={positions!r}"
            )
            counted, _ = naive_search_with_comparisons(text, pattern)
            self.assertEqual(
                counted, expected, msg=f"{context}, counted_naive={counted!r}"
            )

            positions = kmp_search(text, pattern)
            self.assertEqual(
                positions, expected, msg=f"{context}, kmp={positions!r}"
            )
            counted, _, _ = kmp_search_with_comparisons(text, pattern)
            self.assertEqual(counted, expected, msg=f"{context}, counted_kmp={counted!r}")

            for mode in RULE_MODES:
                positions = boyer_moore_search(text, pattern, mode=mode)
                self.assertEqual(
                    positions,
                    expected,
                    msg=f"{context}, mode={mode}, actual={positions!r}",
                )
                counted, _ = boyer_moore_search_with_stats(
                    text, pattern, mode=mode
                )
                self.assertEqual(
                    counted,
                    expected,
                    msg=f"{context}, mode={mode}, counted={counted!r}",
                )
            print(
                f"  {kind}: n={text_length}, m={pattern_length}, "
                f"matches={len(expected)}"
            )

        self.assertEqual(len(cases), 32)


if __name__ == "__main__":
    unittest.main()
