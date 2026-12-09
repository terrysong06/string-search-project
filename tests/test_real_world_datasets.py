import unittest

from experiments.datasets import independent_positions
from experiments.real_world_datasets import (
    extract_gutenberg_body,
    make_dataset_case,
)


class RealWorldDatasetTests(unittest.TestCase):
    def test_gutenberg_extraction_normalizes_line_endings_and_excludes_boilerplate(self):
        source = (
            b"license\r\n*** START OF THE PROJECT GUTENBERG EBOOK TEST ***\r\n"
            b"Title\r\nBody\r\n*** END OF THE PROJECT GUTENBERG EBOOK TEST ***\r\n"
        )
        self.assertEqual(extract_gutenberg_body(source), "Title\nBody")

    def test_periodic_dna_absence_uses_only_the_input_alphabet(self):
        text = "ACGT" * 25
        absent = make_dataset_case(
            text=text,
            dataset_type="periodic_dna",
            pattern_length=10,
            pattern_present=False,
        )
        present = make_dataset_case(
            text=text,
            dataset_type="periodic_dna",
            pattern_length=10,
            pattern_present=True,
        )
        self.assertEqual(absent.pattern, "A" * 10)
        self.assertFalse(independent_positions(absent.text, absent.pattern))
        self.assertTrue(set(absent.pattern) <= set(absent.text))
        self.assertEqual(absent.absence_guarantee, "homopolymer_absent_from_acgt_periodic_text")
        self.assertEqual(present.pattern, text[present.selected_pattern_start :][:10])
        self.assertTrue(present.actual_pattern_present)

    def test_random_dna_absent_pattern_is_reproducible_and_same_alphabet(self):
        parameters = {
            "text": "ACGTACGT" * 100,
            "dataset_type": "random_dna",
            "pattern_length": 10,
            "pattern_present": False,
            "seed": 42,
        }
        first = make_dataset_case(**parameters)
        replay = make_dataset_case(**parameters)
        self.assertEqual(first.case_id, replay.case_id)
        self.assertEqual(first.pattern_sha256, replay.pattern_sha256)
        self.assertFalse(independent_positions(first.text, first.pattern))
        self.assertTrue(set(first.pattern) <= set(first.text))
        self.assertFalse(first.character_set_changed)
        self.assertFalse(first.extra_character_used)


if __name__ == "__main__":
    unittest.main()
