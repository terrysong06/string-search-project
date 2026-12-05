import random
import unittest

from src.boyer_moore import (
    boyer_moore_search,
    boyer_moore_search_with_stats,
)
from src.kmp import kmp_search, kmp_search_with_comparisons
from src.naive import naive_search, naive_search_with_comparisons


SEEDS = (42, 123, 2026, 31415, 27182)
ALPHABET_SIZES = (2, 4, 26, 128)
RULE_MODES = ("bad_character_only", "good_suffix_only", "both")


def sliced_positions(text, pattern):
    if not pattern:
        return list(range(len(text) + 1))
    return [
        start
        for start in range(len(text) - len(pattern) + 1)
        if text[start : start + len(pattern)] == pattern
    ]


def make_case(rng, case_index):
    alphabet_size = ALPHABET_SIZES[case_index % len(ALPHABET_SIZES)]
    alphabet = tuple(chr(0x100 + index) for index in range(alphabet_size))

    if case_index < 1000:
        if case_index % 100 == 0:
            return "".join(
                rng.choice(alphabet) for _ in range(rng.randint(0, 500))
            ), ""

        pattern_length = rng.randint(1, 100)
        text_length = max(rng.randint(0, 500), pattern_length)
        if case_index % 5 == 0:
            character = rng.choice(alphabet)
            pattern = character * pattern_length
            text = character * max(text_length, pattern_length + 1)
            return text, pattern

        text = [rng.choice(alphabet) for _ in range(text_length)]
        pattern = "".join(rng.choice(alphabet) for _ in range(pattern_length))
        placement = case_index % 4
        start = (
            0
            if placement == 0
            else (text_length - pattern_length) // 2
            if placement == 1
            else text_length - pattern_length
            if placement == 2
            else rng.randint(0, text_length - pattern_length)
        )
        text[start : start + pattern_length] = pattern
        return "".join(text), pattern

    pattern_length = rng.randint(1, 100)
    forbidden = rng.choice(alphabet)
    text_alphabet = tuple(character for character in alphabet if character != forbidden)
    text_length = 0 if case_index == 1000 else rng.randint(0, 500)
    text = "".join(rng.choice(text_alphabet) for _ in range(text_length))
    pattern = forbidden + "".join(
        rng.choice(alphabet) for _ in range(pattern_length - 1)
    )
    return text, pattern


class RandomizedDifferentialTests(unittest.TestCase):
    def test_seeded_randomized_searches_against_slicing_reference(self):
        checked = 0
        presence_counts = {True: 0, False: 0}
        alphabet_counts = dict.fromkeys(ALPHABET_SIZES, 0)
        empty_patterns = 0
        for seed in SEEDS:
            rng = random.Random(seed)
            replay_rng = random.Random(seed)
            for case_index in range(2000):
                text, pattern = make_case(rng, case_index)
                self.assertEqual(
                    (text, pattern),
                    make_case(replay_rng, case_index),
                    msg=f"seed={seed}, case_index={case_index}: generation is not repeatable",
                )
                expected = sliced_positions(text, pattern)
                expected_presence = case_index < 1000
                actual_presence = bool(expected)
                context = (
                    f"seed={seed}, text={text!r}, pattern={pattern!r}, "
                    f"expected={expected!r}, expected_presence={expected_presence}, "
                    f"actual_presence={actual_presence}"
                )
                self.assertEqual(actual_presence, expected_presence, msg=context)
                presence_counts[actual_presence] += 1
                alphabet_counts[
                    ALPHABET_SIZES[case_index % len(ALPHABET_SIZES)]
                ] += 1
                empty_patterns += pattern == ""
                self.assertLessEqual(len(text), 500, msg=context)
                self.assertLessEqual(len(pattern), 100, msg=context)

                ordinary = naive_search(text, pattern)
                counted, _ = naive_search_with_comparisons(text, pattern)
                self.assertEqual(
                    ordinary, expected, msg=f"{context}, actual={ordinary!r}"
                )
                self.assertEqual(
                    counted, expected, msg=f"{context}, actual={counted!r}"
                )

                ordinary = kmp_search(text, pattern)
                counted, _, _ = kmp_search_with_comparisons(text, pattern)
                self.assertEqual(
                    ordinary, expected, msg=f"{context}, actual={ordinary!r}"
                )
                self.assertEqual(
                    counted, expected, msg=f"{context}, actual={counted!r}"
                )

                for mode in RULE_MODES:
                    for experiment_mode in ("default", "controlled"):
                        ordinary = boyer_moore_search(
                            text,
                            pattern,
                            mode=mode,
                            experiment_mode=experiment_mode,
                        )
                        counted, _ = boyer_moore_search_with_stats(
                            text,
                            pattern,
                            mode=mode,
                            experiment_mode=experiment_mode,
                        )
                        self.assertEqual(
                            ordinary,
                            expected,
                            msg=(
                                f"{context}, mode={mode}, "
                                f"experiment_mode={experiment_mode}, "
                                f"actual={ordinary!r}"
                            ),
                        )
                        self.assertEqual(
                            counted,
                            expected,
                            msg=(
                                f"{context}, mode={mode}, "
                                f"experiment_mode={experiment_mode}, "
                                f"actual={counted!r}"
                            ),
                        )
                checked += 1

        self.assertEqual(checked, 10_000)
        self.assertEqual(presence_counts, {True: 5000, False: 5000})
        self.assertEqual(alphabet_counts, dict.fromkeys(ALPHABET_SIZES, 2500))
        self.assertEqual(empty_patterns, 50)
        print(
            "Randomized input combinations checked: 10,000 "
            f"(seeds={SEEDS}, 2,000 per seed, "
            f"presence={presence_counts}, alphabets={alphabet_counts})"
        )


if __name__ == "__main__":
    unittest.main()
