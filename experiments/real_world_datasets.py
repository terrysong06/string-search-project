"""Reproducible Project Gutenberg and simulated DNA inputs for DAY 9."""

from __future__ import annotations

import hashlib
import json
import random

from experiments.datasets import DatasetCase, independent_positions


START_MARKER = "*** START OF THE PROJECT GUTENBERG EBOOK"
END_MARKER = "*** END OF THE PROJECT GUTENBERG EBOOK"
DNA_ALPHABET = "ACGT"
TEXT_LENGTHS = (10_000, 100_000)
PATTERN_LENGTHS = (10, 50, 100)
DATASET_TYPES = ("gutenberg_english", "random_dna", "periodic_dna")
INPUT_SEED = 42


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def extract_gutenberg_body(source: bytes) -> str:
    """Decode and extract the ebook body, normalizing only line endings."""
    decoded = source.decode("utf-8-sig")
    lines = decoded.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    start = next(
        (index for index, line in enumerate(lines) if line.startswith(START_MARKER)),
        None,
    )
    end = next(
        (index for index, line in enumerate(lines) if line.startswith(END_MARKER)),
        None,
    )
    if start is None or end is None or start >= end:
        raise ValueError("Project Gutenberg start/end markers were not found in order")
    return "\n".join(lines[start + 1 : end]).strip()


def make_dataset_case(
    *,
    text: str,
    dataset_type: str,
    pattern_length: int,
    pattern_present: bool,
    seed: int = INPUT_SEED,
) -> DatasetCase:
    if dataset_type not in DATASET_TYPES:
        raise ValueError(f"dataset_type must be one of {DATASET_TYPES}")
    if not text or not 1 <= pattern_length <= len(text):
        raise ValueError("pattern_length must be positive and no longer than text")

    alphabet = tuple(dict.fromkeys(text))
    rng = random.Random(seed)
    selected_start: int | None = None
    attempts = 1
    if pattern_present:
        selected_start = rng.randrange(len(text) - pattern_length + 1)
        pattern = text[selected_start : selected_start + pattern_length]
        absence_mode = "not_applicable"
        absence_guarantee = "pattern_selected_from_unchanged_text"
    elif dataset_type == "periodic_dna":
        pattern = "A" * pattern_length
        absence_mode = "verified_same_alphabet"
        absence_guarantee = "homopolymer_absent_from_acgt_periodic_text"
    else:
        for attempts in range(1, 1_001):
            candidate = "".join(rng.choice(alphabet) for _ in range(pattern_length))
            if not independent_positions(text, candidate):
                pattern = candidate
                break
        else:
            raise RuntimeError(
                "could not sample an absent pattern within the input alphabet "
                f"after 1000 attempts (type={dataset_type}, n={len(text)}, "
                f"m={pattern_length}, seed={seed})"
            )
        absence_mode = "verified_same_alphabet"
        absence_guarantee = "conditional_same_alphabet_sampling_verified_absent"

    positions = independent_positions(text, pattern)
    actual_present = bool(positions)
    if actual_present is not pattern_present:
        raise AssertionError(
            f"requested presence does not match oracle for {dataset_type}"
        )
    if not set(pattern).issubset(set(text)):
        raise AssertionError("pattern contains a character outside the text alphabet")

    text_hash = _sha256(text)
    pattern_hash = _sha256(pattern)
    identity = {
        "dataset_type": dataset_type,
        "text_length": len(text),
        "pattern_length": pattern_length,
        "seed": seed,
        "pattern_present": pattern_present,
        "text_sha256": text_hash,
        "pattern_sha256": pattern_hash,
    }
    case_id = "case-" + hashlib.sha256(
        json.dumps(identity, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    return DatasetCase(
        case_id=case_id,
        text=text,
        pattern=pattern,
        input_type=dataset_type,
        generation_input_type=dataset_type,
        text_length=len(text),
        pattern_length=pattern_length,
        alphabet_size=len(set(text)),
        seed=seed,
        generation_attempts=attempts,
        requested_pattern_present=pattern_present,
        actual_pattern_present=actual_present,
        match_count=len(positions),
        insertion_position="selected_substring" if pattern_present else "none",
        actual_insertion_index=None,
        selected_pattern_start=selected_start,
        absence_mode=absence_mode,
        absence_guarantee=absence_guarantee,
        character_set_changed=False,
        extra_character_used=False,
        text_sha256=text_hash,
        pattern_sha256=pattern_hash,
    )


def build_dataset_cases(gutenberg_text: str) -> list[DatasetCase]:
    if len(gutenberg_text) < max(TEXT_LENGTHS):
        raise ValueError(
            f"processed Gutenberg body is shorter than {max(TEXT_LENGTHS)} characters"
        )
    cases: list[DatasetCase] = []
    for dataset_type in DATASET_TYPES:
        for text_length in TEXT_LENGTHS:
            if dataset_type == "gutenberg_english":
                text = gutenberg_text[:text_length]
            elif dataset_type == "random_dna":
                rng = random.Random(INPUT_SEED)
                sequence = "".join(
                    rng.choice(DNA_ALPHABET) for _ in range(max(TEXT_LENGTHS))
                )
                text = sequence[:text_length]
            else:
                text = (DNA_ALPHABET * ((text_length + 3) // 4))[:text_length]

            for pattern_length in PATTERN_LENGTHS:
                for pattern_present in (True, False):
                    cases.append(
                        make_dataset_case(
                            text=text,
                            dataset_type=dataset_type,
                            pattern_length=pattern_length,
                            pattern_present=pattern_present,
                        )
                    )
    return cases
